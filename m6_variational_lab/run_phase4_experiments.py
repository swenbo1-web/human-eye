"""Phase 4 Experimental Suite: Topology-Invariant Context Critic & Hybrid Solver.

Runs Experiments L, M, N, and O inside isolated Blender 5.2.1 LTS processes:
  - Exp L: Healthy zero-interference + LeePerrySmith decimated/corrupted donor robustness
  - Exp M: FaceCap decimated neutral -> active squint cross-expression preservation
  - Exp N: Artec 524-face zero-history mirrored contralateral Pareto trade-off & scan
  - Exp O: Fengchi V21 (28,318v) <- ARCHIVE_NATIVE (27,560v) + Dual-Layer + 2D Zebra critic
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

from m6_variational_lab.cad_reflex_renderer import (  # noqa: E402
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
    ARTEC_BIND,
    ARTEC_INPUT,
    BLENDER_EXE,
    FACECAP_GLB,
    GALLERY_JSON,
    LEE_GLB,
    WIND_048_INPUT,
    WIND_BLEND,
    _extract_blender_mesh_arrays,
    _score_artec_exact,
    _sha256_check,
)
from m6_variational_lab.run_phase3_experiments import (  # noqa: E402
    WIND_ARCHIVE_NPZ,
    _decimate_object,
)

RUN4_DIR = Path(r"D:\HumanEye\runs\M6-VARIATIONAL-MANIFOLD-004")
TMP4_DIR = RUN4_DIR / "tmp"
CFG4_DIR = RUN4_DIR / "blender_cfg"
ART4_DIR = RUN4_DIR / "artifacts"


def _load_facecap_squint_context():
    import bpy  # type: ignore

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(FACECAP_GLB))
    obj = bpy.data.objects["Mesh_2"]

    if obj.data.shape_keys:
        for kb in obj.data.shape_keys.key_blocks:
            kb.value = 0.0
    bpy.context.view_layer.update()
    obj_ref = obj.copy()
    obj_ref.data = obj.data.copy()
    bpy.context.scene.collection.objects.link(obj_ref)
    if obj_ref.data.shape_keys:
        obj_ref.shape_key_clear()
    ref_w, ref_f = _decimate_object(obj_ref, ratio=0.65, apply_rigid=False)
    bpy.data.objects.remove(obj_ref, do_unlink=True)

    if obj.data.shape_keys:
        for kname, val in (("cheekSquint_L", 0.85), ("eyeSquint_L", 0.65), ("mouthSmile_L", 0.4)):
            if kname in obj.data.shape_keys.key_blocks:
                obj.data.shape_keys.key_blocks[kname].value = val
    bpy.context.view_layer.update()
    healthy_expr_w, faces = _extract_blender_mesh_arrays(obj)

    vn = compute_vertex_normals(healthy_expr_w, faces)
    front_mask = (
        (vn[:, 1] < -0.55)
        & (healthy_expr_w[:, 0] > 0.15)
        & (healthy_expr_w[:, 0] < 0.65)
        & (healthy_expr_w[:, 2] > -0.25)
        & (healthy_expr_w[:, 2] < 0.10)
    )
    cand = np.flatnonzero(front_mask)
    anchor = cand[int(np.argmin(np.linalg.norm(healthy_expr_w[cand] - np.array([0.36, -0.75, -0.05]), axis=1)))]
    anchor_pos = healthy_expr_w[anchor]
    patch_radius = 0.28
    dist = np.linalg.norm(healthy_expr_w - anchor_pos, axis=1)
    licensed = (dist <= patch_radius) & (np.dot(vn, vn[anchor]) > 0.35)
    outer_ring, _ = expand_rings(licensed, faces, rings=1)
    hard = (outer_ring & ~licensed) | (licensed & (healthy_expr_w[:, 2] > anchor_pos[2] + 0.60 * patch_radius))
    licensed &= ~hard

    return healthy_expr_w, faces, ref_w, ref_f, licensed, hard, vn, dist, patch_radius


def _load_artec_context():
    fixed = json.loads(ARTEC_INPUT.read_bytes())
    bind = json.loads(ARTEC_BIND.read_bytes())["value"]
    staged = json.loads(_sha256_check(fixed["input_details"]).read_bytes())["real_arrays"]
    history_ref = fixed["expression_repair"]["references"][0]
    with np.load(_sha256_check(staged), allow_pickle=False) as cur, np.load(_sha256_check(history_ref), allow_pickle=False) as old:
        baseline_mm = cur["current_mesh_xyz"].astype(np.float64) * 1000.0
        original_mm = old["world_mm"].astype(np.float64)
        faces = cur["current_faces"].astype(np.int64)

    settings = fixed["expression_repair"]
    direction = np.asarray(settings["direction"], dtype=np.float64)
    tol_mm = float(fixed["metric"]["repeat_mm"])
    fold_limit = float(fixed["metric"]["fold_increase_max_deg"])
    n_verts = len(baseline_mm)
    allowed = np.isin(np.arange(n_verts), settings["licensed"])
    damaged = np.any(baseline_mm != original_mm, axis=1)
    hard_dict = {k: np.isin(np.arange(n_verts), idx) for k, idx in bind["hard_protected_vertices"].items()}
    hard_union = np.zeros(n_verts, dtype=bool)
    for m in hard_dict.values():
        hard_union |= m
    patch = damaged[faces].any(axis=1) & allowed[faces].all(axis=1) & ~np.isin(faces, bind["source_vertices"]).any(axis=1)
    return {
        "baseline_mm": baseline_mm,
        "original_mm": original_mm,
        "faces": faces,
        "direction": direction,
        "tol_mm": tol_mm,
        "fold_limit": fold_limit,
        "allowed": allowed,
        "damaged": damaged,
        "hard_dict": hard_dict,
        "hard_union": hard_union,
        "patch": patch,
    }


def run_experiment_l_non_interference_and_bad_donors() -> Dict[str, Any]:
    """Experiment L: Healthy zero-interference + LeePerrySmith decimated/corrupted donor gating."""
    import bpy  # type: ignore

    # L1a: Healthy FaceCap Squint + decimated neutral reference
    fc_w, fc_f, fc_ref_w, fc_ref_f, fc_lic, fc_hard, _, _, _ = _load_facecap_squint_context()
    p3_fc = transfer_differential_detail_cross_topology(
        fc_w, fc_f, fc_ref_w, fc_ref_f, fc_lic, fc_hard, fold_increase_max_deg=12.0, run_icp=True
    )
    p4_fc = solve_critic_gated_hybrid(
        fc_w, fc_f, fc_lic, fc_hard, ref_vertices=fc_ref_w, ref_faces=fc_ref_f, fold_increase_max_deg=12.0, run_icp=True
    )
    d3_fc = np.linalg.norm(p3_fc["world"][fc_lic] - fc_w[fc_lic], axis=1)
    d4_fc = np.linalg.norm(p4_fc["world"][fc_lic] - fc_w[fc_lic], axis=1)
    fc_rms_3 = float(np.sqrt(np.mean(d3_fc ** 2)))
    fc_rms_4 = float(np.sqrt(np.mean(d4_fc ** 2)))

    # L1b: Healthy Artec original_mm + mirrored contralateral eye
    art = _load_artec_context()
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
    d3_art = np.linalg.norm(p3_art["world"][art["allowed"]] - art["original_mm"][art["allowed"]], axis=1)
    d4_art = np.linalg.norm(p4_art["world"][art["allowed"]] - art["original_mm"][art["allowed"]], axis=1)
    art_rms_3 = float(np.sqrt(np.mean(d3_art ** 2)))
    art_rms_4 = float(np.sqrt(np.mean(d4_art ** 2)))

    l1_healthy = {
        "facecap_healthy_squint": {
            "phase3_drift_rms": fc_rms_3,
            "phase3_drift_peak": float(d3_fc.max()),
            "phase4_drift_rms": fc_rms_4,
            "phase4_drift_peak": float(d4_fc.max()),
            "rms_drift_reduction_pct": 100.0 * (fc_rms_3 - fc_rms_4) / max(fc_rms_3, 1e-12),
            "anomaly_critic": p4_fc["anomaly_critic"],
            "trust_critic": p4_fc["trust_critic"],
            "recommended_mode": p4_fc["recommended_mode"],
            "hard_drift": float(np.max(np.linalg.norm(p4_fc["world"][fc_hard] - fc_w[fc_hard], axis=1))),
        },
        "artec_healthy_original": {
            "phase3_drift_rms_mm": art_rms_3,
            "phase3_drift_peak_mm": float(d3_art.max()),
            "phase4_drift_rms_mm": art_rms_4,
            "phase4_drift_peak_mm": float(d4_art.max()),
            "rms_drift_reduction_pct": 100.0 * (art_rms_3 - art_rms_4) / max(art_rms_3, 1e-12),
            "anomaly_critic": p4_art["anomaly_critic"],
            "trust_critic": p4_art["trust_critic"],
            "recommended_mode": p4_art["recommended_mode"],
            "hard_drift_mm": float(np.max(np.linalg.norm(p4_art["world"][art["hard_union"]] - art["original_mm"][art["hard_union"]], axis=1))),
        },
    }

    # L2: LeePerrySmith decimated (ratio=0.55) & severely corrupted (ratio=0.25 + Gaussian noise)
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

    l2_rows: List[Dict[str, Any]] = []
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

            l2_rows.append(
                {
                    "donor": donor_tag,
                    "condition": sname,
                    "rms_before": rms_before,
                    "phase1_zero_ref_pct": 100.0 * (rms_before - rms_p1) / max(rms_before, 1e-12),
                    "phase3_uncond_pct": 100.0 * (rms_before - rms_p3) / max(rms_before, 1e-12),
                    "phase4_hybrid_pct": 100.0 * (rms_before - rms_p4) / max(rms_before, 1e-12),
                    "g_global": p4["trust_critic"]["g_global"],
                    "dsnr": p4["trust_critic"]["dsnr"],
                    "mean_anomaly": p4["anomaly_critic"]["mean_anomaly"],
                    "p90_anomaly": p4["anomaly_critic"]["p90_anomaly"],
                    "recommended_mode": p4["recommended_mode"],
                    "hard_drift": float(np.max(np.linalg.norm(p4["world"][hard] - dented[hard], axis=1))),
                    "total_ms": p4["total_ms"],
                }
            )

    return {"L1_healthy_non_interference": l1_healthy, "L2_lee_decimated_and_corrupted": l2_rows}


def run_experiment_m_facecap_hybrid() -> Dict[str, Any]:
    """Experiment M: Exact Exp I setup comparing Phase 1 vs Phase 3 vs Phase 4 Critic-Gated Hybrid."""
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

        rows.append(
            {
                "condition": sname,
                "rms_before": rms_before,
                "phase1_zero_ref_pct": 100.0 * (rms_before - rms_p1) / max(rms_before, 1e-12),
                "phase3_uncond_pct": 100.0 * (rms_before - rms_p3) / max(rms_before, 1e-12),
                "phase4_hybrid_pct": 100.0 * (rms_before - rms_p4) / max(rms_before, 1e-12),
                "g_global": p4["trust_critic"]["g_global"],
                "dsnr": p4["trust_critic"]["dsnr"],
                "mean_anomaly": p4["anomaly_critic"]["mean_anomaly"],
                "p90_anomaly": p4["anomaly_critic"]["p90_anomaly"],
                "recommended_mode": p4["recommended_mode"],
                "hard_drift": float(np.max(np.linalg.norm(p4["world"][hard] - dented[hard], axis=1))),
                "total_ms": p4["total_ms"],
            }
        )
    return {"cases": rows}


def run_experiment_n_artec_hybrid_pareto() -> Dict[str, Any]:
    """Experiment N: Artec 524-face zero-history mirrored contralateral Pareto trade-off."""
    art = _load_artec_context()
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
    score_p3 = _score_artec_exact(
        p3["world"],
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

    kw_runs: Dict[str, Any] = {}
    for kw in (2.0, 8.0, 24.0):
        p4 = solve_critic_gated_hybrid(
            art["baseline_mm"],
            art["faces"],
            art["allowed"],
            art["hard_union"],
            ref_vertices=art["baseline_mm"],
            ref_faces=art["faces"],
            mirror_axis=0,
            mirror_plane_coord=0.0,
            keep_weight=kw,
            fold_increase_max_deg=art["fold_limit"],
            run_icp=True,
            crop_pad_factor=0.65,
        )
        sc = _score_artec_exact(
            p4["world"],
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
        kw_runs[f"keep_weight_{kw:.1f}"] = {
            "score": sc,
            "anomaly_critic": p4["anomaly_critic"],
            "trust_critic": p4["trust_critic"],
            "recommended_mode": p4["recommended_mode"],
            "total_ms": p4["total_ms"],
        }

    return {
        "phase3_uncond_contralateral": score_p3,
        "phase4_default": kw_runs["keep_weight_8.0"],
        "keep_weight_sweep": kw_runs,
    }


def run_experiment_o_fengchi_zebra_critic() -> Dict[str, Any]:
    """Experiment O: Fengchi V21 <- ARCHIVE_NATIVE + Dual-Layer + 2D Optical Zebra Structure-Tensor Critic."""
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

    p4_res = solve_critic_gated_hybrid(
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
    p4_norm = solve_protected_normal_fairing(p4_res["world"], faces, orig_vn, licensed, hard_union, geom_weight=2.0)

    def _eval_and_render(tag: str, target_w_mm: np.ndarray | None, target_vn: np.ndarray | None, movable_mask: np.ndarray) -> Dict[str, Any]:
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
        out_b = TMP4_DIR / f"fengchi_{tag}.blend"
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
                TMP4_DIR,
                CFG4_DIR,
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
        quad_tmp = TMP4_DIR / f"quad_{tag}.png"
        p_stats = render_quad_diagnostic(
            o2,
            right_near["world_camera"],
            right_near["scale"],
            quad_tmp,
            TMP4_DIR,
            panel_size=512,
            stripe_freq=22.0,
            roi_box_full=(320, 320, 1120, 1120),
            full_res=1440,
        )
        img = bpy.data.images.load(str(quad_tmp), check_existing=False)
        try:
            arr = np.flipud(np.asarray(img.pixels[:], dtype=np.float32).reshape((1024, 1024, 4))).copy()
        finally:
            bpy.data.images.remove(img)
        p_stats["heatmap_panel"] = arr[512:1024, 512:1024, :3] * 255.0
        roi_box = tuple(p_stats["roi_pixel_box_panel"])
        zebra_score = compute_zebra_continuity_score(p_stats["panel_arrays"]["zebra"], roi_box=roi_box)
        div_lic = diag["normal_div_deg"][licensed]
        return {
            "panels": p_stats,
            "zebra_critic": zebra_score,
            "normal_div_max_deg": float(div_lic.max()),
            "normal_div_median_deg": float(np.median(div_lic)),
            "normal_div_gt_3deg": int(np.count_nonzero(div_lic > 3.0)),
            "cold_reopen": reopen_check,
        }

    arm0 = _eval_and_render("Arm0_Original", None, None, p3_norm["movable_mask"])
    arm1 = _eval_and_render("Arm1_Naive_Archive", p3_res["naive_shrinkwrap_world"], None, p3_norm["movable_mask"])
    arm2 = _eval_and_render("Arm2_Phase3_DualLayer", p3_res["world"], p3_norm["vertex_normals"], p3_norm["movable_mask"])
    arm3 = _eval_and_render("Arm3_Phase4_CriticGated_DualLayer", p4_res["world"], p4_norm["vertex_normals"], p4_norm["movable_mask"])

    row_nat = np.concatenate(
        [arm["panels"]["panel_arrays"]["native"] for arm in (arm0, arm1, arm2, arm3)], axis=1
    )
    row_zeb = np.concatenate(
        [arm["panels"]["panel_arrays"]["zebra"] for arm in (arm0, arm1, arm2, arm3)], axis=1
    )
    row_hea = np.concatenate(
        [arm["panels"]["heatmap_panel"] for arm in (arm0, arm1, arm2, arm3)], axis=1
    )
    grid = np.concatenate([row_nat, row_zeb, row_hea], axis=0) / 255.0
    comp_png = ART4_DIR / "fengchi_phase4_critic_zebra_ablation.png"
    save_rgba_png(grid, comp_png)

    roi = tuple(arm0["panels"]["roi_pixel_box_panel"])
    disp_p3 = np.linalg.norm(p3_res["world"] - world_mm, axis=1)
    disp_p4 = np.linalg.norm(p4_res["world"] - world_mm, axis=1)

    def _summarize_arm(arm: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "zebra_critic": arm["zebra_critic"],
            "normal_div_median_deg": arm["normal_div_median_deg"],
            "normal_div_max_deg": arm["normal_div_max_deg"],
            "normal_div_gt_3deg": arm["normal_div_gt_3deg"],
            "cold_reopen": arm["cold_reopen"],
            "optical_diff_vs_arm0": compare_optical_amplification(
                arm0["panels"]["panel_arrays"], arm["panels"]["panel_arrays"], roi
            ),
        }

    return {
        "target_vertices": n_v,
        "archive_vertices": len(arch_world_mm),
        "licensed_count": int(licensed.sum()),
        "phase3_peak_mm": float(disp_p3.max()),
        "phase3_dose_sum_mm": float(disp_p3.sum()),
        "phase4_peak_mm": float(disp_p4.max()),
        "phase4_dose_sum_mm": float(disp_p4.sum()),
        "phase4_anomaly_critic": p4_res["anomaly_critic"],
        "phase4_trust_critic": p4_res["trust_critic"],
        "phase4_recommended_mode": p4_res["recommended_mode"],
        "phase4_total_ms": p4_res["total_ms"],
        "phase4_hard_moves": {
            k: int(np.count_nonzero(disp_p4[np.isin(np.arange(n_v), idx)] > 0.0))
            for k, idx in inp048["registration"]["hard_regions"].items()
        },
        "arms": {
            "Arm0_Original": {
                "zebra_critic": arm0["zebra_critic"],
                "normal_div_median_deg": arm0["normal_div_median_deg"],
                "normal_div_gt_3deg": arm0["normal_div_gt_3deg"],
            },
            "Arm1_Naive_Archive": _summarize_arm(arm1),
            "Arm2_Phase3_DualLayer": _summarize_arm(arm2),
            "Arm3_Phase4_CriticGated_DualLayer": _summarize_arm(arm3),
        },
        "comparison_image": str(comp_png),
    }


def main() -> None:
    RUN4_DIR.mkdir(parents=True, exist_ok=True)
    TMP4_DIR.mkdir(parents=True, exist_ok=True)
    CFG4_DIR.mkdir(parents=True, exist_ok=True)
    ART4_DIR.mkdir(parents=True, exist_ok=True)

    t0 = perf_counter_ns()
    exp_l = run_experiment_l_non_interference_and_bad_donors()
    exp_m = run_experiment_m_facecap_hybrid()
    exp_n = run_experiment_n_artec_hybrid_pareto()
    exp_o = run_experiment_o_fengchi_zebra_critic()

    results = {
        "experiment_l_non_interference_and_bad_donors": exp_l,
        "experiment_m_facecap_hybrid": exp_m,
        "experiment_n_artec_hybrid_pareto": exp_n,
        "experiment_o_fengchi_zebra_critic": exp_o,
        "total_phase4_wall_s": (perf_counter_ns() - t0) / 1e9,
    }
    out_repo = REPO_ROOT / "m6_variational_lab" / "PHASE4_RESULTS.json"
    out_art = ART4_DIR / "PHASE4_RESULTS.json"
    txt = json.dumps(results, ensure_ascii=False, indent=2) + "\n"
    out_repo.write_text(txt, encoding="utf-8")
    out_art.write_text(txt, encoding="utf-8")
    print("PHASE4_DONE_JSON:", str(out_repo))


if __name__ == "__main__":
    main()
