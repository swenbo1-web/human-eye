"""Adaptive Basin Release Dual-Mode Critic & Masked Multi-Scale Zebra Fracture Verifier.

Phase 5 engine solving the Phase 4 health-vs-amplitude Pareto trade-off and
extending 2D optical verification to projection-masked cross-scale phase breaks:
  1. High-pass prior-verified anomaly detection when donor trust g_global >= 0.45.
  2. Geodesic ring dilation inside internal mask I (only when peak >= trigger_thresh)
     so genuine dent slopes deform smoothly while outer clean anatomy locks at 0.
  3. Exact 3D->2D orthogonal licensed-mask rasterization and cross-scale Zebra
     phase-fracture structure-tensor critic.
"""
from __future__ import annotations

from time import perf_counter_ns
from typing import Any, Dict, Optional, Sequence, Tuple

import numpy as np

from m6_variational_lab.context_critic import (
    _separable_gauss7,
    _unique_directed_edges,
    score_reference_trust_critic,
    score_surface_anomaly_critic,
)
from m6_variational_lab.cross_topology_transfer import (
    _crop_reference_submesh,
    _solve_biharmonic_extension,
    mirror_mesh,
)
from m6_variational_lab.manifold_solver import apply_safety_projection
from m6_variational_lab.sparse_variational import (
    CSRMatrix,
    SparseSubmeshContext,
    build_fast_submesh_context,
    solve_pcg,
)
from m6_variational_lab.spatial_accel import (
    fast_align_reference_collar_icp,
    fast_closest_points_on_triangles,
)


def _smooth_inside_i(
    vals_I: np.ndarray,
    ctx: SparseSubmeshContext,
    rounds: int = 1,
) -> np.ndarray:
    """Apply 1-ring neighbor averaging strictly inside internal vertices I."""
    if rounds <= 0 or len(vals_I) == 0:
        return vals_I.copy()
    I = ctx.internal_local_mask
    n_sub = len(I)
    u_e, v_e = _unique_directed_edges(ctx.sub_faces)
    int_e = I[u_e] & I[v_e]
    ui, vi = u_e[int_e], v_e[int_e]
    deg_i = np.bincount(ui, minlength=n_sub)

    full = np.zeros(n_sub, dtype=np.float64)
    full[I] = vals_I
    for _ in range(rounds):
        nbr_sum = np.bincount(ui, weights=full[vi], minlength=n_sub)
        avg = np.where(deg_i > 0, nbr_sum / np.maximum(deg_i, 1), full)
        full[I] = 0.5 * full[I] + 0.5 * avg[I]
    return full[I]


