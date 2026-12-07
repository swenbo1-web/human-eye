"""Topology-Invariant Local Context Critic & Confidence-Gated Hybrid Solver.

Phase 4 engine providing zero-ground-truth geometric anomaly detection,
cross-topology donor trust scoring, confidence-gated hybrid variational
surface repair, and 2D optical Zebra structure-tensor continuity critique.
"""
from __future__ import annotations

from time import perf_counter_ns
from typing import Any, Dict, Optional, Tuple

import numpy as np

from m6_variational_lab.cross_topology_transfer import (
    _crop_reference_submesh,
    _solve_biharmonic_extension,
    align_reference_collar_icp,
    closest_points_on_triangles,
    mirror_mesh,
)
from m6_variational_lab.manifold_solver import (
    apply_safety_projection,
    compute_mesh_boundary_vertices,
    compute_vertex_normals,
)
from m6_variational_lab.sparse_variational import (
    CSRMatrix,
    SparseSubmeshContext,
    build_fast_submesh_context,
    solve_pcg,
)


def _unique_directed_edges(faces: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Return deduplicated directed edge arrays (u, v) from triangle faces."""
    if len(faces) == 0:
        empty = np.zeros(0, dtype=np.int64)
        return empty, empty
    e_all = np.vstack(
        [
            faces[:, [0, 1]],
            faces[:, [1, 2]],
            faces[:, [2, 0]],
            faces[:, [1, 0]],
            faces[:, [2, 1]],
            faces[:, [0, 2]],
        ]
    )
    e_all = e_all[e_all[:, 0] != e_all[:, 1]]
    if len(e_all) == 0:
        empty = np.zeros(0, dtype=np.int64)
        return empty, empty
    order = np.lexsort((e_all[:, 1], e_all[:, 0]))
    e_s = e_all[order]
    uniq = np.ones(len(e_s), dtype=bool)
    uniq[1:] = (e_s[1:, 0] != e_s[:-1, 0]) | (e_s[1:, 1] != e_s[:-1, 1])
    return e_s[uniq, 0].astype(np.int64), e_s[uniq, 1].astype(np.int64)


def _robust_med_mad(values: np.ndarray, floor: float = 1e-12) -> Tuple[float, float]:
    if len(values) == 0:
        return 0.0, floor
    med = float(np.median(values))
    mad = 1.4826 * float(np.median(np.abs(values - med)))
    return med, max(mad, floor)


def compute_intrinsic_surface_descriptors(
    vertices: np.ndarray,
    faces: np.ndarray,
    ctx: SparseSubmeshContext,
) -> Dict[str, Any]:
    """Compute scale- and topology-invariant discrete differential geometry descriptors."""
    sub_verts = vertices[ctx.sub_vertex_ids].astype(np.float64)
    sub_faces = ctx.sub_faces
    n_sub = len(sub_verts)

    normals = compute_vertex_normals(sub_verts, sub_faces)
    lx = ctx.L_csr.matvec(sub_verts)
    mean_curv_vec = -0.5 * lx / np.maximum(ctx.mass_diag[:, None], 1e-12)
    mean_curvature = np.einsum("ij,ij->i", mean_curv_vec, normals)

    # Gaussian curvature via discrete Gauss-Bonnet angle defect
    i0, i1, i2 = sub_faces[:, 0], sub_faces[:, 1], sub_faces[:, 2]
    v0, v1, v2 = sub_verts[i0], sub_verts[i1], sub_verts[i2]

    def _corner_angles(va: np.ndarray, vb: np.ndarray, vc: np.ndarray) -> np.ndarray:
        e_ab = vb - va
        e_ac = vc - va
        n_ab = np.linalg.norm(e_ab, axis=1)
        n_ac = np.linalg.norm(e_ac, axis=1)
        denom = np.maximum(n_ab * n_ac, 1e-15)
        cos_t = np.clip(np.einsum("ij,ij->i", e_ab, e_ac) / denom, -1.0, 1.0)
        return np.arccos(cos_t)

    angle_sum = np.zeros(n_sub, dtype=np.float64)
    np.add.at(angle_sum, i0, _corner_angles(v0, v1, v2))
    np.add.at(angle_sum, i1, _corner_angles(v1, v2, v0))
    np.add.at(angle_sum, i2, _corner_angles(v2, v0, v1))

    open_boundary = compute_mesh_boundary_vertices(n_sub, sub_faces)
    gaussian_curvature = (2.0 * np.pi - angle_sum) / np.maximum(ctx.mass_diag, 1e-12)
    gaussian_curvature[open_boundary] = 0.0

    # High-pass 1-ring mean curvature oscillation & 1-ring normal deflection RMS
    u_e, v_e = _unique_directed_edges(sub_faces)
    deg = np.bincount(u_e, minlength=n_sub)
    h_nbr_sum = np.bincount(u_e, weights=mean_curvature[v_e], minlength=n_sub)
    h_bar = np.where(deg > 0, h_nbr_sum / np.maximum(deg, 1), mean_curvature)
    delta_H = np.abs(mean_curvature - h_bar)

    n_dots = np.clip(np.einsum("ij,ij->i", normals[u_e], normals[v_e]), -1.0, 1.0)
    edge_ang_deg = np.degrees(np.arccos(n_dots))
    phi_sum2 = np.bincount(u_e, weights=edge_ang_deg ** 2, minlength=n_sub)
    phi_deg = np.sqrt(np.where(deg > 0, phi_sum2 / np.maximum(deg, 1), 0.0))

    edge_lens = np.linalg.norm(sub_verts[u_e] - sub_verts[v_e], axis=1)

    B = ctx.boundary_local_mask
    b_mask_faces = B[sub_faces].all(axis=1)
    b_faces = sub_faces[b_mask_faces] if np.any(b_mask_faces) else sub_faces
    normals_B_pure = compute_vertex_normals(sub_verts, b_faces)
    u_b, v_b = _unique_directed_edges(b_faces)
    deg_b = np.bincount(u_b, minlength=n_sub)
    h_nbr_sum_b = np.bincount(u_b, weights=mean_curvature[v_b], minlength=n_sub)
    h_bar_b = np.where(deg_b > 0, h_nbr_sum_b / np.maximum(deg_b, 1), mean_curvature)
    delta_H_B_pure = np.abs(mean_curvature - h_bar_b)

    nb_dots = np.clip(np.einsum("ij,ij->i", normals_B_pure[u_b], normals_B_pure[v_b]), -1.0, 1.0)
    edge_ang_b = np.degrees(np.arccos(nb_dots))
    phi_sum2_b = np.bincount(u_b, weights=edge_ang_b ** 2, minlength=n_sub)
    phi_B_pure = np.sqrt(np.where(deg_b > 0, phi_sum2_b / np.maximum(deg_b, 1), 0.0))

    ring1_B = ctx.core_local_mask & B & (~open_boundary)
    if int(np.count_nonzero(ring1_B & (deg_b > 0))) >= 3:
        ring1_B = ring1_B & (deg_b > 0)
    elif int(np.count_nonzero(B & (~open_boundary) & (deg_b > 0))) >= 3:
        ring1_B = B & (~open_boundary) & (deg_b > 0)
    elif int(np.count_nonzero(ring1_B)) < 3:
        ring1_B = B & (~open_boundary)
    if int(np.count_nonzero(ring1_B)) == 0:
        ring1_B = B

    patch_pts = sub_verts[ctx.internal_local_mask]
    if len(patch_pts) < 2:
        patch_pts = sub_verts
    patch_diam = max(float(np.linalg.norm(patch_pts.max(axis=0) - patch_pts.min(axis=0))), 1e-6)
    patch_area_scale = max(float(np.sqrt(np.sum(ctx.mass_diag[ctx.internal_local_mask]))), 1e-6)

    b_edge_mask = ring1_B[u_e] if len(u_e) > 0 else np.zeros(0, dtype=bool)
    if np.any(b_edge_mask):
        median_edge_len_B = float(np.median(edge_lens[b_edge_mask]))
    elif len(edge_lens) > 0:
        median_edge_len_B = float(np.median(edge_lens))
    else:
        median_edge_len_B = 1e-3 * patch_diam

    return {
        "normals": normals,
        "mean_curvature": mean_curvature,
        "gaussian_curvature": gaussian_curvature,
        "delta_H": delta_H,
        "delta_H_B_pure": delta_H_B_pure,
        "phi_deg": phi_deg,
        "phi_B_pure": phi_B_pure,
        "open_boundary": open_boundary,
        "ring1_B": ring1_B,
        "patch_diam": patch_diam,
        "patch_area_scale": patch_area_scale,
        "median_edge_len_B": max(median_edge_len_B, 1e-9),
        "u_edges": u_e,
        "v_edges": v_e,
    }


def score_surface_anomaly_critic(
    vertices: np.ndarray,
    faces: np.ndarray,
    licensed_mask: np.ndarray,
    hard_protected_mask: Optional[np.ndarray] = None,
    ctx: Optional[SparseSubmeshContext] = None,
    z_thresh: float = 1.6,
    z_scale: float = 1.5,
) -> Dict[str, Any]:
    """Zero-ground-truth local anomaly detector using matched 1-ring normal excess and area deflection."""
    if ctx is None:
        ctx = build_fast_submesh_context(vertices, faces, licensed_mask, hard_protected_mask)

    I = ctx.internal_local_mask
    B = ctx.boundary_local_mask
    x0_sub = vertices[ctx.sub_vertex_ids].astype(np.float64)
    n_sub = len(x0_sub)

    x_base_I = _solve_biharmonic_extension(ctx, x0_sub[B])
    x_base_sub = x0_sub.copy()
    x_base_sub[I] = x_base_I

    desc = compute_intrinsic_surface_descriptors(vertices, faces, ctx)
    ring1_B = desc["ring1_B"]
    patch_area_scale = desc["patch_area_scale"]
    u_e, v_e = desc["u_edges"], desc["v_edges"]

    # Channel 1: Dimensionally matched 1-ring normal roughness excess over biharmonic base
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

    # Channel 2: Intrinsic area-scale deflection relative to C1 smooth base
    d_base = np.linalg.norm(x0_sub - x_base_sub, axis=1)
    z_d = d_base / max(0.025 * patch_area_scale, 1e-9)

    # Smooth each channel for 2 rounds strictly inside I before taking max fusion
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


def score_reference_trust_critic(
    x0_sub: np.ndarray,
    q_sub: np.ndarray,
    q_nrm: np.ndarray,
    ctx: SparseSubmeshContext,
    collar_rms: float,
    delta_ref_I: np.ndarray,
) -> Dict[str, Any]:
    """Zero-ground-truth donor reliability & sampling-fidelity critic."""
    B = ctx.boundary_local_mask
    I = ctx.internal_local_mask
    n_sub = len(x0_sub)

    n_tgt = compute_vertex_normals(x0_sub, ctx.sub_faces)
    theta_deg = np.degrees(np.arccos(np.clip(np.einsum("ij,ij->i", n_tgt, q_nrm), -1.0, 1.0)))
    theta_med = float(np.median(theta_deg[B])) if np.any(B) else float(np.median(theta_deg))
    g_norm = float(np.exp(-((max(theta_med - 6.0, 0.0) / 12.0) ** 2)))

    # Collar 1-ring high-pass residual jitter of donor displacement field r = q - x0
    r_sub = q_sub - x0_sub
    u_e, v_e = _unique_directed_edges(ctx.sub_faces)
    b_edge = B[u_e] & B[v_e]
    ub, vb = u_e[b_edge], v_e[b_edge]
    deg_b = np.bincount(ub, minlength=n_sub)

    r_hf = np.zeros(n_sub, dtype=np.float64)
    has_b_nbr = B & (deg_b > 0)
    if np.any(has_b_nbr):
        r_bar = np.zeros_like(r_sub)
        for c in range(3):
            r_bar[:, c] = np.bincount(ub, weights=r_sub[vb, c], minlength=n_sub)
        r_bar[has_b_nbr] /= deg_b[has_b_nbr, None]
        r_hf[has_b_nbr] = np.linalg.norm(r_sub[has_b_nbr] - r_bar[has_b_nbr], axis=1)
        rms_r_hf = float(np.sqrt(np.mean(r_hf[has_b_nbr] ** 2)))
    else:
        rms_r_hf = 0.0

    rms_delta = float(np.sqrt(np.mean(np.sum(delta_ref_I ** 2, axis=1)))) if len(delta_ref_I) else 0.0
    dsnr = rms_delta / max(rms_r_hf, 1e-9)
    g_dsnr = float((dsnr ** 2) / (dsnr ** 2 + 1.5 ** 2))

    patch_pts = x0_sub[I] if int(np.count_nonzero(I)) >= 2 else x0_sub
    patch_diam = max(float(np.linalg.norm(patch_pts.max(axis=0) - patch_pts.min(axis=0))), 1e-6)
    eta_fit = float(collar_rms) / patch_diam
    g_fit = float(np.exp(-((max(eta_fit - 0.015, 0.0) / 0.030) ** 2)))

    theta_I = theta_deg[I]
    g_loc_I = np.exp(-((np.maximum(theta_I - 20.0, 0.0) / 25.0) ** 2))

    g_global = float(g_norm * g_fit * g_dsnr)
    trust_I = np.clip(g_global * g_loc_I, 0.0, 1.0)

    return {
        "g_global": g_global,
        "g_norm": g_norm,
        "g_fit": g_fit,
        "g_dsnr": g_dsnr,
        "theta_collar_med_deg": theta_med,
        "rms_r_hf": rms_r_hf,
        "rms_delta_ref": rms_delta,
        "dsnr": float(dsnr),
        "eta_fit": eta_fit,
        "trust_I": trust_I,
        "trust_mean": float(np.mean(trust_I)) if len(trust_I) else 0.0,
    }


def solve_critic_gated_hybrid(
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
    fold_increase_max_deg: float = 8.0,
    run_icp: bool = True,
    crop_pad_factor: float = 0.65,
    dense_threshold: int = 1200,
) -> Dict[str, Any]:
    """Confidence-gated hybrid variational solver unifying zero-ref and cross-topology priors."""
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

    anomaly_res = score_surface_anomaly_critic(
        target_vertices, target_faces, licensed_mask, hard_protected_mask, ctx=ctx
    )
    a_I = anomaly_res["anomaly_I"]
    x_base_I = anomaly_res["x_base_I"]

    collar_rms = 0.0
    collar_max_err = 0.0
    align_ms = 0.0
    trust_res: Dict[str, Any]

    if ref_vertices is not None and ref_faces is not None:
        if run_icp:
            align_res = align_reference_collar_icp(
                x0_sub[B],
                ref_vertices,
                ref_faces,
                crop_pad_factor=crop_pad_factor,
                mirror_axis=mirror_axis,
                mirror_plane_coord=mirror_plane_coord,
            )
            rv_aligned = align_res["ref_aligned_verts"]
            rf_aligned = align_res["ref_aligned_faces"]
            collar_rms = align_res["collar_rms"]
            collar_max_err = align_res["collar_max_err"]
            align_ms = align_res["align_ms"]
        else:
            rv = ref_vertices.astype(np.float64)
            rf = ref_faces.astype(np.int64)
            if mirror_axis is not None:
                rv, rf = mirror_mesh(rv, rf, axis=mirror_axis, plane_coord=mirror_plane_coord)
            span = float(np.linalg.norm(x0_sub.max(axis=0) - x0_sub.min(axis=0)))
            rv_aligned, rf_aligned = _crop_reference_submesh(rv, rf, x0_sub, pad=max(span * crop_pad_factor, 1e-4))
            _, _, b_dists = closest_points_on_triangles(x0_sub[B], rv_aligned, rf_aligned)
            collar_rms = float(np.sqrt(np.mean(b_dists ** 2)))
            collar_max_err = float(b_dists.max())

        q_sub, q_nrm, _ = closest_points_on_triangles(x0_sub, rv_aligned, rf_aligned)
        q_base_I = _solve_biharmonic_extension(ctx, q_sub[B])
        delta_ref_I = q_sub[I] - q_base_I

        trust_res = score_reference_trust_critic(x0_sub, q_sub, q_nrm, ctx, collar_rms, delta_ref_I)
        g_I = trust_res["trust_I"]
        x_hybrid_I = x_base_I + g_I[:, None] * (float(detail_scale) * delta_ref_I)
    else:
        g_I = np.zeros(int(np.count_nonzero(I)), dtype=np.float64)
        trust_res = {
            "g_global": 0.0,
            "g_norm": 0.0,
            "g_fit": 0.0,
            "g_dsnr": 0.0,
            "theta_collar_med_deg": 0.0,
            "rms_r_hf": 0.0,
            "rms_delta_ref": 0.0,
            "dsnr": 0.0,
            "eta_fit": 0.0,
            "trust_I": g_I,
            "trust_mean": 0.0,
        }
        x_hybrid_I = x_base_I

    # Assemble strictly SPD gated linear system calibrated to biharmonic bending Rayleigh quotient:
    # (A_II + diag(W_keep + W_data)) u_I = -(A_II d_I + W_data * d_I), where d_I = x0_I - x_hybrid_I
    m_I = ctx.mass_diag[I]
    d_I = x0_sub[I] - x_hybrid_I
    diag_med = max(float(np.median(ctx.A_II_csr.diagonal() / np.maximum(m_I, 1e-12))), 1e-12)
    ad_I = ctx.A_II_csr.matvec(d_I)
    num_r = float(np.sum(d_I * ad_I))
    den_r = float(np.sum(m_I[:, None] * (d_I ** 2)))
    rayleigh_scale = float(np.clip(num_r / max(den_r, 1e-18), 1e-4 * diag_med, diag_med))

    w_keep = float(keep_weight) * rayleigh_scale * ((1.0 - a_I) ** 2) * m_I
    w_data = float(data_weight) * rayleigh_scale * a_I * m_I
    w_tot = w_keep + w_data

    rhs_I = -(ad_I + w_data[:, None] * d_I)

    if ctx.solve_mode == "dense_cholesky" and ctx.A_II_dense is not None:
        H_II = ctx.A_II_dense + np.diag(w_tot)
        u_I = np.linalg.solve(H_II, rhs_I)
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
    cand_sub[I] += u_I
    safe_sub, alpha, guard = apply_safety_projection(
        x0_sub, cand_sub, ctx.sub_faces, I, fold_increase_max_deg=fold_increase_max_deg
    )
    full_world = target_vertices.copy()
    full_world[ctx.sub_vertex_ids] = safe_sub

    if anomaly_res["is_healthy_surface"]:
        rec_mode = "healthy_no_op"
    elif trust_res["g_global"] < 0.25:
        rec_mode = "zero_ref_fallback"
    else:
        rec_mode = "cross_topology_hybrid"

    return {
        "world": full_world,
        "alpha": float(alpha),
        "safety": guard,
        "solve_mode": ctx.solve_mode,
        "recommended_mode": rec_mode,
        "collar_rms": float(collar_rms),
        "collar_max_err": float(collar_max_err),
        "align_ms": float(align_ms),
        "anomaly_critic": {
            "mean_anomaly": anomaly_res["mean_anomaly"],
            "p90_anomaly": anomaly_res["p90_anomaly"],
            "max_anomaly": anomaly_res["max_anomaly"],
            "is_healthy_surface": anomaly_res["is_healthy_surface"],
        },
        "trust_critic": {
            "g_global": trust_res["g_global"],
            "g_norm": trust_res["g_norm"],
            "g_fit": trust_res["g_fit"],
            "g_dsnr": trust_res["g_dsnr"],
            "theta_collar_med_deg": trust_res["theta_collar_med_deg"],
            "rms_r_hf": trust_res["rms_r_hf"],
            "rms_delta_ref": trust_res["rms_delta_ref"],
            "dsnr": trust_res["dsnr"],
            "eta_fit": trust_res["eta_fit"],
            "trust_mean": trust_res["trust_mean"],
        },
        "total_ms": (perf_counter_ns() - t0) / 1e6,
    }


def _separable_gauss7(arr: np.ndarray) -> np.ndarray:
    """Separable 7-tap 1D binomial/Gaussian blur along Y then X (pure NumPy)."""
    k = np.array([1.0, 6.0, 15.0, 20.0, 15.0, 6.0, 1.0], dtype=np.float64) / 64.0
    pad_y = np.pad(arr, ((3, 3), (0, 0)), mode="edge")
    tmp = np.zeros_like(arr, dtype=np.float64)
    h = arr.shape[0]
    for s in range(7):
        tmp += k[s] * pad_y[s : s + h, :]
    pad_x = np.pad(tmp, ((0, 0), (3, 3)), mode="edge")
    out = np.zeros_like(arr, dtype=np.float64)
    w = arr.shape[1]
    for s in range(7):
        out += k[s] * pad_x[:, s : s + w]
    return out


def compute_zebra_continuity_score(
    zebra_rgb: np.ndarray,
    roi_box: Optional[Tuple[int, int, int, int]] = None,
) -> Dict[str, Any]:
    """2D optical structure-tensor critic measuring CAD Zebra stripe coherency & kink energy."""
    img = zebra_rgb.astype(np.float64)
    if img.ndim == 3:
        gray = 0.299 * img[:, :, 0] + 0.587 * img[:, :, 1] + 0.114 * img[:, :, 2]
    else:
        gray = img
    if float(gray.max()) > 1.01:
        gray = gray / 255.0

    if roi_box is not None:
        x0, y0, x1, y1 = [int(v) for v in roi_box]
        gray = gray[max(y0, 0) : max(y1, y0 + 8), max(x0, 0) : max(x1, x0 + 8)]

    iy, ix = np.gradient(gray)
    jxx = _separable_gauss7(ix * ix)
    jxy = _separable_gauss7(ix * iy)
    jyy = _separable_gauss7(iy * iy)

    trace = jxx + jyy
    diff = jxx - jyy
    rad = np.sqrt(diff * diff + 4.0 * jxy * jxy)
    coherency = rad / np.maximum(trace, 1e-12)

    # Double-angle orientation vector o = (cos 2phi, sin 2phi) from structure tensor eigenvector
    ox = diff / np.maximum(rad, 1e-12)
    oy = (2.0 * jxy) / np.maximum(rad, 1e-12)

    # Evaluate on active stripe boundaries (top 70% of gradient energy), excluding 2px border
    t_thresh = float(np.percentile(trace, 30.0))
    active = (trace > max(t_thresh, 1e-8)) & (rad > 1e-10)
    active[:2, :] = False
    active[-2:, :] = False
    active[:, :2] = False
    active[:, -2:] = False

    dox_y, dox_x = np.gradient(ox)
    doy_y, doy_x = np.gradient(oy)
    kink = dox_x ** 2 + dox_y ** 2 + doy_x ** 2 + doy_y ** 2

    if not np.any(active):
        return {
            "coherency_mean": 0.0,
            "kink_energy": 0.0,
            "active_pixels": 0,
        }

    return {
        "coherency_mean": float(np.mean(coherency[active])),
        "kink_energy": float(np.mean(kink[active])),
        "active_pixels": int(np.count_nonzero(active)),
    }
