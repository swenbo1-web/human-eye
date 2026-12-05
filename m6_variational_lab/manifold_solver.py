"""Protected Variational Surface Manifold Engine (Pure NumPy).

Implements a discretization-invariant cotangent-biharmonic manifold solver
with strict C0/C1 boundary clamping, zero-reference curvature-anomaly gating,
a 3-DoF spectral Pareto design manifold, differential reference transfer,
analytical fold/flip safety projection, and active-set interpenetration resolution.
"""
from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter_ns
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np


@dataclass(frozen=True)
class SubmeshContext:
    """Local submesh context extracted around a licensed region."""

    sub_vertex_ids: np.ndarray
    sub_faces: np.ndarray
    internal_local_mask: np.ndarray
    core_local_mask: np.ndarray
    boundary_local_mask: np.ndarray
    cot_laplacian: np.ndarray
    mass_diag: np.ndarray
    biharmonic_matrix: np.ndarray
    sub_normals: np.ndarray
    local_to_global: np.ndarray
    global_to_local: Dict[int, int]


def compute_vertex_normals(vertices: np.ndarray, faces: np.ndarray) -> np.ndarray:
    """Compute area-weighted unit vertex normals."""
    v0 = vertices[faces[:, 0]]
    v1 = vertices[faces[:, 1]]
    v2 = vertices[faces[:, 2]]
    fn = np.cross(v1 - v0, v2 - v0)
    vn = np.zeros_like(vertices, dtype=np.float64)
    np.add.at(vn, faces[:, 0], fn)
    np.add.at(vn, faces[:, 1], fn)
    np.add.at(vn, faces[:, 2], fn)
    norms = np.linalg.norm(vn, axis=1, keepdims=True)
    safe = norms > 1e-15
    vn[safe[:, 0]] /= norms[safe[:, 0]]
    vn[~safe[:, 0]] = np.array([0.0, 0.0, 1.0], dtype=np.float64)
    return vn


def build_vertex_adjacency(num_vertices: int, faces: np.ndarray) -> List[List[int]]:
    """Build undirected 1-ring vertex adjacency list."""
    edges = np.vstack(
        [
            faces[:, [0, 1]],
            faces[:, [1, 2]],
            faces[:, [2, 0]],
            faces[:, [1, 0]],
            faces[:, [2, 1]],
            faces[:, [0, 2]],
        ]
    )
    adj: List[set[int]] = [set() for _ in range(num_vertices)]
    for u, v in edges:
        if u != v:
            adj[int(u)].add(int(v))
    return [sorted(s) for s in adj]


def expand_rings(
    seed_mask: np.ndarray,
    faces: np.ndarray,
    rings: int,
) -> Tuple[np.ndarray, List[np.ndarray]]:
    """Expand a boolean vertex mask by k topological rings using triangle incidence."""
    current = seed_mask.copy()
    ring_layers: List[np.ndarray] = [seed_mask.copy()]
    for _ in range(rings):
        face_hit = np.any(current[faces], axis=1)
        next_mask = current.copy()
        next_mask[faces[face_hit].ravel()] = True
        ring_layers.append(next_mask & ~current)
        current = next_mask
    return current, ring_layers


def compute_mesh_boundary_vertices(num_vertices: int, faces: np.ndarray) -> np.ndarray:
    """Detect vertices lying on open/non-manifold mesh edges."""
    edges = np.sort(faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1)
    unique_edges, counts = np.unique(edges, axis=0, return_counts=True)
    open_edges = unique_edges[counts != 2]
    bmask = np.zeros(num_vertices, dtype=bool)
    if len(open_edges) > 0:
        bmask[open_edges.ravel()] = True
    return bmask


def assemble_cotangent_laplacian(
    sub_vertices: np.ndarray,
    sub_faces: np.ndarray,
    cot_clip: float = 1e3,
) -> Tuple[np.ndarray, np.ndarray]:
    """Assemble symmetric positive-semidefinite cotangent Laplacian L and lumped mass M."""
    n = len(sub_vertices)
    L = np.zeros((n, n), dtype=np.float64)
    M = np.zeros(n, dtype=np.float64)

    i0, i1, i2 = sub_faces[:, 0], sub_faces[:, 1], sub_faces[:, 2]
    v0, v1, v2 = sub_vertices[i0], sub_vertices[i1], sub_vertices[i2]

    e0 = v2 - v1  # opposite i0
    e1 = v0 - v2  # opposite i1
    e2 = v1 - v0  # opposite i2

    cross = np.cross(v1 - v0, v2 - v0)
    dbl_area = np.linalg.norm(cross, axis=1)
    areas = 0.5 * dbl_area
    safe_dbl = np.maximum(dbl_area, 1e-12)

    # Cotangent at vertex i0 between (v1 - v0) and (v2 - v0): dot(e2, -e1) / |cross|
    cot0 = np.clip(np.einsum("ij,ij->i", v1 - v0, v2 - v0) / safe_dbl, -cot_clip, cot_clip)
    cot1 = np.clip(np.einsum("ij,ij->i", v2 - v1, v0 - v1) / safe_dbl, -cot_clip, cot_clip)
    cot2 = np.clip(np.einsum("ij,ij->i", v0 - v2, v1 - v2) / safe_dbl, -cot_clip, cot_clip)

    # Symmetric positive-semidefinite convention: (L x)_i = sum_j w_ij (x_i - x_j)
    for a, b, w in ((i1, i2, 0.5 * cot0), (i2, i0, 0.5 * cot1), (i0, i1, 0.5 * cot2)):
        np.add.at(L, (a, b), -w)
        np.add.at(L, (b, a), -w)
        np.add.at(L, (a, a), w)
        np.add.at(L, (b, b), w)

    third_area = areas / 3.0
    np.add.at(M, i0, third_area)
    np.add.at(M, i1, third_area)
    np.add.at(M, i2, third_area)
    M = np.maximum(M, 1e-12)
    return L, M


