"""Phase 10 Experimental Suite (M6-VARIATIONAL-MANIFOLD-010):
Validates production capabilities & speedup in isolated Blender 5.2.1 LTS:
  - W1_Performance_And_Gallery_Speedup: Artec lazy-slip speedup + 4-card session cache speedup
  - W2_FaceCap_ForceBasin_And_AutoSafety: Auto healthy protection vs force_basin artist brush
  - W3_PDAS_Eyeball_Clearance_And_FengChi_Reopen: Eyeball de-interpenetration + Fengchi V21 reopen
  - W4_Dirty_Assets_And_5K_Sparse_Stress: Open socket + non-manifold fin + >5K sparse PCG stress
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

from m6_variational_lab.cad_reflex_renderer import compute_mesh_diagnostic_scalars  # noqa: E402
from m6_variational_lab.dual_layer_solver import (  # noqa: E402
    apply_isolated_custom_normals,
    read_blender_loop_normals_and_vertex_avg,
    verify_dual_layer_cold_reopen,
)
from m6_variational_lab.listwise_preference import ListwisePreferenceMemoryCell  # noqa: E402
from m6_variational_lab.manifold_solver import expand_rings  # noqa: E402
from m6_variational_lab.production_m6_session import (  # noqa: E402
    ProductionM6Config,
    prepare_m6_session,
    propose_session_preference_gallery,
    solve_production_m6,
)
from m6_variational_lab.run_breakthrough_suite import (  # noqa: E402
    BLENDER_EXE,
    GALLERY_JSON,
    WIND_048_INPUT,
    WIND_BLEND,
    _score_artec_exact,
)
from m6_variational_lab.run_phase3_experiments import WIND_ARCHIVE_NPZ  # noqa: E402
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

RUN10_DIR = Path(r"D:\HumanEye\runs\M6-VARIATIONAL-MANIFOLD-010")
TMP10_DIR = RUN10_DIR / "tmp"
CFG10_DIR = RUN10_DIR / "blender_cfg"
OUT_JSON = REPO_ROOT / "m6_variational_lab" / "PHASE10_RESULTS.json"


def run_w1_performance_and_gallery() -> Dict[str, Any]:
    """W1: Artec lazy-slip speedup & 4-card preference gallery session cache speedup."""
    art = _load_artec_context()

    # Single-solve comparison: Phase 9 (no lazy skip) vs Phase 10 (lazy pre-filter)
    t0 = perf_counter_ns()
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
    p9_art_ms = (perf_counter_ns() - t0) / 1e6

    t1 = perf_counter_ns()
    p10_art = solve_production_m6(
        art["baseline_mm"],
        art["faces"],
        art["allowed"],
        art["hard_union"],
        ref_vertices=art["baseline_mm"],
        ref_faces=art["faces"],
        mirror_axis=0,
        mirror_plane_coord=0.0,
        config=ProductionM6Config(fold_increase_max_deg=art["fold_limit"]),
    )
    p10_art_ms = (perf_counter_ns() - t1) / 1e6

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
    sc10 = _score_artec_exact(
        p10_art["world"],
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
    artec_world_diff = float(np.max(np.linalg.norm(p9_art["world"] - p10_art["world"], axis=1)))

    # 4-card Preference Gallery benchmark on Artec
    mem = ListwisePreferenceMemoryCell()
    tg0 = perf_counter_ns()
    gal_art_p9 = propose_unified_preference_gallery(
        art["baseline_mm"],
        art["faces"],
        art["allowed"],
        mem,
        hard_protected_mask=art["hard_union"],
        ref_vertices=art["baseline_mm"],
        ref_faces=art["faces"],
        mirror_axis=0,
        mirror_plane_coord=0.0,
        config=UnifiedM6Config(fold_increase_max_deg=art["fold_limit"]),
        round_idx=0,
        seed=5,
    )
    gal_art_p9_ms = (perf_counter_ns() - tg0) / 1e6

    sess_art = prepare_m6_session(
        art["baseline_mm"],
        art["faces"],
        art["allowed"],
        hard_protected_mask=art["hard_union"],
        ref_vertices=art["baseline_mm"],
        ref_faces=art["faces"],
        mirror_axis=0,
        mirror_plane_coord=0.0,
        config=ProductionM6Config(fold_increase_max_deg=art["fold_limit"]),
    )
    gal_art_p10 = propose_session_preference_gallery(sess_art, mem, round_idx=0, seed=5)
    art_card_max_diff = max(
        float(np.max(np.linalg.norm(a["world"] - b["world"], axis=1)))
        for a, b in zip(gal_art_p9["proposals"], gal_art_p10["proposals"])
    )

    # 4-card Preference Gallery benchmark on FaceCap wide_dent
    fc_w, fc_f, ref_w, ref_f, lic, hard, vn, dist, pr = _load_facecap_squint_context()
    vn_avg = np.mean(vn[lic], axis=0)
    vn_avg /= max(float(np.linalg.norm(vn_avg)), 1e-12)
    fc_wide = fc_w + np.where(
        lic, -(0.09 * 2.0 * pr) * np.exp(-0.5 * (dist / (0.75 * pr)) ** 2), 0.0
    )[:, None] * vn_avg[None, :]

    tg1 = perf_counter_ns()
    gal_fc_p9 = propose_unified_preference_gallery(
        fc_wide,
        fc_f,
        lic,
        mem,
        hard_protected_mask=hard,
        ref_vertices=ref_w,
        ref_faces=ref_f,
        config=UnifiedM6Config(fold_increase_max_deg=12.0),
        round_idx=0,
        seed=5,
    )
    gal_fc_p9_ms = (perf_counter_ns() - tg1) / 1e6

    sess_fc = prepare_m6_session(
        fc_wide,
        fc_f,
        lic,
        hard_protected_mask=hard,
        ref_vertices=ref_w,
        ref_faces=ref_f,
        config=ProductionM6Config(fold_increase_max_deg=12.0),
    )
    gal_fc_p10 = propose_session_preference_gallery(sess_fc, mem, round_idx=0, seed=5)
    fc_card_max_diff = max(
        float(np.max(np.linalg.norm(a["world"] - b["world"], axis=1)))
        for a, b in zip(gal_fc_p9["proposals"], gal_fc_p10["proposals"])
    )

    return {
        "artec_single_solve": {
            "phase9_ms": float(p9_art_ms),
            "phase10_ms": float(p10_art_ms),
            "lazy_slip_skipped": bool(p10_art["diagnostics"]["lazy_slip_skipped"]),
            "area_dist_euc_prefilter": float(p10_art["diagnostics"]["area_dist_euc_prefilter"]),
            "world_max_diff": artec_world_diff,
            "phase9_score": sc9,
            "phase10_score": sc10,
        },
        "artec_4card_gallery": {
            "uncached_phase9_ms": float(gal_art_p9_ms),
            "session_prepare_ms": float(gal_art_p10["prepare_ms"]),
            "cached_gallery_solve_ms": float(gal_art_p10["gallery_solve_ms"]),
            "cached_speedup_x": float(gal_art_p9_ms / max(gal_art_p10["gallery_solve_ms"], 1e-6)),
            "cards_max_world_diff": float(art_card_max_diff),
        },
        "facecap_4card_gallery": {
            "uncached_phase9_ms": float(gal_fc_p9_ms),
            "session_prepare_ms": float(gal_fc_p10["prepare_ms"]),
            "cached_gallery_solve_ms": float(gal_fc_p10["gallery_solve_ms"]),
            "cached_speedup_x": float(gal_fc_p9_ms / max(gal_fc_p10["gallery_solve_ms"], 1e-6)),
            "cards_max_world_diff": float(fc_card_max_diff),
        },
    }


def run_w2_facecap_force_basin() -> Dict[str, Any]:
    """W2: Healthy non-interference + FaceCap narrow manual brush (force_basin=True) + med/wide."""
    fc_w, fc_f, ref_w, ref_f, lic, hard, vn, dist, pr = _load_facecap_squint_context()
    vn_avg = np.mean(vn[lic], axis=0)
    vn_avg /= max(float(np.linalg.norm(vn_avg)), 1e-12)
    patch_diam = 2.0 * pr

    p10_hlth = solve_production_m6(
        fc_w,
        fc_f,
        lic,
        hard,
        ref_vertices=ref_w,
        ref_faces=ref_f,
        config=ProductionM6Config(fold_increase_max_deg=12.0, force_basin=False),
    )

    cases: List[Dict[str, Any]] = []
    for sname, sigma, depth in (
        ("narrow_dent", 0.25 * pr, 0.06 * patch_diam),
        ("medium_dent", 0.48 * pr, 0.08 * patch_diam),
        ("wide_dent", 0.75 * pr, 0.09 * patch_diam),
    ):
        dented = fc_w + np.where(lic, -depth * np.exp(-0.5 * (dist / sigma) ** 2), 0.0)[:, None] * vn_avg[None, :]
        rb = float(np.sqrt(np.mean(np.sum((dented[lic] - fc_w[lic]) ** 2, axis=1))))

        res_auto = solve_production_m6(
            dented,
            fc_f,
            lic,
            hard,
            ref_vertices=ref_w,
            ref_faces=ref_f,
            config=ProductionM6Config(fold_increase_max_deg=12.0, force_basin=False),
        )
        ra_auto = float(np.sqrt(np.mean(np.sum((res_auto["world"][lic] - fc_w[lic]) ** 2, axis=1))))
        entry: Dict[str, Any] = {
            "condition": sname,
            "auto_recovery_pct": float(100.0 * (rb - ra_auto) / max(rb, 1e-12)),
            "auto_n_basin": int(res_auto["diagnostics"]["basin"]["n_basin"]),
            "auto_mode": res_auto["diagnostics"]["recommended_mode"],
            "auto_extra_folds": int(res_auto["safety"]["extra_folds_above_limit"]),
            "auto_hard_drift": float(np.max(np.linalg.norm(res_auto["world"][hard] - dented[hard], axis=1))),
            "auto_lazy_slip_skipped": bool(res_auto["diagnostics"]["lazy_slip_skipped"]),
        }

        if sname == "narrow_dent":
            res_brush = solve_production_m6(
                dented,
                fc_f,
                lic,
                hard,
                ref_vertices=ref_w,
                ref_faces=ref_f,
                config=ProductionM6Config(fold_increase_max_deg=12.0, force_basin=True),
            )
            ra_brush = float(np.sqrt(np.mean(np.sum((res_brush["world"][lic] - fc_w[lic]) ** 2, axis=1))))
            entry["force_basin_recovery_pct"] = float(100.0 * (rb - ra_brush) / max(rb, 1e-12))
            entry["force_basin_n_basin"] = int(res_brush["diagnostics"]["basin"]["n_basin"])
            entry["force_basin_extra_folds"] = int(res_brush["safety"]["extra_folds_above_limit"])
            entry["force_basin_hard_drift"] = float(
                np.max(np.linalg.norm(res_brush["world"][hard] - dented[hard], axis=1))
            )

        cases.append(entry)

    return {
        "healthy_drift": float(np.max(np.linalg.norm(p10_hlth["world"] - fc_w, axis=1))),
        "healthy_mode": p10_hlth["diagnostics"]["recommended_mode"],
        "cases": cases,
    }


def run_w3_pdas_and_fengchi_reopen() -> Dict[str, Any]:
    """W3: Eyeball PDAS de-interpenetration + Fengchi V21 production cold-reopen check."""
    import bpy  # type: ignore

    TMP10_DIR.mkdir(parents=True, exist_ok=True)
    CFG10_DIR.mkdir(parents=True, exist_ok=True)

    # 3A: Eyeball PDAS clearance stress test
    v_lid, f_lid = _make_grid_mesh(17, 17, width=2.0, height=2.0)
    r2 = v_lid[:, 0] ** 2 + v_lid[:, 1] ** 2
    v_lid[:, 2] = 0.15 * np.exp(-1.2 * r2)
    r = np.sqrt(r2)
    lic = r <= 0.72
    ring1, _ = expand_rings(lic, f_lid, rings=1)
    hard = ring1 & ~lic

    v_lid_pen = v_lid.copy()
    v_lid_pen[:, 2] -= np.where(r <= 0.35, 0.18 * np.exp(-(r ** 2) / (2.0 * 0.14 ** 2)), 0.0)

    obs_v, obs_f = _make_grid_mesh(21, 21, width=2.4, height=2.4)
    obs_r2 = obs_v[:, 0] ** 2 + obs_v[:, 1] ** 2
    obs_v[:, 2] = 0.17 - 0.35 * obs_r2

    pdas_out = solve_production_m6(
        v_lid_pen,
        f_lid,
        lic,
        hard_protected_mask=hard,
        obstacle_vertices=obs_v,
        obstacle_faces=obs_f,
        config=ProductionM6Config(
            fold_increase_max_deg=25.0,
            obstacle_min_gap=0.004,
            obstacle_max_iters=12,
        ),
    )
    eyeball_res = {
        "obstacle_pdas": pdas_out["diagnostics"]["obstacle_pdas"],
        "safety": pdas_out["safety"],
        "hard_drift": float(np.max(np.linalg.norm(pdas_out["world"][hard] - v_lid_pen[hard], axis=1))),
    }

    # 3B: Fengchi V21 dual-layer cold-reopen via production wrapper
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

    p10_wind = solve_production_m6(
        world_mm,
        faces,
        licensed,
        hard_union,
        ref_vertices=arch_world_mm,
        ref_faces=arch_tris,
        config=ProductionM6Config(
            fold_increase_max_deg=8.0,
            enable_slip_routing=False,
            enable_normal_fairing=True,
            normal_geom_weight=2.0,
        ),
        orig_vertex_normals=orig_vn,
    )
    nf = p10_wind["normal_fairing"]

    if obj.data.shape_keys is None:
        obj.shape_key_add(name="Basis", from_mix=False)
    sk_name = "Human Eye · Phase10 Prod"
    kb = obj.shape_key_add(name=sk_name, from_mix=False)
    mw_inv = np.asarray(obj.matrix_world.inverted(), dtype=np.float64)
    target_m = p10_wind["world"] / 1000.0
    local_t = (target_m @ mw_inv[:3, :3].T) + mw_inv[:3, 3]
    kb.data.foreach_set("co", local_t.astype(np.float32).ravel())
    kb.value = 1.0
    bpy.context.view_layer.update()
    apply_isolated_custom_normals(
        obj, nf["vertex_normals"], nf["movable_mask"], orig_loop_n, orig_raw_custom, orig_sharp_e
    )

    out_blend = TMP10_DIR / "fengchi_phase10.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend))

    reopen_check = verify_dual_layer_cold_reopen(
        out_blend,
        obj_name,
        orig_raw_custom,
        orig_loop_n,
        nf["movable_mask"],
        BLENDER_EXE,
        TMP10_DIR,
        CFG10_DIR,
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
    disp_mm = np.linalg.norm(p10_wind["world"][licensed] - world_mm[licensed], axis=1)

    return {
        "eyeball_pdas_clearance": eyeball_res,
        "fengchi_dual_layer": {
            "diagnostics": p10_wind["diagnostics"],
            "alpha": float(p10_wind["alpha"]),
            "safety": p10_wind["safety"],
            "hard_drift_mm": float(np.max(np.linalg.norm(p10_wind["world"][hard_union] - world_mm[hard_union], axis=1))),
            "licensed_disp_rms_mm": float(np.sqrt(np.mean(disp_mm ** 2))),
            "normal_div_max_deg": float(div_lic.max()),
            "normal_div_median_deg": float(np.median(div_lic)),
            "cold_reopen": reopen_check,
        },
    }


def run_w4_dirty_and_high_density() -> Dict[str, Any]:
    """W4: Dirty mesh (open hole + non-manifold fin) & 6,561-vertex high-density sparse PCG stress."""
    # 4A: Dirty mesh
    verts, faces = _make_grid_mesh(nx=19, ny=19, width=2.0, height=2.0)
    verts[:, 2] = 0.05 * (verts[:, 0] ** 2 - verts[:, 1] ** 2)
    face_centers = np.mean(verts[faces], axis=1)
    hole_dist = np.linalg.norm(face_centers[:, :2] - np.array([0.25, 0.25]), axis=1)
    faces_open = faces[hole_dist > 0.22]
    extra_v = np.array([[0.0, 0.0, 0.25]], dtype=np.float64)
    verts_dirty = np.vstack([verts, extra_v])
    shared_edge = faces_open[0, :2]
    faces_dirty = np.vstack([faces_open, np.array([[shared_edge[0], shared_edge[1], len(verts)]], dtype=np.int64)])
    r = np.sqrt(verts_dirty[:, 0] ** 2 + verts_dirty[:, 1] ** 2)
    lic_dirty = (r <= 0.65) & (np.arange(len(verts_dirty)) < len(verts))
    hard_dirty = np.zeros(len(verts_dirty), dtype=bool)
    hard_dirty[-1] = True

    dented_dirty = verts_dirty.copy()
    dented_dirty[: len(verts), 2] -= np.where(
        r[: len(verts)] <= 0.35, 0.12 * np.exp(-(r[: len(verts)] ** 2) / (2.0 * 0.14 ** 2)), 0.0
    )
    rb_d = float(np.sqrt(np.mean(np.sum((dented_dirty[lic_dirty] - verts_dirty[lic_dirty]) ** 2, axis=1))))

    res_dirty = solve_production_m6(
        dented_dirty,
        faces_dirty,
        lic_dirty,
        hard_protected_mask=hard_dirty,
        ref_vertices=verts_dirty,
        ref_faces=faces_dirty,
        config=ProductionM6Config(fold_increase_max_deg=12.0),
    )
    ra_d = float(np.sqrt(np.mean(np.sum((res_dirty["world"][lic_dirty] - verts_dirty[lic_dirty]) ** 2, axis=1))))

    # 4B: 81x81 = 6,561-vertex high-density sparse PCG
    v_hi, f_hi = _make_grid_mesh(nx=81, ny=81, width=2.0, height=2.0)
    v_hi[:, 2] = 0.06 * (v_hi[:, 0] ** 2 - v_hi[:, 1] ** 2)
    r_hi = np.sqrt(v_hi[:, 0] ** 2 + v_hi[:, 1] ** 2)
    lic_hi = r_hi <= 0.78
    dent_hi = v_hi.copy()
    dent_hi[:, 2] -= np.where(r_hi <= 0.58, 0.14 * np.exp(-(r_hi ** 2) / (2.0 * 0.25 ** 2)), 0.0)
    rb_hi = float(np.sqrt(np.mean(np.sum((dent_hi[lic_hi] - v_hi[lic_hi]) ** 2, axis=1))))

    t0 = perf_counter_ns()
    res_hi = solve_production_m6(
        dent_hi,
        f_hi,
        lic_hi,
        ref_vertices=v_hi,
        ref_faces=f_hi,
        config=ProductionM6Config(fold_increase_max_deg=12.0, dense_threshold=1200),
    )
    hi_ms = (perf_counter_ns() - t0) / 1e6
    ra_hi = float(np.sqrt(np.mean(np.sum((res_hi["world"][lic_hi] - v_hi[lic_hi]) ** 2, axis=1))))

    return {
        "dirty_mesh": {
            "all_finite": bool(np.all(np.isfinite(res_dirty["world"]))),
            "hard_fin_drift": float(np.linalg.norm(res_dirty["world"][-1] - dented_dirty[-1])),
            "recovery_pct": float(100.0 * (rb_d - ra_d) / max(rb_d, 1e-12)),
            "safety": res_dirty["safety"],
        },
        "high_density_81x81": {
            "total_vertices": int(len(v_hi)),
            "n_basin": int(res_hi["diagnostics"]["basin"]["n_basin"]),
            "solve_mode": res_hi["diagnostics"]["solve_mode"],
            "recovery_pct": float(100.0 * (rb_hi - ra_hi) / max(rb_hi, 1e-12)),
            "total_ms": float(hi_ms),
            "safety": res_hi["safety"],
        },
    }


def main() -> None:
    t0 = perf_counter_ns()
    results = {
        "phase": "M6-VARIATIONAL-MANIFOLD-010 (Phase 10)",
        "W1_Performance_And_Gallery_Speedup": run_w1_performance_and_gallery(),
        "W2_FaceCap_ForceBasin_And_AutoSafety": run_w2_facecap_force_basin(),
        "W3_PDAS_Eyeball_Clearance_And_FengChi_Reopen": run_w3_pdas_and_fengchi_reopen(),
        "W4_Dirty_Assets_And_5K_Sparse_Stress": run_w4_dirty_and_high_density(),
        "suite_wall_ms": (perf_counter_ns() - t0) / 1e6,
    }
    OUT_JSON.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"WROTE {OUT_JSON} in {results['suite_wall_ms']:.1f} ms")


if __name__ == "__main__":
    main()
