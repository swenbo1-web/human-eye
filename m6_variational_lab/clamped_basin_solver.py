"""Phase 8: Multi-Scale DoS Auxiliary Critic, Slope-Stopping Hard-Clamped Active Basin,
and Wiener Spectral Macro-Micro Donor Decoupling.

Eliminates soft-spring clean-skin leakage (replacing global keep springs on zero-anomaly
skin with hard Dirichlet clamping outside the active damage basin) and decouples
low-frequency pose/expression bias from high-frequency micro-detail via intrinsic
Neumann cotangent resolvent filtering.
"""

from __future__ import annotations

from time import perf_counter_ns
from typing import Any, Dict, Optional, Tuple
import numpy as np

from m6_variational_lab.adaptive_basin_critic import (
    apply_local_fold_damping_projection,
    score_prior_verified_anomaly,
)
from m6_variational_lab.context_critic import (
    _robust_med_mad,
    _unique_directed_edges,
    score_reference_trust_critic,
    score_surface_anomaly_critic,
)
from m6_variational_lab.cross_topology_transfer import (
    _solve_biharmonic_extension,
    mirror_mesh,
)
from m6_variational_lab.manifold_solver import compute_vertex_normals
from m6_variational_lab.nonrigid_collar_icp import (
    align_collar_point_to_plane_se3,
    fit_collar_nonrigid_warp,
    warp_and_sample_donor,
)
from m6_variational_lab.sparse_variational import (
    CSRMatrix,
    SparseSubmeshContext,
    _build_csr_from_coo,
    build_fast_submesh_context,
    solve_pcg,
)


def _smooth_array_inside_i(
    arr_I: np.ndarray,
    ctx: SparseSubmeshContext,
    rounds: int = 1,
    alpha: float = 0.5,
) -> np.ndarray:
    """Apply zero-Dirichlet-outside-I neighbor smoothing for vector or scalar array on I."""
    if rounds <= 0 or len(arr_I) == 0:
        return arr_I.copy()
    I = ctx.internal_local_mask
    n_sub = len(I)
    u_e, v_e = _unique_directed_edges(ctx.sub_faces)
    int_e = I[u_e] & I[v_e]
    ui, vi = u_e[int_e], v_e[int_e]
    deg_i = np.bincount(ui, minlength=n_sub)

    full = np.zeros((n_sub,) + arr_I.shape[1:], dtype=np.float64)
    full[I] = arr_I
    for _ in range(int(rounds)):
        if full.ndim == 1:
            nbr_sum = np.bincount(ui, weights=full[vi], minlength=n_sub)
            avg = np.where(deg_i > 0, nbr_sum / np.maximum(deg_i, 1), full)
        else:
            avg = np.zeros_like(full)
            for c in range(full.shape[1]):
                nbr_sum = np.bincount(ui, weights=full[vi, c], minlength=n_sub)
                avg[:, c] = np.where(deg_i > 0, nbr_sum / np.maximum(deg_i, 1), full[:, c])
        full[I] = (1.0 - float(alpha)) * full[I] + float(alpha) * avg[I]
    return full[I]


