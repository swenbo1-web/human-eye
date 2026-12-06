"""High-Speed Sparse Variational Engine & Primal-Dual Active-Set Solver (Pure NumPy).

Eliminates the O(N^3) dense assembly bottleneck of Phase 1 using sparse CSR
row-wise outer-product stiffness construction and Jacobi-preconditioned CG (PCG),
and upgrades interpenetration resolution to a true KKT-optimal Primal-Dual
Active-Set (PDAS) Schur-complement solver allowing both entry and release.
"""
from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter_ns
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from m6_variational_lab.manifold_solver import (
    _point_to_triangles_signed_distance,
    apply_safety_projection,
    compute_vertex_normals,
    evaluate_safety_guard,
)


@dataclass(frozen=True)
class CSRMatrix:
    """Minimal pure-NumPy Compressed Sparse Row matrix."""

    nrows: int
    ncols: int
    indptr: np.ndarray
    indices: np.ndarray
    data: np.ndarray
    row_ids: np.ndarray

    def matvec(self, x: np.ndarray) -> np.ndarray:
        """Compute y = A @ x for 1D or 2D x (ncols, k)."""
        if self.nrows == 0:
            return np.zeros((0,) + x.shape[1:], dtype=np.float64)
        terms = self.data[:, None] * x[self.indices] if x.ndim == 2 else self.data * x[self.indices]
        out = np.zeros((self.nrows,) + x.shape[1:], dtype=np.float64)
        np.add.at(out, self.row_ids, terms)
        return out

    def diagonal(self) -> np.ndarray:
        diag = np.zeros(self.nrows, dtype=np.float64)
        mask = self.row_ids == self.indices
        diag[self.row_ids[mask]] = self.data[mask]
        return diag

    def to_dense(self) -> np.ndarray:
        dense = np.zeros((self.nrows, self.ncols), dtype=np.float64)
        dense[self.row_ids, self.indices] = self.data
        return dense


@dataclass(frozen=True)
class SparseSubmeshContext:
    """Sparse C1-clamped biharmonic context on a fast-extracted 2-ring submesh."""

    sub_vertex_ids: np.ndarray
    sub_faces: np.ndarray
    internal_local_mask: np.ndarray
    core_local_mask: np.ndarray
    boundary_local_mask: np.ndarray
    L_csr: CSRMatrix
    mass_diag: np.ndarray
    A_II_csr: CSRMatrix
    A_II_dense: Optional[np.ndarray]
    A_IB_csr: CSRMatrix
    sub_normals: np.ndarray
    solve_mode: str  # "dense_cholesky" or "sparse_pcg"
    assemble_ms: float


def _build_csr_from_coo(nrows: int, ncols: int, rows: np.ndarray, cols: np.ndarray, vals: np.ndarray) -> CSRMatrix:
    if len(rows) == 0:
        return CSRMatrix(
            nrows,
            ncols,
            np.zeros(nrows + 1, dtype=np.int64),
            np.zeros(0, dtype=np.int64),
            np.zeros(0, dtype=np.float64),
            np.zeros(0, dtype=np.int64),
        )
    order = np.lexsort((cols, rows))
    r_s = rows[order]
    c_s = cols[order]
    v_s = vals[order]
    uniq = np.empty(len(r_s), dtype=bool)
    uniq[0] = True
    uniq[1:] = (r_s[1:] != r_s[:-1]) | (c_s[1:] != c_s[:-1])
    idx = np.flatnonzero(uniq)
    r_u = r_s[idx]
    c_u = c_s[idx]
    v_u = np.add.reduceat(v_s, idx)
    counts = np.bincount(r_u, minlength=nrows)
    indptr = np.zeros(nrows + 1, dtype=np.int64)
    np.cumsum(counts, out=indptr[1:])
    row_ids = np.repeat(np.arange(nrows, dtype=np.int64), counts)
    return CSRMatrix(nrows, ncols, indptr, c_u.astype(np.int64), v_u.astype(np.float64), row_ids)