def score_prior_verified_anomaly(
    x0_sub: np.ndarray,
    x_base_I: np.ndarray,
    delta_ref_I: np.ndarray,
    ctx: SparseSubmeshContext,
    base_anomaly_res: Dict[str, Any],
    trust_res: Dict[str, Any],
    collar_rms: float,
) -> Dict[str, Any]:
    """Dual-mode anomaly critic: uses high-pass donor residual when g_global >= 0.45."""
    a_base_I = base_anomaly_res["anomaly_I"].copy()
    g_global = float(trust_res.get("g_global", 0.0))
    if g_global < 0.45:
        return {
            "anomaly_I": a_base_I,
            "prior_anomaly_I": np.zeros_like(a_base_I),
            "prior_verified_used": False,
            "z_prior_raw_p90": 0.0,
            "z_prior_hp_p90": 0.0,
            "mean_anomaly": float(np.mean(a_base_I)),
            "p90_anomaly": float(np.percentile(a_base_I, 90)),
            "max_anomaly": float(np.max(a_base_I)),
        }

    I = ctx.internal_local_mask
    n_sub = len(x0_sub)
    rms_r_hf = float(trust_res.get("rms_r_hf", 0.0))

    diff_I = (x0_sub[I] - x_base_I) - delta_ref_I
    denom_raw = max(float(collar_rms), 2.0 * rms_r_hf, 1e-9)
    z_prior_raw_I = np.linalg.norm(diff_I, axis=1) / denom_raw

    # Strip smooth low-freq expression/asymmetry offset via 3 rounds of 1-ring smoothing
    u_e, v_e = _unique_directed_edges(ctx.sub_faces)
    deg = np.bincount(u_e, minlength=n_sub)
    diff_sub = np.zeros_like(x0_sub, dtype=np.float64)
    diff_sub[I] = diff_I
    sm = diff_sub.copy()
    for _ in range(3):
        nxt = np.zeros_like(sm)
        for c in range(3):
            nxt[:, c] = np.bincount(u_e, weights=sm[v_e, c], minlength=n_sub)
        sm = np.where(deg[:, None] > 0, 0.5 * sm + 0.5 * (nxt / np.maximum(deg[:, None], 1)), sm)
    hp_diff_I = np.linalg.norm(diff_I - sm[I], axis=1)
    z_prior_hp_I = hp_diff_I / max(rms_r_hf, 1e-9)

    z1_s = _smooth_inside_i(z_prior_raw_I, ctx, rounds=1)
    z2_s = _smooth_inside_i(z_prior_hp_I, ctx, rounds=1)

    zp1 = np.maximum(z1_s - 1.65, 0.0)
    a_p1 = (zp1 ** 2) / (zp1 ** 2 + 1.5 ** 2)

    zp2 = np.maximum(z2_s - 1.60, 0.0)
    a_p2 = (zp2 ** 2) / (zp2 ** 2 + 1.5 ** 2)

    a_prior_I = np.maximum(a_p1, a_p2)
    a_fused_I = np.maximum(a_base_I, trust_res["trust_I"] * a_prior_I)

    return {
        "anomaly_I": a_fused_I,
        "prior_anomaly_I": a_prior_I,
        "prior_verified_used": True,
        "z_prior_raw_p90": float(np.percentile(z_prior_raw_I, 90)),
        "z_prior_hp_p90": float(np.percentile(z_prior_hp_I, 90)),
        "mean_anomaly": float(np.mean(a_fused_I)),
        "p90_anomaly": float(np.percentile(a_fused_I, 90)),
        "max_anomaly": float(np.max(a_fused_I)),
    }


def dilate_anomaly_basin(
    anomaly_I: np.ndarray,
    ctx: SparseSubmeshContext,
    trigger_thresh: float = 0.25,
    dilation_rings: int = 2,
    ring_decay: float = 0.72,
) -> np.ndarray:
    """Release damaged dent basin slopes via gated morphological ring dilation inside I."""
    if len(anomaly_I) == 0 or float(np.max(anomaly_I)) < float(trigger_thresh) or dilation_rings <= 0:
        return anomaly_I.copy()

    I = ctx.internal_local_mask
    n_sub = len(I)
    int_ids = np.flatnonzero(I)
    local_to_i = np.full(n_sub, -1, dtype=np.int64)
    local_to_i[int_ids] = np.arange(len(int_ids), dtype=np.int64)

    u_e, v_e = _unique_directed_edges(ctx.sub_faces)
    int_e = I[u_e] & I[v_e]
    ui = local_to_i[u_e[int_e]]
    vi = local_to_i[v_e[int_e]]

    b = anomaly_I.copy().astype(np.float64)
    for _ in range(int(dilation_rings)):
        b_next = b.copy()
        if len(ui) > 0:
            np.maximum.at(b_next, ui, float(ring_decay) * b[vi])
        b = b_next

    # 1 round of 1-ring mean smoothing strictly inside I, never attenuating core peak
    b_smooth = np.maximum(anomaly_I, _smooth_inside_i(b, ctx, rounds=1))
    return np.clip(b_smooth, 0.0, 1.0)


