"""Local Mean-Value Harmonic Disk Parameterization & Cross-Topology Transfer.

Phase 6 Module A (M6-VARIATIONAL-MANIFOLD-006):
- Topological disk component decomposition (connected component + Euler chi=1 + single boundary loop).
- Pure NumPy Floater Mean-Value Harmonic UV solver (strictly positive weights even on obtuse faces).
- Two-step intrinsic donor UV sampling without Boolean mesh cuts:
    1) Project target disk boundary loop onto donor mesh to extract & parameterize donor disk D_donor -> D^2.
    2) Interpolate target boundary UVs via hit barycentrics -> solve target MVC harmonic UV -> 2D AABB-pruned
       barycentric interpolation inside D_donor (with graceful 3D closest-point fallback for out-of-disk vertices).
- Hybrid solver integrating Harmonic UV donor sampling with Phase 5 Dual-Mode Prior Critic, Adaptive Basin
  Dilation, and Local Fold-Damping Projection.
"""

from __future__ import annotations

import heapq
from time import perf_counter_ns
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from m6_variational_lab.adaptive_basin_critic import (
    apply_local_fold_damping_projection,
    dilate_anomaly_basin,
    score_prior_verified_anomaly,
)
from m6_variational_lab.context_critic import (
    score_reference_trust_critic,
    score_surface_anomaly_critic,
)
from m6_variational_lab.cross_topology_transfer import (
    _crop_reference_submesh,
    _solve_biharmonic_extension,
    mirror_mesh,
)
from m6_variational_lab.manifold_solver import (
    apply_safety_projection,
    compute_vertex_normals,
    evaluate_safety_guard,
)
from m6_variational_lab.spatial_accel import (
    fast_align_reference_collar_icp,
    fast_closest_points_on_triangles,
)
from m6_variational_lab.sparse_variational import (
    CSRMatrix,
    SparseSubmeshContext,
    build_fast_submesh_context,
    solve_pcg,
)


def _trace_boundary_loops(faces: np.ndarray) -> Tuple[List[np.ndarray], bool]:
    """Trace undirected boundary loops (edges with face incidence count == 1).

    Returns (loops, is_simple_manifold_boundary). Edges in each loop are ordered
    following directed half-edge orientation whenever possible so UV winding matches 3D faces.
    """
    if len(faces) == 0:
        return [], False

    directed: Dict[Tuple[int, int], int] = {}
    undir_counts: Dict[Tuple[int, int], int] = {}
    for f in faces:
        a, b, c = int(f[0]), int(f[1]), int(f[2])
        for u, v in ((a, b), (b, c), (c, a)):
            directed[(u, v)] = directed.get((u, v), 0) + 1
            key = (u, v) if u < v else (v, u)
            undir_counts[key] = undir_counts.get(key, 0) + 1

    # Boundary undirected edges have count == 1
    b_edges_undir = [k for k, cnt in undir_counts.items() if cnt == 1]
    if not b_edges_undir:
        return [], True

    adj: Dict[int, List[int]] = {}
    next_dir: Dict[int, List[int]] = {}
    for u, v in b_edges_undir:
        adj.setdefault(u, []).append(v)
        adj.setdefault(v, []).append(u)
        if (u, v) in directed and (v, u) not in directed:
            next_dir.setdefault(u, []).append(v)
        elif (v, u) in directed and (u, v) not in directed:
            next_dir.setdefault(v, []).append(u)

    is_simple = all(len(nbs) == 2 for nbs in adj.values())
    if not is_simple:
        return [], False

    visited_edges = set()
    loops: List[np.ndarray] = []

    for start in sorted(adj.keys()):
        for nb0 in adj[start]:
            ekey = (start, nb0) if start < nb0 else (nb0, start)
            if ekey in visited_edges:
                continue

            # Prefer oriented continuation if available
            first_next = nb0
            if start in next_dir and len(next_dir[start]) == 1:
                first_next = next_dir[start][0]

            loop = [start]
            prev = start
            cur = first_next
            visited_edges.add((start, cur) if start < cur else (cur, start))

            guard = 0
            max_steps = len(b_edges_undir) + 2
            while cur != start and guard < max_steps:
                guard += 1
                loop.append(cur)
                nbs = adj[cur]
                nxt = nbs[0] if nbs[1] == prev else nbs[1]
                ek = (cur, nxt) if cur < nxt else (nxt, cur)
                if ek in visited_edges:
                    break
                visited_edges.add(ek)
                prev, cur = cur, nxt

            if cur == start and len(loop) >= 3:
                loops.append(np.asarray(loop, dtype=np.int64))
            else:
                return [], False

    return loops, True


