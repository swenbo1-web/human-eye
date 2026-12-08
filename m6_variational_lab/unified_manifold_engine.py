"""Phase 9 Unified Variational Manifold Engine (M6-VARIATIONAL-MANIFOLD-009).

Consolidates Phases 1-9 into a single deterministic kernel entry point with a
standardized diagnostics schema (`m6_unified_v2`):
  1. Cavity-filtered SE(3) + bounded RBF collar alignment (Phase 8).
  2. Zero-rebuild intrinsic slip auto-router: Euclidean BVH vs Harmonic UV disk (Phase 7).
  3. Multi-scale DoS + prior-verified halo-gated anomaly critic & signed monotonic
     flank-descent hard-clamped active basin re-formulation (Phase 8).
  4. Neumann cotangent Wiener macro-micro spectral decoupling + 1-ring spatial
     coherence noise gate (Phases 8-9).
  5. Optional 4-DoF preference conditioning & Plackett-Luce gallery synthesis (Phases 6-7).
  6. Smooth 1-ring diffused fold-damping safety guard + optional unfold-aware
     verification + dual-layer protected normal fairing (Phases 2, 4, 9).
"""

from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter_ns
from typing import Any, Dict, Optional
import numpy as np

from m6_variational_lab.adaptive_basin_critic import score_prior_verified_anomaly
from m6_variational_lab.clamped_basin_solver import (
    compute_multiscale_dos_signal,
    extract_slope_stopping_basin,
    spectral_macro_micro_filter,
)
from m6_variational_lab.context_critic import (
    _unique_directed_edges,
    score_reference_trust_critic,
    score_surface_anomaly_critic,
)
from m6_variational_lab.cross_topology_transfer import (
    _solve_biharmonic_extension,
    mirror_mesh,
)
from m6_variational_lab.dual_layer_solver import solve_protected_normal_fairing
from m6_variational_lab.fast_harmonic_router import (
    compute_intrinsic_slip_routing,
    fast_sample_donor_via_harmonic_disk,
)
from m6_variational_lab.manifold_solver import compute_vertex_normals
from m6_variational_lab.nonrigid_collar_icp import (
    align_collar_point_to_plane_se3,
    fit_collar_nonrigid_warp,
    warp_and_sample_donor,
)
from m6_variational_lab.preference_memory import extract_patch_context_features
from m6_variational_lab.smooth_safety_guard import (
    apply_diffused_fold_damping_projection,
    compute_spatial_coherence_noise_gate,
)
from m6_variational_lab.sparse_variational import (
    CSRMatrix,
    build_fast_submesh_context,
    solve_pcg,
)


@dataclass
class UnifiedM6Config:
    """Configuration for the unified Phase 9 M6 variational manifold solver."""

    detail_scale: float = 1.0
    keep_weight_basin: float = 0.35
    data_weight: float = 1.0
    trigger_thresh: float = 0.25
    stop_floor: float = 0.08
    max_rings: int = 2
    ring_decay: float = 0.80
    flank_depth_frac: float = 0.20
    max_flank_rings: int = 5
    dos_weight: float = 0.85
    fold_increase_max_deg: float = 8.0
    unfold_aware: bool = False
    use_collar_warp: bool = True
    warp_reg_lambda: float = 0.04
    warp_max_frac: float = 0.15
    enable_slip_routing: bool = True
    slip_gamma_blend_thresh: float = 0.15
    freq_cut_ratio: float = 0.18
    icp_iters: int = 15
    enable_normal_fairing: bool = False
    normal_geom_weight: float = 2.0
    dense_threshold: int = 1200


def _empty_trust(n_I: int) -> Dict[str, Any]:
    return {
        "g_global": 0.0,
        "g_norm": 0.0,
        "g_fit": 0.0,
        "g_dsnr": 0.0,
        "theta_collar_med_deg": 0.0,
        "rms_r_hf": 0.0,
        "rms_delta_ref": 0.0,
        "dsnr": 0.0,
        "eta_fit": 0.0,
        "trust_I": np.zeros(n_I, dtype=np.float64),
        "trust_mean": 0.0,
    }