def apply_local_fold_damping_projection(
    x0_sub: np.ndarray,
    cand_sub: np.ndarray,
    sub_faces: np.ndarray,
    movable_mask: np.ndarray,
    fold_increase_max_deg: float = 8.0,
    max_passes: int = 8,
    damp_factor: float = 0.65,
) -> Tuple[np.ndarray, float, Dict[str, Any]]:
    """Damp only localized fold-violating vertices before final global safety guard."""
    if len(sub_faces) == 0:
        return apply_safety_projection(x0_sub, cand_sub, sub_faces, movable_mask, fold_increase_max_deg=fold_increase_max_deg)

    e_map: Dict[Tuple[int, int], int] = {}
    pairs_list = []
    for fi in range(len(sub_faces)):
        f = sub_faces[fi]
        for a, b in ((int(f[0]), int(f[1])), (int(f[1]), int(f[2])), (int(f[2]), int(f[0]))):
            key = (a, b) if a < b else (b, a)
            if key in e_map:
                pairs_list.append((e_map[key], fi))
            else:
                e_map[key] = fi

    if not pairs_list:
        return apply_safety_projection(x0_sub, cand_sub, sub_faces, movable_mask, fold_increase_max_deg=fold_increase_max_deg)

    pairs = np.asarray(pairs_list, dtype=np.int64)

    def _face_normals(verts: np.ndarray) -> np.ndarray:
        fn = np.cross(verts[sub_faces[:, 1]] - verts[sub_faces[:, 0]], verts[sub_faces[:, 2]] - verts[sub_faces[:, 0]])
        return np.divide(fn, np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-15))

    fn0 = _face_normals(x0_sub)
    ang0 = np.degrees(np.arccos(np.clip(np.einsum("ij,ij->i", fn0[pairs[:, 0]], fn0[pairs[:, 1]]), -1.0, 1.0)))

    u = cand_sub - x0_sub
    n_sub = len(x0_sub)
    for _ in range(int(max_passes)):
        cur = x0_sub + u
        fn = _face_normals(cur)
        ang = np.degrees(np.arccos(np.clip(np.einsum("ij,ij->i", fn[pairs[:, 0]], fn[pairs[:, 1]]), -1.0, 1.0)))
        bad = (
            ((ang - ang0) > float(fold_increase_max_deg))
            | (np.einsum("ij,ij->i", fn[pairs[:, 0]], fn0[pairs[:, 0]]) <= 0.1)
            | (np.einsum("ij,ij->i", fn[pairs[:, 1]], fn0[pairs[:, 1]]) <= 0.1)
        )
        if not np.any(bad):
            break
        bad_faces = np.unique(pairs[bad].ravel())
        bad_verts = np.unique(sub_faces[bad_faces].ravel())
        damp_mask = np.zeros(n_sub, dtype=bool)
        damp_mask[bad_verts] = True
        damp_mask &= movable_mask
        if not np.any(damp_mask):
            break
        u[damp_mask] *= float(damp_factor)

    return apply_safety_projection(
        x0_sub,
        x0_sub + u,
        sub_faces,
        movable_mask,
        fold_increase_max_deg=fold_increase_max_deg,
    )


