"""Phase 3 Breakthrough Experimental Suite: Cross-Topology Differential Transfer.

Runs Experiments H, I, J, and K inside isolated Blender 5.2.1 LTS processes:
  - Exp H: LeePerrySmith decimated/rotated heterogeneous mesh -> original high-detail cheek
  - Exp I: FaceCap decimated neutral mesh -> active squint expression dented cheek
  - Exp J: Frozen Artec 524-face benchmark using ONLY mirrored contralateral eye (0 history)
  - Exp K: Fengchi V21 (28,318v, 935 rebuilt faces) <- Pre-transplant ARCHIVE_NATIVE (27,560v)
           coupled with Phase 2 Dual-Layer isolated custom normals & cold reopen editability.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
from time import perf_counter_ns
from typing import Any, Dict, List

import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from m6_variational_lab.cad_reflex_renderer import (  # noqa: E402
    compare_optical_amplification,
    compute_mesh_diagnostic_scalars,
    render_quad_diagnostic,
    save_rgba_png,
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

RUN3_DIR = Path(r"D:\HumanEye\runs\M6-VARIATIONAL-MANIFOLD-003")
TMP3_DIR = RUN3_DIR / "tmp"
CFG3_DIR = RUN3_DIR / "blender_cfg"
ART3_DIR = RUN3_DIR / "artifacts"

WIND_ARCHIVE_NPZ = Path(r"D:\HumanEye\runs\M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076\wind\construct_001\ARCHIVE_NATIVE.npz")


def _decimate_object(obj, ratio: float, apply_rigid: bool = False):
    import bpy  # type: ignore

    dec = obj.modifiers.new("DecimateRef", type="DECIMATE")
    dec.ratio = float(ratio)
    bpy.context.view_layer.update()
    verts, faces = _extract_blender_mesh_arrays(obj)
    obj.modifiers.remove(dec)
    if apply_rigid:
        th = np.radians(6.0)
        R = np.array([[np.cos(th), -np.sin(th), 0.0], [np.sin(th), np.cos(th), 0.0], [0.0, 0.0, 1.0]])
        verts = (verts @ R.T) + np.array([0.08, -0.06, 0.12])
    return verts, faces


def run_experiment_h_lee_heterogeneous() -> Dict[str, Any]:
    """Experiment H: Decimated & rotated heterogeneous LeePerrySmith -> high-res dented cheek."""
    import bpy  # type: ignore

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(LEE_GLB))
    obj = bpy.data.objects["LeePerrySmith"]
    healthy_w, faces = _extract_blender_mesh_arrays(obj)

    # Create heterogeneous decimated + rigidly perturbed reference mesh
    ref_w, ref_f = _decimate_object(obj, ratio=0.55, apply_rigid=True)

    vn = compute_vertex_normals(healthy_w, faces)
    front_lee = (vn[:, 1] < -0.55) & (healthy_w[:, 0] > 0.35) & (healthy_w[:, 0] < 1.8) & (healthy_w[:, 2] > -0.6) & (healthy_w[:, 2] < 0.5)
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

    rows: List[Dict[str, Any]] = []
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

        xt = transfer_differential_detail_cross_topology(
            dented, faces, ref_w, ref_f, licensed, hard, fold_increase_max_deg=12.0, run_icp=True
        )
        rms_naive = float(np.sqrt(np.mean(np.sum((xt["naive_shrinkwrap_world"][licensed] - healthy_w[licensed]) ** 2, axis=1))))
        rms_xt = float(np.sqrt(np.mean(np.sum((xt["world"][licensed] - healthy_w[licensed]) ** 2, axis=1))))

        rows.append(
            {
                "condition": sname,
                "target_vertices": len(healthy_w),
                "ref_decimated_vertices": len(ref_w),
                "licensed_vertices": int(licensed.sum()),
                "collar_rms": xt["collar_rms"],
                "rms_before": rms_before,
                "phase1_zero_ref_pct": 100.0 * (rms_before - rms_p1) / max(rms_before, 1e-12),
                "naive_shrinkwrap_pct": 100.0 * (rms_before - rms_naive) / max(rms_before, 1e-12),
                "cross_topo_diff_pct": 100.0 * (rms_before - rms_xt) / max(rms_before, 1e-12),
                "hard_drift": float(np.max(np.linalg.norm(xt["world"][hard] - dented[hard], axis=1))),
                "safety_passed": xt["safety"]["passed"],
                "total_ms": xt["total_ms"],
            }
        )
    return {"cases": rows}


def run_experiment_i_facecap_cross_expr() -> Dict[str, Any]:
    """Experiment I: FaceCap decimated neutral -> active squint expression dented cheek."""
    import bpy  # type: ignore

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(FACECAP_GLB))
    obj = bpy.data.objects["Mesh_2"]

    # Reference = decimated NEUTRAL mesh (different topology & expression!)
    # Remove shape keys temporarily on a copy or evaluate Basis before squint
    if obj.data.shape_keys:
        for kb in obj.data.shape_keys.key_blocks:
            kb.value = 0.0
    bpy.context.view_layer.update()
    # Apply decimate on duplicate to get heterogeneous neutral reference
    obj_ref = obj.copy()
    obj_ref.data = obj.data.copy()
    bpy.context.scene.collection.objects.link(obj_ref)
    if obj_ref.data.shape_keys:
        obj_ref.shape_key_clear()
    ref_w, ref_f = _decimate_object(obj_ref, ratio=0.65, apply_rigid=False)
    bpy.data.objects.remove(obj_ref, do_unlink=True)

    # Target = active squint expression on original topology
    if obj.data.shape_keys:
        for kname, val in (("cheekSquint_L", 0.85), ("eyeSquint_L", 0.65), ("mouthSmile_L", 0.4)):
            if kname in obj.data.shape_keys.key_blocks:
                obj.data.shape_keys.key_blocks[kname].value = val
    bpy.context.view_layer.update()
    healthy_expr_w, faces = _extract_blender_mesh_arrays(obj)

    vn = compute_vertex_normals(healthy_expr_w, faces)
    front_mask = (vn[:, 1] < -0.55) & (healthy_expr_w[:, 0] > 0.15) & (healthy_expr_w[:, 0] < 0.65) & (healthy_expr_w[:, 2] > -0.25) & (healthy_expr_w[:, 2] < 0.10)
    cand = np.flatnonzero(front_mask)
    anchor = cand[int(np.argmin(np.linalg.norm(healthy_expr_w[cand] - np.array([0.36, -0.75, -0.05]), axis=1)))]
    anchor_pos = healthy_expr_w[anchor]
    patch_radius = 0.28
    dist = np.linalg.norm(healthy_expr_w - anchor_pos, axis=1)
    licensed = (dist <= patch_radius) & (np.dot(vn, vn[anchor]) > 0.35)
    outer_ring, _ = expand_rings(licensed, faces, rings=1)
    hard = (outer_ring & ~licensed) | (licensed & (healthy_expr_w[:, 2] > anchor_pos[2] + 0.60 * patch_radius))
    licensed &= ~hard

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

        xt = transfer_differential_detail_cross_topology(
            dented, faces, ref_w, ref_f, licensed, hard, fold_increase_max_deg=12.0, run_icp=True
        )
        rms_naive = float(np.sqrt(np.mean(np.sum((xt["naive_shrinkwrap_world"][licensed] - healthy_expr_w[licensed]) ** 2, axis=1))))
        rms_xt = float(np.sqrt(np.mean(np.sum((xt["world"][licensed] - healthy_expr_w[licensed]) ** 2, axis=1))))

        rows.append(
            {
                "condition": sname,
                "target_expr_vertices": len(healthy_expr_w),
                "ref_neutral_decimated_vertices": len(ref_w),
                "licensed_vertices": int(licensed.sum()),
                "collar_rms": xt["collar_rms"],
                "rms_before": rms_before,
                "phase1_zero_ref_pct": 100.0 * (rms_before - rms_p1) / max(rms_before, 1e-12),
                "naive_shrinkwrap_pct": 100.0 * (rms_before - rms_naive) / max(rms_before, 1e-12),
                "cross_topo_diff_pct": 100.0 * (rms_before - rms_xt) / max(rms_before, 1e-12),
                "hard_drift": float(np.max(np.linalg.norm(xt["world"][hard] - dented[hard], axis=1))),
                "safety_passed": xt["safety"]["passed"],
                "total_ms": xt["total_ms"],
            }
        )
    return {"cases": rows}


def run_experiment_j_artec_contralateral() -> Dict[str, Any]:
    """Experiment J: Artec 524-face benchmark with ZERO historical mesh — mirrored contralateral eye only."""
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

    # IMPORTANT: Hide original_mm completely from the solver! Pass baseline_mm itself mirrored across X=0!
    xt_contra = transfer_differential_detail_cross_topology(
        baseline_mm,
        faces,
        baseline_mm,
        faces,
        allowed,
        hard_union,
        mirror_axis=0,
        mirror_plane_coord=0.0,
        fold_increase_max_deg=fold_limit,
        run_icp=True,
        crop_pad_factor=0.65,
    )

    score_diff = _score_artec_exact(
        xt_contra["world"], baseline_mm, original_mm, faces, direction, allowed, damaged, hard_dict, patch, tol_mm, fold_limit
    )
    score_naive = _score_artec_exact(
        xt_contra["naive_shrinkwrap_world"], baseline_mm, original_mm, faces, direction, allowed, damaged, hard_dict, patch, tol_mm, fold_limit
    )

    # Also test natural bilateral asymmetry ceiling: run the SAME contralateral transfer on HEALTHY original_mm!
    xt_asymmetry = transfer_differential_detail_cross_topology(
        original_mm,
        faces,
        original_mm,
        faces,
        allowed,
        hard_union,
        mirror_axis=0,
        mirror_plane_coord=0.0,
        fold_increase_max_deg=fold_limit,
        run_icp=True,
        crop_pad_factor=0.65,
    )
    asym_disp = np.linalg.norm(xt_asymmetry["world"] - original_mm, axis=1)

    return {
        "collar_rms_mm": xt_contra["collar_rms"],
        "collar_max_err_mm": xt_contra["collar_max_err"],
        "total_ms": xt_contra["total_ms"],
        "contralateral_diff_transfer_score": score_diff,
        "contralateral_naive_mirror_score": score_naive,
        "healthy_bilateral_asymmetry_ceiling": {
            "rms_mm_on_524_faces_if_healthy": float(np.sqrt(np.mean(asym_disp[allowed] ** 2))),
            "peak_mm_on_licensed": float(asym_disp[allowed].max()),
        },
    }


def run_experiment_k_fengchi_archive_dual_layer() -> Dict[str, Any]:
    """Experiment K: Fengchi V21 (28,318v) <- Pre-transplant ARCHIVE_NATIVE (27,560v) + Dual-Layer Normals."""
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

    # Cross-topology differential transfer from 27,560-v ARCHIVE_NATIVE -> 28,318-v V21
    xt_res = transfer_differential_detail_cross_topology(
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
    # Match custom normals to the transferred geometry via Phase 2 normal fairing
    norm_res = solve_protected_normal_fairing(
        xt_res["world"], faces, orig_vn, licensed, hard_union, geom_weight=2.0
    )

    def _eval_and_render(tag: str, target_w_mm: np.ndarray | None, target_vn: np.ndarray | None) -> Dict[str, Any]:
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
            apply_isolated_custom_normals(
                o, target_vn, norm_res["movable_mask"], orig_loop_n, orig_raw_custom, orig_sharp_e
            )
        out_b = TMP3_DIR / f"fengchi_{tag}.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(out_b))

        reopen_check = None
        if target_w_mm is not None or target_vn is not None:
            reopen_check = verify_dual_layer_cold_reopen(
                out_b,
                obj_name,
                orig_raw_custom,
                orig_loop_n,
                norm_res["movable_mask"],
                BLENDER_EXE,
                TMP3_DIR,
                CFG3_DIR,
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
        quad_tmp = TMP3_DIR / f"quad_{tag}.png"
        p_stats = render_quad_diagnostic(
            o2,
            right_near["world_camera"],
            right_near["scale"],
            quad_tmp,
            TMP3_DIR,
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
        div_lic = diag["normal_div_deg"][licensed]
        return {
            "panels": p_stats,
            "normal_div_max_deg": float(div_lic.max()),
            "normal_div_median_deg": float(np.median(div_lic)),
            "normal_div_gt_3deg": int(np.count_nonzero(div_lic > 3.0)),
            "cold_reopen": reopen_check,
        }

    arm0 = _eval_and_render("Arm0_Original", None, None)
    arm_naive = _eval_and_render("Arm_Naive_Archive", xt_res["naive_shrinkwrap_world"], None)
    arm_xt_dl = _eval_and_render("Arm_CrossTopo_DualLayer", xt_res["world"], norm_res["vertex_normals"])

    # Save 3-col x 3-row visual comparison: [Native; Zebra; Heatmap] x [Original, NaiveArchive, CrossTopo+DualLayer]
    row_nat = np.concatenate([arm0["panels"]["panel_arrays"]["native"], arm_naive["panels"]["panel_arrays"]["native"], arm_xt_dl["panels"]["panel_arrays"]["native"]], axis=1)
    row_zeb = np.concatenate([arm0["panels"]["panel_arrays"]["zebra"], arm_naive["panels"]["panel_arrays"]["zebra"], arm_xt_dl["panels"]["panel_arrays"]["zebra"]], axis=1)
    row_hea = np.concatenate([arm0["panels"]["heatmap_panel"], arm_naive["panels"]["heatmap_panel"], arm_xt_dl["panels"]["heatmap_panel"]], axis=1)
    grid = np.concatenate([row_nat, row_zeb, row_hea], axis=0) / 255.0
    save_rgba_png(grid, ART3_DIR / "fengchi_phase3_cross_topo_dual_layer.png")

    disp_naive = np.linalg.norm(xt_res["naive_shrinkwrap_world"] - world_mm, axis=1)
    disp_xt = np.linalg.norm(xt_res["world"] - world_mm, axis=1)
    roi = tuple(arm0["panels"]["roi_pixel_box_panel"])

    return {
        "target_vertices": n_v,
        "archive_vertices": len(arch_world_mm),
        "licensed_count": int(licensed.sum()),
        "collar_rms_mm": xt_res["collar_rms"],
        "collar_max_err_mm": xt_res["collar_max_err"],
        "total_transfer_ms": xt_res["total_ms"],
        "naive_archive": {
            "alpha_clamped": xt_res["naive_alpha"],
            "peak_mm": float(disp_naive.max()),
            "dose_sum_mm": float(disp_naive.sum()),
            "safety": xt_res["naive_safety"],
            "normal_div_median_deg": arm_naive["normal_div_median_deg"],
            "cold_reopen": arm_naive["cold_reopen"],
        },
        "cross_topo_dual_layer": {
            "alpha": xt_res["alpha"],
            "peak_mm": float(disp_xt.max()),
            "dose_sum_mm": float(disp_xt.sum()),
            "safety": xt_res["safety"],
            "hard_moves": {k: int(np.count_nonzero(disp_xt[np.isin(np.arange(n_v), idx)] > 0.0)) for k, idx in inp048["registration"]["hard_regions"].items()},
            "normal_div_median_deg": arm_xt_dl["normal_div_median_deg"],
            "normal_div_gt_3deg": arm_xt_dl["normal_div_gt_3deg"],
            "cold_reopen": arm_xt_dl["cold_reopen"],
            "optical_diff_vs_arm0": compare_optical_amplification(
                arm0["panels"]["panel_arrays"], arm_xt_dl["panels"]["panel_arrays"], roi
            ),
        },
        "comparison_image": str(ART3_DIR / "fengchi_phase3_cross_topo_dual_layer.png"),
    }


def main() -> None:
    RUN3_DIR.mkdir(parents=True, exist_ok=True)
    TMP3_DIR.mkdir(parents=True, exist_ok=True)
    CFG3_DIR.mkdir(parents=True, exist_ok=True)
    ART3_DIR.mkdir(parents=True, exist_ok=True)

    t0 = perf_counter_ns()
    exp_h = run_experiment_h_lee_heterogeneous()
    exp_i = run_experiment_i_facecap_cross_expr()
    exp_j = run_experiment_j_artec_contralateral()
    exp_k = run_experiment_k_fengchi_archive_dual_layer()

    results = {
        "experiment_h_lee_heterogeneous": exp_h,
        "experiment_i_facecap_cross_expr": exp_i,
        "experiment_j_artec_contralateral": exp_j,
        "experiment_k_fengchi_archive_dual_layer": exp_k,
        "total_phase3_wall_s": (perf_counter_ns() - t0) / 1e9,
    }
    out_repo = REPO_ROOT / "m6_variational_lab" / "PHASE3_RESULTS.json"
    out_art = ART3_DIR / "PHASE3_RESULTS.json"
    txt = json.dumps(results, ensure_ascii=False, indent=2) + "\n"
    out_repo.write_text(txt, encoding="utf-8")
    out_art.write_text(txt, encoding="utf-8")
    print("PHASE3_DONE_JSON:", str(out_repo))


if __name__ == "__main__":
    main()