def solve_unified_m6_manifold(
    target_vertices: np.ndarray,
    target_faces: np.ndarray,
    licensed_mask: np.ndarray,
    hard_protected_mask: Optional[np.ndarray] = None,
    ref_vertices: Optional[np.ndarray] = None,
    ref_faces: Optional[np.ndarray] = None,
    mirror_axis: Optional[int] = None,
    mirror_plane_coord: float = 0.0,
    config: Optional[UnifiedM6Config] = None,
    preference_memory: Optional[Any] = None,
    theta_override: Optional[np.ndarray] = None,
    orig_vertex_normals: Optional[np.ndarray] = None,
) -> Dict[str, Any]:
    """Run the full consolidated M6 variational repair pipeline."""
    t_start = perf_counter_ns()
    cfg = config if config is not None else UnifiedM6Config()

    verts = np.asarray(target_vertices, dtype=np.float64)
    faces = np.asarray(target_faces, dtype=np.int64)
    licensed = np.asarray(licensed_mask, dtype=bool)
    n_global = len(verts)
    hard = (
        np.zeros(n_global, dtype=bool)
        if hard_protected_mask is None
        else np.asarray(hard_protected_mask, dtype=bool)
    )

    # Stage 1: Initial submesh, base biharmonic critic, and multi-scale DoS
    ctx1 = build_fast_submesh_context(
        verts, faces, licensed, hard, dense_threshold=cfg.dense_threshold
    )
    I1 = ctx1.internal_local_mask
    B1 = ctx1.boundary_local_mask
    x0_sub1 = verts[ctx1.sub_vertex_ids].astype(np.float64)

    base_anom = score_surface_anomaly_critic(verts, faces, licensed, hard, ctx=ctx1)
    x_base1_I = base_anom["x_base_I"]
    dos_res = compute_multiscale_dos_signal(x0_sub1, ctx1, x_base_I=x_base1_I)
    a_geom_I = np.maximum(base_anom["anomaly_I"], float(cfg.dos_weight) * dos_res["dos_I"])

    has_donor = (
        ref_vertices is not None
        and ref_faces is not None
        and len(ref_vertices) > 0
        and len(ref_faces) > 0
    )

    align_res: Optional[Dict[str, Any]] = None
    warp_res: Optional[Dict[str, Any]] = None
    active_warp: Optional[Dict[str, Any]] = None
    trust_res1 = _empty_trust(int(np.count_nonzero(I1)))
    eff_collar_rms = 0.0

    route_decision = "euclidean"
    slip_gamma = 0.0
    used_harmonic_routing = False
    uv_hit_ratio = 0.0
    routed_q_global: Optional[np.ndarray] = None
    routed_qn_global: Optional[np.ndarray] = None

    t_align0 = perf_counter_ns()
    if has_donor:
        rv = np.asarray(ref_vertices, dtype=np.float64)
        rf = np.asarray(ref_faces, dtype=np.int64)
        if mirror_axis is not None:
            rv, rf = mirror_mesh(rv, rf, axis=mirror_axis, plane_coord=mirror_plane_coord)

        align_res = align_collar_point_to_plane_se3(
            x0_sub1[B1],
            rv,
            rf,
            collar_normals=ctx1.sub_normals[B1],
            n_iter=cfg.icp_iters,
        )
        if cfg.use_collar_warp:
            warp_res = fit_collar_nonrigid_warp(
                x0_sub1[B1],
                align_res,
                reg_lambda=cfg.warp_reg_lambda,
                max_warp_frac=cfg.warp_max_frac,
            )
            if float(warp_res["warped_collar_rms"]) < 0.92 * max(
                float(warp_res["rigid_collar_rms"]), 1e-12
            ):
                active_warp = warp_res

        q_euc_sub1, q_euc_nrm1, _ = warp_and_sample_donor(x0_sub1, align_res, active_warp)
        q_sub1 = q_euc_sub1
        q_nrm1 = q_euc_nrm1

        # Stage 2: Zero-rebuild intrinsic slip auto-router (Euclidean vs Harmonic UV disk)
        if cfg.enable_slip_routing and len(ctx1.sub_vertex_ids) <= 2500:
            R_al = np.asarray(align_res["R"], dtype=np.float64)
            t_al = np.asarray(align_res["t"], dtype=np.float64)
            R_tot = R_al.T
            t_tot = -(t_al @ R_al)
            har_res = fast_sample_donor_via_harmonic_disk(
                x0_sub1,
                ctx1.sub_faces,
                align_res["rv_crop"],
                align_res["rf_front"],
                R_tot=R_tot,
                t_tot=t_tot,
                grid_local=align_res["grid_local"],
                q_euc_sub=q_euc_sub1,
                q_euc_nrm=q_euc_nrm1,
            )
            uv_hit_ratio = float(har_res["uv_hit_ratio"])
            if int(har_res["disk_components"]) > 0 and uv_hit_ratio >= 0.50:
                slip_res = compute_intrinsic_slip_routing(
                    x0_sub1, ctx1.sub_faces, I1, q_euc_sub1, har_res["q_sub"]
                )
                slip_gamma = float(slip_res["gamma_global"])
                route_decision = str(slip_res["route_decision"])
                if slip_gamma >= float(cfg.slip_gamma_blend_thresh):
                    used_harmonic_routing = True
                    q_sub1 = (1.0 - slip_gamma) * q_euc_sub1 + slip_gamma * har_res["q_sub"]
                    qn_blend = (1.0 - slip_gamma) * q_euc_nrm1 + slip_gamma * har_res["q_nrm"]
                    qn_norms = np.maximum(np.linalg.norm(qn_blend, axis=1, keepdims=True), 1e-12)
                    q_nrm1 = qn_blend / qn_norms
                    routed_q_global = np.zeros_like(verts)
                    routed_qn_global = np.zeros_like(verts)
                    routed_q_global[ctx1.sub_vertex_ids] = q_sub1
                    routed_qn_global[ctx1.sub_vertex_ids] = q_nrm1
                else:
                    route_decision = "euclidean"

        q_base1_I = _solve_biharmonic_extension(ctx1, q_sub1[B1])
        delta_ref1_I = q_sub1[I1] - q_base1_I

        eff_collar_rms = float(
            active_warp["warped_collar_rms"] if active_warp is not None else align_res["collar_rms"]
        )
        trust_res1 = score_reference_trust_critic(
            x0_sub1, q_sub1, q_nrm1, ctx1, eff_collar_rms, delta_ref1_I
        )

        u_e1, v_e1 = _unique_directed_edges(ctx1.sub_faces)
        med_edge1 = (
            float(np.median(np.linalg.norm(x0_sub1[u_e1] - x0_sub1[v_e1], axis=1)))
            if len(u_e1) > 0
            else 1e-3
        )
        noise_collar_floor = max(eff_collar_rms, 0.01 * med_edge1)
        prior_anom = score_prior_verified_anomaly(
            x0_sub1, x_base1_I, delta_ref1_I, ctx1, base_anom, trust_res1, noise_collar_floor
        )
        raw_ref_disp_I = np.linalg.norm(x0_sub1[I1] - q_sub1[I1], axis=1)
        clean_halo_gate = (
            raw_ref_disp_I > max(2.0 * eff_collar_rms, 0.015 * med_edge1)
        ) | (a_geom_I >= 0.05)
        a_prior_clean_I = np.where(clean_halo_gate, prior_anom["anomaly_I"], base_anom["anomaly_I"])
        a_fused_I = np.maximum(a_prior_clean_I, a_geom_I)
    else:
        a_fused_I = a_geom_I
    align_ms = (perf_counter_ns() - t_align0) / 1e6

    # Stage 3: Active-Basin Extraction & Intrinsic 6D Patch Descriptor
    eff_flank_rings = (
        int(cfg.max_flank_rings)
        if (has_donor and float(trust_res1["g_global"]) >= 0.25)
        else 0
    )
    basin_res = extract_slope_stopping_basin(
        a_fused_I,
        ctx1,
        trigger_thresh=cfg.trigger_thresh,
        stop_floor=cfg.stop_floor,
        max_rings=cfg.max_rings,
        ring_decay=cfg.ring_decay,
        hole_fill=True,
        deficit_vec_I=(x0_sub1[I1] - x_base1_I),
        flank_depth_frac=cfg.flank_depth_frac,
        max_flank_rings=eff_flank_rings,
    )

    basin_mask_I1 = basin_res["basin_mask_I"]
    basin_weights_I1 = basin_res["basin_weights_I"]

    global_I1_ids = ctx1.sub_vertex_ids[I1]
    active_basin_global = np.zeros(n_global, dtype=bool)
    active_basin_global[global_I1_ids[basin_mask_I1]] = True

    global_weights = np.zeros(n_global, dtype=np.float64)
    global_weights[global_I1_ids] = basin_weights_I1

    phi = extract_patch_context_features(
        verts,
        faces,
        licensed,
        hard,
        g_global=float(trust_res1["g_global"]),
        ctx=ctx1,
        base_anomaly=base_anom,
    )

    theta_used: Optional[np.ndarray] = None
    if theta_override is not None:
        theta_used = np.asarray(theta_override, dtype=np.float64).reshape(4)
    elif preference_memory is not None:
        theta_mean, _ = preference_memory.predict(phi)
        theta_used = np.asarray(theta_mean, dtype=np.float64).reshape(4)

    coh_gate_default: Dict[str, Any] = {
        "corr_dm": 0.0,
        "qn_coh": 0.0,
        "g_coh_dm": 0.0,
        "g_coh_qn": 0.0,
        "g_coh": 0.0,
        "g_trust_soft": 0.0,
        "w_macro_gate": 0.0,
        "w_micro_gate": 0.0,
        "donor_rejected": True,
    }
    spec_res: Dict[str, Any] = {"w_macro": 0.0, "w_micro": 0.0, "macro_energy_ratio": 0.0}

    if not np.any(active_basin_global):
        total_ms = (perf_counter_ns() - t_start) / 1e6
        empty_safety = {
            "passed": True,
            "flipped_faces": 0,
            "extra_folds_above_limit": 0,
            "max_fold_increase_deg": 0.0,
        }
        diagnostics = {
            "schema_version": "m6_unified_v2",
            "recommended_mode": "healthy_no_op",
            "solve_mode": ctx1.solve_mode,
            "route_decision": route_decision,
            "slip_gamma": float(slip_gamma),
            "used_harmonic_routing": bool(used_harmonic_routing),
            "uv_hit_ratio": float(uv_hit_ratio),
            "coherence_gate": coh_gate_default,
            "alignment": {
                "collar_rms": float(eff_collar_rms),
                "rigid_collar_rms": float(warp_res["rigid_collar_rms"]) if warp_res is not None else float(eff_collar_rms),
                "warped_collar_rms": float(warp_res["warped_collar_rms"]) if warp_res is not None else float(eff_collar_rms),
                "warp_applied": bool(active_warp is not None),
                "g_global": float(trust_res1["g_global"]),
                "g_fit": float(trust_res1["g_fit"]),
                "g_dsnr": float(trust_res1["g_dsnr"]),
                "theta_collar_med_deg": float(trust_res1["theta_collar_med_deg"]),
                "n_raw_donor_faces": int(align_res["n_raw_faces"]) if align_res is not None else 0,
                "n_front_donor_faces": int(align_res["n_front_faces"]) if align_res is not None else 0,
            },
            "basin": {
                "n_basin": 0,
                "n_stage1_I": int(len(global_I1_ids)),
                "rings_used": 0,
                "fill_fraction": 0.0,
                "anomaly_max": float(np.max(a_fused_I)) if len(a_fused_I) > 0 else 0.0,
                "dos_max": float(dos_res["dos_max"]),
            },
            "spectral": {"w_macro": 0.0, "w_micro": 0.0, "macro_energy_ratio": 0.0},
            "preference": {
                "active": bool(theta_used is not None),
                "theta": theta_used.tolist() if theta_used is not None else None,
            },
            "timings_ms": {"align_ms": float(align_ms), "solve_ms": 0.0, "total_ms": float(total_ms)},
        }
        return {
            "world": verts.copy(),
            "alpha": 1.0,
            "safety": empty_safety,
            "normal_fairing": None,
            "phi": phi,
            "basin_mask_global": active_basin_global,
            "diagnostics": diagnostics,
        }

    # Stage 4: Stage-2 Hard-Clamped Active-Basin Re-Formulation + Spectral + Coherence Gate
    t_solve0 = perf_counter_ns()
    ctx2 = build_fast_submesh_context(
        verts, faces, active_basin_global, hard, dense_threshold=cfg.dense_threshold
    )
    I2 = ctx2.internal_local_mask
    B2 = ctx2.boundary_local_mask
    x0_sub2 = verts[ctx2.sub_vertex_ids].astype(np.float64)
    b_I2 = global_weights[ctx2.sub_vertex_ids[I2]]

    x_base2_I = _solve_biharmonic_extension(ctx2, x0_sub2[B2])
    x_base2_sub = x0_sub2.copy()
    x_base2_sub[I2] = x_base2_I

    coh_gate = dict(coh_gate_default)
    delta_eff_I = np.zeros_like(x_base2_I)

    if align_res is not None:
        if used_harmonic_routing and routed_q_global is not None and routed_qn_global is not None:
            q_sub2 = routed_q_global[ctx2.sub_vertex_ids]
            q_nrm2 = routed_qn_global[ctx2.sub_vertex_ids]
        else:
            q_sub2, q_nrm2, _ = warp_and_sample_donor(x0_sub2, align_res, active_warp)

        q_base2_I = _solve_biharmonic_extension(ctx2, q_sub2[B2])
        delta_ref2_I = q_sub2[I2] - q_base2_I

        spec_res = spectral_macro_micro_filter(
            delta_ref2_I,
            ctx2,
            theta_collar_med_deg=float(trust_res1["theta_collar_med_deg"]),
            g_fit=float(trust_res1["g_fit"]),
            g_dsnr=float(trust_res1["g_dsnr"]),
            freq_cut_ratio=cfg.freq_cut_ratio,
        )
        coh_gate = compute_spatial_coherence_noise_gate(
            spec_res["delta_micro_I"], q_nrm2[I2], ctx2, float(trust_res1["g_global"])
        )
        if coh_gate["donor_rejected"]:
            x_hybrid2_I = x_base2_I
            rec_mode = "zero_ref_fallback"
        else:
            w_mac_eff = float(spec_res["w_macro"]) * float(coh_gate["w_macro_gate"])
            w_mic_eff = float(spec_res["w_micro"]) * float(coh_gate["w_micro_gate"])
            delta_eff_I = w_mac_eff * spec_res["delta_macro_I"] + w_mic_eff * spec_res["delta_micro_I"]
            x_hybrid2_I = x_base2_I + float(cfg.detail_scale) * delta_eff_I
            rec_mode = "cross_topology_hybrid"
    else:
        x_hybrid2_I = x_base2_I
        rec_mode = "zero_ref_fallback"

    # Stage 5: Optional 4-DoF Preference Conditioning & Conservative Zero-Ref Guard
    keep_eff = float(cfg.keep_weight_basin)
    if theta_used is not None:
        keep_eff = float(cfg.keep_weight_basin) * float(np.exp(np.clip(theta_used[3] - 1.5, -1.5, 2.0)))
        patch_pts2 = x0_sub2[I2]
        patch_span = max(float(np.linalg.norm(patch_pts2.max(axis=0) - patch_pts2.min(axis=0))), 1e-6)
        rms_def = max(
            float(np.sqrt(np.mean(np.sum((x0_sub2[I2] - x_base2_I) ** 2, axis=1)))),
            float(np.sqrt(np.mean(np.sum(delta_eff_I ** 2, axis=1)))) if align_res is not None else 0.0,
            1e-6 * patch_span,
        )
        n_base2 = compute_vertex_normals(x_base2_sub, ctx2.sub_faces)[I2]
        dome_amp = float(np.clip(theta_used[0] - 0.8, -1.5, 1.5)) * 0.12 * rms_def
        x_hybrid2_I = x_hybrid2_I + dome_amp * (b_I2[:, None] * n_base2)
    if rec_mode == "zero_ref_fallback" and theta_override is None:
        keep_eff = max(keep_eff, 4.0)

    # Stage 6: Sparse/Dense Biharmonic Solve + Diffused Safety Guard + Optional Normal Fairing
    m_I2 = ctx2.mass_diag[I2]
    d_I2 = x0_sub2[I2] - x_hybrid2_I
    diag_med = max(float(np.median(ctx2.A_II_csr.diagonal() / np.maximum(m_I2, 1e-12))), 1e-12)
    ad_I2 = ctx2.A_II_csr.matvec(d_I2)
    num_r = float(np.sum(d_I2 * ad_I2))
    den_r = float(np.sum(m_I2[:, None] * (d_I2 ** 2)))
    rayleigh_scale = float(np.clip(num_r / max(den_r, 1e-18), 1e-4 * diag_med, diag_med))

    w_keep2 = keep_eff * rayleigh_scale * ((1.0 - b_I2) ** 2) * m_I2
    w_data2 = float(cfg.data_weight) * rayleigh_scale * b_I2 * m_I2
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

    safe_sub2, alpha, guard = apply_diffused_fold_damping_projection(
        x0_sub2,
        cand_sub2,
        ctx2.sub_faces,
        I2,
        fold_increase_max_deg=cfg.fold_increase_max_deg,
        unfold_aware=cfg.unfold_aware,
        smooth_ref_sub=x_base2_sub,
    )

    full_world = verts.copy()
    full_world[ctx2.sub_vertex_ids] = safe_sub2

    normal_fairing = None
    if cfg.enable_normal_fairing:
        vn_in = (
            np.asarray(orig_vertex_normals, dtype=np.float64)
            if orig_vertex_normals is not None
            else compute_vertex_normals(verts, faces)
        )
        normal_fairing = solve_protected_normal_fairing(
            full_world,
            faces,
            vn_in,
            licensed,
            hard,
            geom_weight=cfg.normal_geom_weight,
            dense_threshold=cfg.dense_threshold,
        )

    solve_ms = (perf_counter_ns() - t_solve0) / 1e6
    total_ms = (perf_counter_ns() - t_start) / 1e6

    diagnostics = {
        "schema_version": "m6_unified_v2",
        "recommended_mode": rec_mode,
        "solve_mode": ctx2.solve_mode,
        "route_decision": route_decision,
        "slip_gamma": float(slip_gamma),
        "used_harmonic_routing": bool(used_harmonic_routing),
        "uv_hit_ratio": float(uv_hit_ratio),
        "coherence_gate": coh_gate,
        "alignment": {
            "collar_rms": float(eff_collar_rms),
            "rigid_collar_rms": float(warp_res["rigid_collar_rms"]) if warp_res is not None else float(eff_collar_rms),
            "warped_collar_rms": float(warp_res["warped_collar_rms"]) if warp_res is not None else float(eff_collar_rms),
            "warp_applied": bool(active_warp is not None),
            "g_global": float(trust_res1["g_global"]),
            "g_fit": float(trust_res1["g_fit"]),
            "g_dsnr": float(trust_res1["g_dsnr"]),
            "theta_collar_med_deg": float(trust_res1["theta_collar_med_deg"]),
            "n_raw_donor_faces": int(align_res["n_raw_faces"]) if align_res is not None else 0,
            "n_front_donor_faces": int(align_res["n_front_faces"]) if align_res is not None else 0,
        },
        "basin": {
            "n_basin": int(basin_res["n_basin"]),
            "n_stage1_I": int(len(global_I1_ids)),
            "rings_used": int(basin_res["rings_used"]),
            "fill_fraction": float(basin_res["fill_fraction"]),
            "anomaly_max": float(np.max(a_fused_I)) if len(a_fused_I) > 0 else 0.0,
            "dos_max": float(dos_res["dos_max"]),
        },
        "spectral": {
            "w_macro": float(spec_res["w_macro"]),
            "w_micro": float(spec_res["w_micro"]),
            "macro_energy_ratio": float(spec_res["macro_energy_ratio"]),
        },
        "preference": {
            "active": bool(theta_used is not None),
            "theta": theta_used.tolist() if theta_used is not None else None,
            "keep_weight_eff": float(keep_eff),
        },
        "timings_ms": {
            "align_ms": float(align_ms),
            "solve_ms": float(solve_ms),
            "total_ms": float(total_ms),
        },
    }

    return {
        "world": full_world,
        "alpha": float(alpha),
        "safety": guard,
        "normal_fairing": normal_fairing,
        "phi": phi,
        "basin_mask_global": active_basin_global,
        "diagnostics": diagnostics,
    }


