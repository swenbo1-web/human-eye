"""Phase 10 Production M6 Kernel Wrapper (M6-VARIATIONAL-MANIFOLD-010):

Adds engineering & production capabilities on top of the consolidated Phase 9 kernel
without modifying Phases 1-9:
  1. `PreparedM6Session` & `prepare_m6_session` / `solve_from_session`: Caches all
     front-end alignment, BVH, harmonic UV, spectral decomposition, and Stage-2
     submesh matrices so interactive sliders and 4-card preference galleries skip
     redundant frontend passes.
  2. Lazy Euclidean-distortion pre-filter (`lazy_slip_area_thresh`) avoiding
     unnecessary Harmonic UV disk solving on isometric regions (e.g. Artec 300K).
  3. PDAS (`resolve_interpenetration_primal_dual`) obstacle clearance pass (eyeball /
     teeth / skull anatomical guard) with strict hard-boundary preservation.
  4. Explicit Artist Brush mode (`force_basin=True`) bypassing `trigger_thresh` for
     subtle micro-dents below automatic anatomical anomaly floors.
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
    _crop_reference_submesh,
    _solve_biharmonic_extension,
    mirror_mesh,
)
from m6_variational_lab.dual_layer_solver import solve_protected_normal_fairing
from m6_variational_lab.fast_harmonic_router import (
    _face_area_distortion,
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
    SparseSubmeshContext,
    build_fast_submesh_context,
    resolve_interpenetration_primal_dual,
    solve_pcg,
)
from m6_variational_lab.unified_manifold_engine import UnifiedM6Config, _empty_trust


@dataclass
class ProductionM6Config(UnifiedM6Config):
    """Extended production configuration with session, lazy-slip, PDAS, and brush knobs."""

    force_basin: bool = False
    lazy_slip_area_thresh: float = 0.055
    obstacle_min_gap: float = 0.002
    obstacle_max_iters: int = 10


@dataclass
class PreparedM6Session:
    """Reusable frontend session cache for instant slider & preference gallery solves."""

    verts: np.ndarray
    faces: np.ndarray
    licensed: np.ndarray
    hard: np.ndarray
    config: ProductionM6Config
    ctx1: SparseSubmeshContext
    ctx2: Optional[SparseSubmeshContext]
    active_basin_global: np.ndarray
    b_I2: np.ndarray
    x0_sub2: np.ndarray
    x_base2_I: np.ndarray
    x_base2_sub: np.ndarray
    delta_eff_I: np.ndarray
    x_hybrid2_base_I: np.ndarray
    rec_mode: str
    has_donor: bool
    phi: np.ndarray
    n_base2: np.ndarray
    rms_def_scale: float
    alignment_diag: Dict[str, Any]
    basin_diag: Dict[str, Any]
    route_decision: str
    slip_gamma: float
    used_harmonic_routing: bool
    uv_hit_ratio: float
    lazy_slip_skipped: bool
    area_dist_euc_prefilter: float
    coh_gate: Dict[str, Any]
    spectral_diag: Dict[str, Any]
    prepare_ms: float


def prepare_m6_session(
    target_vertices: np.ndarray,
    target_faces: np.ndarray,
    licensed_mask: np.ndarray,
    hard_protected_mask: Optional[np.ndarray] = None,
    ref_vertices: Optional[np.ndarray] = None,
    ref_faces: Optional[np.ndarray] = None,
    mirror_axis: Optional[int] = None,
    mirror_plane_coord: float = 0.0,
    config: Optional[ProductionM6Config] = None,
) -> PreparedM6Session:
    """Execute one-time expensive alignment, routing, basin extraction & Stage-2 assembly."""
    t_prep = perf_counter_ns()
    cfg = config if config is not None else ProductionM6Config()

    verts = np.asarray(target_vertices, dtype=np.float64)
    faces = np.asarray(target_faces, dtype=np.int64)
    licensed = np.asarray(licensed_mask, dtype=bool)
    n_global = len(verts)
    hard = (
        np.zeros(n_global, dtype=bool)
        if hard_protected_mask is None
        else np.asarray(hard_protected_mask, dtype=bool)
    )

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
    lazy_slip_skipped = False
    area_dist_euc_prefilter = 0.0
    routed_q_global: Optional[np.ndarray] = None
    routed_qn_global: Optional[np.ndarray] = None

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

        if cfg.enable_slip_routing and len(ctx1.sub_vertex_ids) <= 2500:
            face_touch_I = I1[ctx1.sub_faces].any(axis=1)
            active_faces1 = ctx1.sub_faces[face_touch_I] if np.any(face_touch_I) else ctx1.sub_faces
            area_dist_euc_prefilter = _face_area_distortion(x0_sub1, q_euc_sub1, active_faces1)

            if area_dist_euc_prefilter < float(cfg.lazy_slip_area_thresh):
                lazy_slip_skipped = True
                route_decision = "euclidean"
                slip_gamma = 0.0
            else:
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

    if cfg.force_basin:
        basin_mask_I1 = np.ones(len(a_fused_I), dtype=bool)
        basin_weights_I1 = np.maximum(a_fused_I, 0.75)
        basin_res = {
            "basin_mask_I": basin_mask_I1,
            "basin_weights_I": basin_weights_I1,
            "n_basin": int(len(a_fused_I)),
            "rings_used": 0,
            "fill_fraction": 1.0,
        }
    else:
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

    alignment_diag = {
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
    }
    basin_diag = {
        "n_basin": int(basin_res["n_basin"]),
        "n_stage1_I": int(len(global_I1_ids)),
        "rings_used": int(basin_res["rings_used"]),
        "fill_fraction": float(basin_res["fill_fraction"]),
        "anomaly_max": float(np.max(a_fused_I)) if len(a_fused_I) > 0 else 0.0,
        "dos_max": float(dos_res["dos_max"]),
    }
    coh_gate: Dict[str, Any] = {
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
    spectral_diag: Dict[str, Any] = {"w_macro": 0.0, "w_micro": 0.0, "macro_energy_ratio": 0.0}

    if not np.any(active_basin_global):
        prepare_ms = (perf_counter_ns() - t_prep) / 1e6
        empty = np.zeros(0, dtype=np.float64)
        empty3 = np.zeros((0, 3), dtype=np.float64)
        return PreparedM6Session(
            verts=verts,
            faces=faces,
            licensed=licensed,
            hard=hard,
            config=cfg,
            ctx1=ctx1,
            ctx2=None,
            active_basin_global=active_basin_global,
            b_I2=empty,
            x0_sub2=empty3,
            x_base2_I=empty3,
            x_base2_sub=empty3,
            delta_eff_I=empty3,
            x_hybrid2_base_I=empty3,
            rec_mode="healthy_no_op",
            has_donor=has_donor,
            phi=phi,
            n_base2=empty3,
            rms_def_scale=0.0,
            alignment_diag=alignment_diag,
            basin_diag=basin_diag,
            route_decision=route_decision,
            slip_gamma=float(slip_gamma),
            used_harmonic_routing=bool(used_harmonic_routing),
            uv_hit_ratio=float(uv_hit_ratio),
            lazy_slip_skipped=bool(lazy_slip_skipped),
            area_dist_euc_prefilter=float(area_dist_euc_prefilter),
            coh_gate=coh_gate,
            spectral_diag=spectral_diag,
            prepare_ms=float(prepare_ms),
        )

    # Assemble Stage-2 Hard-Clamped Submesh & Spectral Base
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
        spectral_diag = {
            "w_macro": float(spec_res["w_macro"]),
            "w_micro": float(spec_res["w_micro"]),
            "macro_energy_ratio": float(spec_res["macro_energy_ratio"]),
        }
        coh_gate = compute_spatial_coherence_noise_gate(
            spec_res["delta_micro_I"], q_nrm2[I2], ctx2, float(trust_res1["g_global"])
        )
        if coh_gate["donor_rejected"]:
            x_hybrid2_base_I = x_base2_I
            rec_mode = "zero_ref_fallback"
        else:
            w_mac_eff = float(spec_res["w_macro"]) * float(coh_gate["w_macro_gate"])
            w_mic_eff = float(spec_res["w_micro"]) * float(coh_gate["w_micro_gate"])
            delta_eff_I = w_mac_eff * spec_res["delta_macro_I"] + w_mic_eff * spec_res["delta_micro_I"]
            x_hybrid2_base_I = x_base2_I + float(cfg.detail_scale) * delta_eff_I
            rec_mode = "cross_topology_hybrid"
    else:
        x_hybrid2_base_I = x_base2_I
        rec_mode = "zero_ref_fallback"

    patch_pts2 = x0_sub2[I2]
    patch_span = max(float(np.linalg.norm(patch_pts2.max(axis=0) - patch_pts2.min(axis=0))), 1e-6)
    rms_def_scale = max(
        float(np.sqrt(np.mean(np.sum((x0_sub2[I2] - x_base2_I) ** 2, axis=1)))),
        float(np.sqrt(np.mean(np.sum(delta_eff_I ** 2, axis=1)))) if align_res is not None else 0.0,
        1e-6 * patch_span,
    )
    n_base2 = compute_vertex_normals(x_base2_sub, ctx2.sub_faces)[I2]

    prepare_ms = (perf_counter_ns() - t_prep) / 1e6
    return PreparedM6Session(
        verts=verts,
        faces=faces,
        licensed=licensed,
        hard=hard,
        config=cfg,
        ctx1=ctx1,
        ctx2=ctx2,
        active_basin_global=active_basin_global,
        b_I2=b_I2,
        x0_sub2=x0_sub2,
        x_base2_I=x_base2_I,
        x_base2_sub=x_base2_sub,
        delta_eff_I=delta_eff_I,
        x_hybrid2_base_I=x_hybrid2_base_I,
        rec_mode=rec_mode,
        has_donor=has_donor,
        phi=phi,
        n_base2=n_base2,
        rms_def_scale=float(rms_def_scale),
        alignment_diag=alignment_diag,
        basin_diag=basin_diag,
        route_decision=route_decision,
        slip_gamma=float(slip_gamma),
        used_harmonic_routing=bool(used_harmonic_routing),
        uv_hit_ratio=float(uv_hit_ratio),
        lazy_slip_skipped=bool(lazy_slip_skipped),
        area_dist_euc_prefilter=float(area_dist_euc_prefilter),
        coh_gate=coh_gate,
        spectral_diag=spectral_diag,
        prepare_ms=float(prepare_ms),
    )


def solve_from_session(
    session: PreparedM6Session,
    preference_memory: Optional[Any] = None,
    theta_override: Optional[np.ndarray] = None,
    obstacle_vertices: Optional[np.ndarray] = None,
    obstacle_faces: Optional[np.ndarray] = None,
    orig_vertex_normals: Optional[np.ndarray] = None,
) -> Dict[str, Any]:
    """Execute ultra-fast interactive solve reusing cached alignment and Stage-2 matrices."""
    t_solve0 = perf_counter_ns()
    cfg = session.config

    theta_used: Optional[np.ndarray] = None
    if theta_override is not None:
        theta_used = np.asarray(theta_override, dtype=np.float64).reshape(4)
    elif preference_memory is not None:
        theta_mean, _ = preference_memory.predict(session.phi)
        theta_used = np.asarray(theta_mean, dtype=np.float64).reshape(4)

    keep_eff = float(cfg.keep_weight_basin)

    if session.ctx2 is None:
        full_world = session.verts.copy()
        alpha = 1.0
        guard: Dict[str, Any] = {
            "passed": True,
            "flipped_faces": 0,
            "extra_folds_above_limit": 0,
            "max_fold_increase_deg": 0.0,
        }
        solve_mode = session.ctx1.solve_mode
        rec_mode = "healthy_no_op"
    else:
        ctx2 = session.ctx2
        I2 = ctx2.internal_local_mask
        x0_sub2 = session.x0_sub2
        b_I2 = session.b_I2
        rec_mode = session.rec_mode

        x_hybrid2_I = session.x_hybrid2_base_I
        if theta_used is not None:
            keep_eff = float(cfg.keep_weight_basin) * float(
                np.exp(np.clip(theta_used[3] - 1.5, -1.5, 2.0))
            )
            dome_amp = float(np.clip(theta_used[0] - 0.8, -1.5, 1.5)) * 0.12 * session.rms_def_scale
            x_hybrid2_I = x_hybrid2_I + dome_amp * (b_I2[:, None] * session.n_base2)

        if rec_mode == "zero_ref_fallback" and theta_override is None and not cfg.force_basin:
            keep_eff = max(keep_eff, 4.0)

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
            smooth_ref_sub=session.x_base2_sub,
        )

        full_world = session.verts.copy()
        full_world[ctx2.sub_vertex_ids] = safe_sub2
        solve_mode = ctx2.solve_mode

    # Optional PDAS Obstacle Interpenetration Clearance Pass
    pdas_diag: Dict[str, Any] = {
        "active": False,
        "initial_min_signed_dist": None,
        "final_min_signed_dist": None,
        "initial_penetrating_count": 0,
        "final_penetrating_count": 0,
        "iterations": 0,
        "solve_ms": 0.0,
    }
    if obstacle_vertices is not None and obstacle_faces is not None and len(obstacle_faces) > 0:
        lic_pts = session.verts[session.licensed] if np.any(session.licensed) else session.verts
        span_lic = max(float(np.linalg.norm(lic_pts.max(axis=0) - lic_pts.min(axis=0))), 1e-6)
        obs_pad = max(0.5 * span_lic, 10.0 * float(cfg.obstacle_min_gap), 1e-3)
        obs_v_c, obs_f_c = _crop_reference_submesh(
            np.asarray(obstacle_vertices, dtype=np.float64),
            np.asarray(obstacle_faces, dtype=np.int64),
            lic_pts,
            pad=obs_pad,
        )
        if len(obs_v_c) >= 3 and len(obs_f_c) > 0:
            pdas_res = resolve_interpenetration_primal_dual(
                full_world,
                session.faces,
                obs_v_c,
                obs_f_c,
                session.licensed,
                hard_protected_mask=session.hard,
                min_gap=float(cfg.obstacle_min_gap),
                max_iters=int(cfg.obstacle_max_iters),
                fold_increase_max_deg=max(float(cfg.fold_increase_max_deg), 30.0),
            )
            full_world = pdas_res["world"]
            if not bool(pdas_res["safety"]["passed"]):
                guard = pdas_res["safety"]
            pdas_diag = {
                "active": True,
                "initial_min_signed_dist": float(pdas_res["initial_min_signed_dist"]),
                "final_min_signed_dist": float(pdas_res["final_min_signed_dist"]),
                "initial_penetrating_count": int(pdas_res["initial_penetrating_count"]),
                "final_penetrating_count": int(pdas_res["final_penetrating_count"]),
                "iterations": int(pdas_res["iterations"]),
                "solve_ms": float(pdas_res["solve_ms"]),
            }

    # Optional Dual-Layer Normal Fairing
    normal_fairing = None
    if cfg.enable_normal_fairing and (session.ctx2 is not None or pdas_diag["active"]):
        vn_in = (
            np.asarray(orig_vertex_normals, dtype=np.float64)
            if orig_vertex_normals is not None
            else compute_vertex_normals(session.verts, session.faces)
        )
        normal_fairing = solve_protected_normal_fairing(
            full_world,
            session.faces,
            vn_in,
            session.licensed,
            session.hard,
            geom_weight=cfg.normal_geom_weight,
            dense_threshold=cfg.dense_threshold,
        )

    solve_ms = (perf_counter_ns() - t_solve0) / 1e6
    diagnostics = {
        "schema_version": "m6_production_v3",
        "recommended_mode": rec_mode,
        "solve_mode": solve_mode,
        "force_basin": bool(cfg.force_basin),
        "route_decision": session.route_decision,
        "slip_gamma": float(session.slip_gamma),
        "used_harmonic_routing": bool(session.used_harmonic_routing),
        "uv_hit_ratio": float(session.uv_hit_ratio),
        "lazy_slip_skipped": bool(session.lazy_slip_skipped),
        "area_dist_euc_prefilter": float(session.area_dist_euc_prefilter),
        "coherence_gate": session.coh_gate,
        "alignment": session.alignment_diag,
        "basin": session.basin_diag,
        "spectral": session.spectral_diag,
        "obstacle_pdas": pdas_diag,
        "preference": {
            "active": bool(theta_used is not None),
            "theta": theta_used.tolist() if theta_used is not None else None,
            "keep_weight_eff": float(keep_eff),
        },
        "timings_ms": {
            "prepare_ms": float(session.prepare_ms),
            "solve_ms": float(solve_ms),
            "total_ms": float(session.prepare_ms + solve_ms),
        },
    }

    return {
        "world": full_world,
        "alpha": float(alpha),
        "safety": guard,
        "normal_fairing": normal_fairing,
        "phi": session.phi,
        "basin_mask_global": session.active_basin_global,
        "diagnostics": diagnostics,
    }


def propose_session_preference_gallery(
    session: PreparedM6Session,
    memory_cell: Any,
    round_idx: int = 0,
    seed: Optional[int] = 0,
    obstacle_vertices: Optional[np.ndarray] = None,
    obstacle_faces: Optional[np.ndarray] = None,
) -> Dict[str, Any]:
    """Generate 4 disentangled preference cards reusing PreparedM6Session (zero frontend rebuild)."""
    t0 = perf_counter_ns()
    raw_cards = memory_cell.propose_gallery(session.phi, round_idx=round_idx, seed=seed)

    proposals = []
    for idx, item in enumerate(raw_cards):
        cand = solve_from_session(
            session,
            theta_override=item["theta"],
            obstacle_vertices=obstacle_vertices,
            obstacle_faces=obstacle_faces,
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

    gallery_solve_ms = (perf_counter_ns() - t0) / 1e6
    return {
        "phi": session.phi,
        "prepare_ms": float(session.prepare_ms),
        "gallery_solve_ms": float(gallery_solve_ms),
        "proposals": proposals,
    }


def solve_production_m6(
    target_vertices: np.ndarray,
    target_faces: np.ndarray,
    licensed_mask: np.ndarray,
    hard_protected_mask: Optional[np.ndarray] = None,
    ref_vertices: Optional[np.ndarray] = None,
    ref_faces: Optional[np.ndarray] = None,
    mirror_axis: Optional[int] = None,
    mirror_plane_coord: float = 0.0,
    config: Optional[ProductionM6Config] = None,
    preference_memory: Optional[Any] = None,
    theta_override: Optional[np.ndarray] = None,
    obstacle_vertices: Optional[np.ndarray] = None,
    obstacle_faces: Optional[np.ndarray] = None,
    orig_vertex_normals: Optional[np.ndarray] = None,
) -> Dict[str, Any]:
    """One-shot production convenience wrapper (`prepare_m6_session` + `solve_from_session`)."""
    session = prepare_m6_session(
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
    return solve_from_session(
        session,
        preference_memory=preference_memory,
        theta_override=theta_override,
        obstacle_vertices=obstacle_vertices,
        obstacle_faces=obstacle_faces,
        orig_vertex_normals=orig_vertex_normals,
    )