def extract_disk_components(sub_faces: np.ndarray, n_sub: int) -> List[Dict[str, Any]]:
    """Decompose submesh faces into connected vertex/face components and audit disk topology.

    Each component dict contains:
        verts: (Vc,) sorted submesh vertex indices
        faces: (Fc, 3) reindexed faces in 0..Vc-1
        global_to_comp: dict mapping submesh vertex index -> component local index
        loops: List[np.ndarray] of boundary loops in component-local indices
        loops_sub: List[np.ndarray] of boundary loops in submesh vertex indices
        chi: Euler characteristic V - E + F
        is_disk: True iff simple boundary manifold, len(loops) == 1, and chi == 1
    """
    if len(sub_faces) == 0 or n_sub == 0:
        return []

    v_adj: List[List[int]] = [[] for _ in range(n_sub)]
    v_faces: List[List[int]] = [[] for _ in range(n_sub)]
    for fi, f in enumerate(sub_faces):
        a, b, c = int(f[0]), int(f[1]), int(f[2])
        v_adj[a].extend((b, c))
        v_adj[b].extend((a, c))
        v_adj[c].extend((a, b))
        v_faces[a].append(fi)
        v_faces[b].append(fi)
        v_faces[c].append(fi)

    visited = np.zeros(n_sub, dtype=bool)
    components: List[Dict[str, Any]] = []

    for seed in range(n_sub):
        if visited[seed] or not v_faces[seed]:
            continue
        stack = [seed]
        visited[seed] = True
        comp_verts_list: List[int] = []
        comp_faces_set = set()
        while stack:
            u = stack.pop()
            comp_verts_list.append(u)
            for fi in v_faces[u]:
                comp_faces_set.add(fi)
            for w in v_adj[u]:
                if not visited[w]:
                    visited[w] = True
                    stack.append(w)

        comp_verts = np.sort(np.asarray(comp_verts_list, dtype=np.int64))
        remap = np.full(n_sub, -1, dtype=np.int64)
        remap[comp_verts] = np.arange(len(comp_verts), dtype=np.int64)

        raw_faces = sub_faces[sorted(comp_faces_set)]
        local_faces = remap[raw_faces]

        edges = np.sort(local_faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1)
        unique_edges = np.unique(edges, axis=0)
        v_cnt = len(comp_verts)
        e_cnt = len(unique_edges)
        f_cnt = len(local_faces)
        chi = int(v_cnt - e_cnt + f_cnt)

        loops_local, is_simple = _trace_boundary_loops(local_faces)
        loops_sub = [comp_verts[lp] for lp in loops_local]
        is_disk = bool(is_simple and (chi == 1) and (len(loops_local) == 1))

        components.append(
            {
                "verts": comp_verts,
                "faces": local_faces,
                "loops": loops_local,
                "loops_sub": loops_sub,
                "chi": chi,
                "v_count": v_cnt,
                "e_count": e_cnt,
                "f_count": f_cnt,
                "is_simple_boundary": is_simple,
                "is_disk": is_disk,
            }
        )

    components.sort(key=lambda d: d["v_count"], reverse=True)
    return components


def map_boundary_loop_to_circle(
    verts: np.ndarray,
    loop: np.ndarray,
    angle_offset: float = 0.0,
) -> np.ndarray:
    """Chord-length parameterize a closed boundary loop onto the unit circle D^2."""
    pts = verts[loop]
    nxt = np.roll(pts, -1, axis=0)
    seg_len = np.linalg.norm(nxt - pts, axis=1)
    total = float(np.sum(seg_len))
    if total <= 1e-15:
        thetas = np.linspace(0.0, 2.0 * np.pi, len(loop), endpoint=False) + angle_offset
    else:
        cum = np.concatenate(([0.0], np.cumsum(seg_len[:-1])))
        thetas = (2.0 * np.pi) * (cum / total) + angle_offset
    return np.stack((np.cos(thetas), np.sin(thetas)), axis=1).astype(np.float64)


def _solve_bicgstab(A_csr: CSRMatrix, rhs: np.ndarray, tol: float = 1e-10, max_iter: int = 1200) -> np.ndarray:
    """Jacobi-preconditioned BiCGSTAB for non-symmetric sparse linear systems (pure NumPy)."""
    n = A_csr.nrows
    if n == 0:
        return np.zeros((0, rhs.shape[1]), dtype=np.float64)
    diag = np.maximum(np.abs(A_csr.diagonal()), 1e-12)
    inv_diag = 1.0 / diag
    X = np.zeros_like(rhs, dtype=np.float64)
    for col in range(rhs.shape[1]):
        b = rhs[:, col]
        bnorm = max(float(np.linalg.norm(b)), 1e-15)
        x = np.zeros(n, dtype=np.float64)
        r = b - A_csr.matvec(x)
        if float(np.linalg.norm(r)) <= tol * bnorm:
            X[:, col] = x
            continue
        r_hat = r.copy()
        rho = 1.0
        alpha = 1.0
        omega = 1.0
        v = np.zeros(n, dtype=np.float64)
        p = np.zeros(n, dtype=np.float64)
        for _ in range(max_iter):
            rho_new = float(np.dot(r_hat, r))
            if abs(rho_new) < 1e-30:
                break
            beta = (rho_new / rho) * (alpha / omega) if abs(rho * omega) > 1e-30 else 0.0
            p = r + beta * (p - omega * v)
            y = inv_diag * p
            v = A_csr.matvec(y)
            denom = float(np.dot(r_hat, v))
            if abs(denom) < 1e-30:
                break
            alpha = rho_new / denom
            s = r - alpha * v
            if float(np.linalg.norm(s)) <= tol * bnorm:
                x = x + alpha * y
                break
            z = inv_diag * s
            t = A_csr.matvec(z)
            tt = float(np.dot(t, t))
            if tt < 1e-30:
                break
            omega = float(np.dot(t, s)) / tt
            x = x + alpha * y + omega * z
            r = s - omega * t
            rho = rho_new
            if float(np.linalg.norm(r)) <= tol * bnorm:
                break
        X[:, col] = x
    return X


