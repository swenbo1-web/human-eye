"""Phase 5 Experimental Suite: BVH Speedup, Adaptive Basin Critic & Masked Zebra Verifier.

Runs Experiments P, Q, R, and S inside isolated Blender 5.2.1 LTS processes:
  - Exp P: Artec 150k ICP speedup (Phase 3 brute vs MortonBlockBVH vs BlenderBVH)
           + Healthy zero-interference + LeePerrySmith bad-donor robustness
  - Exp Q: FaceCap cross-expression narrow/medium/wide comparison across Phases 1/3/4/5
  - Exp R: Artec 524-face zero-history mirrored contralateral Pareto frontier ablation
  - Exp S: Fengchi V21 <- ARCHIVE_NATIVE + Dual-Layer + Projection-Masked Cross-Scale Zebra
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
from time import perf_counter_ns
from typing import Any, Dict, List

import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from m6_variational_lab.adaptive_basin_critic import (  # noqa: E402
    compute_multiscale_zebra_fracture,
    project_licensed_mask_ortho,
    solve_adaptive_basin_hybrid,
)
from m6_variational_lab.cad_reflex_renderer import (  # noqa: E402
    _jet_rgb,
    compare_optical_amplification,
    compute_mesh_diagnostic_scalars,
    render_quad_diagnostic,
    save_rgba_png,
)
from m6_variational_lab.context_critic import (  # noqa: E402
    compute_zebra_continuity_score,
    solve_critic_gated_hybrid,
)
from m6_variational_lab.cross_topology_transfer import (  # noqa: E402
    align_reference_collar_icp,
    transfer_differential_detail_cross_topology,
)
from m6_variational_lab.dual_layer_solver import (  # noqa: E402
    apply_isolated_custom_normals,
    read_blender_loop_normals_and_vertex_avg,
    solve_protected_normal_fairing,
    verify_dual_layer_cold_reopen,
)
from m6_variational_lab.manifold_solver import (  # noqa: E402
    compute_vertex_normals,
    expand_rings,
    generate_pareto_candidates,
)
from m6_variational_lab.run_breakthrough_suite import (  # noqa: E402
    BLENDER_EXE,
    GALLERY_JSON,
    LEE_GLB,
    WIND_048_INPUT,
    WIND_BLEND,
    _extract_blender_mesh_arrays,
    _score_artec_exact,
)
from m6_variational_lab.run_phase3_experiments import (  # noqa: E402
    WIND_ARCHIVE_NPZ,
    _decimate_object,
)
from m6_variational_lab.run_phase4_experiments import (  # noqa: E402
    _load_artec_context,
    _load_facecap_squint_context,
)
from m6_variational_lab.sparse_variational import build_fast_submesh_context  # noqa: E402
from m6_variational_lab.spatial_accel import fast_align_reference_collar_icp  # noqa: E402

RUN5_DIR = Path(r"D:\HumanEye\runs\M6-VARIATIONAL-MANIFOLD-005")
TMP5_DIR = RUN5_DIR / "tmp"
CFG5_DIR = RUN5_DIR / "blender_cfg"
ART5_DIR = RUN5_DIR / "artifacts"


def run_experiment_p_speed_healthy_and_donors() -> Dict[str, Any]:
    """Exp P: 150k ICP speedup benchmark + Healthy non-interference + Bad-donor robustness."""
    import bpy  # type: ignore

    art = _load_artec_context()
    ctx_a = build_fast_submesh_context(art["baseline_mm"], art["faces"], art["allowed"], art["hard_union"])
    collar_pts = art["baseline_mm"][ctx_a.sub_vertex_ids[ctx_a.boundary_local_mask]].astype(np.float64)

    # P0: Brute-force Phase 3 ICP vs MortonBlockBVH vs BlenderBVH on 150k Artec mirrored eye
    icp_bf = align_reference_collar_icp(
        collar_pts, art["baseline_mm"], art["faces"], mirror_axis=0, mirror_plane_coord=0.0, crop_pad_factor=0.65
    )
    icp_np = fast_align_reference_collar_icp(
        collar_pts,
        art["baseline_mm"],
        art["faces"],
        mirror_axis=0,
        mirror_plane_coord=0.0,
        crop_pad_factor=0.65,
        backend="numpy",
    )
    icp_bv = fast_align_reference_collar_icp(
        collar_pts,
        art["baseline_mm"],
        art["faces"],
        mirror_axis=0,
        mirror_plane_coord=0.0,
        crop_pad_factor=0.65,
        backend="blender",
    )

    p0_speed = {
        "collar_points": int(len(collar_pts)),
        "cropped_faces": int(len(icp_bv["ref_aligned_faces"])),
        "phase3_bruteforce_ms": float(icp_bf["align_ms"]),
        "phase3_collar_rms_mm": float(icp_bf["collar_rms"]),
        "phase5_numpy_morton_bvh_ms": float(icp_np["align_ms"]),
        "phase5_numpy_collar_rms_mm": float(icp_np["collar_rms"]),
        "phase5_numpy_speedup": float(icp_bf["align_ms"] / max(icp_np["align_ms"], 1e-6)),
        "phase5_blender_bvh_ms": float(icp_bv["align_ms"]),
        "phase5_blender_collar_rms_mm": float(icp_bv["collar_rms"]),
        "phase5_blender_speedup": float(icp_bf["align_ms"] / max(icp_bv["align_ms"], 1e-6)),
        "rms_diff_numpy_vs_bf": float(abs(icp_np["collar_rms"] - icp_bf["collar_rms"])),
        "rms_diff_blender_vs_bf": float(abs(icp_bv["collar_rms"] - icp_bf["collar_rms"])),
    }

    # P1: Healthy Non-Interference (FaceCap Squint & Artec original_mm)
    fc_w, fc_f, fc_rw, fc_rf, fc_lic, fc_hard, _, _, _ = _load_facecap_squint_context()
    p3_fc = transfer_differential_detail_cross_topology(
        fc_w, fc_f, fc_rw, fc_rf, fc_lic, fc_hard, fold_increase_max_deg=12.0, run_icp=True
    )
    p4_fc = solve_critic_gated_hybrid(
        fc_w, fc_f, fc_lic, fc_hard, ref_vertices=fc_rw, ref_faces=fc_rf, fold_increase_max_deg=12.0, run_icp=True
    )
    p5_fc = solve_adaptive_basin_hybrid(
        fc_w, fc_f, fc_lic, fc_hard, ref_vertices=fc_rw, ref_faces=fc_rf, fold_increase_max_deg=12.0, run_icp=True
    )
    fc_rms3 = float(np.sqrt(np.mean(np.sum((p3_fc["world"][fc_lic] - fc_w[fc_lic]) ** 2, axis=1))))
    fc_rms4 = float(np.sqrt(np.mean(np.sum((p4_fc["world"][fc_lic] - fc_w[fc_lic]) ** 2, axis=1))))
    fc_rms5 = float(np.sqrt(np.mean(np.sum((p5_fc["world"][fc_lic] - fc_w[fc_lic]) ** 2, axis=1))))

    p3_art = transfer_differential_detail_cross_topology(
        art["original_mm"],
        art["faces"],
        art["original_mm"],
        art["faces"],
        art["allowed"],
        art["hard_union"],
        mirror_axis=0,
        mirror_plane_coord=0.0,
        fold_increase_max_deg=art["fold_limit"],
        run_icp=True,
        crop_pad_factor=0.65,
    )
    p4_art = solve_critic_gated_hybrid(
        art["original_mm"],
        art["faces"],
        art["allowed"],
        art["hard_union"],
        ref_vertices=art["original_mm"],
        ref_faces=art["faces"],
        mirror_axis=0,
        mirror_plane_coord=0.0,
        fold_increase_max_deg=art["fold_limit"],
        run_icp=True,
        crop_pad_factor=0.65,
    )
    p5_art = solve_adaptive_basin_hybrid(
        art["original_mm"],
        art["faces"],
        art["allowed"],
        art["hard_union"],
        ref_vertices=art["original_mm"],
        ref_faces=art["faces"],
        mirror_axis=0,
        mirror_plane_coord=0.0,
        fold_increase_max_deg=art["fold_limit"],
        run_icp=True,
        crop_pad_factor=0.65,
    )
    art_d3 = np.linalg.norm(p3_art["world"][art["allowed"]] - art["original_mm"][art["allowed"]], axis=1)
    art_d4 = np.linalg.norm(p4_art["world"][art["allowed"]] - art["original_mm"][art["allowed"]], axis=1)
    art_d5 = np.linalg.norm(p5_art["world"][art["allowed"]] - art["original_mm"][art["allowed"]], axis=1)
    art_rms3 = float(np.sqrt(np.mean(art_d3 ** 2)))
    art_rms4 = float(np.sqrt(np.mean(art_d4 ** 2)))
    art_rms5 = float(np.sqrt(np.mean(art_d5 ** 2)))

    p1_healthy = {
        "facecap_healthy_squint": {
            "phase3_drift_rms": fc_rms3,
            "phase4_drift_rms": fc_rms4,
            "phase5_drift_rms": fc_rms5,
            "phase5_drift_peak": float(np.max(np.linalg.norm(p5_fc["world"][fc_lic] - fc_w[fc_lic], axis=1))),
            "phase5_rms_reduction_vs_p3_pct": 100.0 * (fc_rms3 - fc_rms5) / max(fc_rms3, 1e-12),
            "anomaly_critic": p5_fc["anomaly_critic"],
            "trust_critic": p5_fc["trust_critic"],
            "recommended_mode": p5_fc["recommended_mode"],
            "hard_drift": float(np.max(np.linalg.norm(p5_fc["world"][fc_hard] - fc_w[fc_hard], axis=1))),
        },
        "artec_healthy_original": {
            "phase3_drift_rms_mm": art_rms3,
            "phase4_drift_rms_mm": art_rms4,
            "phase5_drift_rms_mm": art_rms5,
            "phase5_drift_peak_mm": float(art_d5.max()),
            "phase5_rms_reduction_vs_p3_pct": 100.0 * (art_rms3 - art_rms5) / max(art_rms3, 1e-12),
            "anomaly_critic": p5_art["anomaly_critic"],
            "trust_critic": p5_art["trust_critic"],
            "recommended_mode": p5_art["recommended_mode"],
            "hard_drift_mm": float(
                np.max(np.linalg.norm(p5_art["world"][art["hard_union"]] - art["original_mm"][art["hard_union"]], axis=1))
            ),
        },
    }

    # P2: LeePerrySmith decimated & corrupted donors
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(LEE_GLB))
    obj = bpy.data.objects["LeePerrySmith"]
    healthy_w, faces = _extract_blender_mesh_arrays(obj)
    ref55_w, ref55_f = _decimate_object(obj, ratio=0.55, apply_rigid=True)
    ref25_w, ref25_f = _decimate_object(obj, ratio=0.25, apply_rigid=True)
    rng = np.random.default_rng(123)
    ref25_noisy_w = ref25_w + rng.normal(0.0, 0.04, size=ref25_w.shape)

    vn = compute_vertex_normals(healthy_w, faces)
    front_lee = (
        (vn[:, 1] < -0.55)
        & (healthy_w[:, 0] > 0.35)
        & (healthy_w[:, 0] < 1.8)
        & (healthy_w[:, 2] > -0.6)
        & (healthy_w[:, 2] < 0.5)
    )
    cand = np.flatnonzero(front_lee)
    anchor = cand[int(np.argmin(np.linalg.norm(healthy_w[cand] - np.array([0.95, -2.2, 0.05]), axis=1)))]
    anchor_pos = healthy_w[anchor]
    patch_radius = 1.15
    dist = np.linalg.norm(healthy_w - anchor_pos, axis=1)
    licensed = (dist <= patch_radius) & (np.dot(vn, vn[anchor]) > 0.35)
    outer_ring, _ = expand_rings(licensed, faces, rings=1)
    hard = (outer_ring & ~licensed) | (licensed & (healthy_w[:, 2] > anchor_pos[2] + 0.60 * patch_radius))
    licensed &= ~hard
    vn_avg = np.mean(vn[licensed], axis=0)
    vn_avg /= max(float(np.linalg.norm(vn_avg)), 1e-12)
    patch_diam = 2.0 * patch_radius

    p2_rows: List[Dict[str, Any]] = []
    for donor_tag, rw, rf in (
        ("decimated_055_rigid", ref55_w, ref55_f),
        ("corrupted_025_noise004", ref25_noisy_w, ref25_f),
    ):
        for sname, sigma, depth in (
            ("narrow_dent", 0.25 * patch_radius, 0.06 * patch_diam),
            ("medium_dent", 0.48 * patch_radius, 0.08 * patch_diam),
            ("wide_dent", 0.75 * patch_radius, 0.09 * patch_diam),
        ):
            dented = healthy_w.copy()
            dented += np.where(licensed, -depth * np.exp(-0.5 * (dist / sigma) ** 2), 0.0)[:, None] * vn_avg[None, :]
            rms_before = float(np.sqrt(np.mean(np.sum((dented[licensed] - healthy_w[licensed]) ** 2, axis=1))))

            p1 = generate_pareto_candidates(dented, faces, licensed, hard, fold_increase_max_deg=12.0, use_anomaly_gating=False)
            rms_p1 = float(np.sqrt(np.mean(np.sum((p1["candidates"]["C0_fair"]["world"][licensed] - healthy_w[licensed]) ** 2, axis=1))))

            p3 = transfer_differential_detail_cross_topology(
                dented, faces, rw, rf, licensed, hard, fold_increase_max_deg=12.0, run_icp=True
            )
            rms_p3 = float(np.sqrt(np.mean(np.sum((p3["world"][licensed] - healthy_w[licensed]) ** 2, axis=1))))

            p4 = solve_critic_gated_hybrid(
                dented, faces, licensed, hard, ref_vertices=rw, ref_faces=rf, fold_increase_max_deg=12.0, run_icp=True
            )
            rms_p4 = float(np.sqrt(np.mean(np.sum((p4["world"][licensed] - healthy_w[licensed]) ** 2, axis=1))))

            p5 = solve_adaptive_basin_hybrid(
                dented, faces, licensed, hard, ref_vertices=rw, ref_faces=rf, fold_increase_max_deg=12.0, run_icp=True
            )
            rms_p5 = float(np.sqrt(np.mean(np.sum((p5["world"][licensed] - healthy_w[licensed]) ** 2, axis=1))))

            p2_rows.append(
                {
                    "donor": donor_tag,
                    "condition": sname,
                    "rms_before": rms_before,
                    "phase1_zero_ref_pct": 100.0 * (rms_before - rms_p1) / max(rms_before, 1e-12),
                    "phase3_uncond_pct": 100.0 * (rms_before - rms_p3) / max(rms_before, 1e-12),
                    "phase4_hybrid_pct": 100.0 * (rms_before - rms_p4) / max(rms_before, 1e-12),
                    "phase5_adaptive_pct": 100.0 * (rms_before - rms_p5) / max(rms_before, 1e-12),
                    "g_global": p5["trust_critic"]["g_global"],
                    "prior_verified_used": p5["anomaly_critic"]["prior_verified_used"],
                    "p90_anomaly": p5["anomaly_critic"]["p90_anomaly"],
                    "basin_mean": p5["anomaly_critic"]["basin_mean"],
                    "recommended_mode": p5["recommended_mode"],
                    "hard_drift": float(np.max(np.linalg.norm(p5["world"][hard] - dented[hard], axis=1))),
                    "total_ms": p5["total_ms"],
                }
            )

    return {
        "P0_icp_speedup_artec": p0_speed,
        "P1_healthy_non_interference": p1_healthy,
        "P2_lee_decimated_and_corrupted": p2_rows,
    }


def run_experiment_q_facecap_adaptive() -> Dict[str, Any]:
    """Exp Q: FaceCap cross-expression narrow/medium/wide comparison across Phases 1/3/4/5."""
    healthy_expr_w, faces, ref_w, ref_f, licensed, hard, vn, dist, patch_radius = _load_facecap_squint_context()
    vn_avg = np.mean(vn[licensed], axis=0)
    vn_avg /= max(float(np.linalg.norm(vn_avg)), 1e-12)
    patch_diam = 2.0 * patch_radius

    rows: List[Dict[str, Any]] = []
    for sname, sigma, depth in (
        ("narrow_dent", 0.25 * patch_radius, 0.06 * patch_diam),
        ("medium_dent", 0.48 * patch_radius, 0.08 * patch_diam),
        ("wide_dent", 0.75 * patch_radius, 0.09 * patch_diam),
    ):
        dented = healthy_expr_w.copy()
        dented += np.where(licensed, -depth * np.exp(-0.5 * (dist / sigma) ** 2), 0.0)[:, None] * vn_avg[None, :]
        rms_before = float(np.sqrt(np.mean(np.sum((dented[licensed] - healthy_expr_w[licensed]) ** 2, axis=1))))

        p1 = generate_pareto_candidates(dented, faces, licensed, hard, fold_increase_max_deg=12.0, use_anomaly_gating=False)
        rms_p1 = float(np.sqrt(np.mean(np.sum((p1["candidates"]["C0_fair"]["world"][licensed] - healthy_expr_w[licensed]) ** 2, axis=1))))

        p3 = transfer_differential_detail_cross_topology(
            dented, faces, ref_w, ref_f, licensed, hard, fold_increase_max_deg=12.0, run_icp=True
        )
        rms_p3 = float(np.sqrt(np.mean(np.sum((p3["world"][licensed] - healthy_expr_w[licensed]) ** 2, axis=1))))

        p4 = solve_critic_gated_hybrid(
            dented, faces, licensed, hard, ref_vertices=ref_w, ref_faces=ref_f, fold_increase_max_deg=12.0, run_icp=True
        )
        rms_p4 = float(np.sqrt(np.mean(np.sum((p4["world"][licensed] - healthy_expr_w[licensed]) ** 2, axis=1))))

        p5 = solve_adaptive_basin_hybrid(
            dented, faces, licensed, hard, ref_vertices=ref_w, ref_faces=ref_f, fold_increase_max_deg=12.0, run_icp=True
        )
        rms_p5 = float(np.sqrt(np.mean(np.sum((p5["world"][licensed] - healthy_expr_w[licensed]) ** 2, axis=1))))

        rows.append(
            {
                "condition": sname,
                "rms_before": rms_before,
                "phase1_zero_ref_pct": 100.0 * (rms_before - rms_p1) / max(rms_before, 1e-12),
                "phase3_uncond_pct": 100.0 * (rms_before - rms_p3) / max(rms_before, 1e-12),
                "phase4_hybrid_pct": 100.0 * (rms_before - rms_p4) / max(rms_before, 1e-12),
                "phase5_adaptive_pct": 100.0 * (rms_before - rms_p5) / max(rms_before, 1e-12),
                "g_global": p5["trust_critic"]["g_global"],
                "prior_verified_used": p5["anomaly_critic"]["prior_verified_used"],
                "mean_anomaly": p5["anomaly_critic"]["mean_anomaly"],
                "p90_anomaly": p5["anomaly_critic"]["p90_anomaly"],
                "basin_mean": p5["anomaly_critic"]["basin_mean"],
                "recommended_mode": p5["recommended_mode"],
                "hard_drift": float(np.max(np.linalg.norm(p5["world"][hard] - dented[hard], axis=1))),
                "total_ms": p5["total_ms"],
            }
        )
    return {"cases": rows}


def run_experiment_r_artec_pareto_ablation() -> Dict[str, Any]:
    """Exp R: Artec 524-face zero-history mirrored contralateral Pareto frontier ablation."""
    art = _load_artec_context()

    def _score(w: np.ndarray) -> Dict[str, Any]:
        return _score_artec_exact(
            w,
            art["baseline_mm"],
            art["original_mm"],
            art["faces"],
            art["direction"],
            art["allowed"],
            art["damaged"],
            art["hard_dict"],
            art["patch"],
            art["tol_mm"],
            art["fold_limit"],
        )

    p3 = transfer_differential_detail_cross_topology(
        art["baseline_mm"],
        art["faces"],
        art["baseline_mm"],
        art["faces"],
        art["allowed"],
        art["hard_union"],
        mirror_axis=0,
        mirror_plane_coord=0.0,
        fold_increase_max_deg=art["fold_limit"],
        run_icp=True,
        crop_pad_factor=0.65,
    )
    p4 = solve_critic_gated_hybrid(
        art["baseline_mm"],
        art["faces"],
        art["allowed"],
        art["hard_union"],
        ref_vertices=art["baseline_mm"],
        ref_faces=art["faces"],
        mirror_axis=0,
        mirror_plane_coord=0.0,
        keep_weight=8.0,
        fold_increase_max_deg=art["fold_limit"],
        run_icp=True,
        crop_pad_factor=0.65,
    )

    configs = [
        ("global_clamp_dil0_kw8", False, 0, 8.0),
        ("local_damp_dil0_kw8", True, 0, 8.0),
        ("local_damp_dil2_kw8", True, 2, 8.0),
        ("local_damp_dil2_kw4", True, 2, 4.0),
        ("local_damp_dil0_kw16", True, 0, 16.0),
    ]
    ablations: Dict[str, Any] = {}
    for tag, use_damp, dil, kw in configs:
        res = solve_adaptive_basin_hybrid(
            art["baseline_mm"],
            art["faces"],
            art["allowed"],
            art["hard_union"],
            ref_vertices=art["baseline_mm"],
            ref_faces=art["faces"],
            mirror_axis=0,
            mirror_plane_coord=0.0,
            keep_weight=kw,
            dilation_rings=dil,
            use_local_fold_damping=use_damp,
            fold_increase_max_deg=art["fold_limit"],
            run_icp=True,
            crop_pad_factor=0.65,
        )
        ablations[tag] = {
            "alpha": res["alpha"],
            "align_ms": res["align_ms"],
            "total_ms": res["total_ms"],
            "anomaly_critic": res["anomaly_critic"],
            "trust_critic": res["trust_critic"],
            "recommended_mode": res["recommended_mode"],
            "score": _score(res["world"]),
        }

    return {
        "phase3_uncond_contralateral": {"total_ms": p3["total_ms"], "alpha": p3["alpha"], "score": _score(p3["world"])},
        "phase4_default": {"total_ms": p4["total_ms"], "alpha": p4["alpha"], "score": _score(p4["world"])},
        "phase5_default": ablations["local_damp_dil2_kw8"],
        "phase5_ablations": ablations,
    }


def _overlay_mask_contour(rgb_255: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Draw 1-2px green contour of projected licensed mask onto an RGB [0,255] image."""
    out = rgb_255.copy()
    h, w = mask.shape
    eroded = mask.copy()
    eroded[1 : h - 1, 1 : w - 1] &= (
        mask[0 : h - 2, 1 : w - 1]
        & mask[2:h, 1 : w - 1]
        & mask[1 : h - 1, 0 : w - 2]
        & mask[1 : h - 1, 2:w]
    )
    eroded[0, :] = False
    eroded[-1, :] = False
    eroded[:, 0] = False
    eroded[:, -1] = False
    contour = mask & (~eroded)
    out[contour, 0] = 0.0
    out[contour, 1] = 230.0
    out[contour, 2] = 95.0
    return out