def propose_unified_preference_gallery(
    target_vertices: np.ndarray,
    target_faces: np.ndarray,
    licensed_mask: np.ndarray,
    memory_cell: Any,
    hard_protected_mask: Optional[np.ndarray] = None,
    ref_vertices: Optional[np.ndarray] = None,
    ref_faces: Optional[np.ndarray] = None,
    mirror_axis: Optional[int] = None,
    mirror_plane_coord: float = 0.0,
    config: Optional[UnifiedM6Config] = None,
    round_idx: int = 0,
    seed: Optional[int] = 0,
) -> Dict[str, Any]:
    """Generate 4 disentangled preference gallery candidates via solve_unified_m6_manifold."""
    base_res = solve_unified_m6_manifold(
        target_vertices,
        target_faces,
        licensed_mask,
        hard_protected_mask=hard_protected_mask,
        ref_vertices=ref_vertices,
        ref_faces=ref_faces,
        mirror_axis=mirror_axis,
        mirror_plane_coord=mirror_plane_coord,
        config=config,
    )
    phi = base_res["phi"]
    raw_cards = memory_cell.propose_gallery(phi, round_idx=round_idx, seed=seed)

    proposals = []
    for idx, item in enumerate(raw_cards):
        cand = solve_unified_m6_manifold(
            target_vertices,
            target_faces,
            licensed_mask,
            hard_protected_mask=hard_protected_mask,
            ref_vertices=ref_vertices,
            ref_faces=ref_faces,
            mirror_axis=mirror_axis,
            mirror_plane_coord=mirror_plane_coord,
            config=config,
            theta_override=item["theta"],
        )
        card_label = str(item.get("label") or item.get("name") or f"card_{idx}")
        proposals.append(
            {
                "label": card_label,
                "theta": np.asarray(item["theta"], dtype=np.float64),
                "world": cand["world"],
                "alpha": cand["alpha"],
                "safety": cand["safety"],
                "diagnostics": cand["diagnostics"],
            }
        )

    return {
        "phi": phi,
        "proposals": proposals,
    }