def solve_mean_value_harmonic_uv(
    verts: np.ndarray,
    faces: np.ndarray,
    boundary_ids: np.ndarray,
    boundary_uv: np.ndarray,
    dense_threshold: int = 1200,
) -> np.ndarray:
    """Solve Floater Mean-Value Harmonic UV parameterization on a disk patch.

    Every directed interior weight w_{i->j} accumulates tan(alpha_i / 2) / ||v_j - v_i||
    over the two incident triangles sharing directed edge (i, j). Because tan(alpha/2) > 0
    for all 0 < alpha < pi, off-diagonal weights remain strictly positive even on obtuse faces,
    ensuring an M-matrix system and bijective interior coordinates inside convex UV boundaries.
    """
    n_v = len(verts)
    uv = np.zeros((n_v, 2), dtype=np.float64)
    if n_v == 0 or len(boundary_ids) == 0:
        return uv

    boundary_ids = np.asarray(boundary_ids, dtype=np.int64)
    boundary_uv = np.asarray(boundary_uv, dtype=np.float64)
    uv[boundary_ids] = boundary_uv

    is_boundary = np.zeros(n_v, dtype=bool)
    is_boundary[boundary_ids] = True
    internal_ids = np.flatnonzero(~is_boundary)
    n_I = len(internal_ids)
    if n_I == 0:
        return uv

    # Vectorized accumulation of directed Mean-Value weights (i -> j)
    v0 = verts[faces[:, 0]]
    v1 = verts[faces[:, 1]]
    v2 = verts[faces[:, 2]]
    e01 = v1 - v0
    e12 = v2 - v1
    e20 = v0 - v2

    l01 = np.maximum(np.linalg.norm(e01, axis=1), 1e-12)
    l12 = np.maximum(np.linalg.norm(e12, axis=1), 1e-12)
    l20 = np.maximum(np.linalg.norm(e20, axis=1), 1e-12)

    twice_area = np.linalg.norm(np.cross(e01, -e20), axis=1)
    twice_area = np.maximum(twice_area, 1e-16)

    # Half-angle tangent at each triangle corner via tan(a/2) = sin(a) / (1 + cos(a)) = 2A / (l1*l2 + dot)
    denom0 = np.maximum(l01 * l20 + np.einsum("ij,ij->i", e01, -e20), 1e-12)
    denom1 = np.maximum(l12 * l01 + np.einsum("ij,ij->i", e12, -e01), 1e-12)
    denom2 = np.maximum(l20 * l12 + np.einsum("ij,ij->i", e20, -e12), 1e-12)

    tan_half0 = np.clip(twice_area / denom0, 1e-6, 1e4)
    tan_half1 = np.clip(twice_area / denom1, 1e-6, 1e4)
    tan_half2 = np.clip(twice_area / denom2, 1e-6, 1e4)

    i0, i1, i2 = faces[:, 0], faces[:, 1], faces[:, 2]
    src = np.concatenate((i0, i0, i1, i1, i2, i2))
    dst = np.concatenate((i1, i2, i2, i0, i0, i1))
    wts = np.concatenate(
        (
            tan_half0 / l01,
            tan_half0 / l20,
            tan_half1 / l12,
            tan_half1 / l01,
            tan_half2 / l20,
            tan_half2 / l12,
        )
    )

    # Filter strictly to rows belonging to internal vertices
    global_to_I = np.full(n_v, -1, dtype=np.int64)
    global_to_I[internal_ids] = np.arange(n_I, dtype=np.int64)
    row_I = global_to_I[src]
    keep = row_I >= 0
    row_I = row_I[keep]
    dst_k = dst[keep]
    wts_k = wts[keep]

    row_sum = np.zeros(n_I, dtype=np.float64)
    np.add.at(row_sum, row_I, wts_k)
    row_sum = np.maximum(row_sum, 1e-14)
    norm_wts = wts_k / row_sum[row_I]

    rhs = np.zeros((n_I, 2), dtype=np.float64)
    dst_is_B = is_boundary[dst_k]
    if np.any(dst_is_B):
        np.add.at(rhs, row_I[dst_is_B], norm_wts[dst_is_B, None] * uv[dst_k[dst_is_B]])

    # Build normalized A_II matrix for interior-to-interior edges
    dst_is_I = ~dst_is_B
    ii_rows = row_I[dst_is_I]
    ii_cols = global_to_I[dst_k[dst_is_I]]
    ii_vals = -norm_wts[dst_is_I]

    if n_I <= dense_threshold:
        A_II = np.eye(n_I, dtype=np.float64)
        np.add.at(A_II, (ii_rows, ii_cols), ii_vals)
        uv_I = np.linalg.solve(A_II, rhs)
    else:
        all_rows = np.concatenate((np.arange(n_I, dtype=np.int64), ii_rows))
        all_cols = np.concatenate((np.arange(n_I, dtype=np.int64), ii_cols))
        all_vals = np.concatenate((np.ones(n_I, dtype=np.float64), ii_vals))
        keys = all_rows * n_I + all_cols
        order = np.argsort(keys)
        keys_s = keys[order]
        vals_s = all_vals[order]
        uniq_mask = np.concatenate(([True], keys_s[1:] != keys_s[:-1]))
        uniq_idx = np.flatnonzero(uniq_mask)
        summed = np.add.reduceat(vals_s, uniq_idx)
        u_rows = keys_s[uniq_idx] // n_I
        u_cols = keys_s[uniq_idx] % n_I
        indptr = np.zeros(n_I + 1, dtype=np.int64)
        np.add.at(indptr[1:], u_rows, 1)
        np.cumsum(indptr, out=indptr)
        A_csr = CSRMatrix(n_I, n_I, indptr, u_cols.astype(np.int64), summed, u_rows.astype(np.int64))
        uv_I = _solve_bicgstab(A_csr, rhs)

    uv[internal_ids] = uv_I
    return uv


def count_uv_inversions(uv: np.ndarray, faces: np.ndarray, area_eps: float = 1e-14) -> int:
    """Count triangles whose UV signed orientation disagrees with the majority winding."""
    if len(faces) == 0:
        return 0
    u0 = uv[faces[:, 0]]
    u1 = uv[faces[:, 1]]
    u2 = uv[faces[:, 2]]
    d1 = u1 - u0
    d2 = u2 - u0
    signed_area = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]
    maj = 1.0 if float(np.median(signed_area)) >= 0.0 else -1.0
    return int(np.count_nonzero(signed_area * maj <= area_eps))


