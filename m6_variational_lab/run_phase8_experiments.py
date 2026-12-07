"""Phase 8 Experimental Suite (M6-VARIATIONAL-MANIFOLD-008):
Runs isolated Blender 5.2.1 LTS benchmarks comparing Phase 5 baseline vs Phase 8
(Cavity-Filtered SE(3) + RBF Collar ICP, Multi-Scale DoS + Slope-Stopping Hard-Clamped
Active Basin, and Wiener Spectral Macro-Micro Donor Decoupling):
  - Exp X1: Healthy Zero-Interference + LeePerrySmith Decimated/Corrupted Donors
  - Exp X2: FaceCap Cross-Expression Squint Preservation
  - Exp Y1: Artec Real Scan Zero-History Contralateral Repair
  - Exp Y2: Deep-Fold Stress Guard & Fengchi V21 Dual-Layer Cold-Reopen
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

from m6_variational_lab.adaptive_basin_critic import solve_adaptive_basin_hybrid  # noqa: E402
from m6_variational_lab.cad_reflex_renderer import compute_mesh_diagnostic_scalars  # noqa: E402
from m6_variational_lab.clamped_basin_solver import solve_clamped_basin_spectral_hybrid  # noqa: E402
from m6_variational_lab.dual_layer_solver import (  # noqa: E402
    apply_isolated_custom_normals,
    read_blender_loop_normals_and_vertex_avg,
    solve_protected_normal_fairing,
    verify_dual_layer_cold_reopen,
)
from m6_variational_lab.manifold_solver import compute_vertex_normals, expand_rings  # noqa: E402
from m6_variational_lab.run_breakthrough_suite import (  # noqa: E402
    BLENDER_EXE,
    GALLERY_JSON,
    LEE_GLB,
    WIND_048_INPUT,
    WIND_BLEND,
    _extract_blender_mesh_arrays,
    _score_artec_exact,
)
from m6_variational_lab.run_phase3_experiments import WIND_ARCHIVE_NPZ, _decimate_object  # noqa: E402
from m6_variational_lab.run_phase4_experiments import (  # noqa: E402
    _load_artec_context,
    _load_facecap_squint_context,
)

RUN8_DIR = Path(r"D:\HumanEye\runs\M6-VARIATIONAL-MANIFOLD-008")
TMP8_DIR = RUN8_DIR / "tmp"
CFG8_DIR = RUN8_DIR / "blender_cfg"
OUT_JSON = REPO_ROOT / "m6_variational_lab" / "PHASE8_RESULTS.json"


def run_exp_x1_healthy_and_lee() -> Dict[str, Any]:
    """Exp X1: Healthy zero-interference + LeePerrySmith decimated/corrupted donor robustness."""
    import bpy  # type: ignore

    # X1a: Healthy Non-Interference
    fc_w, fc_f, fc_ref_w, fc_ref_f, fc_lic, fc_hard, _, _, _ = _load_facecap_squint_context()
    p5_fc = solve_adaptive_basin_hybrid(
        fc_w, fc_f, fc_lic, fc_hard, ref_vertices=fc_ref_w, ref_faces=fc_ref_f, fold_increase_max_deg=12.0, run_icp=True
    )
    p8_fc = solve_clamped_basin_spectral_hybrid(
        fc_w, fc_f, fc_lic, fc_hard, ref_vertices=fc_ref_w, ref_faces=fc_ref_f, fold_increase_max_deg=12.0
    )

    art = _load_artec_context()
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
    p8_art = solve_clamped_basin_spectral_hybrid(
        art["original_mm"],
        art["faces"],
        art["allowed"],
        art["hard_union"],
        ref_vertices=art["original_mm"],
        ref_faces=art["faces"],
        mirror_axis=0,
        mirror_plane_coord=0.0,
        fold_increase_max_deg=art["fold_limit"],
    )

    x1a_healthy = {
        "facecap_healthy_squint": {
            "phase5_drift_rms": float(np.sqrt(np.mean(np.sum((p5_fc["world"][fc_lic] - fc_w[fc_lic]) ** 2, axis=1)))),
            "phase5_drift_peak": float(np.max(np.linalg.norm(p5_fc["world"][fc_lic] - fc_w[fc_lic], axis=1))),
            "phase8_drift_rms": float(np.sqrt(np.mean(np.sum((p8_fc["world"][fc_lic] - fc_w[fc_lic]) ** 2, axis=1)))),
            "phase8_drift_peak": float(np.max(np.linalg.norm(p8_fc["world"][fc_lic] - fc_w[fc_lic], axis=1))),
            "phase8_n_basin": int(p8_fc["n_basin"]),
            "phase8_dos_max": float(p8_fc["dos_max"]),
            "phase8_anomaly_max": float(p8_fc["anomaly_max"]),
            "phase8_mode": p8_fc["recommended_mode"],
            "hard_drift": float(np.max(np.linalg.norm(p8_fc["world"][fc_hard] - fc_w[fc_hard], axis=1))),
        },
        "artec_healthy_original": {
            "phase5_drift_rms_mm": float(np.sqrt(np.mean(np.sum((p5_art["world"][art["allowed"]] - art["original_mm"][art["allowed"]]) ** 2, axis=1)))),
            "phase5_drift_peak_mm": float(np.max(np.linalg.norm(p5_art["world"][art["allowed"]] - art["original_mm"][art["allowed"]], axis=1))),
            "phase8_drift_rms_mm": float(np.sqrt(np.mean(np.sum((p8_art["world"][art["allowed"]] - art["original_mm"][art["allowed"]]) ** 2, axis=1)))),
            "phase8_drift_peak_mm": float(np.max(np.linalg.norm(p8_art["world"][art["allowed"]] - art["original_mm"][art["allowed"]], axis=1))),
            "phase8_n_basin": int(p8_art["n_basin"]),
            "phase8_dos_max": float(p8_art["dos_max"]),
            "phase8_anomaly_max": float(p8_art["anomaly_max"]),
            "phase8_mode": p8_art["recommended_mode"],
            "hard_drift_mm": float(np.max(np.linalg.norm(p8_art["world"][art["hard_union"]] - art["original_mm"][art["hard_union"]], axis=1))),
        },
    }

    # X1b: LeePerrySmith Decimated / Corrupted Rigid Donors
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

    lee_rows: List[Dict[str, Any]] = []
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

            p5 = solve_adaptive_basin_hybrid(
                dented, faces, licensed, hard, ref_vertices=rw, ref_faces=rf, fold_increase_max_deg=12.0, run_icp=True
            )
            rms_p5 = float(np.sqrt(np.mean(np.sum((p5["world"][licensed] - healthy_w[licensed]) ** 2, axis=1))))

            p8 = solve_clamped_basin_spectral_hybrid(
                dented, faces, licensed, hard, ref_vertices=rw, ref_faces=rf, fold_increase_max_deg=12.0
            )
            rms_p8 = float(np.sqrt(np.mean(np.sum((p8["world"][licensed] - healthy_w[licensed]) ** 2, axis=1))))

            R_align = p8["align_res"]["R"] if p8.get("align_res") is not None else np.eye(3)
            lee_rows.append(
                {
                    "donor": donor_tag,
                    "condition": sname,
                    "rms_before": rms_before,
                    "phase5_recovery_pct": 100.0 * (rms_before - rms_p5) / max(rms_before, 1e-12),
                    "phase5_g_global": float(p5["trust_critic"]["g_global"]),
                    "phase5_theta_med_deg": float(p5["trust_critic"].get("theta_collar_med_deg", 0.0)),
                    "phase8_recovery_pct": 100.0 * (rms_before - rms_p8) / max(rms_before, 1e-12),
                    "phase8_g_global": float(p8["g_global"]),
                    "phase8_theta_med_deg": float(p8["theta_collar_med_deg"]),
                    "phase8_collar_rms": float(p8["collar_rms"]),
                    "phase8_R_0_1": float(R_align[0, 1]),
                    "phase8_n_raw_donor_faces": int(p8["n_raw_donor_faces"]),
                    "phase8_n_front_donor_faces": int(p8["n_front_donor_faces"]),
                    "phase8_n_basin": int(p8["n_basin"]),
                    "phase8_fill_fraction": float(p8["fill_fraction"]),
                    "phase8_alpha": float(p8["alpha"]),
                    "phase8_extra_folds": int(p8["safety"]["extra_folds_above_limit"]),
                    "phase8_hard_drift": float(np.max(np.linalg.norm(p8["world"][hard] - dented[hard], axis=1))),
                    "phase8_mode": p8["recommended_mode"],
                    "phase8_ms": float(p8["total_ms"]),
                }
            )

    return {"X1a_healthy_non_interference": x1a_healthy, "X1b_lee_decimated_and_corrupted": lee_rows}


def run_exp_x2_facecap() -> Dict[str, Any]:
    """Exp X2: FaceCap neutral -> active squint cross-expression preservation."""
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

        p5 = solve_adaptive_basin_hybrid(
            dented, faces, licensed, hard, ref_vertices=ref_w, ref_faces=ref_f, fold_increase_max_deg=12.0, run_icp=True
        )
        rms_p5 = float(np.sqrt(np.mean(np.sum((p5["world"][licensed] - healthy_expr_w[licensed]) ** 2, axis=1))))

        p8 = solve_clamped_basin_spectral_hybrid(
            dented, faces, licensed, hard, ref_vertices=ref_w, ref_faces=ref_f, fold_increase_max_deg=12.0
        )
        rms_p8 = float(np.sqrt(np.mean(np.sum((p8["world"][licensed] - healthy_expr_w[licensed]) ** 2, axis=1))))

        # Measure clean outer skin leakage inside licensed zone where |dent| < 1e-3
        dent_mag = np.linalg.norm(dented[licensed] - healthy_expr_w[licensed], axis=1)
        clean_in_lic = dent_mag < 1e-3 * patch_diam
        p5_clean_peak = float(np.max(np.linalg.norm(p5["world"][licensed][clean_in_lic] - healthy_expr_w[licensed][clean_in_lic], axis=1))) if np.any(clean_in_lic) else 0.0
        p8_clean_peak = float(np.max(np.linalg.norm(p8["world"][licensed][clean_in_lic] - healthy_expr_w[licensed][clean_in_lic], axis=1))) if np.any(clean_in_lic) else 0.0

        rows.append(
            {
                "condition": sname,
                "rms_before": rms_before,
                "phase5_recovery_pct": 100.0 * (rms_before - rms_p5) / max(rms_before, 1e-12),
                "phase5_clean_peak": p5_clean_peak,
                "phase8_recovery_pct": 100.0 * (rms_before - rms_p8) / max(rms_before, 1e-12),
                "phase8_clean_peak": p8_clean_peak,
                "phase8_g_global": float(p8["g_global"]),
                "phase8_anomaly_max": float(p8["anomaly_max"]),
                "phase8_dos_max": float(p8["dos_max"]),
                "phase8_n_basin": int(p8["n_basin"]),
                "phase8_n_stage1_I": int(p8["n_stage1_I"]),
                "phase8_alpha": float(p8["alpha"]),
                "phase8_spectral": p8["spectral"],
                "phase8_warp_applied": bool(p8["warp_applied"]),
                "phase8_extra_folds": int(p8["safety"]["extra_folds_above_limit"]),
                "phase8_hard_drift": float(np.max(np.linalg.norm(p8["world"][hard] - dented[hard], axis=1))),
                "phase8_mode": p8["recommended_mode"],
                "phase8_ms": float(p8["total_ms"]),
            }
        )

    return {"cases": rows}


def run_exp_y1_artec() -> Dict[str, Any]:
    """Exp Y1: Real Artec 524-face zero-history mirrored contralateral scan repair."""
    art = _load_artec_context()

    p5 = solve_adaptive_basin_hybrid(
        art["baseline_mm"],
        art["faces"],
        art["allowed"],
        art["hard_union"],
        ref_vertices=art["baseline_mm"],
        ref_faces=art["faces"],
        mirror_axis=0,
        mirror_plane_coord=0.0,
        fold_increase_max_deg=art["fold_limit"],
        run_icp=True,
        crop_pad_factor=0.65,
    )
    sc5 = _score_artec_exact(
        p5["world"],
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

    p8 = solve_clamped_basin_spectral_hybrid(
        art["baseline_mm"],
        art["faces"],
        art["allowed"],
        art["hard_union"],
        ref_vertices=art["baseline_mm"],
        ref_faces=art["faces"],
        mirror_axis=0,
        mirror_plane_coord=0.0,
        fold_increase_max_deg=art["fold_limit"],
    )
    sc8 = _score_artec_exact(
        p8["world"],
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

    clean_allowed = art["allowed"] & (~art["damaged"])
    p5_clean_peak = float(np.max(np.linalg.norm(p5["world"][clean_allowed] - art["baseline_mm"][clean_allowed], axis=1)))
    p8_clean_peak = float(np.max(np.linalg.norm(p8["world"][clean_allowed] - art["baseline_mm"][clean_allowed], axis=1)))

    return {
        "phase5_baseline": {
            "score": sc5,
            "clean_peak_mm": p5_clean_peak,
            "alpha": float(p5["alpha"]),
            "ms": float(p5["total_ms"]),
        },
        "phase8_clamped_basin": {
            "score": sc8,
            "clean_peak_mm": p8_clean_peak,
            "n_basin": int(p8["n_basin"]),
            "n_stage1_I": int(p8["n_stage1_I"]),
            "rings_used": int(p8["rings_used"]),
            "fill_fraction": float(p8["fill_fraction"]),
            "alpha": float(p8["alpha"]),
            "g_global": float(p8["g_global"]),
            "theta_collar_med_deg": float(p8["theta_collar_med_deg"]),
            "warp_applied": bool(p8["warp_applied"]),
            "rigid_collar_rms": float(p8.get("rigid_collar_rms", 0.0)),
            "warped_collar_rms": float(p8.get("warped_collar_rms", 0.0)),
            "spectral": p8["spectral"],
            "mode": p8["recommended_mode"],
            "ms": float(p8["total_ms"]),
        },
    }


def run_exp_y2_deep_fold_and_fengchi() -> Dict[str, Any]:
    """Exp Y2: Deep fold safety stress test + Fengchi V21 dual-layer cold-reopen verification."""
    import bpy  # type: ignore

    TMP8_DIR.mkdir(parents=True, exist_ok=True)
    CFG8_DIR.mkdir(parents=True, exist_ok=True)

    # Y2a: Deep Fold Stress Test on FaceCap cheek (extreme 3x steep dent under tight fold_limit=6 deg)
    healthy_expr_w, faces_fc, ref_w, ref_f, licensed_fc, hard_fc, vn_fc, dist_fc, patch_radius_fc = _load_facecap_squint_context()
    vn_avg_fc = np.mean(vn_fc[licensed_fc], axis=0)
    vn_avg_fc /= max(float(np.linalg.norm(vn_avg_fc)), 1e-12)
    deep_dented = healthy_expr_w.copy()
    deep_dented += np.where(
        licensed_fc, -(0.28 * 2.0 * patch_radius_fc) * np.exp(-0.5 * (dist_fc / (0.28 * patch_radius_fc)) ** 2), 0.0
    )[:, None] * vn_avg_fc[None, :]
    rms_deep_before = float(np.sqrt(np.mean(np.sum((deep_dented[licensed_fc] - healthy_expr_w[licensed_fc]) ** 2, axis=1))))

    p8_deep = solve_clamped_basin_spectral_hybrid(
        deep_dented,
        faces_fc,
        licensed_fc,
        hard_fc,
        ref_vertices=ref_w,
        ref_faces=ref_f,
        fold_increase_max_deg=6.0,
    )
    rms_deep_after = float(np.sqrt(np.mean(np.sum((p8_deep["world"][licensed_fc] - healthy_expr_w[licensed_fc]) ** 2, axis=1))))

    y2a_deep_fold = {
        "rms_before": rms_deep_before,
        "rms_after": rms_deep_after,
        "recovery_pct": 100.0 * (rms_deep_before - rms_deep_after) / max(rms_deep_before, 1e-12),
        "alpha": float(p8_deep["alpha"]),
        "safety": p8_deep["safety"],
        "hard_drift": float(np.max(np.linalg.norm(p8_deep["world"][hard_fc] - deep_dented[hard_fc], axis=1))),
        "n_basin": int(p8_deep["n_basin"]),
        "ms": float(p8_deep["total_ms"]),
    }

    # Y2b: Fengchi V21 <- ARCHIVE_NATIVE + Phase 8 + Normal Fairing + Cold Reopen
    inp048 = json.loads(WIND_048_INPUT.read_bytes())
    gallery = json.loads(GALLERY_JSON.read_bytes())
    wind_src = gallery["cases"]["wind"]["sources"]["current"]
    obj_name = inp048["registration"]["object_name"]
    skin_slots = set(wind_src["skin_material_slots"])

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

    p8_wind = solve_clamped_basin_spectral_hybrid(
        world_mm,
        faces,
        licensed,
        hard_union,
        ref_vertices=arch_world_mm,
        ref_faces=arch_tris,
        fold_increase_max_deg=8.0,
    )
    movable_wind = p8_wind["basin_mask_global"] if p8_wind["n_basin"] > 0 else licensed
    p8_norm = solve_protected_normal_fairing(p8_wind["world"], faces, orig_vn, licensed, hard_union, geom_weight=2.0)

    if obj.data.shape_keys is None:
        obj.shape_key_add(name="Basis", from_mix=False)
    sk_name = "Human Eye · Phase8 Clamped"
    kb = obj.shape_key_add(name=sk_name, from_mix=False)
    mw_inv = np.asarray(obj.matrix_world.inverted(), dtype=np.float64)
    target_m = p8_wind["world"] / 1000.0
    local_t = (target_m @ mw_inv[:3, :3].T) + mw_inv[:3, 3]
    kb.data.foreach_set("co", local_t.astype(np.float32).ravel())
    kb.value = 1.0
    bpy.context.view_layer.update()
    apply_isolated_custom_normals(
        obj, p8_norm["vertex_normals"], p8_norm["movable_mask"], orig_loop_n, orig_raw_custom, orig_sharp_e
    )

    out_blend = TMP8_DIR / "fengchi_phase8.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend))

    reopen_check = verify_dual_layer_cold_reopen(
        out_blend,
        obj_name,
        orig_raw_custom,
        orig_loop_n,
        p8_norm["movable_mask"],
        BLENDER_EXE,
        TMP8_DIR,
        CFG8_DIR,
        shape_key_name=sk_name,
    )

    bpy.ops.wm.open_mainfile(filepath=str(out_blend))
    o2 = bpy.data.objects[obj_name]
    if o2.data.shape_keys is not None:
        for k in o2.data.shape_keys.key_blocks:
            if k.name != "Basis":
                k.value = 1.0
        bpy.context.view_layer.update()
    diag = compute_mesh_diagnostic_scalars(o2)
    div_lic = diag["normal_div_deg"][licensed]

    disp_mm = np.linalg.norm(p8_wind["world"][licensed] - world_mm[licensed], axis=1)
    y2b_fengchi = {
        "n_licensed": int(np.count_nonzero(licensed)),
        "n_basin": int(p8_wind["n_basin"]),
        "fill_fraction": float(p8_wind["fill_fraction"]),
        "alpha": float(p8_wind["alpha"]),
        "safety": p8_wind["safety"],
        "hard_drift_mm": float(np.max(np.linalg.norm(p8_wind["world"][hard_union] - world_mm[hard_union], axis=1))),
        "licensed_disp_rms_mm": float(np.sqrt(np.mean(disp_mm ** 2))),
        "licensed_disp_peak_mm": float(np.max(disp_mm)),
        "g_global": float(p8_wind["g_global"]),
        "theta_collar_med_deg": float(p8_wind["theta_collar_med_deg"]),
        "mode": p8_wind["recommended_mode"],
        "normal_div_max_deg": float(div_lic.max()),
        "normal_div_median_deg": float(np.median(div_lic)),
        "cold_reopen": reopen_check,
        "ms": float(p8_wind["total_ms"]),
    }

    return {"Y2a_deep_fold_stress": y2a_deep_fold, "Y2b_fengchi_dual_layer_reopen": y2b_fengchi}


def main() -> None:
    t0 = perf_counter_ns()
    results = {
        "phase": "M6-VARIATIONAL-MANIFOLD-008 (Phase 8)",
        "Exp_X1_Healthy_And_Lee": run_exp_x1_healthy_and_lee(),
        "Exp_X2_FaceCap_CrossExpr": run_exp_x2_facecap(),
        "Exp_Y1_Artec_RealScan": run_exp_y1_artec(),
        "Exp_Y2_DeepFold_And_FengChi": run_exp_y2_deep_fold_and_fengchi(),
        "suite_wall_ms": (perf_counter_ns() - t0) / 1e6,
    }
    OUT_JSON.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"WROTE {OUT_JSON} in {results['suite_wall_ms']:.1f} ms")


if __name__ == "__main__":
    main()