def solve_adaptive_basin_hybrid(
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
    use_local_fold_damping: bool = True,
    run_icp: bool = True,
    crop_pad_factor: float = 0.65,
    dense_threshold: int = 1200,
) -> Dict[str, Any]:
    """Phase 5 unified solver: Dual-Backend BVH + Dual-Mode Prior Critic + Adaptive Basin + Local Fold Damping."""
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
            collar_rms = align_res["collar_rms"]
            collar_max_err = align_res["collar_max_err"]
            align_ms = align_res["align_ms"]

            # Reuse already-built static grid_local via inverse rigid transform on tiny x0_sub
            R = align_res["R"]
            t = align_res["t"]
            x0_in_ref = (x0_sub - t) @ R
            q_local, qn_local, _ = align_res["grid_local"].query(x0_in_ref)
            q_sub = (q_local @ R.T) + t
            q_nrm = qn_local @ R.T
        else:
            rv = np.asarray(ref_vertices, dtype=np.float64)
            rf = np.asarray(ref_faces, dtype=np.int64)
            if mirror_axis is not None:
                rv, rf = mirror_mesh(rv, rf, axis=mirror_axis, plane_coord=mirror_plane_coord)
            span = float(np.linalg.norm(x0_sub.max(axis=0) - x0_sub.min(axis=0)))
            rv_aligned, rf_aligned = _crop_reference_submesh(rv, rf, x0_sub, pad=max(span * crop_pad_factor, 1e-4))
            q_all, qn_all, d_all = fast_closest_points_on_triangles(x0_sub, rv_aligned, rf_aligned)
            q_sub, q_nrm = q_all, qn_all
            collar_rms = float(np.sqrt(np.mean(d_all[B] ** 2)))
            collar_max_err = float(d_all[B].max())

        q_base_I = _solve_biharmonic_extension(ctx, q_sub[B])
        delta_ref_I = q_sub[I] - q_base_I
        trust_res = score_reference_trust_critic(x0_sub, q_sub, q_nrm, ctx, collar_rms, delta_ref_I)
        fused_anomaly = score_prior_verified_anomaly(
            x0_sub, x_base_I, delta_ref_I, ctx, base_anomaly, trust_res, collar_rms
        )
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
        fused_anomaly = {
            "anomaly_I": base_anomaly["anomaly_I"].copy(),
            "prior_anomaly_I": np.zeros_like(base_anomaly["anomaly_I"]),
            "prior_verified_used": False,
            "z_prior_raw_p90": 0.0,
            "z_prior_hp_p90": 0.0,
            "mean_anomaly": base_anomaly["mean_anomaly"],
            "p90_anomaly": base_anomaly["p90_anomaly"],
            "max_anomaly": base_anomaly["max_anomaly"],
        }
        x_hybrid_I = x_base_I

    a_fused_I = fused_anomaly["anomaly_I"]
    b_I = dilate_anomaly_basin(
        a_fused_I,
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
    if use_local_fold_damping:
        safe_sub, alpha, guard = apply_local_fold_damping_projection(
            x0_sub, cand_sub, ctx.sub_faces, I, fold_increase_max_deg=fold_increase_max_deg
        )
    else:
        safe_sub, alpha, guard = apply_safety_projection(
            x0_sub, cand_sub, ctx.sub_faces, I, fold_increase_max_deg=fold_increase_max_deg
        )
    full_world = target_vertices.copy()
    full_world[ctx.sub_vertex_ids] = safe_sub

    is_healthy = bool(fused_anomaly["max_anomaly"] < float(trigger_thresh))
    if is_healthy:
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
        "base_anomaly_critic": {
            "mean_anomaly": base_anomaly["mean_anomaly"],
            "p90_anomaly": base_anomaly["p90_anomaly"],
            "max_anomaly": base_anomaly["max_anomaly"],
        },
        "anomaly_critic": {
            "mean_anomaly": fused_anomaly["mean_anomaly"],
            "p90_anomaly": fused_anomaly["p90_anomaly"],
            "max_anomaly": fused_anomaly["max_anomaly"],
            "prior_verified_used": fused_anomaly["prior_verified_used"],
            "z_prior_raw_p90": fused_anomaly["z_prior_raw_p90"],
            "z_prior_hp_p90": fused_anomaly["z_prior_hp_p90"],
            "basin_mean": float(np.mean(b_I)),
            "basin_p90": float(np.percentile(b_I, 90)),
            "is_healthy_surface": is_healthy,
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


def _dilate_mask_2d(mask: np.ndarray, radius_px: int) -> np.ndarray:
    """Fast pure-NumPy binary box/disk dilation of a 2D boolean mask."""
    if radius_px <= 0:
        return mask
    h, w = mask.shape
    r = int(radius_px)
    # Separable 1D dilation along Y then X
    horiz = np.zeros_like(mask, dtype=bool)
    for dx in range(-r, r + 1):
        if dx < 0:
            horiz[:, : w + dx] |= mask[:, -dx:]
        elif dx > 0:
            horiz[:, dx:] |= mask[:, : w - dx]
        else:
            horiz |= mask
    out = np.zeros_like(mask, dtype=bool)
    for dy in range(-r, r + 1):
        if dy < 0:
            out[: h + dy, :] |= horiz[-dy:, :]
        elif dy > 0:
            out[dy:, :] |= horiz[: h - dy, :]
        else:
            out |= horiz
    return out


def project_licensed_mask_ortho(
    world_m: np.ndarray,
    faces: np.ndarray,
    licensed_mask: np.ndarray,
    world_camera: Sequence[Sequence[float]],
    ortho_scale: float,
    panel_size: int = 512,
    dilate_px: int = 4,
) -> np.ndarray:
    """Project licensed 3D triangles onto orthogonal render pixels and dilate cleanly."""
    cam_4x4 = np.asarray(world_camera, dtype=np.float64)
    inv_cam = np.linalg.inv(cam_4x4)
    cam_pts = (np.asarray(world_m, dtype=np.float64) @ inv_cam[:3, :3].T) + inv_cam[:3, 3]

    u_px = (cam_pts[:, 0] / float(ortho_scale) + 0.5) * float(panel_size)
    v_px = (0.5 - cam_pts[:, 1] / float(ortho_scale)) * float(panel_size)

    tri_lic = licensed_mask[faces].any(axis=1)
    lic_faces = faces[tri_lic]

    mask = np.zeros((panel_size, panel_size), dtype=bool)
    for f in lic_faces:
        x0, x1, x2 = u_px[f[0]], u_px[f[1]], u_px[f[2]]
        y0, y1, y2 = v_px[f[0]], v_px[f[1]], v_px[f[2]]
        ix_min = max(0, int(np.floor(min(x0, x1, x2))))
        ix_max = min(panel_size - 1, int(np.ceil(max(x0, x1, x2))))
        iy_min = max(0, int(np.floor(min(y0, y1, y2))))
        iy_max = min(panel_size - 1, int(np.ceil(max(y0, y1, y2))))
        if ix_min > ix_max or iy_min > iy_max:
            continue

        xs = np.arange(ix_min, ix_max + 1, dtype=np.float64) + 0.5
        ys = np.arange(iy_min, iy_max + 1, dtype=np.float64) + 0.5
        gx, gy = np.meshgrid(xs, ys, indexing="xy")

        # Signed double areas for edge functions (supports either 2D winding)
        e0 = (x1 - x0) * (gy - y0) - (y1 - y0) * (gx - x0)
        e1 = (x2 - x1) * (gy - y1) - (y2 - y1) * (gx - x1)
        e2 = (x0 - x2) * (gy - y2) - (y0 - y2) * (gx - x2)
        inside = ((e0 >= -1e-6) & (e1 >= -1e-6) & (e2 >= -1e-6)) | (
            (e0 <= 1e-6) & (e1 <= 1e-6) & (e2 <= 1e-6)
        )
        mask[iy_min : iy_max + 1, ix_min : ix_max + 1] |= inside

    if dilate_px > 0:
        mask = _dilate_mask_2d(mask, dilate_px)
    return mask


def _separable_binom3(arr: np.ndarray) -> np.ndarray:
    """Separable 3-tap [1, 2, 1]/4 fine smoothing preserving single-facet edges."""
    k = np.array([1.0, 2.0, 1.0], dtype=np.float64) / 4.0
    h, w = arr.shape
    py = np.pad(arr, ((1, 1), (0, 0)), mode="edge")
    tmp = k[0] * py[0:h, :] + k[1] * py[1 : h + 1, :] + k[2] * py[2 : h + 2, :]
    px = np.pad(tmp, ((0, 0), (1, 1)), mode="edge")
    return k[0] * px[:, 0:w] + k[1] * px[:, 1 : w + 1] + k[2] * px[:, 2 : w + 2]


def compute_multiscale_zebra_fracture(
    zebra_rgb: np.ndarray,
    mask_2d: Optional[np.ndarray] = None,
    roi_box: Optional[Tuple[int, int, int, int]] = None,
) -> Dict[str, Any]:
    """Cross-scale Zebra phase-break critic separating faceted C0 seams from C1 curves.

    Measures directional discrepancy F = 1 - o_fine . o_coarse between a 3-tap fine
    structure tensor (resolving piecewise-flat polygonal stripe kinks) and a 2-pass
    7-tap coarse tensor. Flat faceted discontinuities produce sharp polygon-edge breaks
    (high fracture_mean & break_ratio_gt20deg), whereas smooth eyelids curve cleanly.
    """
    img = zebra_rgb.astype(np.float64)
    if img.ndim == 3:
        gray = 0.299 * img[:, :, 0] + 0.587 * img[:, :, 1] + 0.114 * img[:, :, 2]
    else:
        gray = img
    if float(gray.max()) > 1.01:
        gray = gray / 255.0

    iy, ix = np.gradient(gray)
    sxx = ix * ix
    sxy = ix * iy
    syy = iy * iy

    # Fine scale: single 3-tap binomial smooth
    jxx_f = _separable_binom3(sxx)
    jxy_f = _separable_binom3(sxy)
    jyy_f = _separable_binom3(syy)
    trace_f = jxx_f + jyy_f
    diff_f = jxx_f - jyy_f
    rad_f = np.sqrt(diff_f * diff_f + 4.0 * jxy_f * jxy_f)
    ox_f = diff_f / np.maximum(rad_f, 1e-12)
    oy_f = (2.0 * jxy_f) / np.maximum(rad_f, 1e-12)

    # Coarse scale: two passes of 7-tap Gaussian smooth
    jxx_c = _separable_gauss7(_separable_gauss7(sxx))
    jxy_c = _separable_gauss7(_separable_gauss7(sxy))
    jyy_c = _separable_gauss7(_separable_gauss7(syy))
    diff_c = jxx_c - jyy_c
    rad_c = np.sqrt(diff_c * diff_c + 4.0 * jxy_c * jxy_c)
    ox_c = diff_c / np.maximum(rad_c, 1e-12)
    oy_c = (2.0 * jxy_c) / np.maximum(rad_c, 1e-12)

    fracture_full = np.clip(1.0 - (ox_f * ox_c + oy_f * oy_c), 0.0, 2.0)

    h, w = gray.shape
    valid_domain = np.ones((h, w), dtype=bool)
    valid_domain[:2, :] = False
    valid_domain[-2:, :] = False
    valid_domain[:, :2] = False
    valid_domain[:, -2:] = False
    if roi_box is not None:
        rx0, ry0, rx1, ry1 = [int(v) for v in roi_box]
        roi_m = np.zeros((h, w), dtype=bool)
        roi_m[max(ry0, 0) : min(ry1, h), max(rx0, 0) : min(rx1, w)] = True
        valid_domain &= roi_m
    if mask_2d is not None:
        valid_domain &= np.asarray(mask_2d, dtype=bool)

    if not np.any(valid_domain):
        return {
            "fracture_mean": 0.0,
            "fracture_p90": 0.0,
            "break_ratio_gt20deg": 0.0,
            "mask_active_pixels": 0,
            "fracture_map": np.zeros((h, w), dtype=np.float64),
        }

    t_thresh = float(np.percentile(trace_f[valid_domain], 30.0))
    active = valid_domain & (trace_f > max(t_thresh, 1e-8)) & (rad_f > 1e-10) & (rad_c > 1e-10)
    if not np.any(active):
        return {
            "fracture_mean": 0.0,
            "fracture_p90": 0.0,
            "break_ratio_gt20deg": 0.0,
            "mask_active_pixels": 0,
            "fracture_map": np.zeros((h, w), dtype=np.float64),
        }

    f_vals = fracture_full[active]
    break_thresh = 1.0 - float(np.cos(np.radians(40.0)))  # 2*delta_phi > 40 deg => delta_phi > 20 deg
    f_map = np.where(valid_domain, fracture_full, 0.0)

    return {
        "fracture_mean": float(np.mean(f_vals)),
        "fracture_p90": float(np.percentile(f_vals, 90.0)),
        "break_ratio_gt20deg": float(np.mean(f_vals > break_thresh)),
        "mask_active_pixels": int(np.count_nonzero(active)),
        "fracture_map": f_map,
    }