def _closest_points_with_barycentrics(
    points: np.ndarray,
    ref_vertices: np.ndarray,
    ref_faces: np.ndarray,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Compute exact closest points, interpolated normals, distances, hit triangles, and barycentrics.

    Uses Blender BVHTree for triangle index acceleration when available, otherwise vectorized
    AABB-pruned exact triangle distance projection in pure NumPy.
    """
    pts = np.asarray(points, dtype=np.float64)
    rv = np.asarray(ref_vertices, dtype=np.float64)
    rf = np.asarray(ref_faces, dtype=np.int64)
    n_pts = len(pts)
    rn = compute_vertex_normals(rv, rf)

    v0 = rv[rf[:, 0]]
    v1 = rv[rf[:, 1]]
    v2 = rv[rf[:, 2]]
    e0 = v1 - v0
    e1 = v2 - v0

    # Compute exact closest barycentric point on a candidate subset of triangles
    def _project_on_tris(p: np.ndarray, tri_ids: np.ndarray) -> Tuple[np.ndarray, float, int, np.ndarray]:
        tv0 = v0[tri_ids]
        te0 = e0[tri_ids]
        te1 = e1[tri_ids]
        a = np.einsum("ij,ij->i", te0, te0)
        b = np.einsum("ij,ij->i", te0, te1)
        c = np.einsum("ij,ij->i", te1, te1)
        diff = tv0 - p[None, :]
        d = np.einsum("ij,ij->i", te0, diff)
        e = np.einsum("ij,ij->i", te1, diff)

        det = np.maximum(a * c - b * b, 1e-18)
        s = b * e - c * d
        t = b * d - a * e
        u_raw = np.clip(s / det, 0.0, 1.0)
        v_raw = np.clip(t / det, 0.0, 1.0)

        over = (u_raw + v_raw) > 1.0
        if np.any(over):
            num = (c[over] + e[over]) - (b[over] + d[over])
            den = np.maximum(a[over] - 2.0 * b[over] + c[over], 1e-18)
            u_e = np.clip(num / den, 0.0, 1.0)
            u_raw[over] = u_e
            v_raw[over] = 1.0 - u_e

        neg_s = s < 0.0
        if np.any(neg_s):
            v_edge = np.clip(-e[neg_s] / np.maximum(c[neg_s], 1e-18), 0.0, 1.0)
            u_edge = np.clip(-d[neg_s] / np.maximum(a[neg_s], 1e-18), 0.0, 1.0)
            p1 = tv0[neg_s] + v_edge[:, None] * te1[neg_s]
            p2 = tv0[neg_s] + u_edge[:, None] * te0[neg_s]
            use_p1 = np.sum((p1 - p) ** 2, axis=1) <= np.sum((p2 - p) ** 2, axis=1)
            u_raw[neg_s] = np.where(use_p1, 0.0, u_edge)
            v_raw[neg_s] = np.where(use_p1, v_edge, 0.0)

        neg_t = (t < 0.0) & ~neg_s
        if np.any(neg_t):
            u_edge = np.clip(-d[neg_t] / np.maximum(a[neg_t], 1e-18), 0.0, 1.0)
            u_raw[neg_t] = u_edge
            v_raw[neg_t] = 0.0

        closest = tv0 + u_raw[:, None] * te0 + v_raw[:, None] * te1
        d2 = np.sum((closest - p[None, :]) ** 2, axis=1)
        loc_best = int(np.argmin(d2))
        w1 = float(u_raw[loc_best])
        w2 = float(v_raw[loc_best])
        w0 = max(0.0, 1.0 - w1 - w2)
        bary = np.array([w0, w1, w2], dtype=np.float64)
        bary /= max(float(bary.sum()), 1e-14)
        return closest[loc_best], float(np.sqrt(d2[loc_best])), int(tri_ids[loc_best]), bary

    tri_hits = np.zeros(n_pts, dtype=np.int64)
    bary_hits = np.zeros((n_pts, 3), dtype=np.float64)
    q_pts = np.zeros((n_pts, 3), dtype=np.float64)
    dists = np.zeros(n_pts, dtype=np.float64)

    use_bvh = False
    try:
        from mathutils import Vector  # type: ignore
        from mathutils.bvhtree import BVHTree  # type: ignore

        bvh = BVHTree.FromPolygons(rv.tolist(), rf.tolist(), all_triangles=True)
        use_bvh = True
    except Exception:
        bvh = None

    if use_bvh and bvh is not None:
        for i in range(n_pts):
            loc, _, idx, _ = bvh.find_nearest(Vector((float(pts[i, 0]), float(pts[i, 1]), float(pts[i, 2]))))
            if idx is not None and 0 <= int(idx) < len(rf):
                cp, dist, tid, bary = _project_on_tris(pts[i], np.array([int(idx)], dtype=np.int64))
            else:
                cp, dist, tid, bary = _project_on_tris(pts[i], np.arange(len(rf), dtype=np.int64))
            q_pts[i] = cp
            dists[i] = dist
            tri_hits[i] = tid
            bary_hits[i] = bary
    else:
        tri_min = np.minimum(np.minimum(v0, v1), v2)
        tri_max = np.maximum(np.maximum(v0, v1), v2)
        # Vertex proximity heuristic to tighten AABB radius quickly
        all_tris = np.arange(len(rf), dtype=np.int64)
        for i in range(n_pts):
            p = pts[i]
            dv2 = np.sum((rv - p[None, :]) ** 2, axis=1)
            r_ub = float(np.sqrt(np.min(dv2))) + 1e-9
            outside = np.maximum(np.maximum(tri_min - p[None, :], p[None, :] - tri_max), 0.0)
            aabb_d2 = np.sum(outside * outside, axis=1)
            cand = np.flatnonzero(aabb_d2 <= r_ub * r_ub + 1e-12)
            if len(cand) == 0:
                cand = all_tris
            cp, dist, tid, bary = _project_on_tris(p, cand)
            q_pts[i] = cp
            dists[i] = dist
            tri_hits[i] = tid
            bary_hits[i] = bary

    tri_v = rf[tri_hits]
    q_nrm = (
        bary_hits[:, 0:1] * rn[tri_v[:, 0]]
        + bary_hits[:, 1:2] * rn[tri_v[:, 1]]
        + bary_hits[:, 2:3] * rn[tri_v[:, 2]]
    )
    qn_len = np.linalg.norm(q_nrm, axis=1, keepdims=True)
    q_nrm = np.divide(q_nrm, np.maximum(qn_len, 1e-14))
    return q_pts, q_nrm, dists, tri_hits, bary_hits


def _extract_donor_disk_patch(
    x_query_comp: np.ndarray,
    rv: np.ndarray,
    rf: np.ndarray,
    hit_tris: np.ndarray,
    expand_pad_rings: int = 3,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Extract a guaranteed-disk submesh via Disk-Preserving Dual-Graph BFS.

    Grows strictly across manifold edges (shared by exactly 2 faces) starting from
    the triangle nearest the target component centroid. Prioritizes Case-2 ear
    closings (preserving Euler chi=1 without holes or boundary pinch vertices) and
    refuses triangles whose opposite vertex is already on the disk frontier.
    """
    if len(rf) == 0 or len(rv) == 0:
        return np.zeros((0, 3)), np.zeros((0, 3), dtype=np.int64), np.zeros(0, dtype=np.int64)

    v0 = rv[rf[:, 0]]
    v1 = rv[rf[:, 1]]
    v2 = rv[rf[:, 2]]
    fn = np.cross(v1 - v0, v2 - v0)
    fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-14)
    fc = (v0 + v1 + v2) / 3.0

    # Dual adjacency restricted strictly to manifold edges (incidence == 2)
    edge_tris: Dict[Tuple[int, int], List[int]] = {}
    for fi, f in enumerate(rf):
        a, b, c = int(f[0]), int(f[1]), int(f[2])
        for u, v in ((a, b), (b, c), (c, a)):
            k = (u, v) if u < v else (v, u)
            edge_tris.setdefault(k, []).append(fi)

    manifold_adj: List[List[int]] = [[] for _ in range(len(rf))]
    for flist in edge_tris.values():
        if len(flist) == 2:
            f0, f1 = flist
            manifold_adj[f0].append(f1)
            manifold_adj[f1].append(f0)

    centroid = np.mean(x_query_comp, axis=0)
    span_r = float(np.max(np.linalg.norm(x_query_comp - centroid[None, :], axis=1)))
    d_cent = np.linalg.norm(fc - centroid[None, :], axis=1)
    # Prefer a seed face that has manifold neighbors so growth can start reliably
    order_seeds = np.argsort(d_cent)
    seed = int(order_seeds[0])
    for cand_s in order_seeds[:16]:
        if manifold_adj[int(cand_s)]:
            seed = int(cand_s)
            break

    hit_vec = fn[hit_tris].mean(axis=0) if len(hit_tris) > 0 else fn[seed]
    hit_norm = float(np.linalg.norm(hit_vec))
    ref_n = (hit_vec / hit_norm) if hit_norm > 1e-12 else fn[seed]
    if float(np.dot(fn[seed], ref_n)) < 0.0:
        ref_n = fn[seed]
    hit_set = set(int(h) for h in hit_tris)
    mean_edge = float(np.mean(np.linalg.norm(v1 - v0, axis=1)))
    max_r = span_r + (max(1, expand_pad_rings) + 1.5) * mean_edge

    in_S = {seed}
    verts_S = set(int(x) for x in rf[seed])
    edge_cnt: Dict[Tuple[int, int], int] = {}

    def _tri_edges(fi: int) -> List[Tuple[int, int]]:
        a, b, c = int(rf[fi, 0]), int(rf[fi, 1]), int(rf[fi, 2])
        return [
            (a, b) if a < b else (b, a),
            (b, c) if b < c else (c, b),
            (c, a) if c < a else (a, c),
        ]

    for e in _tri_edges(seed):
        edge_cnt[e] = 1

    pq: List[Tuple[float, int]] = []

    def _push_neighbors(fi: int) -> None:
        for nb in manifold_adj[fi]:
            if nb in in_S:
                continue
            if float(np.dot(fn[nb], ref_n)) < -0.35:
                continue
            if d_cent[nb] > max_r and nb not in hit_set:
                continue
            es = _tri_edges(nb)
            b_shared = sum(1 for e in es if edge_cnt.get(e, 0) == 1)
            prio = (-1e6 + float(d_cent[nb])) if b_shared >= 2 else float(d_cent[nb])
            heapq.heappush(pq, (prio, nb))

    _push_neighbors(seed)

    while pq:
        _, cand = heapq.heappop(pq)
        if cand in in_S:
            continue
        es = _tri_edges(cand)
        if any(edge_cnt.get(e, 0) >= 2 for e in es):
            continue
        b_edges = [e for e in es if edge_cnt.get(e, 0) == 1]
        if len(b_edges) == 1:
            e0 = b_edges[0]
            vs = [int(x) for x in rf[cand]]
            opp = [v for v in vs if v not in e0][0]
            if opp in verts_S:
                continue
        elif len(b_edges) != 2:
            continue

        in_S.add(cand)
        for v in rf[cand]:
            verts_S.add(int(v))
        for e in es:
            edge_cnt[e] = edge_cnt.get(e, 0) + 1
        _push_neighbors(cand)

    kept_faces_raw = rf[sorted(in_S)]
    used_verts = np.unique(kept_faces_raw.ravel())
    remap = np.full(len(rv), -1, dtype=np.int64)
    remap[used_verts] = np.arange(len(used_verts), dtype=np.int64)
    return rv[used_verts], remap[kept_faces_raw], used_verts