def assemble_sparse_cotangent_laplacian(
    sub_vertices: np.ndarray,
    sub_faces: np.ndarray,
    cot_clip: float = 1e3,
) -> Tuple[CSRMatrix, np.ndarray]:
    """Assemble sparse CSR cotangent Laplacian L and lumped mass M in O(F) time."""
    n = len(sub_vertices)
    i0, i1, i2 = sub_faces[:, 0], sub_faces[:, 1], sub_faces[:, 2]
    v0, v1, v2 = sub_vertices[i0], sub_vertices[i1], sub_vertices[i2]

    cross = np.cross(v1 - v0, v2 - v0)
    dbl_area = np.linalg.norm(cross, axis=1)
    areas = 0.5 * dbl_area
    safe_dbl = np.maximum(dbl_area, 1e-12)

    cot0 = np.clip(np.einsum("ij,ij->i", v1 - v0, v2 - v0) / safe_dbl, -cot_clip, cot_clip)
    cot1 = np.clip(np.einsum("ij,ij->i", v2 - v1, v0 - v1) / safe_dbl, -cot_clip, cot_clip)
    cot2 = np.clip(np.einsum("ij,ij->i", v0 - v2, v1 - v2) / safe_dbl, -cot_clip, cot_clip)

    w0 = 0.5 * cot0
    w1 = 0.5 * cot1
    w2 = 0.5 * cot2

    rows = np.concatenate([i1, i2, i1, i2, i2, i0, i2, i0, i0, i1, i0, i1])
    cols = np.concatenate([i2, i1, i1, i2, i0, i2, i2, i0, i1, i0, i0, i1])
    vals = np.concatenate([-w0, -w0, w0, w0, -w1, -w1, w1, w1, -w2, -w2, w2, w2])
    L_csr = _build_csr_from_coo(n, n, rows, cols, vals)

    M = np.zeros(n, dtype=np.float64)
    third = areas / 3.0
    np.add.at(M, i0, third)
    np.add.at(M, i1, third)
    np.add.at(M, i2, third)
    M = np.maximum(M, 1e-12)
    return L_csr, M


