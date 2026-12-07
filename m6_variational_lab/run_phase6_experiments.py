"""Phase 6 Experiment Suite (M6-VARIATIONAL-MANIFOLD-006).

Runs inside isolated Blender 5.2+:
- Exp T: Local Mean-Value Harmonic Disk Parameterization vs Phase 5 Euclidean Closest-Point
    * T1: Deep pinched & tangentially sheared furrow benchmark
    * T2: FaceCap Cross-Expression (squint target <- 0.65x decimated neutral donor)
    * T3: Artec Real Human Scan Two-Component Disk Decomposition (chi=2, loops=[113,101])
    * T4: Fengchi V21 <- ARCHIVE_NATIVE + Dual-Layer Custom Normals + Cold Reopen + Quad Zebra Render
- Exp U: Online 3-DoF Bayesian Pareto Preference Memory Cell
    * 3 Artist Personas (Crisp Detail, Silky Smooth, Adaptive Balanced)
    * 12 Train patches (FaceCap + LeePerrySmith) -> 6 Held-Out Unseen patches (including Artec)
    * Evaluates Fixed Prior vs Direct Online Updates vs Pairwise Gallery Preference Learning
    * Audits 3D mesh RMSE against persona ideal mesh, zero hard-region drift, safety guard, and speed.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from time import perf_counter_ns
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from m6_variational_lab.adaptive_basin_critic import (  # noqa: E402
    compute_multiscale_zebra_fracture,
    project_licensed_mask_ortho,
    solve_adaptive_basin_hybrid,
)
from m6_variational_lab.cad_reflex_renderer import (  # noqa: E402
    compare_optical_amplification,
    compute_mesh_diagnostic_scalars,
    render_quad_diagnostic,
    save_rgba_png,
)
from m6_variational_lab.dual_layer_solver import (  # noqa: E402
    apply_isolated_custom_normals,
    read_blender_loop_normals_and_vertex_avg,
    solve_protected_normal_fairing,
    verify_dual_layer_cold_reopen,
)
from m6_variational_lab.harmonic_disk_transfer import (  # noqa: E402
    extract_disk_components,
    sample_donor_via_harmonic_disk,
    transfer_harmonic_disk_hybrid,
)
from m6_variational_lab.manifold_solver import compute_vertex_normals, expand_rings  # noqa: E402
from m6_variational_lab.preference_memory import (  # noqa: E402
    BayesianPreferenceMemoryCell,
    extract_patch_context_features,
    prepare_manifold_synthesis_basis,
    synthesize_preference_candidate,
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
from m6_variational_lab.spatial_accel import fast_closest_points_on_triangles  # noqa: E402
from m6_variational_lab.test_phase6 import _make_grid_mesh  # noqa: E402

RUN6_DIR = Path(r"D:\HumanEye\runs\M6-VARIATIONAL-MANIFOLD-006")
TMP6_DIR = RUN6_DIR / "tmp"
CFG6_DIR = RUN6_DIR / "blender_cfg"
ART6_DIR = RUN6_DIR / "artifacts"


def _ensure_dirs() -> None:
    for d in (RUN6_DIR, TMP6_DIR, CFG6_DIR, ART6_DIR):
        d.mkdir(parents=True, exist_ok=True)


def run_exp_t1_deep_fold_benchmark() -> Dict[str, Any]:
    """T1: Deep pinched & tangentially sheared furrow benchmark comparing Euc-Hybrid vs HarUV."""
    vd_uv, fd = _make_grid_mesh(19, 19, width=2.4, height=2.4)
    u_d, v_d = vd_uv[:, 0], vd_uv[:, 1]
    vd = np.stack((u_d, v_d, 0.55 * np.exp(-(u_d / 0.35) ** 2) - 0.12 * (u_d ** 2 + v_d ** 2)), axis=1)

    vt_uv, ft = _make_grid_mesh(13, 13, width=2.0, height=2.0)
    u_t, v_t = vt_uv[:, 0], vt_uv[:, 1]
    r2 = np.clip(1.0 - np.maximum(np.abs(u_t), np.abs(v_t)), 0.0, 1.0)
    u_eval = u_t + 0.36 * r2 * np.exp(-2.0 * v_t * v_t)
    vt = np.stack((u_t, v_t, 0.55 * np.exp(-(u_eval / 0.35) ** 2) - 0.12 * (u_eval ** 2 + v_t ** 2)), axis=1)
    vt[:, 0] = u_t - 0.32 * r2
    # Add local furrow dent anomaly on fold crest
    truth_pts = np.stack((u_t, v_t, 0.55 * np.exp(-(u_t / 0.35) ** 2) - 0.12 * (u_t ** 2 + v_t ** 2)), axis=1)

    # Boundary 1-ring hard protected, interior licensed
    on_rim = (np.abs(u_t) > 0.85) | (np.abs(v_t) > 0.85)
    licensed = ~on_rim
    hard = on_rim

    # First benchmark raw correspondence quality (Euc vs HarUV)
    q_euc, _, _ = fast_closest_points_on_triangles(vt, vd, fd)
    har_samp = sample_donor_via_harmonic_disk(vt, ft, vd, fd)
    corr_euc_rms = float(np.sqrt(np.mean(np.sum((q_euc[licensed] - truth_pts[licensed]) ** 2, axis=1))))
    corr_har_rms = float(np.sqrt(np.mean(np.sum((har_samp["q_sub"][licensed] - truth_pts[licensed]) ** 2, axis=1))))

    # Full solver comparison on sheared deep furrow
    rms_before = float(np.sqrt(np.mean(np.sum((vt[licensed] - truth_pts[licensed]) ** 2, axis=1))))
    res_euc = solve_adaptive_basin_hybrid(
        vt, ft, licensed, hard_protected_mask=hard, ref_vertices=vd, ref_faces=fd, run_icp=False, fold_increase_max_deg=25.0
    )
    res_har_dir = transfer_harmonic_disk_hybrid(
        vt,
        ft,
        licensed,
        hard_protected_mask=hard,
        ref_vertices=vd,
        ref_faces=fd,
        run_icp=False,
        use_critic_gating=False,
        fold_increase_max_deg=25.0,
    )
    res_har_hyb = transfer_harmonic_disk_hybrid(
        vt,
        ft,
        licensed,
        hard_protected_mask=hard,
        ref_vertices=vd,
        ref_faces=fd,
        run_icp=False,
        use_critic_gating=True,
        fold_increase_max_deg=25.0,
    )

    def _row(r: Dict[str, Any]) -> Dict[str, Any]:
        rms = float(np.sqrt(np.mean(np.sum((r["world"][licensed] - truth_pts[licensed]) ** 2, axis=1))))
        out = {
            "rms_after": rms,
            "recovery_pct": float(100.0 * (rms_before - rms) / max(rms_before, 1e-12)),
            "safety_passed": bool(r["safety"]["passed"]),
            "solve_ms": float(r["solve_ms"] if "solve_ms" in r else r.get("total_ms", 0.0)),
        }
        if "uv_diagnostics" in r:
            out["uv_diagnostics"] = r["uv_diagnostics"]
        return out

    return {
        "rms_before": rms_before,
        "raw_correspondence": {
            "euclidean_rms": corr_euc_rms,
            "harmonic_uv_rms": corr_har_rms,
            "error_reduction_pct": float(100.0 * (corr_euc_rms - corr_har_rms) / max(corr_euc_rms, 1e-12)),
            "uv_hit_ratio": har_samp["uv_hit_ratio"],
            "target_uv_inversions": har_samp["target_uv_inversions"],
            "donor_uv_inversions": har_samp["donor_uv_inversions"],
        },
        "euc_hybrid": _row(res_euc),
        "har_uv_direct": _row(res_har_dir),
        "har_uv_hybrid": _row(res_har_hyb),
    }


def run_exp_t2_facecap_harmonic_vs_euclidean() -> Dict[str, Any]:
    """T2: FaceCap Cross-Expression (squint target <- 0.65x decimated neutral donor)."""
    healthy_w, faces, ref_w, ref_f, licensed, hard, vn, dist, patch_radius = _load_facecap_squint_context()
    vn_avg = np.mean(vn[licensed], axis=0)
    vn_avg /= max(float(np.linalg.norm(vn_avg)), 1e-12)
    patch_diam = 2.0 * patch_radius

    rows: List[Dict[str, Any]] = []
    for sname, sigma, depth in (
        ("healthy", 0.25 * patch_radius, 0.0),
        ("narrow_dent", 0.25 * patch_radius, 0.06 * patch_diam),
        ("medium_dent", 0.48 * patch_radius, 0.08 * patch_diam),
        ("wide_dent", 0.75 * patch_radius, 0.09 * patch_diam),
    ):
        if depth > 0.0:
            inp_w = healthy_w + np.where(licensed, -depth * np.exp(-0.5 * (dist / sigma) ** 2), 0.0)[:, None] * vn_avg[None, :]
        else:
            inp_w = healthy_w.copy()
        rms_before = float(np.sqrt(np.mean(np.sum((inp_w[licensed] - healthy_w[licensed]) ** 2, axis=1))))

        p5 = solve_adaptive_basin_hybrid(
            inp_w, faces, licensed, hard, ref_vertices=ref_w, ref_faces=ref_f, fold_increase_max_deg=12.0, run_icp=True
        )
        p6 = transfer_harmonic_disk_hybrid(
            inp_w, faces, licensed, hard, ref_vertices=ref_w, ref_faces=ref_f, fold_increase_max_deg=12.0, run_icp=True
        )

        rms_p5 = float(np.sqrt(np.mean(np.sum((p5["world"][licensed] - healthy_w[licensed]) ** 2, axis=1))))
        rms_p6 = float(np.sqrt(np.mean(np.sum((p6["world"][licensed] - healthy_w[licensed]) ** 2, axis=1))))
        hard_drift_p6 = float(np.max(np.linalg.norm(p6["world"][hard] - inp_w[hard], axis=1)))

        row: Dict[str, Any] = {
            "condition": sname,
            "rms_before": rms_before,
            "euc_hybrid_rms": rms_p5,
            "har_uv_hybrid_rms": rms_p6,
            "uv_diagnostics": p6["uv_diagnostics"],
            "hard_drift": hard_drift_p6,
            "safety_passed": bool(p6["safety"]["passed"]),
            "euc_ms": float(p5["total_ms"]),
            "har_ms": float(p6["solve_ms"]),
            "harmonic_uv_ms": float(p6["harmonic_ms"]),
            "g_global": float(p6["trust_critic"]["g_global"]),
        }
        if rms_before > 1e-12:
            row["euc_recovery_pct"] = float(100.0 * (rms_before - rms_p5) / rms_before)
            row["har_recovery_pct"] = float(100.0 * (rms_before - rms_p6) / rms_before)
        else:
            row["euc_recovery_pct"] = 0.0
            row["har_recovery_pct"] = 0.0
        rows.append(row)

    return {"rows": rows}


def run_exp_t3_artec_two_component() -> Dict[str, Any]:
    """T3: Real Artec scan two-component topological disk decomposition (chi=2, loops=[113,101])."""
    art = _load_artec_context()

    # Run on damaged baseline_mm
    p5_dmg = solve_adaptive_basin_hybrid(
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
    p6_dmg = transfer_harmonic_disk_hybrid(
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
    sc_p5 = _score_artec_exact(
        p5_dmg["world"],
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
    sc_p6 = _score_artec_exact(
        p6_dmg["world"],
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

    # Healthy original_mm non-interference test
    p6_healthy = transfer_harmonic_disk_hybrid(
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
    d_healthy = np.linalg.norm(p6_healthy["world"][art["allowed"]] - art["original_mm"][art["allowed"]], axis=1)

    # Audit component breakdown directly on ctx
    comps = extract_disk_components(p6_dmg["context"].sub_faces, len(p6_dmg["context"].sub_vertex_ids))
    comp_summary = [
        {"verts": c["v_count"], "faces": c["f_count"], "chi": c["chi"], "loop_lens": [int(len(l)) for l in c["loops"]], "is_disk": c["is_disk"]}
        for c in comps
    ]

    return {
        "component_audit": comp_summary,
        "damaged_euc_hybrid": {
            "score": sc_p5,
            "total_ms": float(p5_dmg["total_ms"]),
        },
        "damaged_har_uv_hybrid": {
            "score": sc_p6,
            "uv_diagnostics": p6_dmg["uv_diagnostics"],
            "trust_critic": {k: v for k, v in p6_dmg["trust_critic"].items() if k != "trust_I"},
            "harmonic_ms": float(p6_dmg["harmonic_ms"]),
            "solve_ms": float(p6_dmg["solve_ms"]),
        },
        "healthy_non_interference": {
            "drift_rms_mm": float(np.sqrt(np.mean(d_healthy ** 2))),
            "drift_peak_mm": float(d_healthy.max()),
            "hard_drift_mm": float(np.max(np.linalg.norm(p6_healthy["world"][art["hard_union"]] - art["original_mm"][art["hard_union"]], axis=1))),
            "uv_diagnostics": p6_healthy["uv_diagnostics"],
        },
    }


def run_exp_t4_fengchi_harmonic_dual_layer() -> Dict[str, Any]:
    """T4: Fengchi V21 <- ARCHIVE_NATIVE Harmonic UV + Dual-Layer Custom Normals + Cold Reopen + Quad PNG."""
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
    p6_res = transfer_harmonic_disk_hybrid(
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
    p6_norm = solve_protected_normal_fairing(p6_res["world"], faces, orig_vn, licensed, hard_union, geom_weight=2.0)

    def _eval_and_render(tag: str, target_w_mm: Optional[np.ndarray], target_vn: Optional[np.ndarray]) -> Tuple[Dict[str, Any], np.ndarray]:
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
                o, target_vn, p6_norm["movable_mask"], orig_loop_n, orig_raw_custom, orig_sharp_e
            )
        out_b = TMP6_DIR / f"fengchi_{tag}.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(out_b))

        reopen_check = None
        if target_w_mm is not None or target_vn is not None:
            reopen_check = verify_dual_layer_cold_reopen(
                out_b,
                obj_name,
                orig_raw_custom,
                orig_loop_n,
                p6_norm["movable_mask"],
                BLENDER_EXE,
                TMP6_DIR,
                CFG6_DIR,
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
        quad_tmp = TMP6_DIR / f"quad_{tag}.png"
        p_stats = render_quad_diagnostic(
            o2,
            right_near["world_camera"],
            right_near["scale"],
            quad_tmp,
            TMP6_DIR,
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
        return {
            "diag": diag,
            "panel_stats": p_stats,
            "cold_reopen": reopen_check,
        }, arr

    st_in, q_in = _eval_and_render("p6_input", None, None)
    st_p5, q_p5 = _eval_and_render("p6_euc_hybrid", p5_res["world"], None)
    st_p6, q_p6 = _eval_and_render("p6_har_hybrid", p6_res["world"], None)
    st_p6_dual, q_p6_dual = _eval_and_render("p6_har_dual", p6_res["world"], p6_norm["vertex_normals"])

    # Compose 2048x1024 hero diagnostic image:
    # Left 1024x1024 = HarUV DualLayer Full CAD Quad [Native | Clay; Zebra | Heatmap]
    # Right 1024x1024 = 2x2 Zebra panel comparison [Input | Phase 5 Euc; Phase 6 HarUV Geom | Phase 6 HarUV DualLayer]
    zebra_grid = np.zeros((1024, 1024, 4), dtype=np.float32)
    zebra_grid[0:512, 0:512] = q_in[512:1024, 0:512]
    zebra_grid[0:512, 512:1024] = q_p5[512:1024, 0:512]
    zebra_grid[512:1024, 0:512] = q_p6[512:1024, 0:512]
    zebra_grid[512:1024, 512:1024] = q_p6_dual[512:1024, 0:512]
    hero = np.concatenate((q_p6_dual, zebra_grid), axis=1)
    hero_path = ART6_DIR / "fengchi_phase6_harmonic_uv_dual_layer.png"
    save_rgba_png(hero, hero_path)

    roi = tuple(st_in["panel_stats"]["roi_pixel_box_panel"])
    mask_2d = project_licensed_mask_ortho(
        world_mm / 1000.0, faces, licensed, right_near["world_camera"], right_near["scale"], panel_size=512, dilate_px=4
    )
    opt_p5 = compare_optical_amplification(st_in["panel_stats"]["panel_arrays"], st_p5["panel_stats"]["panel_arrays"], roi)
    opt_p6 = compare_optical_amplification(st_in["panel_stats"]["panel_arrays"], st_p6["panel_stats"]["panel_arrays"], roi)
    opt_p6_dual = compare_optical_amplification(
        st_in["panel_stats"]["panel_arrays"], st_p6_dual["panel_stats"]["panel_arrays"], roi
    )
    zfrac_in = compute_multiscale_zebra_fracture(st_in["panel_stats"]["panel_arrays"]["zebra"], mask_2d=mask_2d, roi_box=roi)
    zfrac_p5 = compute_multiscale_zebra_fracture(st_p5["panel_stats"]["panel_arrays"]["zebra"], mask_2d=mask_2d, roi_box=roi)
    zfrac_p6 = compute_multiscale_zebra_fracture(st_p6["panel_stats"]["panel_arrays"]["zebra"], mask_2d=mask_2d, roi_box=roi)
    zfrac_p6_dual = compute_multiscale_zebra_fracture(
        st_p6_dual["panel_stats"]["panel_arrays"]["zebra"], mask_2d=mask_2d, roi_box=roi
    )

    def _lic_diag(st: Dict[str, Any]) -> Dict[str, Any]:
        div = np.asarray(st["diag"]["normal_div_deg"])[licensed]
        return {
            "normal_div_median_deg": float(np.median(div)),
            "normal_div_max_deg": float(np.max(div)),
            "normal_div_gt_3deg": int(np.count_nonzero(div > 3.0)),
        }

    return {
        "euc_hybrid_solve_ms": float(p5_res["total_ms"]),
        "har_uv_hybrid_solve_ms": float(p6_res["solve_ms"]),
        "harmonic_uv_ms": float(p6_res["harmonic_ms"]),
        "uv_diagnostics": p6_res["uv_diagnostics"],
        "trust_critic": {k: v for k, v in p6_res["trust_critic"].items() if k != "trust_I"},
        "licensed_geom_metrics": {
            "input": _lic_diag(st_in),
            "euc_hybrid": _lic_diag(st_p5),
            "har_uv_hybrid": _lic_diag(st_p6),
            "har_uv_dual_layer": _lic_diag(st_p6_dual),
        },
        "multiscale_zebra_fracture": {
            "input": {k: v for k, v in zfrac_in.items() if k != "fracture_map"},
            "euc_hybrid": {k: v for k, v in zfrac_p5.items() if k != "fracture_map"},
            "har_uv_hybrid": {k: v for k, v in zfrac_p6.items() if k != "fracture_map"},
            "har_uv_dual_layer": {k: v for k, v in zfrac_p6_dual.items() if k != "fracture_map"},
        },
        "optical_zebra_comparison": {
            "euc_hybrid_vs_input": opt_p5,
            "har_uv_geom_vs_input": opt_p6,
            "har_uv_dual_vs_input": opt_p6_dual,
        },
        "cold_reopen_verification": st_p6_dual["cold_reopen"],
        "hero_artifact_png": str(hero_path),
    }


def _build_multi_asset_patch_corpus() -> List[Dict[str, Any]]:
    """Build 18 diverse patches across FaceCap, LeePerrySmith, and Artec (for cross-topology Exp U)."""
    import bpy  # type: ignore

    corpus: List[Dict[str, Any]] = []

    # 1) FaceCap patches (6 train patches with varied dent depths/widths + healthy)
    fc_w, fc_f, _, _, fc_lic, fc_hard, fc_vn, fc_dist, fc_r = _load_facecap_squint_context()
    fc_vn_avg = np.mean(fc_vn[fc_lic], axis=0)
    fc_vn_avg /= max(float(np.linalg.norm(fc_vn_avg)), 1e-12)
    fc_diam = 2.0 * fc_r
    for idx, (tag, sigma_m, depth_m, g_val, split) in enumerate(
        (
            ("fc_healthy", 0.30, 0.00, 0.90, "train"),
            ("fc_narrow", 0.25, 0.06, 0.85, "train"),
            ("fc_medium", 0.48, 0.08, 0.78, "train"),
            ("fc_wide", 0.75, 0.09, 0.72, "train"),
            ("fc_deep", 0.42, 0.11, 0.55, "train"),
            ("fc_heldout_mild", 0.38, 0.05, 0.82, "test"),
            ("fc_heldout_steep", 0.30, 0.10, 0.45, "test"),
        )
    ):
        if depth_m > 0.0:
            v = fc_w + np.where(fc_lic, -(depth_m * fc_diam) * np.exp(-0.5 * (fc_dist / (sigma_m * fc_r)) ** 2), 0.0)[:, None] * fc_vn_avg[None, :]
        else:
            v = fc_w.copy()
        phi = extract_patch_context_features(v, fc_f, fc_lic, fc_hard, g_global=g_val)
        prep = prepare_manifold_synthesis_basis(v, fc_f, fc_lic, fc_hard)
        corpus.append(
            {
                "id": tag,
                "asset": "FaceCap",
                "split": split,
                "verts": v,
                "faces": fc_f,
                "licensed": fc_lic,
                "hard": fc_hard,
                "phi": phi,
                "prepared": prep,
            }
        )

    # 2) LeePerrySmith patches (7 train + 2 test)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(LEE_GLB))
    obj_lee = bpy.data.objects["LeePerrySmith"]
    lee_w, lee_f = _extract_blender_mesh_arrays(obj_lee)
    lee_vn = compute_vertex_normals(lee_w, lee_f)
    front_lee = (lee_vn[:, 1] < -0.55) & (lee_w[:, 0] > 0.35) & (lee_w[:, 0] < 1.8) & (lee_w[:, 2] > -0.6) & (lee_w[:, 2] < 0.5)
    cand = np.flatnonzero(front_lee)
    anchor_r = cand[int(np.argmin(np.linalg.norm(lee_w[cand] - np.array([0.95, -2.2, 0.05]), axis=1)))]
    patch_r = 1.15
    dist_l = np.linalg.norm(lee_w - lee_w[anchor_r], axis=1)
    lic_l = (dist_l <= patch_r) & (np.dot(lee_vn, lee_vn[anchor_r]) > 0.35)
    ring1_l, _ = expand_rings(lic_l, lee_f, rings=1)
    hard_l = (ring1_l & ~lic_l) | (lic_l & (lee_w[:, 2] > lee_w[anchor_r, 2] + 0.60 * patch_r))
    lic_l &= ~hard_l
    lee_vn_avg = np.mean(lee_vn[lic_l], axis=0)
    lee_vn_avg /= max(float(np.linalg.norm(lee_vn_avg)), 1e-12)
    lee_diam = 2.0 * patch_r

    for tag, sigma_m, depth_m, g_val, split in (
        ("lee_healthy_low_g", 0.35, 0.00, 0.25, "train"),
        ("lee_healthy_high_g", 0.35, 0.00, 0.88, "train"),
        ("lee_narrow_clean", 0.25, 0.06, 0.85, "train"),
        ("lee_med_noisy_donor", 0.45, 0.08, 0.20, "train"),
        ("lee_wide_clean", 0.72, 0.09, 0.80, "train"),
        ("lee_deep_bad_donor", 0.40, 0.11, 0.15, "train"),
        ("lee_shallow", 0.50, 0.035, 0.65, "train"),
        ("lee_heldout_corrupt", 0.35, 0.095, 0.18, "test"),
        ("lee_heldout_clean", 0.55, 0.075, 0.88, "test"),
    ):
        if depth_m > 0.0:
            v = lee_w + np.where(lic_l, -(depth_m * lee_diam) * np.exp(-0.5 * (dist_l / (sigma_m * patch_r)) ** 2), 0.0)[:, None] * lee_vn_avg[None, :]
        else:
            v = lee_w.copy()
        phi = extract_patch_context_features(v, lee_f, lic_l, hard_l, g_global=g_val)
        prep = prepare_manifold_synthesis_basis(v, lee_f, lic_l, hard_l)
        corpus.append(
            {
                "id": tag,
                "asset": "LeePerrySmith",
                "split": split,
                "verts": v,
                "faces": lee_f,
                "licensed": lic_l,
                "hard": hard_l,
                "phi": phi,
                "prepared": prep,
            }
        )

    # 3) Artec real human scan patches (strictly held-out unseen topology in mm!)
    art = _load_artec_context()
    for tag, v, g_val in (
        ("artec_heldout_damaged", art["baseline_mm"], 0.38),
        ("artec_heldout_healthy", art["original_mm"], 0.85),
    ):
        phi = extract_patch_context_features(v, art["faces"], art["allowed"], art["hard_union"], g_global=g_val)
        prep = prepare_manifold_synthesis_basis(v, art["faces"], art["allowed"], art["hard_union"])
        corpus.append(
            {
                "id": tag,
                "asset": "Artec",
                "split": "test",
                "verts": v,
                "faces": art["faces"],
                "licensed": art["allowed"],
                "hard": art["hard_union"],
                "phi": phi,
                "prepared": prep,
            }
        )

    return corpus


def run_exp_u_bayesian_preference_cell() -> Dict[str, Any]:
    """Exp U: Online 3-DoF Bayesian Pareto Preference Memory across 3 Personas & Held-Out Topologies."""
    corpus = _build_multi_asset_patch_corpus()
    train_items = [c for c in corpus if c["split"] == "train"]
    test_items = [c for c in corpus if c["split"] == "test"]

    # Three distinct realistic artist preference policies over 6D normalized patch features
    personas: Dict[str, np.ndarray] = {
        "Crisp_Detail_Preserver": np.array(
            [
                [0.45, 0.05, 0.00, 2.80],
                [0.10, 0.08, 0.00, 0.40],
                [0.65, 0.05, -0.05, -2.20],
                [-0.15, 0.00, 0.05, 0.65],
                [0.25, -0.10, 0.00, -0.45],
                [-0.15, 0.05, -0.05, 0.35],
            ],
            dtype=np.float64,
        ),
        "Silky_Smooth_Fairing": np.array(
            [
                [1.10, -0.05, 0.05, -0.35],
                [0.25, -0.10, 0.00, -0.40],
                [0.55, 0.10, 0.00, -0.90],
                [0.10, 0.00, 0.00, 0.25],
                [0.30, -0.05, 0.00, -0.30],
                [0.10, 0.05, 0.05, -0.25],
            ],
            dtype=np.float64,
        ),
        "Adaptive_Balanced_Artist": np.array(
            [
                [0.55, 0.00, 0.00, 1.85],
                [0.20, 0.22, 0.00, 0.55],
                [0.85, 0.05, -0.05, -2.40],
                [-0.10, 0.00, 0.08, 0.85],
                [0.20, -0.12, 0.00, -0.35],
                [0.05, 0.05, -0.05, 0.15],
            ],
            dtype=np.float64,
        ),
    }

    persona_reports: Dict[str, Any] = {}
    all_safety_passed = True
    max_hard_drift_all = 0.0
    update_times_ms: List[float] = []
    propose_times_ms: List[float] = []
    synth_times_ms: List[float] = []
    roundtrip_max_diff = 0.0

    # Precompute ideal 3D mesh for each persona on every test patch
    baseline_cell = BayesianPreferenceMemoryCell()

    for pname, W_persona in personas.items():
        cell_direct = BayesianPreferenceMemoryCell()
        cell_pair = BayesianPreferenceMemoryCell()

        # Train Direct Memory (1 pass over 12 train patches)
        for item in train_items:
            theta_star = item["phi"] @ W_persona
            t0 = perf_counter_ns()
            cell_direct.update_direct(item["phi"], theta_star)
            update_times_ms.append((perf_counter_ns() - t0) / 1e6)

        # Precompute ideal 3D surface on train patches for the visual 3D gallery oracle
        ideal_train_world: Dict[str, np.ndarray] = {}
        for item in train_items:
            theta_star = item["phi"] @ W_persona
            ideal_res = synthesize_preference_candidate(
                item["verts"],
                item["faces"],
                item["licensed"],
                theta_star,
                item["hard"],
                prepared=item["prepared"],
                fold_increase_max_deg=12.0,
            )
            ideal_train_world[item["id"]] = ideal_res["world"]

        # Train Pairwise Memory (3 active gallery rounds over 12 train patches, zero direct theta supervision;
        # oracle chooses winner/loser purely by 3D mesh RMSE on licensed vertices)
        for r_idx in range(3):
            for i_idx, item in enumerate(train_items):
                tp0 = perf_counter_ns()
                gallery = cell_pair.propose_gallery(item["phi"], seed=200 + 47 * r_idx + i_idx)
                propose_times_ms.append((perf_counter_ns() - tp0) / 1e6)
                ref_w_train = ideal_train_world[item["id"]][item["licensed"]]
                mesh_errs: List[float] = []
                for cand in gallery:
                    c_res = synthesize_preference_candidate(
                        item["verts"],
                        item["faces"],
                        item["licensed"],
                        cand["theta"],
                        item["hard"],
                        prepared=item["prepared"],
                        fold_increase_max_deg=12.0,
                    )
                    err = float(np.sqrt(np.mean(np.sum((c_res["world"][item["licensed"]] - ref_w_train) ** 2, axis=1))))
                    mesh_errs.append(err)
                win_i = int(np.argmin(mesh_errs))
                lose_i = int(np.argmax(mesh_errs))
                t0 = perf_counter_ns()
                cell_pair.update_pairwise(item["phi"], gallery[win_i]["theta"], gallery[lose_i]["theta"])
                update_times_ms.append((perf_counter_ns() - t0) / 1e6)

        # Verify JSON persistence roundtrip on learned direct cell
        mem_json_path = TMP6_DIR / f"persona_{pname}.json"
        mem_json_path.write_text(json.dumps(cell_direct.to_dict()), encoding="utf-8")
        restored_direct = BayesianPreferenceMemoryCell.from_dict(json.loads(mem_json_path.read_text(encoding="utf-8")))

        # Evaluate Fixed Prior vs Direct Memory vs Pairwise Memory on the 6 strictly held-out patches
        test_rows: List[Dict[str, Any]] = []
        for item in test_items:
            phi = item["phi"]
            theta_star = np.clip(phi @ W_persona, np.array([-2.5, -2.0, -2.0, -2.0]), np.array([2.5, 2.0, 2.0, 4.5]))
            ideal_mesh = synthesize_preference_candidate(
                item["verts"],
                item["faces"],
                item["licensed"],
                theta_star,
                item["hard"],
                prepared=item["prepared"],
                fold_increase_max_deg=12.0,
            )
            synth_times_ms.append(ideal_mesh["solve_ms"])

            th_base, std_base = baseline_cell.predict(phi)
            th_dir, std_dir = restored_direct.predict(phi)
            th_dir_raw, _ = cell_direct.predict(phi)
            roundtrip_max_diff = max(roundtrip_max_diff, float(np.max(np.abs(th_dir - th_dir_raw))))
            th_pair, std_pair = cell_pair.predict(phi)

            # Scale normalized RMSE relative to patch bounding span so FaceCap/Lee/Artec are comparable
            lic_pts = item["verts"][item["licensed"]]
            patch_span = max(float(np.linalg.norm(lic_pts.max(axis=0) - lic_pts.min(axis=0))), 1e-8)

            def _eval_theta(th: np.ndarray) -> Tuple[float, float, float]:
                nonlocal all_safety_passed, max_hard_drift_all
                res = synthesize_preference_candidate(
                    item["verts"],
                    item["faces"],
                    item["licensed"],
                    th,
                    item["hard"],
                    prepared=item["prepared"],
                    fold_increase_max_deg=12.0,
                )
                synth_times_ms.append(res["solve_ms"])
                all_safety_passed = all_safety_passed and bool(res["safety"]["passed"])
                hdr = float(np.max(np.linalg.norm(res["world"][item["hard"]] - item["verts"][item["hard"]], axis=1)))
                max_hard_drift_all = max(max_hard_drift_all, hdr)
                rmse_abs = float(np.sqrt(np.mean(np.sum((res["world"][item["licensed"]] - ideal_mesh["world"][item["licensed"]]) ** 2, axis=1))))
                return float(np.linalg.norm(th - theta_star)), rmse_abs, float(100.0 * rmse_abs / patch_span)

            e_th_base, e_mesh_base, e_pct_base = _eval_theta(th_base)
            e_th_dir, e_mesh_dir, e_pct_dir = _eval_theta(th_dir)
            e_th_pair, e_mesh_pair, e_pct_pair = _eval_theta(th_pair)

            test_rows.append(
                {
                    "patch_id": item["id"],
                    "asset": item["asset"],
                    "std_ratio_direct_vs_prior": float(np.mean(std_dir / std_base)),
                    "std_ratio_pair_vs_prior": float(np.mean(std_pair / std_base)),
                    "theta_err_prior": e_th_base,
                    "theta_err_direct": e_th_dir,
                    "theta_err_pairwise": e_th_pair,
                    "mesh_err_pct_span_prior": e_pct_base,
                    "mesh_err_pct_span_direct": e_pct_dir,
                    "mesh_err_pct_span_pairwise": e_pct_pair,
                }
            )

        mean_th_base = float(np.mean([r["theta_err_prior"] for r in test_rows]))
        mean_th_dir = float(np.mean([r["theta_err_direct"] for r in test_rows]))
        mean_th_pair = float(np.mean([r["theta_err_pairwise"] for r in test_rows]))
        mean_m_base = float(np.mean([r["mesh_err_pct_span_prior"] for r in test_rows]))
        mean_m_dir = float(np.mean([r["mesh_err_pct_span_direct"] for r in test_rows]))
        mean_m_pair = float(np.mean([r["mesh_err_pct_span_pairwise"] for r in test_rows]))

        persona_reports[pname] = {
            "heldout_summary": {
                "mean_theta_err_prior": mean_th_base,
                "mean_theta_err_direct": mean_th_dir,
                "mean_theta_err_pairwise": mean_th_pair,
                "direct_theta_err_reduction_pct": float(100.0 * (mean_th_base - mean_th_dir) / max(mean_th_base, 1e-12)),
                "pairwise_theta_err_reduction_pct": float(100.0 * (mean_th_base - mean_th_pair) / max(mean_th_base, 1e-12)),
                "mean_mesh_err_pct_span_prior": mean_m_base,
                "mean_mesh_err_pct_span_direct": mean_m_dir,
                "mean_mesh_err_pct_span_pairwise": mean_m_pair,
                "direct_mesh_err_reduction_pct": float(100.0 * (mean_m_base - mean_m_dir) / max(mean_m_base, 1e-12)),
                "pairwise_mesh_err_reduction_pct": float(100.0 * (mean_m_base - mean_m_pair) / max(mean_m_base, 1e-12)),
                "mean_std_shrink_direct": float(np.mean([r["std_ratio_direct_vs_prior"] for r in test_rows])),
                "mean_std_shrink_pairwise": float(np.mean([r["std_ratio_pair_vs_prior"] for r in test_rows])),
            },
            "heldout_patches": test_rows,
        }

    return {
        "train_patch_count": len(train_items),
        "heldout_patch_count": len(test_items),
        "heldout_assets": sorted(list({c["asset"] for c in test_items})),
        "personas": persona_reports,
        "safety_and_invariance": {
            "all_candidates_safety_passed": bool(all_safety_passed),
            "max_hard_protected_drift": float(max_hard_drift_all),
            "json_roundtrip_max_theta_diff": float(roundtrip_max_diff),
        },
        "latency_ms": {
            "mean_update_ms": float(np.mean(update_times_ms)),
            "mean_propose_gallery_ms": float(np.mean(propose_times_ms)),
            "mean_cached_synthesize_ms": float(np.mean(synth_times_ms)),
        },
    }


def main() -> None:
    _ensure_dirs()
    t0 = perf_counter_ns()
    t1 = run_exp_t1_deep_fold_benchmark()
    t2 = run_exp_t2_facecap_harmonic_vs_euclidean()
    t3 = run_exp_t3_artec_two_component()
    t4 = run_exp_t4_fengchi_harmonic_dual_layer()
    exp_u = run_exp_u_bayesian_preference_cell()

    results = {
        "phase": "M6-VARIATIONAL-MANIFOLD-006",
        "exp_T_harmonic_disk_transfer": {
            "T1_deep_fold_benchmark": t1,
            "T2_facecap_cross_expr": t2,
            "T3_artec_two_component": t3,
            "T4_fengchi_dual_layer": t4,
        },
        "exp_U_bayesian_preference_cell": exp_u,
        "total_runtime_s": float((perf_counter_ns() - t0) / 1e9),
    }

    def _json_default(obj: Any):
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        if isinstance(obj, (np.floating, np.integer, np.bool_)):
            return obj.item()
        raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")

    out_repo = REPO_ROOT / "m6_variational_lab" / "PHASE6_RESULTS.json"
    out_art = ART6_DIR / "PHASE6_RESULTS.json"
    blob = json.dumps(results, indent=2, ensure_ascii=False, default=_json_default)
    out_repo.write_text(blob, encoding="utf-8")
    out_art.write_text(blob, encoding="utf-8")
    print(f"PHASE6_DONE total_s={results['total_runtime_s']:.2f} saved={out_repo}")


if __name__ == "__main__":
    main()