def _sample_2d_uv_mesh(
    query_uv: np.ndarray,
    donor_uv: np.ndarray,
    donor_faces: np.ndarray,
    donor_pos_3d: np.ndarray,
    donor_nrm_3d: np.ndarray,
    eps: float = 1e-4,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """2D AABB-pruned barycentric lookup of target UVs inside donor UV triangulation."""
    n_q = len(query_uv)
    q_pos = np.zeros((n_q, 3), dtype=np.float64)
    q_nrm = np.zeros((n_q, 3), dtype=np.float64)
    hits = np.zeros(n_q, dtype=bool)
    if len(donor_faces) == 0 or n_q == 0:
        return q_pos, q_nrm, hits

    u0 = donor_uv[donor_faces[:, 0]]
    u1 = donor_uv[donor_faces[:, 1]]
    u2 = donor_uv[donor_faces[:, 2]]
    tri_min = np.minimum(np.minimum(u0, u1), u2) - eps
    tri_max = np.maximum(np.maximum(u0, u1), u2) + eps

    d1 = u1 - u0
    d2 = u2 - u0
    det = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]
    valid_tri = np.abs(det) > 1e-14

    for i in range(n_q):
        uv = query_uv[i]
        cand = np.flatnonzero(
            valid_tri
            & (uv[0] >= tri_min[:, 0])
            & (uv[0] <= tri_max[:, 0])
            & (uv[1] >= tri_min[:, 1])
            & (uv[1] <= tri_max[:, 1])
        )
        if len(cand) == 0:
            continue
        dp = uv[None, :] - u0[cand]
        c_d1 = d1[cand]
        c_d2 = d2[cand]
        c_det = det[cand]
        w1 = (dp[:, 0] * c_d2[:, 1] - dp[:, 1] * c_d2[:, 0]) / c_det
        w2 = (c_d1[:, 0] * dp[:, 1] - c_d1[:, 1] * dp[:, 0]) / c_det
        w0 = 1.0 - w1 - w2

        inside = (w0 >= -eps) & (w1 >= -eps) & (w2 >= -eps)
        if not np.any(inside):
            continue
        in_idx = np.flatnonzero(inside)
        # Pick triangle with largest minimum barycentric weight (deepest interior match)
        min_b = np.minimum(np.minimum(w0[in_idx], w1[in_idx]), w2[in_idx])
        best_local = in_idx[int(np.argmax(min_b))]
        tri_id = int(cand[best_local])
        b = np.array([max(0.0, w0[best_local]), max(0.0, w1[best_local]), max(0.0, w2[best_local])], dtype=np.float64)
        b /= max(float(b.sum()), 1e-14)

        fa, fb, fc = donor_faces[tri_id]
        q_pos[i] = b[0] * donor_pos_3d[fa] + b[1] * donor_pos_3d[fb] + b[2] * donor_pos_3d[fc]
        n_interp = b[0] * donor_nrm_3d[fa] + b[1] * donor_nrm_3d[fb] + b[2] * donor_nrm_3d[fc]
        n_len = float(np.linalg.norm(n_interp))
        q_nrm[i] = n_interp / max(n_len, 1e-14)
        hits[i] = True

    return q_pos, q_nrm, hits