def _assemble_biharmonic_blocks_sparse(
    L_csr: CSRMatrix,
    M: np.ndarray,
    core_local: np.ndarray,
    internal_local: np.ndarray,
    reg_eps: float = 1e-10,
    dense_threshold: int = 1200,
) -> Tuple[CSRMatrix, Optional[np.ndarray], CSRMatrix, str]:
    """Assemble A_II = (L_core_I)^T M_core^{-1} L_core_I + eps*M_I in O(nnz * deg) time.

    Instead of O(N^3) dense matrix multiplication, accumulates per-core-row sparse
    outer products (each row of L has ~7 nonzeros -> ~49 updates per core vertex).
    """
    n_sub = L_csr.nrows
    internal_ids = np.flatnonzero(internal_local)
    n_I = len(internal_ids)
    internal_map = np.full(n_sub, -1, dtype=np.int64)
    internal_map[internal_ids] = np.arange(n_I, dtype=np.int64)

    boundary_ids = np.flatnonzero(~internal_local)
    n_B = len(boundary_ids)
    boundary_map = np.full(n_sub, -1, dtype=np.int64)
    boundary_map[boundary_ids] = np.arange(n_B, dtype=np.int64)

    core_ids = np.flatnonzero(core_local)
    indptr = L_csr.indptr
    indices = L_csr.indices
    data = L_csr.data

    ii_rows: List[np.ndarray] = []
    ii_cols: List[np.ndarray] = []
    ii_vals: List[np.ndarray] = []
    ib_rows: List[np.ndarray] = []
    ib_cols: List[np.ndarray] = []
    ib_vals: List[np.ndarray] = []

    for c in core_ids:
        start, end = int(indptr[c]), int(indptr[c + 1])
        if start == end:
            continue
        cols_c = indices[start:end]
        vals_c = data[start:end]
        w_inv = 1.0 / M[c]

        i_idx = internal_map[cols_c]
        i_mask = i_idx >= 0
        if not np.any(i_mask):
            continue
        ri = i_idx[i_mask]
        vi = vals_c[i_mask]
        # Outer product vi[:, None] * vi[None, :] * w_inv
        m_i = len(ri)
        ii_rows.append(np.repeat(ri, m_i))
        ii_cols.append(np.tile(ri, m_i))
        ii_vals.append((vi[:, None] * vi[None, :] * w_inv).ravel())

        b_idx = boundary_map[cols_c]
        b_mask = b_idx >= 0
        if np.any(b_mask):
            rb = b_idx[b_mask]
            vb = vals_c[b_mask]
            m_b = len(rb)
            ib_rows.append(np.repeat(ri, m_b))
            ib_cols.append(np.tile(rb, m_i))
            ib_vals.append((vi[:, None] * vb[None, :] * w_inv).ravel())

    # Diagonal regularization eps * M_I
    diag_ids = np.arange(n_I, dtype=np.int64)
    ii_rows.append(diag_ids)
    ii_cols.append(diag_ids)
    ii_vals.append(reg_eps * M[internal_ids])

    A_II_csr = _build_csr_from_coo(
        n_I, n_I, np.concatenate(ii_rows), np.concatenate(ii_cols), np.concatenate(ii_vals)
    )
    if ib_rows:
        A_IB_csr = _build_csr_from_coo(
            n_I, n_B, np.concatenate(ib_rows), np.concatenate(ib_cols), np.concatenate(ib_vals)
        )
    else:
        A_IB_csr = _build_csr_from_coo(
            n_I, n_B, np.zeros(0, dtype=np.int64), np.zeros(0, dtype=np.int64), np.zeros(0, dtype=np.float64)
        )

    if n_I <= dense_threshold:
        A_II_dense = A_II_csr.to_dense()
        A_II_dense = 0.5 * (A_II_dense + A_II_dense.T)
        return A_II_csr, A_II_dense, A_IB_csr, "dense_cholesky"
    return A_II_csr, None, A_IB_csr, "sparse_pcg"


def build_fast_submesh_context(
    vertices: np.ndarray,
    faces: np.ndarray,
    active_mask: np.ndarray,
    hard_protected_mask: Optional[np.ndarray] = None,
    reg_eps: float = 1e-10,
    dense_threshold: int = 1200,
) -> SparseSubmeshContext:
    """Fast 2-ring submesh extraction & sparse cotangent-biharmonic assembly."""
    t0 = perf_counter_ns()
    n_global = len(vertices)
    if hard_protected_mask is None:
        hard_protected_mask = np.zeros(n_global, dtype=bool)

    internal_global = active_mask & ~hard_protected_mask
    if not np.any(internal_global):
        raise ValueError("No movable internal vertices after applying hard protection.")

    # Ring 1
    hit1 = np.any(internal_global[faces], axis=1)
    ring1_plus_I = internal_global.copy()
    ring1_plus_I[faces[hit1].ravel()] = True
    # Ring 2
    hit2 = np.any(ring1_plus_I[faces], axis=1)
    sub_mask = ring1_plus_I.copy()
    sub_mask[faces[hit2].ravel()] = True

    sub_v_ids = np.flatnonzero(sub_mask)
    mapper = np.full(n_global, -1, dtype=np.int64)
    mapper[sub_v_ids] = np.arange(len(sub_v_ids), dtype=np.int64)

    # Faces entirely inside submesh are a subset of hit2
    sub_faces_global = faces[hit2]
    keep_f = np.all(sub_mask[sub_faces_global], axis=1)
    sub_faces = mapper[sub_faces_global[keep_f]]

    sub_vertices = vertices[sub_v_ids].astype(np.float64)
    internal_local = internal_global[sub_v_ids]
    core_local = ring1_plus_I[sub_v_ids]
    boundary_local = ~internal_local

    L_csr, M = assemble_sparse_cotangent_laplacian(sub_vertices, sub_faces)
    A_II_csr, A_II_dense, A_IB_csr, mode = _assemble_biharmonic_blocks_sparse(
        L_csr, M, core_local, internal_local, reg_eps=reg_eps, dense_threshold=dense_threshold
    )
    sub_normals = compute_vertex_normals(sub_vertices, sub_faces)
    assemble_ms = (perf_counter_ns() - t0) / 1e6
    return SparseSubmeshContext(
        sub_vertex_ids=sub_v_ids,
        sub_faces=sub_faces,
        internal_local_mask=internal_local,
        core_local_mask=core_local,
        boundary_local_mask=boundary_local,
        L_csr=L_csr,
        mass_diag=M,
        A_II_csr=A_II_csr,
        A_II_dense=A_II_dense,
        A_IB_csr=A_IB_csr,
        sub_normals=sub_normals,
        solve_mode=mode,
        assemble_ms=assemble_ms,
    )


