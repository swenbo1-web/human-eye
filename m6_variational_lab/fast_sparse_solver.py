"""Phase 11 High-Speed Pure-NumPy Sparse Solvers & BVH-PDAS (M6-VARIATIONAL-MANIFOLD-011).

Eliminates three bottlenecks observed in Phase 10 on high-density & large-donor assets:
  1. `fast_csr_matvec` (`np.add.reduceat`) + Harmonic warm-start + Factored
     L_II M^{-1} L_II damped-Jacobi preconditioner (`5-7x` speedup on sparse PCG).
  2. `align_collar_fast_compact_se3`: Adaptive tight bounding-box crop with automatic
     fallback widening plus vertex-table compaction before BVH build.
  3. `resolve_interpenetration_bvh_pdas`: Exact KKT Primal-Dual Active-Set solver
     backed by BVH barycentric pseudo-normals instead of O(V*F) brute-force distance.
"""

from __future__ import annotations

from time import perf_counter_ns
from typing import Any, Callable, Dict, Optional, Tuple
import numpy as np

from m6_variational_lab.context_critic import (
    _robust_med_mad,
    compute_intrinsic_surface_descriptors,
)
from m6_variational_lab.cross_topology_transfer import _crop_reference_submesh
from m6_variational_lab.fast_harmonic_router import fast_closest_points_with_barycentrics
from m6_variational_lab.manifold_solver import (
    apply_safety_projection,
    compute_vertex_normals,
    evaluate_safety_guard,
)
from m6_variational_lab.nonrigid_collar_icp import (
    _compute_face_normals,
    _normalize_rows,
    _so3_exp,
)
from m6_variational_lab.sparse_variational import (
    CSRMatrix,
    SparseSubmeshContext,
    _build_csr_from_coo,
    build_fast_submesh_context,
)
from m6_variational_lab.spatial_accel import SpatialHashTriangles


def fast_csr_matvec(A: CSRMatrix, x: np.ndarray) -> np.ndarray:
    """Vectorized CSR matvec using np.add.reduceat (~2.8x faster than np.add.at)."""
    if A.nrows == 0:
        return np.zeros((0,) + x.shape[1:], dtype=np.float64)
    if len(A.data) == 0:
        return np.zeros((A.nrows,) + x.shape[1:], dtype=np.float64)

    terms = A.data[:, None] * x[A.indices] if x.ndim == 2 else A.data * x[A.indices]
    starts = A.indptr[:-1]
    ends = A.indptr[1:]
    if np.all(ends > starts):
        return np.add.reduceat(terms, starts, axis=0)

    non_empty = np.flatnonzero(ends > starts)
    out = np.zeros((A.nrows,) + x.shape[1:], dtype=np.float64)
    if len(non_empty) > 0:
        out[non_empty] = np.add.reduceat(terms, starts[non_empty], axis=0)
    return out


def extract_submatrix_csr(
    M_csr: CSRMatrix,
    row_mask: np.ndarray,
    col_mask: np.ndarray,
) -> CSRMatrix:
    """Extract M_csr[row_mask, col_mask] in O(nnz) time."""
    r_ids = np.flatnonzero(row_mask)
    c_ids = np.flatnonzero(col_mask)
    n_r = len(r_ids)
    n_c = len(c_ids)
    if n_r == 0 or n_c == 0 or len(M_csr.data) == 0:
        empty_i = np.zeros(0, dtype=np.int64)
        return _build_csr_from_coo(n_r, n_c, empty_i, empty_i, np.zeros(0, dtype=np.float64))

    inv_r = np.full(len(row_mask), -1, dtype=np.int64)
    inv_r[r_ids] = np.arange(n_r, dtype=np.int64)
    inv_c = np.full(len(col_mask), -1, dtype=np.int64)
    inv_c[c_ids] = np.arange(n_c, dtype=np.int64)

    keep = row_mask[M_csr.row_ids] & col_mask[M_csr.indices]
    if not np.any(keep):
        empty_i = np.zeros(0, dtype=np.int64)
        return _build_csr_from_coo(n_r, n_c, empty_i, empty_i, np.zeros(0, dtype=np.float64))

    return _build_csr_from_coo(
        n_r,
        n_c,
        inv_r[M_csr.row_ids[keep]],
        inv_c[M_csr.indices[keep]],
        M_csr.data[keep],
    )