def compute_multiscale_dos_signal(
    x0_sub: np.ndarray,
    ctx: SparseSubmeshContext,
    x_base_I: Optional[np.ndarray] = None,
    dos_low_k: int = 1,
    dos_high_k: int = 10,
    z_thresh: float = 1.65,
    z_scale: float = 1.25,
) -> Dict[str, Any]:
    """Difference-of-Smoothings (DoS) auxiliary anomaly signal on biharmonic deficit e_I.

    Using e_I = x0_sub[I] - x_base_I cancels global smooth ambient curvature cleanly,
    then (S_{low}(e_I) - S_{high}(e_I)) isolates coherent multi-ring dents/bumps while
    rejecting single-vertex noise and smooth global curves.
    """
    I = ctx.internal_local_mask
    B = ctx.boundary_local_mask
    if x_base_I is None:
        x_base_I = _solve_biharmonic_extension(ctx, x0_sub[B])

    n_I = int(np.count_nonzero(I))
    if n_I == 0:
        empty = np.zeros(0, dtype=np.float64)
        return {
            "dos_I": empty,
            "dos_raw_I": empty,
            "band_mag_I": empty,
            "dos_max": 0.0,
            "dos_p90": 0.0,
        }

    e_I = x0_sub[I].astype(np.float64) - np.asarray(x_base_I, dtype=np.float64)
    s_low = _smooth_array_inside_i(e_I, ctx, rounds=max(int(dos_low_k), 1), alpha=0.55)
    s_high = _smooth_array_inside_i(e_I, ctx, rounds=max(int(dos_high_k), int(dos_low_k) + 2), alpha=0.55)

    band_I = s_low - s_high
    band_mag_I = np.linalg.norm(band_I, axis=1)

    patch_area_scale = max(float(np.sqrt(np.sum(ctx.mass_diag[I]))), 1e-6)
    u_e, v_e = _unique_directed_edges(ctx.sub_faces)
    edge_lens = np.linalg.norm(x0_sub[u_e] - x0_sub[v_e], axis=1) if len(u_e) > 0 else np.array([1e-3 * patch_area_scale])
    med_edge = float(np.median(edge_lens))

    med_b, mad_b = _robust_med_mad(band_mag_I, floor=1e-12)
    geom_floor = max(0.003 * patch_area_scale, 0.02 * med_edge, 1e-9)
    scale_bg = max(med_b + 2.0 * mad_b, geom_floor)

    dos_z_I = band_mag_I / scale_bg
    z_pos = np.maximum(dos_z_I - float(z_thresh), 0.0)
    dos_I = (z_pos ** 2) / (z_pos ** 2 + float(z_scale) ** 2)

    return {
        "dos_I": dos_I,
        "dos_raw_I": dos_z_I,
        "band_mag_I": band_mag_I,
        "dos_max": float(np.max(dos_I)),
        "dos_p90": float(np.percentile(dos_I, 90)),
    }


def _build_internal_neumann_laplacian(ctx: SparseSubmeshContext) -> CSRMatrix:
    """Build SPD-edge-weighted zero-row-sum Neumann cotangent Laplacian strictly on I."""
    I = ctx.internal_local_mask
    internal_ids = np.flatnonzero(I)
    n_I = len(internal_ids)
    n_sub = len(I)
    if n_I == 0:
        return _build_csr_from_coo(0, 0, np.zeros(0, dtype=np.int64), np.zeros(0, dtype=np.int64), np.zeros(0, dtype=np.float64))

    inv_map = np.full(n_sub, -1, dtype=np.int64)
    inv_map[internal_ids] = np.arange(n_I, dtype=np.int64)

    r_raw = ctx.L_csr.row_ids
    c_raw = ctx.L_csr.indices
    v_raw = ctx.L_csr.data

    keep = I[r_raw] & I[c_raw] & (r_raw != c_raw)
    ri = inv_map[r_raw[keep]]
    ci = inv_map[c_raw[keep]]
    # Edge stiffness w_uv = max(-L_uv, small_eps) guarantees positive edge weights even on obtuse tris
    vi = np.maximum(-v_raw[keep], 1e-6)

    if len(ri) == 0:
        idx = np.arange(n_I, dtype=np.int64)
        return _build_csr_from_coo(n_I, n_I, idx, idx, np.zeros(n_I, dtype=np.float64))

    diag_vals = np.bincount(ri, weights=vi, minlength=n_I)
    idx = np.arange(n_I, dtype=np.int64)
    rows = np.concatenate([ri, idx])
    cols = np.concatenate([ci, idx])
    vals = np.concatenate([-vi, diag_vals])
    return _build_csr_from_coo(n_I, n_I, rows, cols, vals)


