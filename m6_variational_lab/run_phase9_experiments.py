"""Phase 9 Experimental Suite (M6-VARIATIONAL-MANIFOLD-009):
Validates the consolidated Phase 9 Unified M6 Engine (`unified_manifold_engine.py` +
`smooth_safety_guard.py`) inside isolated Blender 5.2.1 LTS across all core benchmarks:
  - Z1_Healthy_And_Lee: Zero-interference + Lee dec55/cor25 (strict & unfold-aware + noise gate)
  - Z2_FaceCap_And_Artec: FaceCap wide/med jump + Artec real scan exact score
  - Z3_DeepFold_Routing_And_Preference_Gallery: Harmonic UV routing + 6-round Listwise loop
  - Z4_FengChi_DualLayer_ColdReopen: Unified dual-layer geometry + normal fairing + cold reopen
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
    verify_dual_layer_cold_reopen,
)
from m6_variational_lab.listwise_preference import ListwisePreferenceMemoryCell  # noqa: E402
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
from m6_variational_lab.test_phase6 import _make_grid_mesh  # noqa: E402
from m6_variational_lab.unified_manifold_engine import (  # noqa: E402
    UnifiedM6Config,
    propose_unified_preference_gallery,
    solve_unified_m6_manifold,
)

RUN9_DIR = Path(r"D:\HumanEye\runs\M6-VARIATIONAL-MANIFOLD-009")
TMP9_DIR = RUN9_DIR / "tmp"
CFG9_DIR = RUN9_DIR / "blender_cfg"
OUT_JSON = REPO_ROOT / "m6_variational_lab" / "PHASE9_RESULTS.json"


def run_z1_healthy_and_lee() -> Dict[str, Any]:
    """Z1: Healthy exact non-interference + LeePerrySmith dec55 & cor25_noise004."""
    import bpy  # type: ignore

    fc_w, fc_f, fc_ref_w, fc_ref_f, fc_lic, fc_hard, _, _, _ = _load_facecap_squint_context()
    p5_fc = solve_adaptive_basin_hybrid(
        fc_w, fc_f, fc_lic, fc_hard, ref_vertices=fc_ref_w, ref_faces=fc_ref_f, fold_increase_max_deg=12.0, run_icp=True
    )
    p8_fc = solve_clamped_basin_spectral_hybrid(
        fc_w, fc_f, fc_lic, fc_hard, ref_vertices=fc_ref_w, ref_faces=fc_ref_f, fold_increase_max_deg=12.0
    )
    p9_fc = solve_unified_m6_manifold(
        fc_w,
        fc_f,
        fc_lic,
        fc_hard,
        ref_vertices=fc_ref_w,
        ref_faces=fc_ref_f,
        config=UnifiedM6Config(fold_increase_max_deg=12.0),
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
    p9_art = solve_unified_m6_manifold(
        art["original_mm"],
        art["faces"],
        art["allowed"],
        art["hard_union"],
        ref_vertices=art["original_mm"],
        ref_faces=art["faces"],
        mirror_axis=0,
        mirror_plane_coord=0.0,
        config=UnifiedM6Config(fold_increase_max_deg=art["fold_limit"]),
    )

    healthy = {
        "facecap_healthy_squint": {
            "phase5_drift_rms": float(np.sqrt(np.mean(np.sum((p5_fc["world"][fc_lic] - fc_w[fc_lic]) ** 2, axis=1)))),
            "phase8_drift_rms": float(np.sqrt(np.mean(np.sum((p8_fc["world"][fc_lic] - fc_w[fc_lic]) ** 2, axis=1)))),
            "phase9_drift_rms": float(np.sqrt(np.mean(np.sum((p9_fc["world"][fc_lic] - fc_w[fc_lic]) ** 2, axis=1)))),
            "phase9_drift_peak": float(np.max(np.linalg.norm(p9_fc["world"][fc_lic] - fc_w[fc_lic], axis=1))),
            "phase9_n_basin": int(p9_fc["diagnostics"]["basin"]["n_basin"]),
            "phase9_mode": p9_fc["diagnostics"]["recommended_mode"],
            "phase9_hard_drift": float(np.max(np.linalg.norm(p9_fc["world"][fc_hard] - fc_w[fc_hard], axis=1))),
        },
        "artec_healthy_original": {
            "phase5_drift_rms_mm": float(np.sqrt(np.mean(np.sum((p5_art["world"][art["allowed"]] - art["original_mm"][art["allowed"]]) ** 2, axis=1)))),
            "phase8_drift_rms_mm": float(np.sqrt(np.mean(np.sum((p8_art["world"][art["allowed"]] - art["original_mm"][art["allowed"]]) ** 2, axis=1)))),
            "phase9_drift_rms_mm": float(np.sqrt(np.mean(np.sum((p9_art["world"][art["allowed"]] - art["original_mm"][art["allowed"]]) ** 2, axis=1)))),
            "phase9_drift_peak_mm": float(np.max(np.linalg.norm(p9_art["world"][art["allowed"]] - art["original_mm"][art["allowed"]], axis=1))),
            "phase9_n_basin": int(p9_art["diagnostics"]["basin"]["n_basin"]),
            "phase9_mode": p9_art["diagnostics"]["recommended_mode"],
            "phase9_hard_drift_mm": float(np.max(np.linalg.norm(p9_art["world"][art["hard_union"]] - art["original_mm"][art["hard_union"]], axis=1))),
        },
    }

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

            p9_strict = solve_unified_m6_manifold(
                dented,
                faces,
                licensed,
                hard,
                ref_vertices=rw,
                ref_faces=rf,
                config=UnifiedM6Config(fold_increase_max_deg=12.0, unfold_aware=False),
            )
            rms_p9s = float(np.sqrt(np.mean(np.sum((p9_strict["world"][licensed] - healthy_w[licensed]) ** 2, axis=1))))

            row: Dict[str, Any] = {
                "donor": donor_tag,
                "condition": sname,
                "rms_before": rms_before,
                "phase5_recovery_pct": 100.0 * (rms_before - rms_p5) / max(rms_before, 1e-12),
                "phase8_recovery_pct": 100.0 * (rms_before - rms_p8) / max(rms_before, 1e-12),
                "phase9_strict_recovery_pct": 100.0 * (rms_before - rms_p9s) / max(rms_before, 1e-12),
                "phase9_strict_alpha": float(p9_strict["alpha"]),
                "phase9_strict_extra_folds": int(p9_strict["safety"]["extra_folds_above_limit"]),
                "phase9_strict_hard_drift": float(np.max(np.linalg.norm(p9_strict["world"][hard] - dented[hard], axis=1))),
                "phase9_g_global": float(p9_strict["diagnostics"]["alignment"]["g_global"]),
                "phase9_coherence_gate": p9_strict["diagnostics"]["coherence_gate"],
                "phase9_route_decision": p9_strict["diagnostics"]["route_decision"],
                "phase9_mode": p9_strict["diagnostics"]["recommended_mode"],
                "phase9_ms": float(p9_strict["diagnostics"]["timings_ms"]["total_ms"]),
            }

            if donor_tag == "decimated_055_rigid":
                p9_unfold = solve_unified_m6_manifold(
                    dented,
                    faces,
                    licensed,
                    hard,
                    ref_vertices=rw,
                    ref_faces=rf,
                    config=UnifiedM6Config(fold_increase_max_deg=12.0, unfold_aware=True),
                )
                rms_p9u = float(np.sqrt(np.mean(np.sum((p9_unfold["world"][licensed] - healthy_w[licensed]) ** 2, axis=1))))
                row["phase9_unfold_recovery_pct"] = 100.0 * (rms_before - rms_p9u) / max(rms_before, 1e-12)
                row["phase9_unfold_alpha"] = float(p9_unfold["alpha"])
                row["phase9_unfold_safety"] = p9_unfold["safety"]

            lee_rows.append(row)

    return {"healthy_non_interference": healthy, "lee_decimated_and_corrupted": lee_rows}


def run_z2_facecap_and_artec() -> Dict[str, Any]:
    """Z2: FaceCap cross-expression preservation + Artec real scan repair."""
    healthy_expr_w, faces, ref_w, ref_f, licensed, hard, vn, dist, patch_radius = _load_facecap_squint_context()
    vn_avg = np.mean(vn[licensed], axis=0)
    vn_avg /= max(float(np.linalg.norm(vn_avg)), 1e-12)
    patch_diam = 2.0 * patch_radius

    fc_rows: List[Dict[str, Any]] = []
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

        p9 = solve_unified_m6_manifold(
            dented,
            faces,
            licensed,
            hard,
            ref_vertices=ref_w,
            ref_faces=ref_f,
            config=UnifiedM6Config(fold_increase_max_deg=12.0),
        )
        rms_p9 = float(np.sqrt(np.mean(np.sum((p9["world"][licensed] - healthy_expr_w[licensed]) ** 2, axis=1))))

        dent_mag = np.linalg.norm(dented[licensed] - healthy_expr_w[licensed], axis=1)
        clean_in_lic = dent_mag < 1e-3 * patch_diam
        p9_clean_peak = (
            float(np.max(np.linalg.norm(p9["world"][licensed][clean_in_lic] - healthy_expr_w[licensed][clean_in_lic], axis=1)))
            if np.any(clean_in_lic)
            else 0.0
        )

        fc_rows.append(
            {
                "condition": sname,
                "rms_before": rms_before,
                "phase5_recovery_pct": 100.0 * (rms_before - rms_p5) / max(rms_before, 1e-12),
                "phase8_recovery_pct": 100.0 * (rms_before - rms_p8) / max(rms_before, 1e-12),
                "phase9_recovery_pct": 100.0 * (rms_before - rms_p9) / max(rms_before, 1e-12),
                "phase9_clean_peak": p9_clean_peak,
                "phase9_alpha": float(p9["alpha"]),
                "phase9_n_basin": int(p9["diagnostics"]["basin"]["n_basin"]),
                "phase9_extra_folds": int(p9["safety"]["extra_folds_above_limit"]),
                "phase9_hard_drift": float(np.max(np.linalg.norm(p9["world"][hard] - dented[hard], axis=1))),
                "phase9_mode": p9["diagnostics"]["recommended_mode"],
                "phase9_ms": float(p9["diagnostics"]["timings_ms"]["total_ms"]),
            }
        )

    art = _load_artec_context()
    p5_art = solve_adaptive_basin_hybrid(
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
        p5_art["world"],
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

    p8_art = solve_clamped_basin_spectral_hybrid(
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
        p8_art["world"],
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

    p9_art = solve_unified_m6_manifold(
        art["baseline_mm"],
        art["faces"],
        art["allowed"],
        art["hard_union"],
        ref_vertices=art["baseline_mm"],
        ref_faces=art["faces"],
        mirror_axis=0,
        mirror_plane_coord=0.0,
        config=UnifiedM6Config(fold_increase_max_deg=art["fold_limit"]),
    )
    sc9 = _score_artec_exact(
        p9_art["world"],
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

    return {
        "facecap_cross_expr": fc_rows,
        "artec_real_scan": {
            "phase5_score": sc5,
            "phase8_score": sc8,
            "phase9_score": sc9,
            "phase9_diagnostics": p9_art["diagnostics"],
            "phase9_alpha": float(p9_art["alpha"]),
        },
    }


def run_z3_routing_and_preference_loop() -> Dict[str, Any]:
    """Z3: Intrinsic slip auto-routing (deep fold vs isometric) + 6-round Plackett-Luce loop."""
    # Deep fold routing benchmark
    vd_uv, fd = _make_grid_mesh(19, 19, width=2.4, height=2.4)
    u_d, v_d = vd_uv[:, 0], vd_uv[:, 1]
    vd = np.stack((u_d, v_d, 0.55 * np.exp(-(u_d / 0.35) ** 2) - 0.12 * (u_d ** 2 + v_d ** 2)), axis=1)

    vt_uv, ft = _make_grid_mesh(13, 13, width=2.0, height=2.0)
    u_t, v_t = vt_uv[:, 0], vt_uv[:, 1]
    r2 = np.clip(1.0 - np.maximum(np.abs(u_t), np.abs(v_t)), 0.0, 1.0)
    u_eval = u_t + 0.36 * r2 * np.exp(-2.0 * v_t * v_t)
    vt = np.stack((u_t, v_t, 0.55 * np.exp(-(u_eval / 0.35) ** 2) - 0.12 * (u_eval ** 2 + v_t ** 2)), axis=1)
    vt[:, 0] = u_t - 0.32 * r2
    r_mid = np.sqrt(u_t ** 2 + v_t ** 2)
    rim = (np.abs(u_t) > 0.85) | (np.abs(v_t) > 0.85)
    vt_dented = vt.copy()
    vt_dented[~rim, 2] -= 0.14 * np.exp(-6.0 * (r_mid[~rim] ** 2))

    res_fold = solve_unified_m6_manifold(
        vt_dented,
        ft,
        ~rim,
        hard_protected_mask=rim,
        ref_vertices=vd,
        ref_faces=fd,
        config=UnifiedM6Config(fold_increase_max_deg=12.0, enable_slip_routing=True, icp_iters=0),
    )

    # Isometric benchmark
    v_iso, f_iso = _make_grid_mesh(19, 19, width=2.0, height=2.0)
    v_iso[:, 2] = 0.08 * (v_iso[:, 0] ** 2 - v_iso[:, 1] ** 2)
    r_iso = np.sqrt(v_iso[:, 0] ** 2 + v_iso[:, 1] ** 2)
    lic_iso = r_iso <= 0.72
    v_iso_dent = v_iso.copy()
    v_iso_dent[:, 2] -= np.where(r_iso <= 0.35, 0.12 * np.exp(-(r_iso ** 2) / (2.0 * 0.14 ** 2)), 0.0)
    res_iso = solve_unified_m6_manifold(
        v_iso_dent,
        f_iso,
        lic_iso,
        ref_vertices=v_iso,
        ref_faces=f_iso,
        config=UnifiedM6Config(fold_increase_max_deg=12.0, enable_slip_routing=True),
    )

    # 6-round simulated Plackett-Luce preference convergence loop through unified gallery
    mem = ListwisePreferenceMemoryCell()
    theta_gt = np.array([1.85, 0.0, 0.0, 0.15], dtype=np.float64)
    dof_scales = np.array([0.55, 0.35, 0.35, 0.70], dtype=np.float64)
    rounds: List[Dict[str, Any]] = []
    for rnd in range(6):
        gal = propose_unified_preference_gallery(
            v_iso_dent,
            f_iso,
            lic_iso,
            mem,
            ref_vertices=v_iso,
            ref_faces=f_iso,
            config=UnifiedM6Config(fold_increase_max_deg=12.0),
            round_idx=rnd,
            seed=42 + rnd,
        )
        th_mean_pre, th_std_pre = mem.predict(gal["phi"])
        thetas = [p["theta"] for p in gal["proposals"]]
        dists = [float(np.linalg.norm((th - theta_gt) / dof_scales)) for th in thetas]
        win_idx = int(np.argmin(dists))
        mem.update_listwise(gal["phi"], thetas, win_idx=win_idx)
        th_mean_post, th_std_post = mem.predict(gal["phi"])
        rounds.append(
            {
                "round": rnd,
                "win_label": gal["proposals"][win_idx]["label"],
                "norm_err_pre": float(np.linalg.norm((th_mean_pre - theta_gt) / dof_scales)),
                "norm_err_post": float(np.linalg.norm((th_mean_post - theta_gt) / dof_scales)),
                "theta_mean_post": th_mean_post.tolist(),
                "theta_std_post": th_std_post.tolist(),
                "all_cards_safe": all(bool(p["safety"]["passed"]) for p in gal["proposals"]),
            }
        )

    return {
        "deep_fold_route": {
            "route_decision": res_fold["diagnostics"]["route_decision"],
            "slip_gamma": res_fold["diagnostics"]["slip_gamma"],
            "used_harmonic_routing": res_fold["diagnostics"]["used_harmonic_routing"],
            "uv_hit_ratio": res_fold["diagnostics"]["uv_hit_ratio"],
            "safety": res_fold["safety"],
        },
        "isometric_route": {
            "route_decision": res_iso["diagnostics"]["route_decision"],
            "slip_gamma": res_iso["diagnostics"]["slip_gamma"],
            "used_harmonic_routing": res_iso["diagnostics"]["used_harmonic_routing"],
            "safety": res_iso["safety"],
        },
        "preference_convergence_6_rounds": rounds,
    }


def run_z4_fengchi_dual_layer_reopen() -> Dict[str, Any]:
    """Z4: Unified engine + protected normal fairing + Blender cold-reopen check on Fengchi V21."""
    import bpy  # type: ignore

    TMP9_DIR.mkdir(parents=True, exist_ok=True)
    CFG9_DIR.mkdir(parents=True, exist_ok=True)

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

    p9_wind = solve_unified_m6_manifold(
        world_mm,
        faces,
        licensed,
        hard_union,
        ref_vertices=arch_world_mm,
        ref_faces=arch_tris,
        config=UnifiedM6Config(
            fold_increase_max_deg=8.0,
            enable_slip_routing=False,
            enable_normal_fairing=True,
            normal_geom_weight=2.0,
        ),
        orig_vertex_normals=orig_vn,
    )
    nf = p9_wind["normal_fairing"]

    if obj.data.shape_keys is None:
        obj.shape_key_add(name="Basis", from_mix=False)
    sk_name = "Human Eye · Phase9 Unified"
    kb = obj.shape_key_add(name=sk_name, from_mix=False)
    mw_inv = np.asarray(obj.matrix_world.inverted(), dtype=np.float64)
    target_m = p9_wind["world"] / 1000.0
    local_t = (target_m @ mw_inv[:3, :3].T) + mw_inv[:3, 3]
    kb.data.foreach_set("co", local_t.astype(np.float32).ravel())
    kb.value = 1.0
    bpy.context.view_layer.update()
    apply_isolated_custom_normals(
        obj, nf["vertex_normals"], nf["movable_mask"], orig_loop_n, orig_raw_custom, orig_sharp_e
    )

    out_blend = TMP9_DIR / "fengchi_phase9.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend))

    reopen_check = verify_dual_layer_cold_reopen(
        out_blend,
        obj_name,
        orig_raw_custom,
        orig_loop_n,
        nf["movable_mask"],
        BLENDER_EXE,
        TMP9_DIR,
        CFG9_DIR,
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
    disp_mm = np.linalg.norm(p9_wind["world"][licensed] - world_mm[licensed], axis=1)

    return {
        "n_licensed": int(np.count_nonzero(licensed)),
        "diagnostics": p9_wind["diagnostics"],
        "alpha": float(p9_wind["alpha"]),
        "safety": p9_wind["safety"],
        "hard_drift_mm": float(np.max(np.linalg.norm(p9_wind["world"][hard_union] - world_mm[hard_union], axis=1))),
        "licensed_disp_rms_mm": float(np.sqrt(np.mean(disp_mm ** 2))),
        "licensed_disp_peak_mm": float(np.max(disp_mm)),
        "normal_div_max_deg": float(div_lic.max()),
        "normal_div_median_deg": float(np.median(div_lic)),
        "cold_reopen": reopen_check,
    }


def main() -> None:
    t0 = perf_counter_ns()
    results = {
        "phase": "M6-VARIATIONAL-MANIFOLD-009 (Phase 9)",
        "Z1_Healthy_And_Lee": run_z1_healthy_and_lee(),
        "Z2_FaceCap_And_Artec": run_z2_facecap_and_artec(),
        "Z3_DeepFold_Routing_And_Preference_Gallery": run_z3_routing_and_preference_loop(),
        "Z4_FengChi_DualLayer_ColdReopen": run_z4_fengchi_dual_layer_reopen(),
        "suite_wall_ms": (perf_counter_ns() - t0) / 1e6,
    }
    OUT_JSON.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"WROTE {OUT_JSON} in {results['suite_wall_ms']:.1f} ms")


if __name__ == "__main__":
    main()