def solve_fast_pcg(
    A: CSRMatrix,
    rhs: np.ndarray,
    x_init: Optional[np.ndarray] = None,
    tol: float = 1e-7,
    max_iters: int = 400,
    precond: Optional[Callable[[np.ndarray], np.ndarray]] = None,
) -> Tuple[np.ndarray, int]:
    """reduceat-accelerated PCG for 1D or 2D RHS with optional warm-start & preconditioner."""
    is_1d = rhs.ndim == 1
    rhs_2d = np.asarray(rhs[:, None] if is_1d else rhs, dtype=np.float64)
    if A.nrows == 0 or rhs_2d.shape[1] == 0:
        out = np.zeros_like(rhs_2d, dtype=np.float64)
        return (out[:, 0] if is_1d else out), 0

    diag = np.maximum(A.diagonal(), 1e-12)
    inv_d = 1.0 / diag

    if x_init is not None:
        x_in = np.asarray(x_init[:, None] if (is_1d and x_init.ndim == 1) else x_init, dtype=np.float64).copy()
        r = rhs_2d - fast_csr_matvec(A, x_in)
    else:
        x_in = np.zeros_like(rhs_2d, dtype=np.float64)
        r = rhs_2d.copy()

    rhs_norm = np.maximum(np.linalg.norm(rhs_2d, axis=0), 1e-12)
    if float(np.max(np.linalg.norm(r, axis=0) / rhs_norm)) <= tol:
        return (x_in[:, 0] if is_1d else x_in), 0

    z = precond(r) if precond is not None else (inv_d[:, None] * r)
    p = z.copy()
    rz_old = np.sum(r * z, axis=0)

    iters = 0
    for it in range(int(max_iters)):
        iters = it + 1
        Ap = fast_csr_matvec(A, p)
        pAp = np.maximum(np.sum(p * Ap, axis=0), 1e-30)
        alpha = rz_old / pAp
        x_in += p * alpha[None, :]
        r -= Ap * alpha[None, :]
        rel_err = float(np.max(np.linalg.norm(r, axis=0) / rhs_norm))
        if rel_err <= tol:
            break
        z = precond(r) if precond is not None else (inv_d[:, None] * r)
        rz_new = np.sum(r * z, axis=0)
        beta = rz_new / np.maximum(rz_old, 1e-30)
        p = z + p * beta[None, :]
        rz_old = rz_new

    return (x_in[:, 0] if is_1d else x_in), iters


def _make_factored_biharmonic_precond(
    L_mat: CSRMatrix,
    mass_I: np.ndarray,
    damped_omega: float = 0.72,
    jacobi_steps: int = 3,
) -> Callable[[np.ndarray], np.ndarray]:
    """Build SPD preconditioner approximating (L_mat)^{-1} M_I (L_mat)^{-1}."""
    inv_dL = 1.0 / np.maximum(L_mat.diagonal(), 1e-12)
    m_I = np.maximum(mass_I, 1e-12)

    def _precond(rv: np.ndarray) -> np.ndarray:
        y = inv_dL[:, None] * rv
        for _ in range(int(jacobi_steps)):
            y += float(damped_omega) * inv_dL[:, None] * (rv - fast_csr_matvec(L_mat, y))
        y = y * m_I[:, None]
        z = inv_dL[:, None] * y
        for _ in range(int(jacobi_steps)):
            z += float(damped_omega) * inv_dL[:, None] * (y - fast_csr_matvec(L_mat, z))
        return z

    return _precond