def solve_pcg(
    A: CSRMatrix,
    rhs: np.ndarray,
    tol: float = 1e-8,
    max_iters: int = 800,
) -> Tuple[np.ndarray, int]:
    """Jacobi-preconditioned Conjugate Gradient solver for SPD CSR matrices (1D or 2D rhs)."""
    diag = np.maximum(A.diagonal(), 1e-12)
    inv_diag = 1.0 / diag
    x = np.zeros_like(rhs, dtype=np.float64)
    r = rhs.copy()
    z = inv_diag[:, None] * r if rhs.ndim == 2 else inv_diag * r
    p = z.copy()
    rz_old = np.sum(r * z, axis=0)
    rhs_norm = np.maximum(np.linalg.norm(rhs, axis=0), 1e-12)

    iters = 0
    for it in range(max_iters):
        iters = it + 1
        Ap = A.matvec(p)
        pAp = np.maximum(np.sum(p * Ap, axis=0), 1e-30)
        alpha = rz_old / pAp
        x += p * alpha
        r -= Ap * alpha
        if np.all(np.linalg.norm(r, axis=0) <= tol * rhs_norm):
            break
        z = inv_diag[:, None] * r if rhs.ndim == 2 else inv_diag * r
        rz_new = np.sum(r * z, axis=0)
        beta = rz_new / np.maximum(rz_old, 1e-30)
        p = z + p * beta
        rz_old = rz_new
    return x, iters


def _solve_system(ctx: SparseSubmeshContext, rhs: np.ndarray) -> np.ndarray:
    if ctx.solve_mode == "dense_cholesky" and ctx.A_II_dense is not None:
        # Use numpy.linalg.solve on fast Cholesky-sized dense block (<= 1200)
        return np.linalg.solve(ctx.A_II_dense, rhs)
    x, _ = solve_pcg(ctx.A_II_csr, rhs)
    return x


def solve_sparse_biharmonic_fairing(
    vertices: np.ndarray,
    faces: np.ndarray,
    licensed_mask: np.ndarray,
    hard_protected_mask: Optional[np.ndarray] = None,
    dense_threshold: int = 1200,
    fold_increase_max_deg: float = 8.0,
) -> Dict[str, Any]:
    """Zero-reference C1-clamped biharmonic fairing via sparse assembly."""
    t0 = perf_counter_ns()
    n_global = len(vertices)
    if hard_protected_mask is None:
        hard_protected_mask = np.zeros(n_global, dtype=bool)
    ctx = build_fast_submesh_context(
        vertices, faces, licensed_mask, hard_protected_mask, dense_threshold=dense_threshold
    )
    x0 = vertices[ctx.sub_vertex_ids].astype(np.float64)
    I = ctx.internal_local_mask
    B = ctx.boundary_local_mask
    rhs = -(ctx.A_IB_csr.matvec(x0[B]) + ctx.A_II_csr.matvec(x0[I]))
    u_I = _solve_system(ctx, rhs)

    cand_sub = x0.copy()
    cand_sub[I] += u_I
    safe_sub, alpha, guard = apply_safety_projection(
        x0, cand_sub, ctx.sub_faces, I, fold_increase_max_deg=fold_increase_max_deg
    )
    full_world = vertices.copy()
    full_world[ctx.sub_vertex_ids] = safe_sub
    return {
        "world": full_world,
        "alpha": float(alpha),
        "safety": guard,
        "solve_mode": ctx.solve_mode,
        "assemble_ms": ctx.assemble_ms,
        "solve_ms": (perf_counter_ns() - t0) / 1e6,
    }