def spectral_macro_micro_filter(
    delta_ref_I: np.ndarray,
    ctx: SparseSubmeshContext,
    theta_collar_med_deg: float = 0.0,
    g_fit: float = 1.0,
    g_dsnr: float = 1.0,
    freq_cut_ratio: float = 0.18,
    macro_damp_deg: float = 32.0,
) -> Dict[str, Any]:
    """Intrinsic Wiener resolvent decomposition into low-freq macro pose & high-freq micro detail.

    Solves (M_I + tau * L_neu) delta_macro = M_I delta_ref_I. Because L_neu @ const = 0,
    any constant / low-frequency pose/expression bias passes purely into delta_macro while
    delta_micro = delta_ref_I - delta_macro preserves zero-DC local micro-detail.
    """
    delta_in = np.asarray(delta_ref_I, dtype=np.float64)
    n_I = len(delta_in)
    if n_I == 0:
        return {
            "delta_macro_I": delta_in.copy(),
            "delta_micro_I": delta_in.copy(),
            "delta_fused_I": delta_in.copy(),
            "w_macro": 1.0,
            "w_micro": 1.0,
            "tau": 0.0,
            "macro_energy_ratio": 0.0,
        }

    m_I = np.maximum(ctx.mass_diag[ctx.internal_local_mask], 1e-12)
    L_neu = _build_internal_neumann_laplacian(ctx)
    l_diag = L_neu.diagonal()
    pos_l = l_diag[l_diag > 1e-12]
    lam_med = float(np.median(pos_l / m_I[l_diag > 1e-12])) if len(pos_l) > 0 else 1.0
    tau = 1.0 / (max(float(freq_cut_ratio), 1e-4) * max(lam_med, 1e-12))

    # System A = diag(m_I) + tau * L_neu
    idx = np.arange(n_I, dtype=np.int64)
    rows = np.concatenate([L_neu.row_ids, idx])
    cols = np.concatenate([L_neu.indices, idx])
    vals = np.concatenate([tau * L_neu.data, m_I])
    A_csr = _build_csr_from_coo(n_I, n_I, rows, cols, vals)

    rhs = m_I[:, None] * delta_in if delta_in.ndim == 2 else m_I * delta_in
    if n_I <= 400:
        delta_macro_I = np.linalg.solve(A_csr.to_dense(), rhs)
    else:
        delta_macro_I, _ = solve_pcg(A_csr, rhs, tol=1e-7, max_iters=400)

    delta_micro_I = delta_in - delta_macro_I

    # Macro carrier is damped strongly when collar angular discrepancy is high or global fit is weak
    w_macro = float(np.clip(g_fit, 0.0, 1.0)) * float(
        np.exp(-((float(theta_collar_med_deg) / max(float(macro_damp_deg), 1e-3)) ** 2))
    )
    # Micro detail relies primarily on intrinsic donor coherence & DSNR, bounded slightly by orientation
    w_orient_micro = float(np.exp(-((float(theta_collar_med_deg) / max(2.0 * float(macro_damp_deg), 1e-3)) ** 2)))
    w_micro = float(np.clip(max(w_macro, float(g_dsnr) * w_orient_micro), 0.0, 1.0))

    delta_fused_I = w_macro * delta_macro_I + w_micro * delta_micro_I

    e_tot = float(np.sum(delta_in ** 2)) + 1e-18
    e_mac = float(np.sum(delta_macro_I ** 2))

    return {
        "delta_macro_I": delta_macro_I,
        "delta_micro_I": delta_micro_I,
        "delta_fused_I": delta_fused_I,
        "w_macro": float(w_macro),
        "w_micro": float(w_micro),
        "tau": float(tau),
        "macro_energy_ratio": float(e_mac / e_tot),
    }