def solve_fast_biharmonic_extension(
    ctx: SparseSubmeshContext,
    boundary_values: np.ndarray,
    tol: float = 1e-7,
    max_iters: int = 400,
) -> np.ndarray:
    """Solve C1 biharmonic harmonic extension: A_II x_I = -A_IB x_B with warm-start & L_II precond."""
    is_1d = boundary_values.ndim == 1
    bv = np.asarray(boundary_values[:, None] if is_1d else boundary_values, dtype=np.float64)

    if ctx.solve_mode == "dense_cholesky" and ctx.A_II_dense is not None:
        rhs = -fast_csr_matvec(ctx.A_IB_csr, bv)
        out = np.linalg.solve(ctx.A_II_dense, rhs)
        return out[:, 0] if is_1d else out

    I = ctx.internal_local_mask
    B = ctx.boundary_local_mask
    mu = np.mean(bv, axis=0)
    b_s = bv - mu[None, :]

    L_II = extract_submatrix_csr(ctx.L_csr, I, I)
    L_IB = extract_submatrix_csr(ctx.L_csr, I, B)
    rhs_h = -fast_csr_matvec(L_IB, b_s)
    x_h, _ = solve_fast_pcg(L_II, rhs_h, tol=1e-6, max_iters=200)

    pre_L2 = _make_factored_biharmonic_precond(L_II, ctx.mass_diag[I])
    rhs_b = -fast_csr_matvec(ctx.A_IB_csr, b_s)
    x_s, _ = solve_fast_pcg(
        ctx.A_II_csr,
        rhs_b,
        x_init=x_h,
        tol=tol,
        max_iters=max_iters,
        precond=pre_L2,
    )
    out = x_s + mu[None, :]
    return out[:, 0] if is_1d else out


def solve_fast_damped_biharmonic(
    ctx: SparseSubmeshContext,
    w_tot: np.ndarray,
    rhs_I: np.ndarray,
    tol: float = 1e-7,
    max_iters: int = 400,
) -> Tuple[np.ndarray, int]:
    """Solve (A_II + diag(w_tot)) u_I = rhs_I using dense Cholesky or factored L_II_reg PCG."""
    if ctx.solve_mode == "dense_cholesky" and ctx.A_II_dense is not None:
        H_II = ctx.A_II_dense + np.diag(w_tot)
        return np.linalg.solve(H_II, rhs_I), 1

    I = ctx.internal_local_mask
    row_ids = ctx.A_II_csr.row_ids
    is_diag = row_ids == ctx.A_II_csr.indices
    new_data = ctx.A_II_csr.data.copy()
    new_data[is_diag] += w_tot[row_ids[is_diag]]
    H_csr = CSRMatrix(
        ctx.A_II_csr.nrows,
        ctx.A_II_csr.ncols,
        ctx.A_II_csr.indptr,
        ctx.A_II_csr.indices,
        new_data,
        row_ids,
    )

    m_I = np.maximum(ctx.mass_diag[I], 1e-12)
    L_II = extract_submatrix_csr(ctx.L_csr, I, I)
    # Approximate (L_II^2 M^{-1} + W) via (L_II + sqrt(W * M)) M^{-1} (L_II + sqrt(W * M))
    reg_diag = np.sqrt(np.maximum(w_tot, 0.0) * m_I)
    l_r = L_II.row_ids
    l_is_diag = l_r == L_II.indices
    l_data_reg = L_II.data.copy()
    l_data_reg[l_is_diag] += reg_diag[l_r[l_is_diag]]
    L_II_reg = CSRMatrix(
        L_II.nrows,
        L_II.ncols,
        L_II.indptr,
        L_II.indices,
        l_data_reg,
        l_r,
    )
    pre_reg = _make_factored_biharmonic_precond(L_II_reg, m_I)
    return solve_fast_pcg(H_csr, rhs_I, tol=tol, max_iters=max_iters, precond=pre_reg)