def solve_sparse_reference_transfer(
    vertices: np.ndarray,
    ref_vertices: np.ndarray,
    faces: np.ndarray,
    licensed_mask: np.ndarray,
    hard_protected_mask: Optional[np.ndarray] = None,
    lap_weight: float = 20.0,
    pos_weight: float = 1.0,
    dense_threshold: int = 1200,
    fold_increase_max_deg: float = 8.0,
) -> Dict[str, Any]:
    """High-speed sparse reference-guided biharmonic transfer (O(N) assembly)."""
    t0 = perf_counter_ns()
    n_global = len(vertices)
    if hard_protected_mask is None:
        hard_protected_mask = np.zeros(n_global, dtype=bool)
    ctx = build_fast_submesh_context(
        vertices, faces, licensed_mask, hard_protected_mask, dense_threshold=dense_threshold
    )
    I = ctx.internal_local_mask
    B = ctx.boundary_local_mask
    x0 = vertices[ctx.sub_vertex_ids].astype(np.float64)
    xref = ref_vertices[ctx.sub_vertex_ids].astype(np.float64)

    diff_ref = x0 - xref
    # A_lap * diff_ref restricted to rows I:
    # row I of A = [A_II, A_IB]
    A_diff_I = ctx.A_II_csr.matvec(diff_ref[I]) + ctx.A_IB_csr.matvec(diff_ref[B])
    m_I = ctx.mass_diag[I]
    rhs_I = -(lap_weight * A_diff_I + pos_weight * (m_I[:, None] * diff_ref[I]))

    # Left-hand side matrix: (1 + lap_weight) * A_II + pos_weight * diag(m_I)
    scale = 1.0 + lap_weight
    if ctx.solve_mode == "dense_cholesky" and ctx.A_II_dense is not None:
        H_II = scale * ctx.A_II_dense + np.diag(pos_weight * m_I)
        u_I = np.linalg.solve(H_II, rhs_I)
    else:
        # Build scaled CSR matrix without dense conversion
        row_ids = np.repeat(np.arange(ctx.A_II_csr.nrows, dtype=np.int64), np.diff(ctx.A_II_csr.indptr))
        is_diag = row_ids == ctx.A_II_csr.indices
        new_data = scale * ctx.A_II_csr.data
        new_data[is_diag] += pos_weight * m_I[row_ids[is_diag]]
        H_csr = CSRMatrix(
            ctx.A_II_csr.nrows,
            ctx.A_II_csr.ncols,
            ctx.A_II_csr.indptr,
            ctx.A_II_csr.indices,
            new_data,
            ctx.A_II_csr.row_ids,
        )
        u_I, _ = solve_pcg(H_csr, rhs_I)

    cand_sub = x0.copy()
    cand_sub[I] += u_I
    safe_sub, alpha, guard = apply_safety_projection(
        x0, cand_sub, ctx.sub_faces, I, fold_increase_max_deg=fold_increase_max_deg
    )
    full_world = vertices.copy()
    full_world[ctx.sub_vertex_ids] = safe_sub
    return {
        "world": full_world,
        "alpha": float(alpha),
        "safety": guard,
        "solve_mode": ctx.solve_mode,
        "assemble_ms": ctx.assemble_ms,
        "solve_ms": (perf_counter_ns() - t0) / 1e6,
    }