def sample_donor_via_harmonic_disk(
    x0_sub: np.ndarray,
    sub_faces: np.ndarray,
    rv_crop: np.ndarray,
    rf_crop: np.ndarray,
    R_tot: Optional[np.ndarray] = None,
    t_tot: Optional[np.ndarray] = None,
    donor_pad_rings: int = 3,
) -> Dict[str, Any]:
    """Two-step local Mean-Value Harmonic UV correspondence between target disk components and donor mesh."""
    n_sub = len(x0_sub)
    if R_tot is not None and t_tot is not None:
        x_query = (x0_sub - t_tot) @ R_tot
    else:
        x_query = x0_sub.copy()

    # Fallback baseline in 3D for any vertex outside disk or UV misses
    q_fb_in_ref, qn_fb_in_ref, _ = fast_closest_points_on_triangles(x_query, rv_crop, rf_crop)
    q_in_ref = q_fb_in_ref.copy()
    qn_in_ref = qn_fb_in_ref.copy()

    components = extract_disk_components(sub_faces, n_sub)
    rn_crop = compute_vertex_normals(rv_crop, rf_crop)

    total_verts = 0
    uv_hit_count = 0
    target_uv_inversions = 0
    donor_uv_inversions = 0
    disk_comp_count = 0
    fallback_count = 0

    for comp in components:
        comp_verts_sub = comp["verts"]
        comp_faces = comp["faces"]
        total_verts += len(comp_verts_sub)
        if not comp["is_disk"]:
            fallback_count += len(comp_verts_sub)
            continue

        disk_comp_count += 1
        tgt_loop_local = comp["loops"][0]
        tgt_loop_sub = comp["loops_sub"][0]

        # Step 1: Project target boundary loop onto cropped donor mesh & build donor disk patch
        _, _, _, hit_tris, _ = _closest_points_with_barycentrics(
            x_query[tgt_loop_sub], rv_crop, rf_crop
        )
        donor_pts, donor_faces, donor_global = _extract_donor_disk_patch(
            x_query[comp_verts_sub],
            rv_crop,
            rf_crop,
            hit_tris,
            expand_pad_rings=donor_pad_rings,
        )
        donor_comps = extract_disk_components(donor_faces, len(donor_pts))
        if not donor_comps or not donor_comps[0]["is_disk"]:
            fallback_count += len(comp_verts_sub)
            continue

        donor_nrm = rn_crop[donor_global]
        donor_loop = donor_comps[0]["loops"][0]
        donor_b_uv = map_boundary_loop_to_circle(donor_pts, donor_loop)
        donor_uv = solve_mean_value_harmonic_uv(donor_pts, donor_faces, donor_loop, donor_b_uv)
        donor_uv_inversions += count_uv_inversions(donor_uv, donor_faces)

        # Map target boundary loop vertices onto donor harmonic disk UV via barycentrics on D_donor
        _, _, _, d_hit_tris, d_bary = _closest_points_with_barycentrics(
            x_query[tgt_loop_sub], donor_pts, donor_faces
        )
        tri_verts = donor_faces[d_hit_tris]
        tgt_b_uv = (
            d_bary[:, 0:1] * donor_uv[tri_verts[:, 0]]
            + d_bary[:, 1:2] * donor_uv[tri_verts[:, 1]]
            + d_bary[:, 2:3] * donor_uv[tri_verts[:, 2]]
        )

        # Solve target Mean-Value Harmonic UV inside tgt_b_uv
        tgt_pts = x0_sub[comp_verts_sub]
        tgt_uv = solve_mean_value_harmonic_uv(tgt_pts, comp_faces, tgt_loop_local, tgt_b_uv)
        inv_tgt = count_uv_inversions(tgt_uv, comp_faces)

        # If donor boundary UV projection caused local concavity inversions on boundary faces,
        # re-parameterize target loop onto matched arc-length unit circle with optimal rotation alignment
        if inv_tgt > 0:
            # Align circle rotation to best match tgt_b_uv directions
            angles_tgt = np.arctan2(tgt_b_uv[:, 1], tgt_b_uv[:, 0])
            base_circle = map_boundary_loop_to_circle(tgt_pts, tgt_loop_local)
            angles_circ = np.arctan2(base_circle[:, 1], base_circle[:, 0])
            # Circular mean offset with both winding orientations
            best_inv = inv_tgt
            best_uv = tgt_uv
            for sign_w in (1.0, -1.0):
                circ_cand = np.stack((base_circle[:, 0], sign_w * base_circle[:, 1]), axis=1)
                ang_c = sign_w * angles_circ
                diff = angles_tgt - ang_c
                theta0 = float(np.arctan2(np.mean(np.sin(diff)), np.mean(np.cos(diff))))
                c0, s0 = np.cos(theta0), np.sin(theta0)
                R2 = np.array([[c0, -s0], [s0, c0]], dtype=np.float64)
                uv_c = solve_mean_value_harmonic_uv(tgt_pts, comp_faces, tgt_loop_local, circ_cand @ R2.T)
                inv_c = count_uv_inversions(uv_c, comp_faces)
                if inv_c < best_inv:
                    best_inv = inv_c
                    best_uv = uv_c
            tgt_uv = best_uv
            inv_tgt = best_inv

        target_uv_inversions += inv_tgt

        # Step 2: 2D UV barycentric lookup inside donor disk
        comp_q, comp_qn, comp_hits = _sample_2d_uv_mesh(
            tgt_uv, donor_uv, donor_faces, donor_pts, donor_nrm
        )
        hit_sub_ids = comp_verts_sub[comp_hits]
        q_in_ref[hit_sub_ids] = comp_q[comp_hits]
        qn_in_ref[hit_sub_ids] = comp_qn[comp_hits]
        n_hits = int(np.count_nonzero(comp_hits))
        uv_hit_count += n_hits
        fallback_count += int(len(comp_verts_sub) - n_hits)

    if R_tot is not None and t_tot is not None:
        q_sub = (q_in_ref @ R_tot.T) + t_tot
        q_nrm = qn_in_ref @ R_tot.T
    else:
        q_sub = q_in_ref
        q_nrm = qn_in_ref

    uv_hit_ratio = float(uv_hit_count / max(total_verts, 1))
    return {
        "q_sub": q_sub,
        "q_nrm": q_nrm,
        "uv_hit_ratio": uv_hit_ratio,
        "target_uv_inversions": int(target_uv_inversions),
        "donor_uv_inversions": int(donor_uv_inversions),
        "disk_components": int(disk_comp_count),
        "total_components": int(len(components)),
        "fallback_vertices": int(fallback_count),
    }