def fast_score_surface_anomaly_critic(
    vertices: np.ndarray,
    faces: np.ndarray,
    ctx: SparseSubmeshContext,
    x_base_I: Optional[np.ndarray] = None,
    z_thresh: float = 1.6,
    z_scale: float = 1.5,
) -> Dict[str, Any]:
    """Fast equivalent of score_surface_anomaly_critic accelerated with solve_fast_biharmonic_extension."""
    I = ctx.internal_local_mask
    B = ctx.boundary_local_mask
    x0_sub = vertices[ctx.sub_vertex_ids].astype(np.float64)
    n_sub = len(x0_sub)

    if x_base_I is None:
        x_base_I = solve_fast_biharmonic_extension(ctx, x0_sub[B])
    x_base_sub = x0_sub.copy()
    x_base_sub[I] = x_base_I

    desc = compute_intrinsic_surface_descriptors(vertices, faces, ctx)
    ring1_B = desc["ring1_B"]
    patch_area_scale = desc["patch_area_scale"]
    u_e, v_e = desc["u_edges"], desc["v_edges"]

    n_base = compute_vertex_normals(x_base_sub, ctx.sub_faces)
    deg = np.bincount(u_e, minlength=n_sub)
    nb_dots = np.clip(np.einsum("ij,ij->i", n_base[u_e], n_base[v_e]), -1.0, 1.0)
    phi_base = np.sqrt(
        np.where(
            deg > 0,
            np.bincount(u_e, weights=np.degrees(np.arccos(nb_dots)) ** 2, minlength=n_sub) / np.maximum(deg, 1),
            0.0,
        )
    )
    dphi_ex = np.maximum(desc["phi_deg"] - phi_base, 0.0)
    med_phi, mad_phi = _robust_med_mad(desc["phi_B_pure"][ring1_B], floor=0.5)
    z_phi = dphi_ex / max(mad_phi, 0.35 * med_phi, 1.5)

    d_base = np.linalg.norm(x0_sub - x_base_sub, axis=1)
    z_d = d_base / max(0.025 * patch_area_scale, 1e-9)

    int_edge = I[u_e] & I[v_e]
    ui, vi = u_e[int_edge], v_e[int_edge]
    deg_i = np.bincount(ui, minlength=n_sub)

    def _smooth_inside_i(arr: np.ndarray) -> np.ndarray:
        z_s = arr.copy()
        for _ in range(2):
            nbr_sum = np.bincount(ui, weights=z_s[vi], minlength=n_sub)
            z_nbr = np.where(deg_i > 0, nbr_sum / np.maximum(deg_i, 1), z_s)
            z_s[I] = 0.5 * z_s[I] + 0.5 * z_nbr[I]
        return z_s

    z_phi_s = _smooth_inside_i(z_phi)
    z_d_s = _smooth_inside_i(z_d)
    z_comb_I = np.maximum(z_phi_s[I], z_d_s[I])

    z_pos = np.maximum(z_comb_I - float(z_thresh), 0.0)
    z_sq = z_pos ** 2
    anomaly_I = z_sq / (z_sq + float(z_scale) ** 2)

    mean_anom = float(np.mean(anomaly_I))
    p90_anom = float(np.percentile(anomaly_I, 90))
    max_anom = float(np.max(anomaly_I))
    return {
        "anomaly_I": anomaly_I,
        "x_base_I": x_base_I,
        "z_I": z_comb_I,
        "mean_anomaly": mean_anom,
        "p90_anomaly": p90_anom,
        "max_anomaly": max_anom,
        "is_healthy_surface": bool(p90_anom < 0.20),
        "descriptors": desc,
    }