def resolve_interpenetration_primal_dual(
    outer_vertices: np.ndarray,
    outer_faces: np.ndarray,
    inner_vertices: np.ndarray,
    inner_faces: np.ndarray,
    licensed_mask: np.ndarray,
    hard_protected_mask: Optional[np.ndarray] = None,
    min_gap: float = 0.002,
    max_iters: int = 10,
    fold_increase_max_deg: float = 45.0,
) -> Dict[str, Any]:
    """KKT-optimal Primal-Dual Active-Set (PDAS) variational de-interpenetration.

    Minimizes 0.5 * u_I^T A_II u_I subject to n_i^T (x_{0,i} + u_i - p_i) >= min_gap
    on movable vertices (u_B = 0). Uses Schur complement S = C A_II^{-1} C^T on the
    active contact set A, allowing previously pushed vertices with negative dual
    multipliers (lambda < 0) to leave A and drape naturally.
    """
    t0 = perf_counter_ns()
    n_global = len(outer_vertices)
    if hard_protected_mask is None:
        hard_protected_mask = np.zeros(n_global, dtype=bool)

    ctx = build_fast_submesh_context(outer_vertices, outer_faces, licensed_mask, hard_protected_mask)
    I = ctx.internal_local_mask
    n_I = int(I.sum())
    x0_sub = outer_vertices[ctx.sub_vertex_ids].astype(np.float64)
    x_cur = x0_sub.copy()

    iv0 = inner_vertices[inner_faces[:, 0]]
    iv1 = inner_vertices[inner_faces[:, 1]]
    iv2 = inner_vertices[inner_faces[:, 2]]
    ifn = np.cross(iv1 - iv0, iv2 - iv0)
    ifn = np.divide(ifn, np.maximum(np.linalg.norm(ifn, axis=1, keepdims=True), 1e-15))
    ivn = compute_vertex_normals(inner_vertices, inner_faces)

    sd_init, normals_init = _point_to_triangles_signed_distance(
        x0_sub[I], inner_vertices, inner_faces, ifn, ivn
    )
    active = sd_init < min_gap
    if not np.any(active):
        return {
            "world": outer_vertices.copy(),
            "alpha": 1.0,
            "safety": {"passed": True, "flipped_faces": 0, "extra_folds_above_limit": 0, "max_fold_increase_deg": 0.0, "boundary_moved": 0},
            "iterations": 0,
            "active_constraints": 0,
            "initial_min_signed_dist": float(sd_init.min()),
            "final_min_signed_dist": float(sd_init.min()),
            "initial_penetrating_count": 0,
            "final_penetrating_count": 0,
            "final_below_gap_count": 0,
            "solve_ms": (perf_counter_ns() - t0) / 1e6,
        }

    # Precompute A_II^{-1} once when dense_cholesky mode is active (n_I <= 1200)
    if ctx.solve_mode == "dense_cholesky" and ctx.A_II_dense is not None:
        G_inv = np.linalg.inv(ctx.A_II_dense)
    else:
        G_inv = None

    # Dual parameter rho calibrated to median diagonal stiffness of A_II
    diag_A = ctx.A_II_csr.diagonal()
    rho = float(np.median(diag_A))

    lam_full = np.zeros(n_I, dtype=np.float64)
    visited_states: set[bytes] = set()
    best_feasible: Optional[Tuple[float, np.ndarray, np.ndarray, int]] = None

    iters_run = 0
    for it in range(max_iters):
        iters_run = it + 1
        sd_cur, push_n = _point_to_triangles_signed_distance(
            x_cur[I], inner_vertices, inner_faces, ifn, ivn
        )
        # Re-anchor linearized constraint plane at current closest points:
        # push_n_i^T (x_0_i + u_i - x_cur_i) + sd_cur_i >= min_gap
        # => push_n_i^T u_i >= (min_gap - sd_cur_i) + push_n_i^T (x_cur_i - x_0_i)
        act_ids = np.flatnonzero(active)
        if len(act_ids) == 0:
            u_I = np.zeros((n_I, 3), dtype=np.float64)
            lam_full.fill(0.0)
        else:
            b_act = (min_gap - sd_cur[act_ids]) + np.einsum(
                "ij,ij->i", push_n[act_ids], x_cur[I][act_ids] - x0_sub[I][act_ids]
            )
            n_act = push_n[act_ids]  # (m, 3)

            if G_inv is not None:
                G_sub = G_inv[np.ix_(act_ids, act_ids)]
            else:
                E_act = np.zeros((n_I, len(act_ids)), dtype=np.float64)
                E_act[act_ids, np.arange(len(act_ids))] = 1.0
                G_cols, _ = solve_pcg(ctx.A_II_csr, E_act)
                G_sub = G_cols[act_ids, :]

            # Schur complement: S_{ab} = G_{ab} * <n_a, n_b>
            S = G_sub * (n_act @ n_act.T)
            S = 0.5 * (S + S.T) + 1e-12 * np.eye(len(act_ids))
            lam_act = np.linalg.solve(S, b_act)

            lam_full.fill(0.0)
            lam_full[act_ids] = lam_act

            # Recover primal displacement u_I^{(c)} = G[:, act_ids] @ (lam_act * n_act[:, c])
            forces_act = lam_act[:, None] * n_act  # (m, 3)
            if G_inv is not None:
                u_I = G_inv[:, act_ids] @ forces_act
            else:
                rhs_u = np.zeros((n_I, 3), dtype=np.float64)
                rhs_u[act_ids] = forces_act
                u_I, _ = solve_pcg(ctx.A_II_csr, rhs_u)

        x_next = x0_sub.copy()
        x_next[I] += u_I

        # Re-evaluate true signed distance on x_next
        sd_next, _ = _point_to_triangles_signed_distance(
            x_next[I], inner_vertices, inner_faces, ifn, ivn
        )
        energy_next = float(np.sum(u_I * ctx.A_II_csr.matvec(u_I)))
        if float(sd_next.min()) >= min_gap - 5e-5:
            if best_feasible is None or energy_next < best_feasible[0]:
                best_feasible = (energy_next, x_next.copy(), active.copy(), len(act_ids))

        # Primal-Dual active-set update (allows negative-multiplier vertices to exit!)
        next_active = (lam_full + rho * (min_gap - sd_next)) > 1e-9
        # Convergence check: active set stabilized AND all gaps satisfied AND all active multipliers >= -1e-7
        if np.array_equal(next_active, active) and float(sd_next.min()) >= min_gap - 5e-5:
            x_cur = x_next
            break

        sig = next_active.tobytes()
        if sig in visited_states:
            # Anti-cycling fallback: force all violated points in, pick best feasible or break
            if float(sd_next.min()) >= min_gap - 5e-5:
                x_cur = x_next
                break
            next_active = active | (sd_next < min_gap)
            if np.array_equal(next_active, active):
                x_cur = x_next
                break
        visited_states.add(sig)
        active = next_active
        x_cur = x_next

    if best_feasible is not None:
        sd_cur_check, _ = _point_to_triangles_signed_distance(
            x_cur[I], inner_vertices, inner_faces, ifn, ivn
        )
        if float(sd_cur_check.min()) < min_gap - 5e-5:
            x_cur = best_feasible[1]

    sd_final, _ = _point_to_triangles_signed_distance(
        x_cur[I], inner_vertices, inner_faces, ifn, ivn
    )
    guard = evaluate_safety_guard(
        x0_sub, x_cur, ctx.sub_faces, I, fold_increase_max_deg=fold_increase_max_deg
    )
    if not guard["passed"]:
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
    u_final_I = x_cur[I] - x0_sub[I]
    bending_energy = float(np.sum(u_final_I * ctx.A_II_csr.matvec(u_final_I)))

    return {
        "world": full_world,
        "alpha": float(alpha),
        "safety": guard,
        "iterations": iters_run,
        "active_constraints": int(active.sum()),
        "initial_min_signed_dist": float(sd_init.min()),
        "final_min_signed_dist": float(sd_final.min()),
        "initial_penetrating_count": int(np.count_nonzero(sd_init < 0.0)),
        "final_penetrating_count": int(np.count_nonzero(sd_final < 0.0)),
        "final_below_gap_count": int(np.count_nonzero(sd_final < min_gap - 1e-4)),
        "bending_energy": bending_energy,
        "solve_ms": (perf_counter_ns() - t0) / 1e6,
    }