def _render_fracture_overlay(zebra_255: np.ndarray, fracture_map: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Composite masked cross-scale Zebra fracture heatmap over dimmed Zebra background."""
    bg = zebra_255 * 0.35
    heat = (_jet_rgb(np.clip(fracture_map.ravel() / 0.80, 0.0, 1.0))[:, :3] * 255.0).reshape(zebra_255.shape)
    out = np.where(mask[:, :, None], 0.25 * bg + 0.75 * heat, bg)
    return _overlay_mask_contour(out, mask)


def run_experiment_s_fengchi_masked_zebra() -> Dict[str, Any]:
    """Exp S: Fengchi V21 <- ARCHIVE_NATIVE + Dual-Layer + Projection-Masked Multiscale Zebra Critic."""
    import bpy  # type: ignore

    inp048 = json.loads(WIND_048_INPUT.read_bytes())
    gallery = json.loads(GALLERY_JSON.read_bytes())
    wind_src = gallery["cases"]["wind"]["sources"]["current"]
    obj_name = inp048["registration"]["object_name"]
    skin_slots = set(wind_src["skin_material_slots"])
    right_near = wind_src["views"]["right_near"]

    with np.load(WIND_ARCHIVE_NPZ, allow_pickle=False) as arch:
        arch_world_mm = arch["world"].astype(np.float64) * 1000.0
        arch_tris = arch["triangles"].astype(np.int64)

    bpy.ops.wm.open_mainfile(filepath=str(WIND_BLEND))
    obj = bpy.data.objects[obj_name]
    mesh = obj.data
    mesh.calc_loop_triangles()

    n_v = len(mesh.vertices)
    local_co = np.empty(n_v * 3, dtype=np.float32)
    mesh.vertices.foreach_get("co", local_co)
    local_co = local_co.reshape((n_v, 3)).astype(np.float64)
    mw = np.asarray(obj.matrix_world, dtype=np.float64)
    world_mm = ((local_co @ mw[:3, :3].T) + mw[:3, 3]) * 1000.0

    n_tris = len(mesh.loop_triangles)
    faces = np.empty(n_tris * 3, dtype=np.int32)
    mesh.loop_triangles.foreach_get("vertices", faces)
    faces = faces.reshape((n_tris, 3)).astype(np.int64)

    poly_mats = np.empty(len(mesh.polygons), dtype=np.int32)
    mesh.polygons.foreach_get("material_index", poly_mats)
    tri_poly = np.empty(n_tris, dtype=np.int32)
    mesh.loop_triangles.foreach_get("polygon_index", tri_poly)
    skin_tri_mask = np.isin(poly_mats[tri_poly], list(skin_slots))
    skin_verts = np.zeros(n_v, dtype=bool)
    skin_verts[faces[skin_tri_mask].ravel()] = True

    pt_mm = np.asarray(inp048["registration"]["point_world"], dtype=np.float64) * 1000.0
    dist_mm = np.linalg.norm(world_mm - pt_mm, axis=1)
    hard_dict = {k: np.isin(np.arange(n_v), idx) for k, idx in inp048["registration"]["hard_regions"].items()}
    hard_union = np.zeros(n_v, dtype=bool)
    for m in hard_dict.values():
        hard_union |= m
    licensed = skin_verts & (dist_mm <= 12.5) & ~hard_union

    orig_loop_n, orig_vn, orig_raw_custom, orig_sharp_e = read_blender_loop_normals_and_vertex_avg(obj)

    p3_res = transfer_differential_detail_cross_topology(
        world_mm,
        faces,
        arch_world_mm,
        arch_tris,
        licensed,
        hard_union,
        fold_increase_max_deg=8.0,
        run_icp=True,
        crop_pad_factor=0.90,
    )
    p3_norm = solve_protected_normal_fairing(p3_res["world"], faces, orig_vn, licensed, hard_union, geom_weight=2.0)

    p5_res = solve_adaptive_basin_hybrid(
        world_mm,
        faces,
        licensed,
        hard_union,
        ref_vertices=arch_world_mm,
        ref_faces=arch_tris,
        fold_increase_max_deg=8.0,
        run_icp=True,
        crop_pad_factor=0.90,
    )
    p5_norm = solve_protected_normal_fairing(p5_res["world"], faces, orig_vn, licensed, hard_union, geom_weight=2.0)

    def _eval_and_render(
        tag: str,
        target_w_mm: np.ndarray | None,
        target_vn: np.ndarray | None,
        movable_mask: np.ndarray,
    ) -> Dict[str, Any]:
        bpy.ops.wm.open_mainfile(filepath=str(WIND_BLEND))
        o = bpy.data.objects[obj_name]
        sk_name = None
        if target_w_mm is not None:
            if o.data.shape_keys is None:
                o.shape_key_add(name="Basis", from_mix=False)
            sk_name = f"Human Eye · {tag}"
            kb = o.shape_key_add(name=sk_name, from_mix=False)
            mw_inv = np.asarray(o.matrix_world.inverted(), dtype=np.float64)
            target_m = target_w_mm / 1000.0
            local_t = (target_m @ mw_inv[:3, :3].T) + mw_inv[:3, 3]
            kb.data.foreach_set("co", local_t.astype(np.float32).ravel())
            kb.value = 1.0
            bpy.context.view_layer.update()
        if target_vn is not None:
            apply_isolated_custom_normals(o, target_vn, movable_mask, orig_loop_n, orig_raw_custom, orig_sharp_e)
        out_b = TMP5_DIR / f"fengchi_{tag}.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(out_b))

        reopen_check = None
        if target_w_mm is not None or target_vn is not None:
            reopen_check = verify_dual_layer_cold_reopen(
                out_b,
                obj_name,
                orig_raw_custom,
                orig_loop_n,
                movable_mask,
                BLENDER_EXE,
                TMP5_DIR,
                CFG5_DIR,
                shape_key_name=sk_name,
            )

        bpy.ops.wm.open_mainfile(filepath=str(out_b))
        o2 = bpy.data.objects[obj_name]
        if o2.data.shape_keys is not None:
            for kb in o2.data.shape_keys.key_blocks:
                if kb.name != "Basis":
                    kb.value = 1.0
            bpy.context.view_layer.update()
        diag = compute_mesh_diagnostic_scalars(o2)
        quad_tmp = TMP5_DIR / f"quad_{tag}.png"
        p_stats = render_quad_diagnostic(
            o2,
            right_near["world_camera"],
            right_near["scale"],
            quad_tmp,
            TMP5_DIR,
            panel_size=512,
            stripe_freq=22.0,
            roi_box_full=(320, 320, 1120, 1120),
            full_res=1440,
        )
        cur_w_m = (target_w_mm if target_w_mm is not None else world_mm) / 1000.0
        mask_2d = project_licensed_mask_ortho(
            cur_w_m,
            faces,
            licensed,
            right_near["world_camera"],
            right_near["scale"],
            panel_size=512,
            dilate_px=4,
        )
        roi_box = tuple(p_stats["roi_pixel_box_panel"])
        zebra_arr = p_stats["panel_arrays"]["zebra"]
        global_zebra = compute_zebra_continuity_score(zebra_arr, roi_box=roi_box)
        masked_fracture = compute_multiscale_zebra_fracture(zebra_arr, mask_2d=mask_2d)

        div_lic = diag["normal_div_deg"][licensed]
        return {
            "panels": p_stats,
            "mask_2d": mask_2d,
            "zebra_global_legacy": global_zebra,
            "zebra_masked_fracture": {
                "fracture_mean": masked_fracture["fracture_mean"],
                "fracture_p90": masked_fracture["fracture_p90"],
                "break_ratio_gt20deg": masked_fracture["break_ratio_gt20deg"],
                "mask_active_pixels": masked_fracture["mask_active_pixels"],
                "mask_total_pixels": int(np.count_nonzero(mask_2d)),
            },
            "fracture_map": masked_fracture["fracture_map"],
            "normal_div_max_deg": float(div_lic.max()),
            "normal_div_median_deg": float(np.median(div_lic)),
            "normal_div_gt_3deg": int(np.count_nonzero(div_lic > 3.0)),
            "cold_reopen": reopen_check,
        }

    arm0 = _eval_and_render("Arm0_Original", None, None, p3_norm["movable_mask"])
    arm1 = _eval_and_render("Arm1_Naive_Archive", p3_res["naive_shrinkwrap_world"], None, p3_norm["movable_mask"])
    arm2 = _eval_and_render("Arm2_Phase3_DualLayer", p3_res["world"], p3_norm["vertex_normals"], p3_norm["movable_mask"])
    arm3 = _eval_and_render(
        "Arm3_Phase5_AdaptiveBasin_DualLayer",
        p5_res["world"],
        p5_norm["vertex_normals"],
        p5_norm["movable_mask"],
    )

    row_nat = np.concatenate([arm["panels"]["panel_arrays"]["native"] for arm in (arm0, arm1, arm2, arm3)], axis=1)
    row_zeb = np.concatenate(
        [_overlay_mask_contour(arm["panels"]["panel_arrays"]["zebra"], arm["mask_2d"]) for arm in (arm0, arm1, arm2, arm3)],
        axis=1,
    )
    row_frac = np.concatenate(
        [_render_fracture_overlay(arm["panels"]["panel_arrays"]["zebra"], arm["fracture_map"], arm["mask_2d"]) for arm in (arm0, arm1, arm2, arm3)],
        axis=1,
    )
    grid = np.concatenate([row_nat, row_zeb, row_frac], axis=0) / 255.0
    comp_png = ART5_DIR / "fengchi_phase5_zebra_mask_ablation.png"
    save_rgba_png(grid, comp_png)

    roi = tuple(arm0["panels"]["roi_pixel_box_panel"])
    disp_p5 = np.linalg.norm(p5_res["world"] - world_mm, axis=1)

    def _summarize_arm(arm: Dict[str, Any], include_opt: bool = True) -> Dict[str, Any]:
        d: Dict[str, Any] = {
            "zebra_masked_fracture": arm["zebra_masked_fracture"],
            "zebra_global_legacy": arm["zebra_global_legacy"],
            "normal_div_median_deg": arm["normal_div_median_deg"],
            "normal_div_max_deg": arm["normal_div_max_deg"],
            "normal_div_gt_3deg": arm["normal_div_gt_3deg"],
            "cold_reopen": arm["cold_reopen"],
        }
        if include_opt:
            d["optical_diff_vs_arm0"] = compare_optical_amplification(
                arm0["panels"]["panel_arrays"], arm["panels"]["panel_arrays"], roi
            )
        return d

    return {
        "target_vertices": n_v,
        "archive_vertices": len(arch_world_mm),
        "licensed_count": int(licensed.sum()),
        "phase5_peak_mm": float(disp_p5.max()),
        "phase5_dose_sum_mm": float(disp_p5.sum()),
        "phase5_alpha": p5_res["alpha"],
        "phase5_anomaly_critic": p5_res["anomaly_critic"],
        "phase5_trust_critic": p5_res["trust_critic"],
        "phase5_recommended_mode": p5_res["recommended_mode"],
        "phase5_total_ms": p5_res["total_ms"],
        "phase5_hard_moves": {
            k: int(np.count_nonzero(disp_p5[np.isin(np.arange(n_v), idx)] > 0.0))
            for k, idx in inp048["registration"]["hard_regions"].items()
        },
        "arms": {
            "Arm0_Original": _summarize_arm(arm0, include_opt=False),
            "Arm1_Naive_Archive": _summarize_arm(arm1),
            "Arm2_Phase3_DualLayer": _summarize_arm(arm2),
            "Arm3_Phase5_AdaptiveBasin_DualLayer": _summarize_arm(arm3),
        },
        "comparison_image": str(comp_png),
    }


def main() -> None:
    RUN5_DIR.mkdir(parents=True, exist_ok=True)
    TMP5_DIR.mkdir(parents=True, exist_ok=True)
    CFG5_DIR.mkdir(parents=True, exist_ok=True)
    ART5_DIR.mkdir(parents=True, exist_ok=True)

    t0 = perf_counter_ns()
    exp_p = run_experiment_p_speed_healthy_and_donors()
    exp_q = run_experiment_q_facecap_adaptive()
    exp_r = run_experiment_r_artec_pareto_ablation()
    exp_s = run_experiment_s_fengchi_masked_zebra()

    results = {
        "experiment_p_speed_healthy_and_donors": exp_p,
        "experiment_q_facecap_adaptive": exp_q,
        "experiment_r_artec_pareto_ablation": exp_r,
        "experiment_s_fengchi_masked_zebra": exp_s,
        "total_phase5_wall_s": (perf_counter_ns() - t0) / 1e9,
    }
    out_repo = REPO_ROOT / "m6_variational_lab" / "PHASE5_RESULTS.json"
    out_art = ART5_DIR / "PHASE5_RESULTS.json"
    txt = json.dumps(results, ensure_ascii=False, indent=2) + "\n"
    out_repo.write_text(txt, encoding="utf-8")
    out_art.write_text(txt, encoding="utf-8")
    print("PHASE5_DONE_JSON:", str(out_repo))


if __name__ == "__main__":
    main()