def transfer_harmonic_disk_hybrid(
    target_vertices: np.ndarray,
    target_faces: np.ndarray,
    licensed_mask: np.ndarray,
    hard_protected_mask: Optional[np.ndarray] = None,
    ref_vertices: Optional[np.ndarray] = None,
    ref_faces: Optional[np.ndarray] = None,
    mirror_axis: Optional[int] = None,
    mirror_plane_coord: float = 0.0,
    detail_scale: float = 1.0,
    keep_weight: float = 8.0,
    data_weight: float = 1.0,
    trigger_thresh: float = 0.25,
    dilation_rings: int = 2,
    ring_decay: float = 0.72,
    fold_increase_max_deg: float = 8.0,
    use_critic_gating: bool = True,
    use_local_fold_damping: bool = True,
    run_icp: bool = True,
    crop_pad_factor: float = 0.65,
    dense_threshold: int = 1200,
) -> Dict[str, Any]:
    """Phase 6 cross-topology hybrid transfer using Local Mean-Value Harmonic UV sampling."""
    t0 = perf_counter_ns()
    n_global = len(target_vertices)
    if hard_protected_mask is None:
        hard_protected_mask = np.zeros(n_global, dtype=bool)

    ctx = build_fast_submesh_context(
        target_vertices,
        target_faces,
        licensed_mask,
        hard_protected_mask,
        dense_threshold=dense_threshold,
    )
    I = ctx.internal_local_mask
    B = ctx.boundary_local_mask
    x0_sub = target_vertices[ctx.sub_vertex_ids].astype(np.float64)

    base_anomaly = score_surface_anomaly_critic(
        target_vertices, target_faces, licensed_mask, hard_protected_mask, ctx=ctx
    )
    x_base_I = base_anomaly["x_base_I"]

    collar_rms = 0.0
    collar_max_err = 0.0
    align_ms = 0.0
    harmonic_ms = 0.0
    uv_diag: Dict[str, Any] = {
        "uv_hit_ratio": 0.0,
        "target_uv_inversions": 0,
        "donor_uv_inversions": 0,
        "disk_components": 0,
        "total_components": 0,
        "fallback_vertices": 0,
    }

    if ref_vertices is not None and ref_faces is not None:
        if run_icp:
            align_res = fast_align_reference_collar_icp(
                x0_sub[B],
                ref_vertices,
                ref_faces,
                crop_pad_factor=crop_pad_factor,
                mirror_axis=mirror_axis,
                mirror_plane_coord=mirror_plane_coord,
            )
            collar_rms = float(align_res["collar_rms"])
            collar_max_err = float(align_res["collar_max_err"])
            align_ms = float(align_res["align_ms"])
            rv_crop = align_res["ref_crop_local_verts"]
            rf_crop = align_res["ref_aligned_faces"]
            R_tot = align_res["R"]
            t_tot = align_res["t"]
        else:
            rv = np.asarray(ref_vertices, dtype=np.float64)
            rf = np.asarray(ref_faces, dtype=np.int64)
            if mirror_axis is not None:
                rv, rf = mirror_mesh(rv, rf, axis=mirror_axis, plane_coord=mirror_plane_coord)
            span = float(np.linalg.norm(x0_sub.max(axis=0) - x0_sub.min(axis=0)))
            rv_crop, rf_crop = _crop_reference_submesh(rv, rf, x0_sub, pad=max(span * crop_pad_factor, 1e-4))
            R_tot, t_tot = None, None
            _, _, d_all = fast_closest_points_on_triangles(x0_sub[B], rv_crop, rf_crop)
            collar_rms = float(np.sqrt(np.mean(d_all ** 2))) if len(d_all) else 0.0
            collar_max_err = float(d_all.max()) if len(d_all) else 0.0

        th0 = perf_counter_ns()
        uv_res = sample_donor_via_harmonic_disk(
            x0_sub,
            ctx.sub_faces,
            rv_crop,
            rf_crop,
            R_tot=R_tot,
            t_tot=t_tot,
        )
        harmonic_ms = (perf_counter_ns() - th0) / 1e6
        q_sub = uv_res["q_sub"]
        q_nrm = uv_res["q_nrm"]
        uv_diag = {k: uv_res[k] for k in uv_diag.keys()}

        q_base_I = _solve_biharmonic_extension(ctx, q_sub[B])
        delta_ref_I = q_sub[I] - q_base_I
        trust_res = score_reference_trust_critic(x0_sub, q_sub, q_nrm, ctx, collar_rms, delta_ref_I)
        fused_anomaly = score_prior_verified_anomaly(
            x0_sub, x_base_I, delta_ref_I, ctx, base_anomaly, trust_res, collar_rms
        )
        g_I = trust_res["trust_I"] if use_critic_gating else np.ones(int(np.count_nonzero(I)), dtype=np.float64)
        x_hybrid_I = x_base_I + g_I[:, None] * (float(detail_scale) * delta_ref_I)
    else:
        trust_res = {"g_global": 0.0, "trust_mean": 0.0, "trust_I": np.zeros(int(np.count_nonzero(I)))}
        fused_anomaly = {
            "anomaly_I": base_anomaly["anomaly_I"].copy(),
            "prior_verified_used": False,
            "mean_anomaly": base_anomaly["mean_anomaly"],
            "p90_anomaly": base_anomaly["p90_anomaly"],
            "max_anomaly": base_anomaly["max_anomaly"],
        }
        x_hybrid_I = x_base_I

    if use_critic_gating:
        b_I = dilate_anomaly_basin(
            fused_anomaly["anomaly_I"],
            ctx,
            trigger_thresh=trigger_thresh,
            dilation_rings=dilation_rings,
            ring_decay=ring_decay,
        )
        m_I = ctx.mass_diag[I]
        d_I = x0_sub[I] - x_hybrid_I
        diag_med = max(float(np.median(ctx.A_II_csr.diagonal() / np.maximum(m_I, 1e-12))), 1e-12)
        ad_I = ctx.A_II_csr.matvec(d_I)
        num_r = float(np.sum(d_I * ad_I))
        den_r = float(np.sum(m_I[:, None] * (d_I ** 2)))
        rayleigh_scale = float(np.clip(num_r / max(den_r, 1e-18), 1e-4 * diag_med, diag_med))

        w_keep = float(keep_weight) * rayleigh_scale * ((1.0 - b_I) ** 2) * m_I
        w_data = float(data_weight) * rayleigh_scale * b_I * m_I
        w_tot = w_keep + w_data
        rhs_I = -(ad_I + w_data[:, None] * d_I)

        if ctx.solve_mode == "dense_cholesky" and ctx.A_II_dense is not None:
            u_I = np.linalg.solve(ctx.A_II_dense + np.diag(w_tot), rhs_I)
        else:
            row_ids = np.repeat(np.arange(ctx.A_II_csr.nrows, dtype=np.int64), np.diff(ctx.A_II_csr.indptr))
            is_diag = row_ids == ctx.A_II_csr.indices
            new_data = ctx.A_II_csr.data.copy()
            new_data[is_diag] += w_tot[row_ids[is_diag]]
            H_csr = CSRMatrix(
                ctx.A_II_csr.nrows,
                ctx.A_II_csr.ncols,
                ctx.A_II_csr.indptr,
                ctx.A_II_csr.indices,
                new_data,
                ctx.A_II_csr.row_ids,
            )
            u_I, _ = solve_pcg(H_csr, rhs_I)
        cand_sub = x0_sub.copy()
        cand_sub[I] = x0_sub[I] + u_I
    else:
        cand_sub = x0_sub.copy()
        cand_sub[I] = x_hybrid_I

    if use_local_fold_damping:
        safe_sub, alpha, guard = apply_local_fold_damping_projection(
            x0_sub,
            cand_sub,
            ctx.sub_faces,
            I,
            fold_increase_max_deg=fold_increase_max_deg,
        )
    else:
        safe_sub, alpha, guard = apply_safety_projection(
            x0_sub,
            cand_sub,
            ctx.sub_faces,
            I,
            fold_increase_max_deg=fold_increase_max_deg,
        )

    # Fallback check if still failing safety
    if not guard.get("passed", True):
        guard = evaluate_safety_guard(x0_sub, safe_sub, ctx.sub_faces, I, fold_increase_max_deg=fold_increase_max_deg)

    full_world = target_vertices.copy()
    full_world[ctx.sub_vertex_ids] = safe_sub
    solve_ms = (perf_counter_ns() - t0) / 1e6
    return {
        "world": full_world,
        "alpha": float(alpha),
        "safety": guard,
        "collar_rms": collar_rms,
        "collar_max_err": collar_max_err,
        "align_ms": align_ms,
        "harmonic_ms": harmonic_ms,
        "solve_ms": solve_ms,
        "solve_mode": ctx.solve_mode,
        "uv_diagnostics": uv_diag,
        "trust_critic": {k: v for k, v in trust_res.items() if k != "trust_I"},
        "anomaly_summary": {
            "mean_anomaly": float(fused_anomaly["mean_anomaly"]),
            "p90_anomaly": float(fused_anomaly["p90_anomaly"]),
            "max_anomaly": float(fused_anomaly["max_anomaly"]),
            "prior_verified_used": bool(fused_anomaly["prior_verified_used"]),
        },
        "context": ctx,
    }