def extract_slope_stopping_basin(
    anomaly_I: np.ndarray,
    ctx: SparseSubmeshContext,
    trigger_thresh: float = 0.25,
    stop_floor: float = 0.08,
    max_rings: int = 2,
    ring_decay: float = 0.80,
    hole_fill: bool = True,
    deficit_vec_I: Optional[np.ndarray] = None,
    flank_depth_frac: float = 0.20,
    max_flank_rings: int = 5,
) -> Dict[str, Any]:
    """Identify the active damage basin via seed thresholding + slope-stopping expansion.

    Expands along internal mesh edges onto neighbors where anomaly >= stop_floor
    OR (when deficit_vec_I is provided) along strictly descending dent flanks down to
    flank_depth_frac * d_peak so Gaussian inflection rings are crossed cleanly without
    spilling onto clean outer skin (which is HARD Dirichlet clamped in Stage 2).
    """
    a_I = np.asarray(anomaly_I, dtype=np.float64)
    n_I = len(a_I)
    if n_I == 0:
        return {
            "basin_mask_I": np.zeros(0, dtype=bool),
            "basin_weights_I": np.zeros(0, dtype=np.float64),
            "n_seeds": 0,
            "n_basin": 0,
            "rings_used": 0,
            "fill_fraction": 0.0,
        }

    seeds = a_I >= float(trigger_thresh)
    if not np.any(seeds):
        return {
            "basin_mask_I": np.zeros(n_I, dtype=bool),
            "basin_weights_I": np.zeros(n_I, dtype=np.float64),
            "n_seeds": 0,
            "n_basin": 0,
            "rings_used": 0,
            "fill_fraction": 0.0,
        }

    I = ctx.internal_local_mask
    internal_ids = np.flatnonzero(I)
    n_sub = len(I)
    inv_map = np.full(n_sub, -1, dtype=np.int64)
    inv_map[internal_ids] = np.arange(n_I, dtype=np.int64)

    u_e, v_e = _unique_directed_edges(ctx.sub_faces)
    int_e = I[u_e] & I[v_e]
    ui = inv_map[u_e[int_e]]
    vi = inv_map[v_e[int_e]]

    basin = seeds.copy()
    weights = np.where(basin, np.maximum(a_I, 0.35), 0.0)
    rings_used = 0

    d_signed: Optional[np.ndarray] = None
    d_peak = 0.0
    if deficit_vec_I is not None and len(deficit_vec_I) == n_I:
        d_vec = np.asarray(deficit_vec_I, dtype=np.float64)
        seed_dir = np.mean(d_vec[seeds], axis=0)
        sd_norm = float(np.linalg.norm(seed_dir))
        if sd_norm > 1e-12:
            seed_dir = seed_dir / sd_norm
            d_signed = d_vec @ seed_dir
            d_peak = float(np.percentile(np.maximum(d_signed[seeds], 0.0), 90))

    total_loop_rings = max(int(max_rings), int(max_flank_rings) if d_signed is not None else 0)
    for _r in range(total_loop_rings):
        if len(ui) == 0:
            break
        frontier = np.zeros(n_I, dtype=bool)
        # Vertices u not yet in basin with at least one neighbor v in basin
        cand_edges = basin[vi] & (~basin[ui])
        if not np.any(cand_edges):
            break
        cand_u = np.unique(ui[cand_edges])

        admit_mask = np.zeros(len(cand_u), dtype=bool)
        if _r < int(max_rings):
            admit_mask |= a_I[cand_u] >= float(stop_floor)

        if d_signed is not None and d_peak > 1e-9 and _r < int(max_flank_rings):
            max_nbr_d = np.full(n_I, -1e12, dtype=np.float64)
            np.maximum.at(max_nbr_d, ui[cand_edges], d_signed[vi[cand_edges]])
            admit_mask |= (
                (d_signed[cand_u] >= float(flank_depth_frac) * d_peak)
                & (d_signed[cand_u] < 0.98 * max_nbr_d[cand_u])
            )

        admit = cand_u[admit_mask]
        if len(admit) == 0:
            break
        frontier[admit] = True

        # Propagate decayed weights from current basin neighbors
        w_prop = np.zeros(n_I, dtype=np.float64)
        np.maximum.at(w_prop, ui[cand_edges], float(ring_decay) * weights[vi[cand_edges]])
        basin |= frontier
        weights[frontier] = np.maximum(a_I[frontier], w_prop[frontier])
        rings_used += 1

    if hole_fill and len(ui) > 0:
        deg = np.bincount(ui, minlength=n_I)
        nbr_in_basin = np.bincount(ui, weights=basin[vi].astype(np.float64), minlength=n_I)
        # Fill vertices whose strict majority (>= 60%, at least 3) neighbors belong to basin
        holes = (~basin) & (deg >= 3) & (nbr_in_basin >= 0.6 * deg)
        if np.any(holes):
            basin |= holes
            w_hole = np.zeros(n_I, dtype=np.float64)
            np.maximum.at(w_hole, ui, float(ring_decay) * weights[vi])
            weights[holes] = np.maximum(a_I[holes], np.maximum(w_hole[holes], 0.5))

    n_seeds = int(np.count_nonzero(seeds))
    n_basin = int(np.count_nonzero(basin))
    return {
        "basin_mask_I": basin,
        "basin_weights_I": np.clip(weights, 0.0, 1.0),
        "n_seeds": n_seeds,
        "n_basin": n_basin,
        "rings_used": int(rings_used),
        "fill_fraction": float(n_basin / max(n_I, 1)),
    }


