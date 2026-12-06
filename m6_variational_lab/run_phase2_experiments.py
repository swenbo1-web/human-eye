"""Phase 2 Breakthrough Experimental Suite (Experiments E, F, G).

Runs inside isolated Blender 5.2.1 LTS processes on codex/m6-variational-manifold-001:
  - Exp E: Fengchi V21 4-Arm Dual-Layer Ablation (GeoOnly vs NormalOnly vs Joint)
           with byte-exact custom_normal protection and downstream +1mm editability check.
  - Exp F: Sparse CSR + PCG Acceleration & Scaling Benchmark on Artec 524 + 2500-v grid.
  - Exp G: Primal-Dual Active-Set (PDAS) De-Interpenetration vs Naive & Phase 1
           plus real-asset LeePerrySmith curved shell collision resolution.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
from time import perf_counter_ns
from typing import Any, Dict, List, Tuple

import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from m6_variational_lab.cad_reflex_renderer import (  # noqa: E402
    compare_optical_amplification,
    compute_mesh_diagnostic_scalars,
    render_quad_diagnostic,
    save_rgba_png,
)
from m6_variational_lab.dual_layer_solver import (  # noqa: E402
    apply_isolated_custom_normals,
    read_blender_loop_normals_and_vertex_avg,
    solve_dual_layer_joint,
    solve_protected_normal_fairing,
    verify_dual_layer_cold_reopen,
)
from m6_variational_lab.manifold_solver import (  # noqa: E402
    _point_to_triangles_signed_distance,
    build_submesh_context,
    compute_vertex_normals,
    expand_rings,
    resolve_interpenetration,
    solve_reference_guided_biharmonic,
)
from m6_variational_lab.run_breakthrough_suite import (  # noqa: E402
    ARTEC_BIND,
    ARTEC_INPUT,
    BLENDER_EXE,
    GALLERY_JSON,
    LEE_GLB,
    WIND_048_INPUT,
    WIND_BLEND,
    _boundary_angles,
    _extract_blender_mesh_arrays,
    _make_curved_shell_pair,
    _score_artec_exact,
    _sha256_check,
)
from m6_variational_lab.sparse_variational import (  # noqa: E402
    resolve_interpenetration_primal_dual,
    solve_sparse_biharmonic_fairing,
    solve_sparse_reference_transfer,
)
from m6_variational_lab.test_manifold_solver import make_grid_mesh  # noqa: E402

RUN2_DIR = Path(r"D:\HumanEye\runs\M6-VARIATIONAL-MANIFOLD-002")
TMP2_DIR = RUN2_DIR / "tmp"
CFG2_DIR = RUN2_DIR / "blender_cfg"
ART2_DIR = RUN2_DIR / "artifacts"


def _render_arm_panels(
    blend_path: Path,
    obj_name: str,
    world_camera: Any,
    ortho_scale: float,
    out_quad_tmp: Path,
) -> Dict[str, Any]:
    import bpy  # type: ignore

    bpy.ops.wm.open_mainfile(filepath=str(blend_path))
    obj = bpy.data.objects[obj_name]
    if obj.data.shape_keys is not None:
        for kb in obj.data.shape_keys.key_blocks:
            if kb.name != "Basis":
                kb.value = 1.0
        bpy.context.view_layer.update()

    diag = compute_mesh_diagnostic_scalars(obj)
    stats = render_quad_diagnostic(
        obj,
        world_camera,
        ortho_scale,
        out_quad_tmp,
        TMP2_DIR,
        panel_size=512,
        stripe_freq=22.0,
        roi_box_full=(320, 320, 1120, 1120),
        full_res=1440,
    )
    # Also read rendered heatmap panel from out_quad_tmp so we can build 4x3 ablation grid
    import bpy as _bpy

    img = _bpy.data.images.load(str(out_quad_tmp), check_existing=False)
    try:
        arr = np.asarray(img.pixels[:], dtype=np.float32).reshape((1024, 1024, 4))
        arr = np.flipud(arr).copy()
    finally:
        _bpy.data.images.remove(img)
    stats["heatmap_panel"] = arr[512:1024, 512:1024, :3] * 255.0
    stats["diag_normal_div_deg"] = diag["normal_div_deg"]
    return stats


def run_experiment_e_fengchi_dual_layer() -> Dict[str, Any]:
    """Experiment E: Fengchi V21 4-Arm Dual-Layer Ablation."""
    import bpy  # type: ignore

    inp048 = json.loads(WIND_048_INPUT.read_bytes())
    gallery = json.loads(GALLERY_JSON.read_bytes())
    wind_src = gallery["cases"]["wind"]["sources"]["current"]
    obj_name = inp048["registration"]["object_name"]
    skin_slots = set(wind_src["skin_material_slots"])
    right_near = wind_src["views"]["right_near"]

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

    # Solve Arm1 (GeoOnly), Arm2 (NormalOnly), Arm3 (DualLayer Joint)
    geo_only = solve_sparse_biharmonic_fairing(world_mm, faces, licensed, hard_union, fold_increase_max_deg=8.0)
    norm_only = solve_protected_normal_fairing(world_mm, faces, orig_vn, licensed, hard_union, geom_weight=2.0)
    dual_joint = solve_dual_layer_joint(
        world_mm, faces, orig_vn, licensed, hard_union, geom_weight_for_normals=2.0, fold_increase_max_deg=8.0
    )

    arms_data: Dict[str, Any] = {}
    arm_panels: Dict[str, Dict[str, Any]] = {}

    def _save_and_evaluate_arm(
        arm_name: str,
        target_world_mm: Optional[np.ndarray],
        target_vn: Optional[np.ndarray],
        movable_mask: np.ndarray,
        solve_ms: float,
    ) -> None:
        bpy.ops.wm.open_mainfile(filepath=str(WIND_BLEND))
        o = bpy.data.objects[obj_name]
        sk_name = None
        if target_world_mm is not None:
            if o.data.shape_keys is None:
                o.shape_key_add(name="Basis", from_mix=False)
            sk_name = f"Human Eye · {arm_name}"
            kb = o.shape_key_add(name=sk_name, from_mix=False)
            mw_inv = np.asarray(o.matrix_world.inverted(), dtype=np.float64)
            target_m = target_world_mm / 1000.0
            local_t = (target_m @ mw_inv[:3, :3].T) + mw_inv[:3, 3]
            kb.data.foreach_set("co", local_t.astype(np.float32).ravel())
            kb.value = 1.0
            bpy.context.view_layer.update()

        if target_vn is not None:
            apply_isolated_custom_normals(
                o, target_vn, movable_mask, orig_loop_n, orig_raw_custom, orig_sharp_e
            )

        out_blend = TMP2_DIR / f"fengchi_{arm_name}.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(out_blend))

        reopen_check = verify_dual_layer_cold_reopen(
            out_blend,
            obj_name,
            orig_raw_custom,
            orig_loop_n,
            movable_mask,
            BLENDER_EXE,
            TMP2_DIR,
            CFG2_DIR,
            shape_key_name=sk_name,
        )
        p_stats = _render_arm_panels(
            out_blend,
            obj_name,
            right_near["world_camera"],
            right_near["scale"],
            TMP2_DIR / f"quad_{arm_name}.png",
        )
        arm_panels[arm_name] = p_stats
        div_lic = p_stats["diag_normal_div_deg"][licensed]
        arms_data[arm_name] = {
            "solve_ms": solve_ms,
            "licensed_normal_div_max_deg": float(div_lic.max()),
            "licensed_normal_div_median_deg": float(np.median(div_lic)),
            "licensed_normal_div_gt_3deg": int(np.count_nonzero(div_lic > 3.0)),
            "cold_reopen_editability": reopen_check,
        }

    # Arm0_Original
    arm0_stats = _render_arm_panels(
        WIND_BLEND, obj_name, right_near["world_camera"], right_near["scale"], TMP2_DIR / "quad_Arm0_Original.png"
    )
    arm_panels["Arm0_Original"] = arm0_stats
    div0 = arm0_stats["diag_normal_div_deg"][licensed]
    arms_data["Arm0_Original"] = {
        "solve_ms": 0.0,
        "licensed_normal_div_max_deg": float(div0.max()),
        "licensed_normal_div_median_deg": float(np.median(div0)),
        "licensed_normal_div_gt_3deg": int(np.count_nonzero(div0 > 3.0)),
    }

    _save_and_evaluate_arm("Arm1_GeoOnly", geo_only["world"], None, licensed, geo_only["solve_ms"])
    _save_and_evaluate_arm("Arm2_NormalOnly", None, norm_only["vertex_normals"], norm_only["movable_mask"], norm_only["solve_ms"])
    _save_and_evaluate_arm("Arm3_DualLayer_Joint", dual_joint["world"], dual_joint["vertex_normals"], dual_joint["movable_mask"], dual_joint["total_solve_ms"])

    # Compute optical difference relative to Arm0_Original
    roi = tuple(arm0_stats["roi_pixel_box_panel"])
    for aname in ("Arm1_GeoOnly", "Arm2_NormalOnly", "Arm3_DualLayer_Joint"):
        arms_data[aname]["optical_diff_vs_arm0"] = compare_optical_amplification(
            arm_panels["Arm0_Original"]["panel_arrays"],
            arm_panels[aname]["panel_arrays"],
            roi,
        )

    # Assemble 4-column x 3-row visual ablation matrix: [Native; Zebra; Heatmap] x [Arm0, Arm1, Arm2, Arm3]
    order = ("Arm0_Original", "Arm1_GeoOnly", "Arm2_NormalOnly", "Arm3_DualLayer_Joint")
    row_native = np.concatenate([arm_panels[k]["panel_arrays"]["native"] for k in order], axis=1)
    row_zebra = np.concatenate([arm_panels[k]["panel_arrays"]["zebra"] for k in order], axis=1)
    row_heat = np.concatenate([arm_panels[k]["heatmap_panel"] for k in order], axis=1)
    grid = np.concatenate([row_native, row_zebra, row_heat], axis=0) / 255.0
    save_rgba_png(grid, ART2_DIR / "fengchi_dual_layer_ablation.png")

    return {
        "licensed_count": int(licensed.sum()),
        "hard_counts": {k: int(m.sum()) for k, m in hard_dict.items()},
        "arms": arms_data,
        "ablation_image": str(ART2_DIR / "fengchi_dual_layer_ablation.png"),
    }


def run_experiment_f_sparse_scaling() -> Dict[str, Any]:
    """Experiment F: Sparse Acceleration on Artec 524 + Large-Scale PCG Scaling."""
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

    # Compare Phase 1 Dense vs Phase 2 Sparse on exact Artec 953 vertices
    p1 = solve_reference_guided_biharmonic(
        baseline_mm, original_mm, faces, allowed, hard_union, lap_weight=20.0, pos_weight=1.0, fold_increase_max_deg=fold_limit
    )
    p2_chol = solve_sparse_reference_transfer(
        baseline_mm, original_mm, faces, allowed, hard_union, lap_weight=20.0, pos_weight=1.0, dense_threshold=1200, fold_increase_max_deg=fold_limit
    )
    p2_pcg = solve_sparse_reference_transfer(
        baseline_mm, original_mm, faces, allowed, hard_union, lap_weight=20.0, pos_weight=1.0, dense_threshold=10, fold_increase_max_deg=fold_limit
    )

    s_p1 = _score_artec_exact(p1["world"], baseline_mm, original_mm, faces, direction, allowed, damaged, hard_dict, patch, tol_mm, fold_limit)
    s_p2 = _score_artec_exact(p2_chol["world"], baseline_mm, original_mm, faces, direction, allowed, damaged, hard_dict, patch, tol_mm, fold_limit)
    s_pcg = _score_artec_exact(p2_pcg["world"], baseline_mm, original_mm, faces, direction, allowed, damaged, hard_dict, patch, tol_mm, fold_limit)

    # Scaling curve on grid meshes with ~300, ~950, ~2500 movable vertices
    scaling_rows = []
    for n_grid, r_frac in ((29, 0.36), (43, 0.42), (65, 0.44)):
        clean, g_faces = make_grid_mesh(n_grid, n_grid, 20.0)
        r = np.linalg.norm(clean[:, :2], axis=1)
        lic = r <= (20.0 * r_frac)
        dented = clean.copy()
        dented[:, 2] -= np.where(r < 5.0, 0.6 * np.exp(-(r ** 2) / 6.0), 0.0)
        n_mov = int(lic.sum())

        p1_ms = None
        if n_mov <= 1100:
            t0 = perf_counter_ns()
            ctx1 = build_submesh_context(dented, g_faces, lic)
            _ = solve_reference_guided_biharmonic(dented, clean, g_faces, lic)
            p1_ms = (perf_counter_ns() - t0) / 1e6

        res_sparse = solve_sparse_reference_transfer(dented, clean, g_faces, lic, dense_threshold=1200)
        scaling_rows.append(
            {
                "grid_vertices": len(clean),
                "movable_vertices": n_mov,
                "phase1_dense_ms": p1_ms,
                "phase2_sparse_ms": res_sparse["solve_ms"],
                "phase2_assemble_ms": res_sparse["assemble_ms"],
                "phase2_mode": res_sparse["solve_mode"],
            }
        )

    return {
        "artec_953_comparison": {
            "phase1_dense_ms": p1["solve_ms"],
            "phase2_sparse_cholesky_ms": p2_chol["solve_ms"],
            "phase2_sparse_assemble_ms": p2_chol["assemble_ms"],
            "phase2_pcg_ms": p2_pcg["solve_ms"],
            "speedup_cholesky_vs_phase1": p1["solve_ms"] / max(p2_chol["solve_ms"], 1e-6),
            "parity_max_world_diff_mm": float(np.max(np.linalg.norm(p1["world"] - p2_chol["world"], axis=1))),
            "pcg_vs_cholesky_max_diff_mm": float(np.max(np.linalg.norm(p2_pcg["world"] - p2_chol["world"], axis=1))),
            "phase1_score": s_p1,
            "phase2_cholesky_score": s_p2,
            "phase2_pcg_score": s_pcg,
        },
        "scaling_curve": scaling_rows,
    }


def _render_deinterpenetration_pair(
    v_in: np.ndarray,
    f_in: np.ndarray,
    v_out_before: np.ndarray,
    v_out_after: np.ndarray,
    f_out: np.ndarray,
    out_png: Path,
) -> None:
    """Render side-by-side 3D view of LeePerrySmith inner mesh vs outer cloth before/after PDAS."""
    import bpy  # type: ignore
    from mathutils import Vector  # type: ignore

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"

    def make_obj(name: str, verts: np.ndarray, faces: np.ndarray, color: Tuple[float, float, float, float]):
        m = bpy.data.meshes.new(name + "_mesh")
        m.from_pydata(verts.tolist(), [], faces.tolist())
        m.polygons.foreach_set("use_smooth", [True] * len(m.polygons))
        m.update()
        o = bpy.data.objects.new(name, m)
        scene.collection.objects.link(o)
        mat = bpy.data.materials.new(name + "_mat")
        mat.use_nodes = True
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = color
        bsdf.inputs["Roughness"].default_value = 0.45
        m.materials.append(mat)
        return o

    # Lights & Camera facing -Y (front of LeePerrySmith)
    ldata = bpy.data.lights.new("Sun", type="SUN")
    ldata.energy = 2.5
    lobj = bpy.data.objects.new("Sun", ldata)
    scene.collection.objects.link(lobj)
    lobj.location = (1.5, -5.0, 2.5)
    lobj.rotation_euler = Vector((-1.0, 2.5, -1.0)).to_track_quat("-Z", "Y").to_euler()

    center = np.mean(v_in, axis=0)
    cam_data = bpy.data.cameras.new("Cam")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = float(np.max(v_in.max(axis=0) - v_in.min(axis=0))) * 1.35
    cam_obj = bpy.data.objects.new("Cam", cam_data)
    scene.collection.objects.link(cam_obj)
    # 25 deg oblique camera from -Y/+X/+Z to highlight depth & collision
    cam_pos = center + np.array([1.2, -4.5, 0.8])
    cam_obj.location = tuple(cam_pos.tolist())
    cam_obj.rotation_euler = Vector((center - cam_pos).tolist()).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam_obj

    scene.render.resolution_x = 720
    scene.render.resolution_y = 720
    scene.render.image_settings.file_format = "PNG"

    o_in = make_obj("InnerBody", v_in, f_in, (0.85, 0.22, 0.18, 1.0))  # Coral-Red body pokes through
    o_out = make_obj("OuterShell", v_out_before, f_out, (0.20, 0.68, 0.85, 1.0))  # Cyan armor/cloth

    tmp_p = TMP2_DIR / "_pdas_tmp.png"
    scene.render.filepath = str(tmp_p)
    bpy.ops.render.render(write_still=True)
    img_b = bpy.data.images.load(str(tmp_p), check_existing=False)
    arr_b = np.flipud(np.asarray(img_b.pixels[:], dtype=np.float32).reshape((720, 720, 4))).copy()
    bpy.data.images.remove(img_b)

    o_out.data.vertices.foreach_set("co", v_out_after.astype(np.float32).ravel())
    o_out.data.update()
    bpy.context.view_layer.update()
    bpy.ops.render.render(write_still=True)
    img_a = bpy.data.images.load(str(tmp_p), check_existing=False)
    arr_a = np.flipud(np.asarray(img_a.pixels[:], dtype=np.float32).reshape((720, 720, 4))).copy()
    bpy.data.images.remove(img_a)

    pair = np.concatenate([arr_b, arr_a], axis=1)
    save_rgba_png(pair, out_png)
    if tmp_p.exists():
        tmp_p.unlink()


def run_experiment_g_pdas_deinterpenetration() -> Dict[str, Any]:
    """Experiment G: PDAS vs Naive & Phase 1 + Real LeePerrySmith Shell Collision."""
    import bpy  # type: ignore

    min_gap = 0.12
    scenarios = (
        ("broad_shallow_0.35", 0.35, 14.0),
        ("broad_deep_1.15", 1.15, 14.0),
        ("localized_poke_0.70", 0.70, 2.2),
        ("localized_poke_1.15", 1.15, 2.2),
    )
    synthetic_rows = []
    for label, pen_depth, sigma2 in scenarios:
        v_in, f_in, v_out, f_out = _make_curved_shell_pair(
            nx=23, ny=23, span=20.0, pen_depth=pen_depth, sigma2=sigma2
        )
        r = np.linalg.norm(v_out[:, :2], axis=1)
        licensed = r <= 7.5
        hard = r > 7.5

        ctx = build_submesh_context(v_out, f_out, licensed, hard)
        I = ctx.internal_local_mask
        A_II = ctx.biharmonic_matrix[np.ix_(I, I)]

        iv0, iv1, iv2 = v_in[f_in[:, 0]], v_in[f_in[:, 1]], v_in[f_in[:, 2]]
        ifn = np.cross(iv1 - iv0, iv2 - iv0)
        ifn = np.divide(ifn, np.maximum(np.linalg.norm(ifn, axis=1, keepdims=True), 1e-15))
        ivn = compute_vertex_normals(v_in, f_in)
        sd_init, push_n = _point_to_triangles_signed_distance(v_out[licensed], v_in, f_in, ifn, ivn)
        naive_out = v_out.copy()
        viol = sd_init < min_gap
        lic_ids = np.flatnonzero(licensed)
        naive_out[lic_ids[viol]] += (min_gap - sd_init[viol] + 1e-5)[:, None] * push_n[viol]
        naive_angles = _boundary_angles(v_out, naive_out, f_out, np.any(naive_out != v_out, axis=1), 8.0)
        u_naive = (naive_out[ctx.sub_vertex_ids] - v_out[ctx.sub_vertex_ids])[I]
        e_naive = float(np.sum(u_naive * (A_II @ u_naive)))

        mono = resolve_interpenetration(v_out, f_out, v_in, f_in, licensed, hard, min_gap=min_gap, fold_increase_max_deg=45.0)
        u_mono = (mono["world"][ctx.sub_vertex_ids] - v_out[ctx.sub_vertex_ids])[I]
        e_mono = float(np.sum(u_mono * (A_II @ u_mono)))

        pdas = resolve_interpenetration_primal_dual(v_out, f_out, v_in, f_in, licensed, hard, min_gap=min_gap, fold_increase_max_deg=45.0)
        e_pdas = pdas["bending_energy"]

        synthetic_rows.append(
            {
                "case": label,
                "initial_penetrating_count": pdas["initial_penetrating_count"],
                "naive_bending_energy": e_naive,
                "naive_max_fold_deg": naive_angles.get("max_fold_increase_deg", 0.0),
                "phase1_mono_bending_energy": e_mono,
                "phase1_mono_max_fold_deg": mono["safety"]["max_fold_increase_deg"],
                "phase1_mono_ms": mono["solve_ms"],
                "pdas_bending_energy": e_pdas,
                "pdas_energy_vs_naive_pct": 100.0 * (e_naive - e_pdas) / max(e_naive, 1e-12),
                "pdas_energy_vs_mono_pct": 100.0 * (e_mono - e_pdas) / max(e_mono, 1e-12),
                "pdas_max_fold_deg": pdas["safety"]["max_fold_increase_deg"],
                "pdas_final_min_sd": pdas["final_min_signed_dist"],
                "pdas_penetrating_after": pdas["final_penetrating_count"],
                "pdas_below_gap_after": pdas["final_below_gap_count"],
                "pdas_iterations": pdas["iterations"],
                "pdas_active_constraints": pdas["active_constraints"],
                "pdas_ms": pdas["solve_ms"],
            }
        )

    # Real 3D asset collision test on LeePerrySmith cheek/bridge patch
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(LEE_GLB))
    obj_lee = bpy.data.objects["LeePerrySmith"]
    w_lee, f_lee = _extract_blender_mesh_arrays(obj_lee)
    vn_lee = compute_vertex_normals(w_lee, f_lee)

    # Extract connected front facial submesh around nose/cheek (radius 1.00 around [0.4, -2.1, 0.15])
    center_pt = np.array([0.4, -2.1, 0.15])
    d_center = np.linalg.norm(w_lee - center_pt, axis=1)
    patch_v = (d_center <= 1.00) & (vn_lee[:, 1] < -0.25)
    sub_ids = np.flatnonzero(patch_v)
    mapper = np.full(len(w_lee), -1, dtype=np.int64)
    mapper[sub_ids] = np.arange(len(sub_ids), dtype=np.int64)
    keep_f = np.all(patch_v[f_lee], axis=1)
    f_sub = mapper[f_lee[keep_f]]
    v_inner_sub = w_lee[sub_ids]
    vn_sub = compute_vertex_normals(v_inner_sub, f_sub)

    # Construct draped outer mask shell offset +0.08 along normal, then indent central region so it collides
    v_outer_sub = v_inner_sub + 0.08 * vn_sub
    d_sub = np.linalg.norm(v_inner_sub - center_pt, axis=1)
    # Lock outer 2 rings of the submesh
    open_edges_v = np.zeros(len(v_inner_sub), dtype=bool)
    edges = np.sort(f_sub[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1)
    u_e, cnts = np.unique(edges, axis=0, return_counts=True)
    open_edges_v[u_e[cnts != 2].ravel()] = True
    hard_ring, _ = expand_rings(open_edges_v, f_sub, rings=1)
    licensed_sub = ~hard_ring

    # Push central cheek/bridge zone inward by 0.24 so outer mask penetrates real face geometry
    poke = np.where(licensed_sub, -0.24 * np.exp(-0.5 * (d_sub / 0.30) ** 2), 0.0)
    v_outer_colliding = v_outer_sub + poke[:, None] * vn_sub

    real_gap = 0.05
    pdas_real = resolve_interpenetration_primal_dual(
        v_outer_colliding, f_sub, v_inner_sub, f_sub, licensed_sub, hard_ring, min_gap=real_gap, fold_increase_max_deg=45.0
    )

    # Naive push on same real asset for energy comparison (using fast sparse context)
    from m6_variational_lab.sparse_variational import build_fast_submesh_context
    ctx_r = build_fast_submesh_context(v_outer_colliding, f_sub, licensed_sub, hard_ring)
    Ir = ctx_r.internal_local_mask
    Ar = ctx_r.A_II_csr
    ifn_r = np.cross(v_inner_sub[f_sub[:, 1]] - v_inner_sub[f_sub[:, 0]], v_inner_sub[f_sub[:, 2]] - v_inner_sub[f_sub[:, 0]])
    ifn_r /= np.maximum(np.linalg.norm(ifn_r, axis=1, keepdims=True), 1e-15)
    sd_r, pn_r = _point_to_triangles_signed_distance(v_outer_colliding[licensed_sub], v_inner_sub, f_sub, ifn_r, vn_sub)
    naive_r = v_outer_colliding.copy()
    viol_r = sd_r < real_gap
    lic_r_ids = np.flatnonzero(licensed_sub)
    naive_r[lic_r_ids[viol_r]] += (real_gap - sd_r[viol_r] + 1e-5)[:, None] * pn_r[viol_r]
    u_naive_r = (naive_r[ctx_r.sub_vertex_ids] - v_outer_colliding[ctx_r.sub_vertex_ids])[Ir]
    e_naive_r = float(np.sum(u_naive_r * Ar.matvec(u_naive_r)))
    u_pdas_r = (pdas_real["world"][ctx_r.sub_vertex_ids] - v_outer_colliding[ctx_r.sub_vertex_ids])[Ir]
    e_pdas_r = float(np.sum(u_pdas_r * Ar.matvec(u_pdas_r)))
    naive_r_angles = _boundary_angles(v_outer_colliding, naive_r, f_sub, np.any(naive_r != v_outer_colliding, axis=1), 8.0)

    _render_deinterpenetration_pair(
        v_inner_sub,
        f_sub,
        v_outer_colliding,
        pdas_real["world"],
        f_sub,
        ART2_DIR / "real_asset_pdas_deinterpenetration.png",
    )

    return {
        "synthetic_suite": synthetic_rows,
        "real_asset_lee_shell": {
            "submesh_vertices": len(v_inner_sub),
            "submesh_faces": len(f_sub),
            "licensed_vertices": int(licensed_sub.sum()),
            "hard_border_vertices": int(hard_ring.sum()),
            "target_min_gap": real_gap,
            "initial_penetrating_count": pdas_real["initial_penetrating_count"],
            "initial_min_signed_dist": pdas_real["initial_min_signed_dist"],
            "final_penetrating_count": pdas_real["final_penetrating_count"],
            "final_below_gap_count": pdas_real["final_below_gap_count"],
            "final_min_signed_dist": pdas_real["final_min_signed_dist"],
            "hard_border_moved": int(np.count_nonzero(np.any(pdas_real["world"][hard_ring] != v_outer_colliding[hard_ring], axis=1))),
            "flipped_faces": pdas_real["safety"]["flipped_faces"],
            "pdas_max_fold_deg": pdas_real["safety"]["max_fold_increase_deg"],
            "naive_max_fold_deg": naive_r_angles.get("max_fold_increase_deg", 0.0),
            "naive_bending_energy": e_naive_r,
            "pdas_bending_energy": e_pdas_r,
            "pdas_energy_reduction_vs_naive_pct": 100.0 * (e_naive_r - e_pdas_r) / max(e_naive_r, 1e-12),
            "iterations": pdas_real["iterations"],
            "solve_ms": pdas_real["solve_ms"],
            "render_image": str(ART2_DIR / "real_asset_pdas_deinterpenetration.png"),
        },
    }


def main() -> None:
    RUN2_DIR.mkdir(parents=True, exist_ok=True)
    TMP2_DIR.mkdir(parents=True, exist_ok=True)
    CFG2_DIR.mkdir(parents=True, exist_ok=True)
    ART2_DIR.mkdir(parents=True, exist_ok=True)

    t0 = perf_counter_ns()
    exp_e = run_experiment_e_fengchi_dual_layer()
    exp_f = run_experiment_f_sparse_scaling()
    exp_g = run_experiment_g_pdas_deinterpenetration()

    results = {
        "experiment_e_fengchi_dual_layer": exp_e,
        "experiment_f_sparse_scaling": exp_f,
        "experiment_g_pdas_deinterpenetration": exp_g,
        "total_phase2_wall_s": (perf_counter_ns() - t0) / 1e9,
    }
    out_repo = REPO_ROOT / "m6_variational_lab" / "PHASE2_RESULTS.json"
    out_art = ART2_DIR / "PHASE2_RESULTS.json"
    txt = json.dumps(results, ensure_ascii=False, indent=2) + "\n"
    out_repo.write_text(txt, encoding="utf-8")
    out_art.write_text(txt, encoding="utf-8")
    print("PHASE2_DONE_JSON:", str(out_repo))


if __name__ == "__main__":
    main()