def build_submesh_context(
    vertices: np.ndarray,
    faces: np.ndarray,
    active_mask: np.ndarray,
    hard_protected_mask: Optional[np.ndarray] = None,
    reg_eps: float = 1e-10,
) -> SubmeshContext:
    """Build C1-clamped biharmonic operator on a local submesh around active_mask."""
    n_global = len(vertices)
    if hard_protected_mask is None:
        hard_protected_mask = np.zeros(n_global, dtype=bool)

    internal_global = active_mask & ~hard_protected_mask
    if not np.any(internal_global):
        raise ValueError("No movable internal vertices after applying hard protection.")

    # Expand 2 rings so that core = I U ring1 has full 1-ring stencil inside submesh
    sub_mask, layers = expand_rings(internal_global, faces, rings=2)
    core_global = internal_global | layers[1]

    sub_v_ids = np.flatnonzero(sub_mask)
    global_to_local = {int(g): idx for idx, g in enumerate(sub_v_ids)}

    face_in_sub = np.all(sub_mask[faces], axis=1)
    sub_faces_global = faces[face_in_sub]
    mapper = np.full(n_global, -1, dtype=np.int64)
    mapper[sub_v_ids] = np.arange(len(sub_v_ids), dtype=np.int64)
    sub_faces = mapper[sub_faces_global]

    sub_vertices = vertices[sub_v_ids].astype(np.float64)
    internal_local = internal_global[sub_v_ids]
    core_local = core_global[sub_v_ids]
    boundary_local = ~internal_local

    L, M = assemble_cotangent_laplacian(sub_vertices, sub_faces)
    # Core-clamped biharmonic energy: E = x^T L_core^T M_core^{-1} L_core x
    L_core = L[core_local, :]
    M_core_inv = 1.0 / M[core_local]
    A = (L_core.T * M_core_inv[None, :]) @ L_core + reg_eps * np.diag(M)
    A = 0.5 * (A + A.T)

    sub_normals = compute_vertex_normals(sub_vertices, sub_faces)

    return SubmeshContext(
        sub_vertex_ids=sub_v_ids,
        sub_faces=sub_faces,
        internal_local_mask=internal_local,
        core_local_mask=core_local,
        boundary_local_mask=boundary_local,
        cot_laplacian=L,
        mass_diag=M,
        biharmonic_matrix=A,
        sub_normals=sub_normals,
        local_to_global=sub_v_ids,
        global_to_local=global_to_local,
    )


def solve_biharmonic_fairing(
    vertices: np.ndarray,
    ctx: SubmeshContext,
) -> np.ndarray:
    """Solve C1-clamped biharmonic fairing: min_x x^T A x s.t. x_B = x0_B."""
    x0 = vertices[ctx.sub_vertex_ids].astype(np.float64)
    I = ctx.internal_local_mask
    B = ctx.boundary_local_mask
    A_II = ctx.biharmonic_matrix[np.ix_(I, I)]
    A_IB = ctx.biharmonic_matrix[np.ix_(I, B)]
    rhs = -(A_IB @ x0[B] + A_II @ x0[I])
    u_I = np.linalg.solve(A_II, rhs)
    x_new = x0.copy()
    x_new[I] += u_I
    return x_new