def solve_clamped_basin_spectral_hybrid(
    target_vertices: np.ndarray,
    target_faces: np.ndarray,
    licensed_mask: np.ndarray,
    hard_protected_mask: Optional[np.ndarray] = None,
    ref_vertices: Optional[np.ndarray] = None,
    ref_faces: Optional[np.ndarray] = None,
    mirror_axis: Optional[int] = None,
    mirror_plane_coord: float = 0.0,
    detail_scale: float = 1.0,
    keep_weight_basin: float = 0.35,
    data_weight: float = 1.0,
    trigger_thresh: float = 0.25,
    stop_floor: float = 0.08,
    max_rings: int = 2,
    ring_decay: float = 0.80,
    dos_weight: float = 0.85,
    fold_increase_max_deg: float = 8.0,
    use_collar_warp: bool = True,
    warp_reg_lambda: float = 0.04,
    warp_max_frac: float = 0.15,
    freq_cut_ratio: float = 0.18,
    icp_iters: int = 15,
    dense_threshold: int = 1200,
) -> Dict[str, Any]:
    """Phase 8 unified variational engine:
    Cavity-filtered SE(3) + RBF collar ICP -> Multi-scale DoS + Prior Critic ->
    Slope-Stopping Basin -> Stage-2 Hard-Clamped Active-Basin Biharmonic + Wiener Spectral Hybrid.
    """
    t0 = perf_counter_ns()
    n_global = len(target_vertices)
    if hard_protected_mask is None:
        hard_protected_mask = np.zeros(n_global, dtype=bool)
    else:
        hard_protected_mask = np.asarray(hard_protected_mask, dtype=bool)

    licensed_mask = np.asarray(licensed_mask, dtype=bool)
    ctx1 = build_fast_submesh_context(
        target_vertices,
        target_faces,
        licensed_mask,
        hard_protected_mask,
        dense_threshold=dense_threshold,
    )
    I1 = ctx1.internal_local_mask
    B1 = ctx1.boundary_local_mask
    x0_sub1 = target_vertices[ctx1.sub_vertex_ids].astype(np.float64)

    base_anom = score_surface_anomaly_critic(
        target_vertices, target_faces, licensed_mask, hard_protected_mask, ctx=ctx1
    )
    x_base1_I = base_anom["x_base_I"]
    dos_res = compute_multiscale_dos_signal(x0_sub1, ctx1, x_base_I=x_base1_I)
    a_geom_I = np.maximum(base_anom["anomaly_I"], float(dos_weight) * dos_res["dos_I"])

    align_res: Optional[Dict[str, Any]] = None
    warp_res: Optional[Dict[str, Any]] = None
    active_warp: Optional[Dict[str, Any]] = None
    trust_res1: Dict[str, Any] = {
        "g_global": 0.0,
        "g_norm": 0.0,
        "g_fit": 0.0,
        "g_dsnr": 0.0,
        "theta_collar_med_deg": 0.0,
        "rms_r_hf": 0.0,
        "rms_delta_ref": 0.0,
        "dsnr": 0.0,
        "eta_fit": 0.0,
        "trust_I": np.zeros(int(np.count_nonzero(I1)), dtype=np.float64),
        "trust_mean": 0.0,
    }
    prior_anom: Dict[str, Any] = {
        "anomaly_I": base_anom["anomaly_I"].copy(),
        "prior_anomaly_I": np.zeros_like(base_anom["anomaly_I"]),
        "prior_verified_used": False,
        "z_prior_raw_p90": 0.0,
        "z_prior_hp_p90": 0.0,
    }

    if ref_vertices is not None and ref_faces is not None and len(ref_vertices) > 0 and len(ref_faces) > 0:
        rv = np.asarray(ref_vertices, dtype=np.float64)
        rf = np.asarray(ref_faces, dtype=np.int64)
        if mirror_axis is not None:
            rv, rf = mirror_mesh(rv, rf, axis=mirror_axis, plane_coord=mirror_plane_coord)

        align_res = align_collar_point_to_plane_se3(
            x0_sub1[B1],
            rv,
            rf,
            collar_normals=ctx1.sub_normals[B1],
            n_iter=icp_iters,
        )
        if use_collar_warp:
            warp_res = fit_collar_nonrigid_warp(
                x0_sub1[B1],
                align_res,
                reg_lambda=warp_reg_lambda,
                max_warp_frac=warp_max_frac,
            )
            if float(warp_res["warped_collar_rms"]) < 0.92 * max(float(warp_res["rigid_collar_rms"]), 1e-12):
                active_warp = warp_res

        q_sub1, q_nrm1, _ = warp_and_sample_donor(x0_sub1, align_res, active_warp)
        q_base1_I = _solve_biharmonic_extension(ctx1, q_sub1[B1])
        delta_ref1_I = q_sub1[I1] - q_base1_I

        eff_collar_rms = float(
            active_warp["warped_collar_rms"] if active_warp is not None else align_res["collar_rms"]
        )
        trust_res1 = score_reference_trust_critic(
            x0_sub1, q_sub1, q_nrm1, ctx1, eff_collar_rms, delta_ref1_I
        )
        u_e1, v_e1 = _unique_directed_edges(ctx1.sub_faces)
        med_edge1 = float(np.median(np.linalg.norm(x0_sub1[u_e1] - x0_sub1[v_e1], axis=1))) if len(u_e1) > 0 else 1e-3
        noise_collar_floor = max(eff_collar_rms, 0.01 * med_edge1)
        prior_anom = score_prior_verified_anomaly(
            x0_sub1, x_base1_I, delta_ref1_I, ctx1, base_anom, trust_res1, noise_collar_floor
        )
        # Gate out 3-ring smoothing halo on clean vertices where raw donor discrepancy is negligible
        raw_ref_disp_I = np.linalg.norm(x0_sub1[I1] - q_sub1[I1], axis=1)
        clean_halo_gate = (raw_ref_disp_I > max(2.0 * eff_collar_rms, 0.015 * med_edge1)) | (a_geom_I >= 0.05)
        a_prior_clean_I = np.where(clean_halo_gate, prior_anom["anomaly_I"], base_anom["anomaly_I"])
        a_fused_I = np.maximum(a_prior_clean_I, a_geom_I)
    else:
        eff_collar_rms = 0.0
        a_fused_I = a_geom_I

    basin_res = extract_slope_stopping_basin(
        a_fused_I,
        ctx1,
        trigger_thresh=trigger_thresh,
        stop_floor=stop_floor,
        max_rings=max_rings,
        ring_decay=ring_decay,
        hole_fill=True,
        deficit_vec_I=(x0_sub1[I1] - x_base1_I),
    )

    basin_mask_I1 = basin_res["basin_mask_I"]
    basin_weights_I1 = basin_res["basin_weights_I"]

    global_I1_ids = ctx1.sub_vertex_ids[I1]
    active_basin_global = np.zeros(n_global, dtype=bool)
    active_basin_global[global_I1_ids[basin_mask_I1]] = True

    global_weights = np.zeros(n_global, dtype=np.float64)
    global_weights[global_I1_ids] = basin_weights_I1

    if not np.any(active_basin_global):
        total_ms = (perf_counter_ns() - t0) / 1e6
        return {
            "world": target_vertices.copy(),
            "alpha": 1.0,
            "safety": {
                "passed": True,
                "flipped_faces": 0,
                "extra_folds_above_limit": 0,
                "max_fold_increase_deg": 0.0,
            },
            "solve_mode": ctx1.solve_mode,
            "recommended_mode": "healthy_no_op",
            "n_basin": 0,
            "n_stage1_I": int(len(global_I1_ids)),
            "fill_fraction": 0.0,
            "rings_used": 0,
            "collar_rms": float(eff_collar_rms),
            "g_global": float(trust_res1["g_global"]),
            "theta_collar_med_deg": float(trust_res1["theta_collar_med_deg"]),
            "anomaly_max": float(np.max(a_fused_I)) if len(a_fused_I) > 0 else 0.0,
            "dos_max": float(dos_res["dos_max"]),
            "warp_applied": bool(active_warp is not None),
            "spectral": {"w_macro": 0.0, "w_micro": 0.0, "macro_energy_ratio": 0.0},
            "total_ms": float(total_ms),
            "basin_mask_global": active_basin_global,
        }

    # Stage 2: Re-formulate sparse variational context strictly on active basin vertices.
    # Surrounding clean anatomy becomes exact hard Dirichlet B2 (u = 0 strictly, zero spring leak).
    ctx2 = build_fast_submesh_context(
        target_vertices,
        target_faces,
        active_basin_global,
        hard_protected_mask,
        dense_threshold=dense_threshold,
    )
    I2 = ctx2.internal_local_mask
    B2 = ctx2.boundary_local_mask
    x0_sub2 = target_vertices[ctx2.sub_vertex_ids].astype(np.float64)
    b_I2 = global_weights[ctx2.sub_vertex_ids[I2]]

    x_base2_I = _solve_biharmonic_extension(ctx2, x0_sub2[B2])

    spec_res: Dict[str, Any] = {
        "w_macro": 0.0,
        "w_micro": 0.0,
        "macro_energy_ratio": 0.0,
    }

    if align_res is not None:
        q_sub2, q_nrm2, _ = warp_and_sample_donor(x0_sub2, align_res, active_warp)
        q_base2_I = _solve_biharmonic_extension(ctx2, q_sub2[B2])
        delta_ref2_I = q_sub2[I2] - q_base2_I

        spec_res = spectral_macro_micro_filter(
            delta_ref2_I,
            ctx2,
            theta_collar_med_deg=float(trust_res1["theta_collar_med_deg"]),
            g_fit=float(trust_res1["g_fit"]),
            g_dsnr=float(trust_res1["g_dsnr"]),
            freq_cut_ratio=freq_cut_ratio,
        )
        g_scale = float(trust_res1["g_global"])
        # Smooth gate: if donor passed global fit/normal OR strong DSNR micro coherence
        delta_applied_I = spec_res["delta_fused_I"]
        if g_scale < 0.15 and float(trust_res1["g_dsnr"]) < 0.25:
            x_hybrid2_I = x_base2_I
            rec_mode = "zero_ref_fallback"
        else:
            x_hybrid2_I = x_base2_I + float(detail_scale) * delta_applied_I
            rec_mode = "cross_topology_hybrid"
    else:
        x_hybrid2_I = x_base2_I
        rec_mode = "zero_ref_fallback"

    m_I2 = ctx2.mass_diag[I2]
    d_I2 = x0_sub2[I2] - x_hybrid2_I
    diag_med = max(float(np.median(ctx2.A_II_csr.diagonal() / np.maximum(m_I2, 1e-12))), 1e-12)
    ad_I2 = ctx2.A_II_csr.matvec(d_I2)
    num_r = float(np.sum(d_I2 * ad_I2))
    den_r = float(np.sum(m_I2[:, None] * (d_I2 ** 2)))
    rayleigh_scale = float(np.clip(num_r / max(den_r, 1e-18), 1e-4 * diag_med, diag_med))

    w_keep2 = float(keep_weight_basin) * rayleigh_scale * ((1.0 - b_I2) ** 2) * m_I2
    w_data2 = float(data_weight) * rayleigh_scale * b_I2 * m_I2
    w_tot2 = w_keep2 + w_data2

    rhs_I2 = -(ad_I2 + w_data2[:, None] * d_I2)
    if ctx2.solve_mode == "dense_cholesky" and ctx2.A_II_dense is not None:
        H_II = ctx2.A_II_dense + np.diag(w_tot2)
        u_I2 = np.linalg.solve(H_II, rhs_I2)
    else:
        row_ids = ctx2.A_II_csr.row_ids
        is_diag = row_ids == ctx2.A_II_csr.indices
        new_data = ctx2.A_II_csr.data.copy()
        new_data[is_diag] += w_tot2[row_ids[is_diag]]
        H_csr = CSRMatrix(
            ctx2.A_II_csr.nrows,
            ctx2.A_II_csr.ncols,
            ctx2.A_II_csr.indptr,
            ctx2.A_II_csr.indices,
            new_data,
            row_ids,
        )
        u_I2, _ = solve_pcg(H_csr, rhs_I2)

    cand_sub2 = x0_sub2.copy()
    cand_sub2[I2] += u_I2
    safe_sub2, alpha, guard = apply_local_fold_damping_projection(
        x0_sub2, cand_sub2, ctx2.sub_faces, I2, fold_increase_max_deg=fold_increase_max_deg
    )

    full_world = target_vertices.copy()
    full_world[ctx2.sub_vertex_ids] = safe_sub2
    total_ms = (perf_counter_ns() - t0) / 1e6

    return {
        "world": full_world,
        "alpha": float(alpha),
        "safety": guard,
        "solve_mode": ctx2.solve_mode,
        "recommended_mode": rec_mode,
        "n_basin": int(basin_res["n_basin"]),
        "n_stage1_I": int(len(global_I1_ids)),
        "fill_fraction": float(basin_res["fill_fraction"]),
        "rings_used": int(basin_res["rings_used"]),
        "collar_rms": float(eff_collar_rms),
        "g_global": float(trust_res1["g_global"]),
        "theta_collar_med_deg": float(trust_res1["theta_collar_med_deg"]),
        "anomaly_max": float(np.max(a_fused_I)) if len(a_fused_I) > 0 else 0.0,
        "dos_max": float(dos_res["dos_max"]),
        "warp_applied": bool(active_warp is not None),
        "rigid_collar_rms": float(warp_res["rigid_collar_rms"]) if warp_res is not None else float(eff_collar_rms),
        "warped_collar_rms": float(warp_res["warped_collar_rms"]) if warp_res is not None else float(eff_collar_rms),
        "n_raw_donor_faces": int(align_res["n_raw_faces"]) if align_res is not None else 0,
        "n_front_donor_faces": int(align_res["n_front_faces"]) if align_res is not None else 0,
        "spectral": {
            "w_macro": float(spec_res["w_macro"]),
            "w_micro": float(spec_res["w_micro"]),
            "macro_energy_ratio": float(spec_res["macro_energy_ratio"]),
        },
        "total_ms": float(total_ms),
        "basin_mask_global": active_basin_global,
        "align_res": align_res,
    }