def align_collar_fast_compact_se3(
    collar_pts: np.ndarray,
    ref_vertices: np.ndarray,
    ref_faces: np.ndarray,
    collar_normals: Optional[np.ndarray] = None,
    n_iter: int = 15,
    tight_pad_factor: float = 0.30,
    fallback_pad_factor: float = 3.5,
    normal_dot_min: float = 0.05,
    huber_k: float = 2.5,
    max_step_rot_deg: float = 15.0,
) -> Dict[str, Any]:
    """Tight-crop + vertex-compacted cavity-filtered SE(3) point-to-plane collar ICP."""
    pts = np.asarray(collar_pts, dtype=np.float64)
    rv = np.asarray(ref_vertices, dtype=np.float64)
    rf = np.asarray(ref_faces, dtype=np.int64)

    if len(pts) < 4 or len(rv) < 3 or len(rf) == 0:
        grid = SpatialHashTriangles(rv, rf, backend="auto") if (len(rv) >= 3 and len(rf) > 0) else None
        return {
            "R": np.eye(3, dtype=np.float64),
            "t": np.zeros(3, dtype=np.float64),
            "collar_rms": 0.0,
            "collar_med": 0.0,
            "rv_crop": rv,
            "rf_crop": rf,
            "rf_front": rf,
            "grid_local": grid,
            "n_raw_faces": int(len(rf)),
            "n_front_faces": int(len(rf)),
            "n_iters": 0,
            "used_tight_crop": False,
        }

    span = max(float(np.linalg.norm(pts.max(axis=0) - pts.min(axis=0))), 1e-6)
    cn = None
    mean_tn = None
    if collar_normals is not None and len(collar_normals) == len(pts):
        cn = _normalize_rows(collar_normals)
        m = np.mean(cn, axis=0)
        m_norm = float(np.linalg.norm(m))
        if m_norm > 1e-8:
            mean_tn = m / m_norm

    tv0 = rv[rf[:, 0]]
    tv1 = rv[rf[:, 1]]
    tv2 = rv[rf[:, 2]]
    tri_min = np.minimum(np.minimum(tv0, tv1), tv2)
    tri_max = np.maximum(np.maximum(tv0, tv1), tv2)
    pmin = pts.min(axis=0)
    pmax = pts.max(axis=0)

    def _crop_and_filter(pad_f: float) -> Tuple[int, np.ndarray]:
        pad_d = float(pad_f) * span
        bmin = pmin - pad_d
        bmax = pmax + pad_d
        hit = np.all((tri_max >= bmin) & (tri_min <= bmax), axis=1)
        rf_sub = rf[hit]
        if len(rf_sub) == 0:
            return 0, np.zeros((0, 3), dtype=np.int64)
        rf_front_sub = rf_sub
        if mean_tn is not None:
            fn_c = _compute_face_normals(rv, rf_sub)
            keep_f = (fn_c @ mean_tn) > float(normal_dot_min)
            if int(np.sum(keep_f)) >= max(4, min(16, len(rf_sub) // 4)):
                rf_front_sub = rf_sub[keep_f]
        return int(len(rf_sub)), rf_front_sub

    n_raw_faces, rf_f = _crop_and_filter(tight_pad_factor)
    min_req_front = min(200, max(16, len(rf) // 2))
    used_tight = True
    if len(rf_f) < min_req_front:
        used_tight = False
        n_raw_faces, rf_f = _crop_and_filter(fallback_pad_factor)
        if len(rf_f) == 0:
            n_raw_faces = int(len(rf))
            rf_f = rf
            if mean_tn is not None:
                fn_c = _compute_face_normals(rv, rf)
                keep_f = (fn_c @ mean_tn) > float(normal_dot_min)
                if int(np.sum(keep_f)) >= max(4, min(16, len(rf) // 4)):
                    rf_f = rf[keep_f]

    n_front_faces = int(len(rf_f))

    # Vertex-table compaction strictly referencing only rf_f triangles before BVH build
    uniq_v, inv_f = np.unique(rf_f.ravel(), return_inverse=True)
    rv_compact = rv[uniq_v]
    rf_compact = inv_f.reshape((-1, 3)).astype(np.int64)
    grid = SpatialHashTriangles(rv_compact, rf_compact, backend="auto")

    R = np.eye(3, dtype=np.float64)
    t = np.zeros(3, dtype=np.float64)
    max_step_rot_rad = float(np.deg2rad(max_step_rot_deg))
    n_pts = len(pts)
    n_iters_done = 0

    for _it in range(int(n_iter)):
        P = pts @ R.T + t
        q, q_nrm, d_euclid = grid.query(P)

        if cn is not None:
            cn_rot = cn @ R.T
            dots = np.sum(cn_rot * q_nrm, axis=1)
            orient_ok = dots > float(normal_dot_min)
            if int(np.sum(orient_ok)) < max(4, n_pts // 4):
                orient_ok = dots > -0.2
            if int(np.sum(orient_ok)) < 4:
                orient_ok = np.ones(n_pts, dtype=bool)
        else:
            orient_ok = np.ones(n_pts, dtype=bool)

        d_ok = d_euclid[orient_ok]
        med_d = float(np.median(d_ok))
        mad = max(
            float(np.median(np.abs(d_ok - med_d))) * 1.4826,
            0.25 * med_d,
            1e-6,
        )
        thresh = max(med_d + float(huber_k) * mad, 1e-5)
        w = np.where(d_euclid <= thresh, 1.0, thresh / np.maximum(d_euclid, 1e-12))
        w = np.where(orient_ok, w, 0.0)
        w_sum = float(np.sum(w))
        if w_sum <= 1e-12:
            break

        mu_P = np.sum(P * w[:, None], axis=0) / w_sum
        P_c = P - mu_P

        J = np.empty((n_pts, 6), dtype=np.float64)
        J[:, :3] = np.cross(P_c, q_nrm)
        J[:, 3:] = q_nrm
        rhs_vec = -np.sum((P - q) * q_nrm, axis=1)

        Jw = J * w[:, None]
        H = Jw.T @ J
        g = Jw.T @ rhs_vec

        rot_damp = max(span * span, 1e-4) * 1e-3 * max(w_sum, 1.0)
        trn_damp = 1e-5 * max(w_sum, 1.0)
        H += np.diag([rot_damp, rot_damp, rot_damp, trn_damp, trn_damp, trn_damp])

        try:
            delta = np.linalg.solve(H, g)
        except np.linalg.LinAlgError:
            delta, *_ = np.linalg.lstsq(H, g, rcond=None)

        omega = delta[:3]
        dv = delta[3:]
        om_norm = float(np.linalg.norm(omega))
        if om_norm > max_step_rot_rad:
            omega = omega * (max_step_rot_rad / om_norm)
        dv_norm = float(np.linalg.norm(dv))
        max_step_trn = 0.5 * span
        if dv_norm > max_step_trn:
            dv = dv * (max_step_trn / dv_norm)

        dR = _so3_exp(omega)
        R = dR @ R
        U_r, _, Vt_r = np.linalg.svd(R)
        R = U_r @ Vt_r
        if np.linalg.det(R) < 0.0:
            U_r[:, -1] *= -1.0
            R = U_r @ Vt_r

        t = dR @ t + (mu_P - dR @ mu_P + dv)
        n_iters_done += 1

        if om_norm < 1e-5 and dv_norm < 1e-6 * span:
            break

    P_final = pts @ R.T + t
    _, _, d_final = grid.query(P_final)
    return {
        "R": R,
        "t": t,
        "collar_rms": float(np.sqrt(np.mean(d_final ** 2))),
        "collar_med": float(np.median(d_final)),
        "rv_crop": rv_compact,
        "rf_crop": rf_compact,
        "rf_front": rf_compact,
        "grid_local": grid,
        "n_raw_faces": n_raw_faces,
        "n_front_faces": n_front_faces,
        "n_iters": int(n_iters_done),
        "used_tight_crop": bool(used_tight),
    }


def resolve_interpenetration_bvh_pdas(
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
    """BVH-accelerated KKT Primal-Dual Active-Set (PDAS) obstacle clearance solver."""
    t0 = perf_counter_ns()
    n_global = len(outer_vertices)
    if hard_protected_mask is None:
        hard_protected_mask = np.zeros(n_global, dtype=bool)

    ctx = build_fast_submesh_context(outer_vertices, outer_faces, licensed_mask, hard_protected_mask)
    I = ctx.internal_local_mask
    n_I = int(I.sum())
    x0_sub = outer_vertices[ctx.sub_vertex_ids].astype(np.float64)
    x_cur = x0_sub.copy()

    iv = np.asarray(inner_vertices, dtype=np.float64)
    if_idx = np.asarray(inner_faces, dtype=np.int64)
    ivn = compute_vertex_normals(iv, if_idx)
    obs_grid = SpatialHashTriangles(iv, if_idx, backend="auto")

    def _query_sd(pts: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        q_p, q_n, dists, _, _ = fast_closest_points_with_barycentrics(
            pts, iv, if_idx, grid_local=obs_grid, ref_normals=ivn
        )
        dots = np.einsum("ij,ij->i", pts - q_p, q_n)
        sd = np.where(dots >= 0.0, dists, -dists)
        return sd, q_n

    sd_init, _ = _query_sd(x0_sub[I])
    active = sd_init < min_gap
    if not np.any(active):
        return {
            "world": outer_vertices.copy(),
            "alpha": 1.0,
            "safety": {
                "passed": True,
                "flipped_faces": 0,
                "extra_folds_above_limit": 0,
                "max_fold_increase_deg": 0.0,
                "boundary_moved": 0,
            },
            "iterations": 0,
            "active_constraints": 0,
            "initial_min_signed_dist": float(sd_init.min()),
            "final_min_signed_dist": float(sd_init.min()),
            "initial_penetrating_count": 0,
            "final_penetrating_count": 0,
            "final_below_gap_count": 0,
            "solve_ms": (perf_counter_ns() - t0) / 1e6,
        }

    if ctx.solve_mode == "dense_cholesky" and ctx.A_II_dense is not None:
        G_inv = np.linalg.inv(ctx.A_II_dense)
    else:
        G_inv = None

    diag_A = ctx.A_II_csr.diagonal()
    rho = float(np.median(diag_A))
    lam_full = np.zeros(n_I, dtype=np.float64)
    visited_states: set[bytes] = set()
    best_feasible: Optional[Tuple[float, np.ndarray, np.ndarray, int]] = None

    iters_run = 0
    for it in range(int(max_iters)):
        iters_run = it + 1
        sd_cur, push_n = _query_sd(x_cur[I])
        act_ids = np.flatnonzero(active)
        if len(act_ids) == 0:
            u_I = np.zeros((n_I, 3), dtype=np.float64)
            lam_full.fill(0.0)
        else:
            b_act = (min_gap - sd_cur[act_ids]) + np.einsum(
                "ij,ij->i", push_n[act_ids], x_cur[I][act_ids] - x0_sub[I][act_ids]
            )
            n_act = push_n[act_ids]
            if G_inv is not None:
                G_sub = G_inv[np.ix_(act_ids, act_ids)]
            else:
                E_act = np.zeros((n_I, len(act_ids)), dtype=np.float64)
                E_act[act_ids, np.arange(len(act_ids))] = 1.0
                G_cols, _ = solve_fast_pcg(ctx.A_II_csr, E_act)
                G_sub = G_cols[act_ids, :]

            S = G_sub * (n_act @ n_act.T)
            S = 0.5 * (S + S.T) + 1e-12 * np.eye(len(act_ids))
            lam_act = np.linalg.solve(S, b_act)

            lam_full.fill(0.0)
            lam_full[act_ids] = lam_act

            forces_act = lam_act[:, None] * n_act
            if G_inv is not None:
                u_I = G_inv[:, act_ids] @ forces_act
            else:
                rhs_u = np.zeros((n_I, 3), dtype=np.float64)
                rhs_u[act_ids] = forces_act
                u_I, _ = solve_fast_pcg(ctx.A_II_csr, rhs_u)

        x_next = x0_sub.copy()
        x_next[I] += u_I

        sd_next, _ = _query_sd(x_next[I])
        energy_next = float(np.sum(u_I * fast_csr_matvec(ctx.A_II_csr, u_I)))
        if float(sd_next.min()) >= min_gap - 5e-5:
            if best_feasible is None or energy_next < best_feasible[0]:
                best_feasible = (energy_next, x_next.copy(), active.copy(), len(act_ids))

        next_active = (lam_full + rho * (min_gap - sd_next)) > 1e-9
        if np.array_equal(next_active, active) and float(sd_next.min()) >= min_gap - 5e-5:
            x_cur = x_next
            break

        sig = next_active.tobytes()
        if sig in visited_states:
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
        sd_cur_check, _ = _query_sd(x_cur[I])
        if float(sd_cur_check.min()) < min_gap - 5e-5:
            x_cur = best_feasible[1]

    sd_final, _ = _query_sd(x_cur[I])
    guard = evaluate_safety_guard(
        x0_sub, x_cur, ctx.sub_faces, I, fold_increase_max_deg=fold_increase_max_deg
    )
    if not guard["passed"]:
        x_cur, alpha, guard = apply_safety_projection(
            x0_sub, x_cur, ctx.sub_faces, I, fold_increase_max_deg=fold_increase_max_deg
        )
        sd_final, _ = _query_sd(x_cur[I])
    else:
        alpha = 1.0

    full_world = outer_vertices.copy()
    full_world[ctx.sub_vertex_ids] = x_cur
    u_final_I = x_cur[I] - x0_sub[I]
    bending_energy = float(np.sum(u_final_I * fast_csr_matvec(ctx.A_II_csr, u_final_I)))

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