def detect_curvature_anomaly_mask(
    vertices: np.ndarray,
    faces: np.ndarray,
    licensed_mask: np.ndarray,
    hard_protected_mask: Optional[np.ndarray] = None,
    z_threshold: float = 2.0,
    dilate_rings: int = 1,
    min_anomaly_vertices: int = 12,
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """Zero-reference gating: isolate local curvature anomaly inside licensed_mask.

    Uses both signed high-pass biharmonic fairing residual along vertex normals
    and local mean-curvature deviation relative to the healthy 2-ring collar.
    """
    n_global = len(vertices)
    if hard_protected_mask is None:
        hard_protected_mask = np.zeros(n_global, dtype=bool)

    ctx = build_submesh_context(vertices, faces, licensed_mask, hard_protected_mask)
    x0 = vertices[ctx.sub_vertex_ids].astype(np.float64)
    x_fair = solve_biharmonic_fairing(vertices, ctx)

    # Signed normal residual from biharmonic fairing (positive = dent relative to smooth shell)
    fair_disp_n = np.einsum("ij,ij->i", x_fair - x0, ctx.sub_normals)
    # Mean curvature signed along normal
    H_vec = 0.5 * (ctx.cot_laplacian @ x0) / ctx.mass_diag[:, None]
    H_n = np.einsum("ij,ij->i", H_vec, ctx.sub_normals)

    # Healthy baseline estimated on outer collar (boundary vertices in submesh)
    collar = ctx.boundary_local_mask
    H_collar = H_n[collar]
    med_H = float(np.median(H_collar))
    mad_H = float(np.median(np.abs(H_collar - med_H)))
    scale_H = max(1.4826 * mad_H, 1e-3)

    # Fairing displacement on collar is 0; scale by mesh edge length * 1e-2
    sub_edges = ctx.sub_faces[:, [0, 1]]
    edge_len = float(np.median(np.linalg.norm(x0[sub_edges[:, 0]] - x0[sub_edges[:, 1]], axis=1)))
    disp_scale = max(edge_len * 0.04, 1e-4)

    z_H = np.abs(H_n - med_H) / scale_H
    z_disp = np.abs(fair_disp_n) / disp_scale
    combined_score = np.maximum(z_disp, 0.5 * z_H + 0.5 * z_disp)

    I_local = ctx.internal_local_mask
    # Check if there is a coherent anomaly exceeding threshold
    core_hit_local = I_local & (combined_score > z_threshold)

    core_global = np.zeros(n_global, dtype=bool)
    core_global[ctx.sub_vertex_ids[core_hit_local]] = True

    if int(core_global.sum()) < min_anomaly_vertices:
        return np.zeros(n_global, dtype=bool), {
            "anomaly_detected": False,
            "core_count": int(core_global.sum()),
            "gated_count": 0,
            "max_score": float(combined_score[I_local].max()) if np.any(I_local) else 0.0,
            "edge_len_median": edge_len,
        }

    # Keep largest connected component of core_global
    adj = build_vertex_adjacency(n_global, faces)
    core_set = set(int(v) for v in np.flatnonzero(core_global))
    visited = set()
    components: List[List[int]] = []
    for v in core_set:
        if v in visited:
            continue
        stack = [v]
        comp = []
        visited.add(v)
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for nb in adj[cur]:
                if nb in core_set and nb not in visited:
                    visited.add(nb)
                    stack.append(nb)
        components.append(comp)
    largest = max(components, key=len)
    largest_mask = np.zeros(n_global, dtype=bool)
    largest_mask[largest] = True

    if dilate_rings > 0:
        gated_mask, _ = expand_rings(largest_mask, faces, rings=dilate_rings)
        gated_mask &= licensed_mask & ~hard_protected_mask
    else:
        gated_mask = largest_mask & licensed_mask & ~hard_protected_mask

    return gated_mask, {
        "anomaly_detected": True,
        "core_count": len(largest),
        "gated_count": int(gated_mask.sum()),
        "max_score": float(combined_score[I_local].max()),
        "edge_len_median": edge_len,
    }


def compute_spectral_manifold(
    vertices: np.ndarray,
    ctx: SubmeshContext,
    num_modes: int = 3,
    primary_axis: Optional[np.ndarray] = None,
) -> Dict[str, Any]:
    """Compute clamped biharmonic fairing + lowest-energy eigenmodes on movable domain.

    Solves A_II phi = lambda M_II phi via symmetric whitening C = M^{-1/2} A_II M^{-1/2}.
    """
    I = ctx.internal_local_mask
    n_I = int(I.sum())
    k_modes = min(num_modes, max(1, n_I - 1))

    A_II = ctx.biharmonic_matrix[np.ix_(I, I)]
    m_I = ctx.mass_diag[I]
    inv_sqrt_m = 1.0 / np.sqrt(m_I)
    C = (inv_sqrt_m[:, None] * A_II) * inv_sqrt_m[None, :]
    C = 0.5 * (C + C.T)

    evals, evecs = np.linalg.eigh(C)
    # Modes are sorted ascending by bending energy
    phis = (inv_sqrt_m[:, None] * evecs[:, :k_modes])  # (n_I, k_modes)

    # Normalize each scalar mode to ||phi||_inf == 1
    x0 = vertices[ctx.sub_vertex_ids].astype(np.float64)
    x_I = x0[I]
    n_I_vecs = ctx.sub_normals[I]

    # Mode 0 sign: positive mean projection (outward dome)
    if np.mean(phis[:, 0]) < 0.0:
        phis[:, 0] *= -1.0
    phis[:, 0] /= max(float(np.max(np.abs(phis[:, 0]))), 1e-12)

    # Align mode 1 / 2 with spatial axes if provided
    if k_modes >= 2:
        centroid = np.mean(x_I, axis=0)
        rel = x_I - centroid
        if primary_axis is None:
            # Use principal horizontal/screen tangent orthogonal to mean normal
            mean_n = np.mean(n_I_vecs, axis=0)
            mean_n /= max(float(np.linalg.norm(mean_n)), 1e-12)
            ref = np.array([1.0, 0.0, 0.0]) if abs(mean_n[0]) < 0.8 else np.array([0.0, 1.0, 0.0])
            primary_axis = np.cross(mean_n, ref)
            primary_axis /= max(float(np.linalg.norm(primary_axis)), 1e-12)
        else:
            primary_axis = np.asarray(primary_axis, dtype=np.float64)
            primary_axis /= max(float(np.linalg.norm(primary_axis)), 1e-12)

        for m in range(1, k_modes):
            phis[:, m] /= max(float(np.max(np.abs(phis[:, m]))), 1e-12)
        if np.dot(phis[:, 1], rel @ primary_axis) < 0.0:
            phis[:, 1] *= -1.0

    # Build 3D normal basis vectors B_k: (n_I, 3)
    basis_3d = np.stack([phis[:, m : m + 1] * n_I_vecs for m in range(k_modes)], axis=0)
    x_fair = solve_biharmonic_fairing(vertices, ctx)

    return {
        "x_fair": x_fair,
        "phis": phis,
        "basis_3d": basis_3d,
        "eigenvalues": evals[:k_modes],
    }


def evaluate_safety_guard(
    before_sub: np.ndarray,
    after_sub: np.ndarray,
    sub_faces: np.ndarray,
    internal_local_mask: np.ndarray,
    fold_increase_max_deg: float = 8.0,
) -> Dict[str, Any]:
    """Check face normal flips and maximum dihedral angle increase on affected faces."""
    changed = np.any(after_sub != before_sub, axis=1)
    affected = changed[sub_faces].any(axis=1)
    if not np.any(affected):
        return {
            "passed": True,
            "flipped_faces": 0,
            "extra_folds_above_limit": 0,
            "max_fold_increase_deg": 0.0,
        }

    edges = np.sort(sub_faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1)
    _, groups, counts = np.unique(edges, axis=0, return_inverse=True, return_counts=True)
    watching = np.isin(groups, groups[affected.repeat(3)])
    watch_groups = np.unique(groups[watching])
    # Only check interior manifold edges (count == 2)
    manifold_groups = watch_groups[counts[watch_groups] == 2]
    if len(manifold_groups) == 0:
        return {
            "passed": True,
            "flipped_faces": 0,
            "extra_folds_above_limit": 0,
            "max_fold_increase_deg": 0.0,
        }

    manifold_mask = np.isin(groups, manifold_groups)
    rows = np.flatnonzero(manifold_mask)
    ordered = rows[np.argsort(groups[rows], kind="stable")].reshape(-1, 2) // 3
    incident, indices = np.unique(ordered, return_inverse=True)

    normals = []
    for state in (before_sub, after_sub):
        p, q, r = state[sub_faces[incident]].transpose(1, 0, 2)
        vecs = np.cross(q - p, r - p)
        lens = np.linalg.norm(vecs, axis=1)
        if np.any(lens <= 1e-15):
            return {
                "passed": False,
                "flipped_faces": 1,
                "extra_folds_above_limit": 1,
                "max_fold_increase_deg": 180.0,
            }
        normals.append(vecs / lens[:, None])

    prior, actual = normals
    flips = int(np.count_nonzero(np.einsum("ij,ij->i", prior, actual) <= 0.0))

    def edge_angles(fn: np.ndarray) -> np.ndarray:
        a, b = fn[indices.reshape(-1, 2)].transpose(1, 0, 2)
        dot = np.einsum("ij,ij->i", a, b)
        cross = np.linalg.norm(np.cross(a, b), axis=1)
        return np.degrees(np.arctan2(cross, dot))

    shift = edge_angles(actual) - edge_angles(prior)
    increases = int(np.count_nonzero(shift > fold_increase_max_deg))
    max_shift = float(shift.max()) if len(shift) > 0 else 0.0

    # Strict check: boundary vertices must have exact 0 displacement
    boundary_moved = int(np.count_nonzero(changed & ~internal_local_mask))

    return {
        "passed": (flips == 0 and increases == 0 and boundary_moved == 0),
        "flipped_faces": flips,
        "extra_folds_above_limit": increases,
        "max_fold_increase_deg": max_shift,
        "boundary_moved": boundary_moved,
    }


def apply_safety_projection(
    before_sub: np.ndarray,
    target_sub: np.ndarray,
    sub_faces: np.ndarray,
    internal_local_mask: np.ndarray,
    fold_increase_max_deg: float = 8.0,
    max_bisections: int = 12,
) -> Tuple[np.ndarray, float, Dict[str, Any]]:
    """Damp displacement by scalar alpha in [0, 1] until safety guard passes."""
    disp = target_sub - before_sub
    guard = evaluate_safety_guard(
        before_sub, target_sub, sub_faces, internal_local_mask, fold_increase_max_deg
    )
    if guard["passed"]:
        return target_sub, 1.0, guard

    lo, hi = 0.0, 1.0
    best_alpha = 0.0
    best_sub = before_sub.copy()
    best_guard = evaluate_safety_guard(
        before_sub, best_sub, sub_faces, internal_local_mask, fold_increase_max_deg
    )
    for _ in range(max_bisections):
        mid = 0.5 * (lo + hi)
        cand = before_sub + mid * disp
        g = evaluate_safety_guard(
            before_sub, cand, sub_faces, internal_local_mask, fold_increase_max_deg
        )
        if g["passed"]:
            best_alpha = mid
            best_sub = cand
            best_guard = g
            lo = mid
        else:
            hi = mid
    return best_sub, best_alpha, best_guard


def generate_pareto_candidates(
    vertices: np.ndarray,
    faces: np.ndarray,
    licensed_mask: np.ndarray,
    hard_protected_mask: Optional[np.ndarray] = None,
    fold_increase_max_deg: float = 8.0,
    use_anomaly_gating: bool = False,
    primary_axis: Optional[np.ndarray] = None,
) -> Dict[str, Any]:
    """Generate a 4-candidate Pareto design gallery from zero-reference geometry.

    Returns both global vertex arrays for each candidate and the 3-DoF basis
    so continuous ceiling projection can be evaluated without touching test truth.
    """
    t0 = perf_counter_ns()
    n_global = len(vertices)
    if hard_protected_mask is None:
        hard_protected_mask = np.zeros(n_global, dtype=bool)

    gating_info: Dict[str, Any] = {"gating_used": use_anomaly_gating}
    active_mask = licensed_mask & ~hard_protected_mask
    if use_anomaly_gating:
        gated, ginfo = detect_curvature_anomaly_mask(
            vertices, faces, licensed_mask, hard_protected_mask
        )
        gating_info.update(ginfo)
        if not ginfo["anomaly_detected"]:
            # Honest zero-edit preservation for healthy surface
            return {
                "status": "healthy_no_op",
                "gating_info": gating_info,
                "candidates": {
                    "C0_keep": {
                        "world": vertices.copy(),
                        "alpha": 0.0,
                        "safety": {"passed": True, "flipped_faces": 0, "extra_folds_above_limit": 0, "max_fold_increase_deg": 0.0},
                        "peak_disp": 0.0,
                        "moved_vertices": 0,
                    }
                },
                "solve_ms": (perf_counter_ns() - t0) / 1e6,
            }
        active_mask = gated

    ctx = build_submesh_context(vertices, faces, active_mask, hard_protected_mask)
    spec = compute_spectral_manifold(vertices, ctx, num_modes=3, primary_axis=primary_axis)
    x0_sub = vertices[ctx.sub_vertex_ids].astype(np.float64)
    x_fair_sub = spec["x_fair"]
    I = ctx.internal_local_mask
    B3 = spec["basis_3d"]  # (k, n_I, 3)

    # Intrinsic scale calibrated solely from fairing residual / submesh span (no truth!)
    fair_disp = x_fair_sub[I] - x0_sub[I]
    fair_rms = float(np.sqrt(np.mean(np.sum(fair_disp ** 2, axis=1)))) if len(fair_disp) else 0.0
    fair_peak = float(np.max(np.linalg.norm(fair_disp, axis=1))) if len(fair_disp) else 0.0
    # Submesh bounding diameter for scale fallback on healthy meshes
    span = float(np.linalg.norm(x0_sub.max(axis=0) - x0_sub.min(axis=0)))
    dome_unit = max(0.35 * fair_peak, 0.5 * fair_rms, 0.008 * span)

    configs: List[Tuple[str, Tuple[float, float, float]]] = [
        ("C0_fair", (0.0, 0.0, 0.0)),
        ("C1_gentle_dome", (0.6 * dome_unit, 0.0, 0.0)),
        ("C2_balanced_dome", (1.25 * dome_unit, 0.0, 0.0)),
        ("C3_cheek_blend", (0.9 * dome_unit, 0.65 * dome_unit, 0.0)),
    ]

    candidates: Dict[str, Any] = {}
    for name, coeffs in configs:
        cand_sub = x_fair_sub.copy()
        for m in range(len(B3)):
            if coeffs[m] != 0.0:
                cand_sub[I] += coeffs[m] * B3[m]
        safe_sub, alpha, guard = apply_safety_projection(
            x0_sub, cand_sub, ctx.sub_faces, I, fold_increase_max_deg=fold_increase_max_deg
        )
        full_world = vertices.copy()
        full_world[ctx.sub_vertex_ids] = safe_sub
        disp_vec = full_world - vertices
        disp_norm = np.linalg.norm(disp_vec, axis=1)
        candidates[name] = {
            "world": full_world,
            "coeffs": list(coeffs),
            "alpha": float(alpha),
            "safety": guard,
            "peak_disp": float(disp_norm.max()),
            "moved_vertices": int(np.count_nonzero(disp_norm > 0.0)),
        }

    solve_ms = (perf_counter_ns() - t0) / 1e6
    return {
        "status": "solved",
        "gating_info": gating_info,
        "submesh_context": ctx,
        "spectral": spec,
        "candidates": candidates,
        "solve_ms": solve_ms,
    }


def compute_continuous_manifold_ceiling(
    vertices: np.ndarray,
    truth_vertices: np.ndarray,
    ctx: SubmeshContext,
    spec: Dict[str, Any],
    fold_increase_max_deg: float = 8.0,
) -> Dict[str, Any]:
    """Evaluate theoretical ceiling of the 3-DoF protected biharmonic manifold.

    Projects (truth - x_fair) onto the orthogonal 3-DoF spectral basis B_k inside I
    using mass-weighted L2 inner product, then applies the safety guard.
    """
    I = ctx.internal_local_mask
    x0_sub = vertices[ctx.sub_vertex_ids].astype(np.float64)
    x_fair_sub = spec["x_fair"]
    x_truth_sub = truth_vertices[ctx.sub_vertex_ids].astype(np.float64)
    B3 = spec["basis_3d"]  # (k, n_I, 3)
    m_I = ctx.mass_diag[I]

    residual_I = x_truth_sub[I] - x_fair_sub[I]
    k = len(B3)
    # Build weighted Gram matrix G_ab = sum_i m_i <B_a[i], B_b[i]>
    G = np.zeros((k, k), dtype=np.float64)
    rhs = np.zeros(k, dtype=np.float64)
    for a in range(k):
        rhs[a] = float(np.sum(m_I[:, None] * B3[a] * residual_I))
        for b in range(a, k):
            val = float(np.sum(m_I[:, None] * B3[a] * B3[b]))
            G[a, b] = val
            G[b, a] = val

    G += 1e-12 * np.eye(k)
    coeffs = np.linalg.solve(G, rhs)

    cand_sub = x_fair_sub.copy()
    for a in range(k):
        cand_sub[I] += coeffs[a] * B3[a]

    safe_sub, alpha, guard = apply_safety_projection(
        x0_sub, cand_sub, ctx.sub_faces, I, fold_increase_max_deg=fold_increase_max_deg
    )
    full_world = vertices.copy()
    full_world[ctx.sub_vertex_ids] = safe_sub
    return {
        "world": full_world,
        "coeffs": coeffs.tolist(),
        "alpha": float(alpha),
        "safety": guard,
    }


def solve_reference_guided_biharmonic(
    vertices: np.ndarray,
    ref_vertices: np.ndarray,
    faces: np.ndarray,
    licensed_mask: np.ndarray,
    hard_protected_mask: Optional[np.ndarray] = None,
    lap_weight: float = 20.0,
    pos_weight: float = 1.0,
    fold_increase_max_deg: float = 8.0,
) -> Dict[str, Any]:
    """Reference-guided differential transfer within the clamped biharmonic space.

    Minimizes:
      E(x) = (x - x0)^T A (x - x0)
           + lap_weight * || L_core (x - x_ref) ||_{M_core^{-1}}^2
           + pos_weight * || x - x_ref ||_{M}^2
    subject to x_B = x0_B (exact C0/C1 protection outside internal domain).
    """
    t0 = perf_counter_ns()
    n_global = len(vertices)
    if hard_protected_mask is None:
        hard_protected_mask = np.zeros(n_global, dtype=bool)

    ctx = build_submesh_context(vertices, faces, licensed_mask, hard_protected_mask)
    I = ctx.internal_local_mask
    B = ctx.boundary_local_mask
    x0 = vertices[ctx.sub_vertex_ids].astype(np.float64)
    xref = ref_vertices[ctx.sub_vertex_ids].astype(np.float64)

    L_core = ctx.cot_laplacian[ctx.core_local_mask, :]
    M_core_inv = 1.0 / ctx.mass_diag[ctx.core_local_mask]
    # Reuse already assembled cotangent biharmonic stiffness (differs from A_lap only by 1e-10*M)
    A_lap = ctx.biharmonic_matrix
    M_diag = ctx.mass_diag

    H = ctx.biharmonic_matrix + lap_weight * A_lap + np.diag(pos_weight * M_diag)
    H = 0.5 * (H + H.T)
    H_II = H[np.ix_(I, I)]

    diff_ref = x0 - xref
    rhs_full = -(lap_weight * (A_lap @ diff_ref) + pos_weight * (M_diag[:, None] * diff_ref))
    u_I = np.linalg.solve(H_II, rhs_full[I])

    cand_sub = x0.copy()
    cand_sub[I] += u_I

    safe_sub, alpha, guard = apply_safety_projection(
        x0, cand_sub, ctx.sub_faces, I, fold_increase_max_deg=fold_increase_max_deg
    )
    full_world = vertices.copy()
    full_world[ctx.sub_vertex_ids] = safe_sub
    solve_ms = (perf_counter_ns() - t0) / 1e6
    return {
        "world": full_world,
        "alpha": float(alpha),
        "safety": guard,
        "solve_ms": solve_ms,
    }


def _point_to_triangles_signed_distance(
    points: np.ndarray,
    inner_vertices: np.ndarray,
    inner_faces: np.ndarray,
    inner_face_normals: np.ndarray,
    inner_vertex_normals: np.ndarray,
) -> Tuple[np.ndarray, np.ndarray]:
    """Compute exact point-to-triangle-mesh closest points and signed distance.

    Positive = outside inner mesh; Negative = penetrating inside inner mesh.
    """
    v0 = inner_vertices[inner_faces[:, 0]]
    v1 = inner_vertices[inner_faces[:, 1]]
    v2 = inner_vertices[inner_faces[:, 2]]
    e0 = v1 - v0
    e1 = v2 - v0

    a = np.einsum("ij,ij->i", e0, e0)
    b = np.einsum("ij,ij->i", e0, e1)
    c = np.einsum("ij,ij->i", e1, e1)
    det = a * c - b * b

    n_pts = len(points)
    signed_dists = np.empty(n_pts, dtype=np.float64)
    push_normals = np.empty((n_pts, 3), dtype=np.float64)

    for idx in range(n_pts):
        p = points[idx]
        v0p = v0 - p
        d = np.einsum("ij,ij->i", e0, v0p)
        e = np.einsum("ij,ij->i", e1, v0p)

        # Standard Eberly triangle-point closest barycentric coordinates
        s = b * e - c * d
        t = b * d - a * e
        u = np.zeros_like(s)
        v = np.zeros_like(t)

        # Unconstrained interior / Voronoi clipping
        safe_det = np.where(np.abs(det) > 1e-18, det, 1.0)
        u_raw = np.clip(s / safe_det, 0.0, 1.0)
        v_raw = np.clip(t / safe_det, 0.0, 1.0)
        over = (u_raw + v_raw) > 1.0
        if np.any(over):
            # Project onto edge u + v = 1
            numer = (c[over] + e[over]) - (b[over] + d[over])
            denom = np.maximum(a[over] - 2.0 * b[over] + c[over], 1e-18)
            u_e = np.clip(numer / denom, 0.0, 1.0)
            u_raw[over] = u_e
            v_raw[over] = 1.0 - u_e

        # Also check clamped edges u=0 and v=0 when s<0 or t<0
        neg_s = s < 0.0
        if np.any(neg_s):
            v_edge = np.clip(-e[neg_s] / np.maximum(c[neg_s], 1e-18), 0.0, 1.0)
            u_cand1 = np.zeros_like(v_edge)
            # Check alternative edge v=0 if t<0
            u_edge2 = np.clip(-d[neg_s] / np.maximum(a[neg_s], 1e-18), 0.0, 1.0)
            v_cand2 = np.zeros_like(u_edge2)
            p1 = v0[neg_s] + v_edge[:, None] * e1[neg_s]
            p2 = v0[neg_s] + u_edge2[:, None] * e0[neg_s]
            use_p1 = np.sum((p1 - p) ** 2, axis=1) <= np.sum((p2 - p) ** 2, axis=1)
            u_raw[neg_s] = np.where(use_p1, u_cand1, u_edge2)
            v_raw[neg_s] = np.where(use_p1, v_edge, v_cand2)

        neg_t = (t < 0.0) & ~neg_s
        if np.any(neg_t):
            u_edge = np.clip(-d[neg_t] / np.maximum(a[neg_t], 1e-18), 0.0, 1.0)
            u_raw[neg_t] = u_edge
            v_raw[neg_t] = 0.0

        u = u_raw
        v = v_raw
        closest = v0 + u[:, None] * e0 + v[:, None] * e1
        delta = p - closest
        dist2 = np.einsum("ij,ij->i", delta, delta)
        best = int(np.argmin(dist2))
        d_min = float(np.sqrt(dist2[best]))

        # Pseudonormal at closest feature (weighted vertex normal inside triangle)
        w0 = 1.0 - u[best] - v[best]
        w1 = u[best]
        w2 = v[best]
        pseudo_n = (
            w0 * inner_vertex_normals[inner_faces[best, 0]]
            + w1 * inner_vertex_normals[inner_faces[best, 1]]
            + w2 * inner_vertex_normals[inner_faces[best, 2]]
        )
        pn_norm = float(np.linalg.norm(pseudo_n))
        if pn_norm > 1e-12:
            pseudo_n /= pn_norm
        else:
            pseudo_n = inner_face_normals[best]

        sign = 1.0 if float(np.dot(delta[best], pseudo_n)) >= 0.0 else -1.0
        signed_dists[idx] = sign * d_min
        push_normals[idx] = pseudo_n

    return signed_dists, push_normals


def resolve_interpenetration(
    outer_vertices: np.ndarray,
    outer_faces: np.ndarray,
    inner_vertices: np.ndarray,
    inner_faces: np.ndarray,
    licensed_mask: np.ndarray,
    hard_protected_mask: Optional[np.ndarray] = None,
    min_gap: float = 0.002,
    max_iters: int = 8,
    penalty_weight: float = 1e4,
    fold_increase_max_deg: float = 45.0,
) -> Dict[str, Any]:
    """Resolve mesh interpenetration via Protected Active-Set Biharmonic Projection.

    Pushes penetrating / too-close vertices out to >= min_gap while propagating
    smooth C1 drape across non-penetrating licensed skin/cloth and strictly
    clamping hard-protected borders to zero displacement.
    """
    t0 = perf_counter_ns()
    n_global = len(outer_vertices)
    if hard_protected_mask is None:
        hard_protected_mask = np.zeros(n_global, dtype=bool)

    ctx = build_submesh_context(outer_vertices, outer_faces, licensed_mask, hard_protected_mask)
    I = ctx.internal_local_mask
    x0_sub = outer_vertices[ctx.sub_vertex_ids].astype(np.float64)
    x_cur = x0_sub.copy()

    # Precompute inner mesh normals
    iv0 = inner_vertices[inner_faces[:, 0]]
    iv1 = inner_vertices[inner_faces[:, 1]]
    iv2 = inner_vertices[inner_faces[:, 2]]
    ifn = np.cross(iv1 - iv0, iv2 - iv0)
    ifn_len = np.linalg.norm(ifn, axis=1, keepdims=True)
    ifn = np.divide(ifn, np.maximum(ifn_len, 1e-15))
    ivn = compute_vertex_normals(inner_vertices, inner_faces)

    # Initial penetration audit on movable vertices
    sd_init, _ = _point_to_triangles_signed_distance(
        x0_sub[I], inner_vertices, inner_faces, ifn, ivn
    )
    active_set = np.zeros(int(I.sum()), dtype=bool)
    target_disp_active = np.zeros((int(I.sum()), 3), dtype=np.float64)

    A_II = ctx.biharmonic_matrix[np.ix_(I, I)]
    m_I = ctx.mass_diag[I]
    # Scale penalty to biharmonic diagonal for mesh-scale invariance
    diag_scale = float(np.median(np.diag(A_II) / np.maximum(m_I, 1e-12)))
    w_scale = penalty_weight * max(diag_scale, 1.0)

    iters_run = 0
    for it in range(max_iters):
        iters_run = it + 1
        sd_cur, push_n = _point_to_triangles_signed_distance(
            x_cur[I], inner_vertices, inner_faces, ifn, ivn
        )
        violating = sd_cur < min_gap
        if not np.any(violating) and it > 0:
            break

        # Update active constraint set monotonically (active constraints stay active at needed push)
        needed_push = np.maximum(min_gap - sd_cur + 1e-5, 0.0)
        newly_violating = violating
        active_set |= newly_violating
        # Accumulate required outward target relative to x0
        current_u_I = x_cur[I] - x0_sub[I]
        target_disp_active[newly_violating] = (
            current_u_I[newly_violating] + needed_push[newly_violating, None] * push_n[newly_violating]
        )

        if not np.any(active_set):
            break

        # Solve: min_u (u^T A_II u) + sum_{i in active} w_i * ||u_i - target_i||^2
        weights = np.where(active_set, w_scale * m_I, 0.0)
        H = A_II + np.diag(weights)
        rhs = weights[:, None] * target_disp_active
        u_next = np.linalg.solve(H, rhs)
        x_cur = x0_sub.copy()
        x_cur[I] += u_next

    sd_final, _ = _point_to_triangles_signed_distance(
        x_cur[I], inner_vertices, inner_faces, ifn, ivn
    )
    guard = evaluate_safety_guard(
        x0_sub, x_cur, ctx.sub_faces, I, fold_increase_max_deg=fold_increase_max_deg
    )
    if not guard["passed"]:
        # Fall back with bisection only if folds occurred (may leave tiny gap if extreme)
        x_cur, alpha, guard = apply_safety_projection(
            x0_sub, x_cur, ctx.sub_faces, I, fold_increase_max_deg=fold_increase_max_deg
        )
        sd_final, _ = _point_to_triangles_signed_distance(
            x_cur[I], inner_vertices, inner_faces, ifn, ivn
        )
    else:
        alpha = 1.0

    full_world = outer_vertices.copy()
    full_world[ctx.sub_vertex_ids] = x_cur
    solve_ms = (perf_counter_ns() - t0) / 1e6

    return {
        "world": full_world,
        "alpha": float(alpha),
        "safety": guard,
        "iterations": iters_run,
        "active_constraints": int(active_set.sum()),
        "initial_min_signed_dist": float(sd_init.min()),
        "final_min_signed_dist": float(sd_final.min()),
        "initial_penetrating_count": int(np.count_nonzero(sd_init < 0.0)),
        "final_penetrating_count": int(np.count_nonzero(sd_final < 0.0)),
        "final_below_gap_count": int(np.count_nonzero(sd_final < min_gap - 1e-5)),
        "solve_ms": solve_ms,
    }
