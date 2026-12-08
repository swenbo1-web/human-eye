"""Phase 11 Experimental Suite (M6-VARIATIONAL-MANIFOLD-011):
Benchmarks Phase 10 vs Phase 11 (`fast_sparse_solver.py` + `fast_production_engine.py`)
inside isolated Blender 5.2.1 LTS:
  - V1_HighDensity_81x81_Speedup: 6,561-vertex sparse PCG speedup & recovery
  - V2_Artec_300K_And_Gallery_Speedup: Compact tight-crop Artec 300K speedup & gallery
  - V3_BVH_PDAS_Speedup_And_FengChi: BVH-PDAS obstacle speedup + Fengchi V21 cold reopen
  - V4_Core_Benchmarks_Zero_Regression: FaceCap + Lee dec55/cor25 regression check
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
from m6_variational_lab.fast_production_engine import (  # noqa: E402
    prepare_fast_m6_session,
    propose_fast_preference_gallery,
    solve_fast_production_m6,
)
from m6_variational_lab.listwise_preference import ListwisePreferenceMemoryCell  # noqa: E402
from m6_variational_lab.manifold_solver import compute_vertex_normals, expand_rings  # noqa: E402
from m6_variational_lab.production_m6_session import (  # noqa: E402
    ProductionM6Config,
    solve_production_m6,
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
from m6_variational_lab.run_phase3_experiments import WIND_ARCHIVE_NPZ, _decimate_object  # noqa: E402
from m6_variational_lab.run_phase4_experiments import (  # noqa: E402
    _load_artec_context,
    _load_facecap_squint_context,
)
from m6_variational_lab.test_phase6 import _make_grid_mesh  # noqa: E402

RUN11_DIR = Path(r"D:\HumanEye\runs\M6-VARIATIONAL-MANIFOLD-011")
TMP11_DIR = RUN11_DIR / "tmp"
CFG11_DIR = RUN11_DIR / "blender_cfg"
OUT_JSON = REPO_ROOT / "m6_variational_lab" / "PHASE11_RESULTS.json"


def run_v1_high_density_81x81() -> Dict[str, Any]:
    """V1: 81x81 (6,561 verts) sparse PCG speedup: Phase 10 vs Phase 11."""
    v, f = _make_grid_mesh(nx=81, ny=81, width=2.0, height=2.0)
    v[:, 2] = 0.06 * (v[:, 0] ** 2 - v[:, 1] ** 2)
    r = np.sqrt(v[:, 0] ** 2 + v[:, 1] ** 2)
    lic = r <= 0.78
    dent = v.copy()
    dent[:, 2] -= np.where(r <= 0.58, 0.14 * np.exp(-(r ** 2) / (2.0 * 0.25 ** 2)), 0.0)
    rb = float(np.sqrt(np.mean(np.sum((dent[lic] - v[lic]) ** 2, axis=1))))

    cfg = ProductionM6Config(fold_increase_max_deg=12.0, dense_threshold=1200)
    t0 = perf_counter_ns()
    p10 = solve_production_m6(dent, f, lic, ref_vertices=v, ref_faces=f, config=cfg)
    p10_ms = (perf_counter_ns() - t0) / 1e6
    ra10 = float(np.sqrt(np.mean(np.sum((p10["world"][lic] - v[lic]) ** 2, axis=1))))

    t1 = perf_counter_ns()
    p11 = solve_fast_production_m6(dent, f, lic, ref_vertices=v, ref_faces=f, config=cfg)
    p11_ms = (perf_counter_ns() - t1) / 1e6
    ra11 = float(np.sqrt(np.mean(np.sum((p11["world"][lic] - v[lic]) ** 2, axis=1))))

    return {
        "total_vertices": int(len(v)),
        "n_basin": int(p11["diagnostics"]["basin"]["n_basin"]),
        "solve_mode": p11["diagnostics"]["solve_mode"],
        "phase10_ms": float(p10_ms),
        "phase11_ms": float(p11_ms),
        "speedup_x": float(p10_ms / max(p11_ms, 1e-6)),
        "phase10_recovery_pct": float(100.0 * (rb - ra10) / max(rb, 1e-12)),
        "phase11_recovery_pct": float(100.0 * (rb - ra11) / max(rb, 1e-12)),
        "phase11_safety": p11["safety"],
        "world_max_diff": float(np.max(np.linalg.norm(p11["world"] - p10["world"], axis=1))),
    }


def run_v2_artec_300k() -> Dict[str, Any]:
    """V2: Artec 300K donor compact tight-crop speedup & 4-card gallery."""
    art = _load_artec_context()
    cfg = ProductionM6Config(fold_increase_max_deg=art["fold_limit"])

    # Warm run Phase 10 vs Phase 11
    t0 = perf_counter_ns()
    p10 = solve_production_m6(
        art["baseline_mm"],
        art["faces"],
        art["allowed"],
        art["hard_union"],
        ref_vertices=art["baseline_mm"],
        ref_faces=art["faces"],
        mirror_axis=0,
        mirror_plane_coord=0.0,
        config=cfg,
    )
    p10_ms = (perf_counter_ns() - t0) / 1e6

    t1 = perf_counter_ns()
    p11 = solve_fast_production_m6(
        art["baseline_mm"],
        art["faces"],
        art["allowed"],
        art["hard_union"],
        ref_vertices=art["baseline_mm"],
        ref_faces=art["faces"],
        mirror_axis=0,
        mirror_plane_coord=0.0,
        config=cfg,
    )
    p11_ms = (perf_counter_ns() - t1) / 1e6

    sc10 = _score_artec_exact(
        p10["world"],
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
    sc11 = _score_artec_exact(
        p11["world"],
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

    mem = ListwisePreferenceMemoryCell()
    sess11 = prepare_fast_m6_session(
        art["baseline_mm"],
        art["faces"],
        art["allowed"],
        hard_protected_mask=art["hard_union"],
        ref_vertices=art["baseline_mm"],
        ref_faces=art["faces"],
        mirror_axis=0,
        mirror_plane_coord=0.0,
        config=cfg,
    )
    gal11 = propose_fast_preference_gallery(sess11, mem, round_idx=0, seed=5)

    return {
        "phase10_ms": float(p10_ms),
        "phase11_ms": float(p11_ms),
        "speedup_x": float(p10_ms / max(p11_ms, 1e-6)),
        "used_tight_crop": bool(p11["diagnostics"]["alignment"].get("used_tight_crop", False)),
        "phase10_raw_faces": int(p10["diagnostics"]["alignment"]["n_raw_donor_faces"]),
        "phase10_front_faces": int(p10["diagnostics"]["alignment"]["n_front_donor_faces"]),
        "phase11_raw_faces": int(p11["diagnostics"]["alignment"]["n_raw_donor_faces"]),
        "phase11_front_faces": int(p11["diagnostics"]["alignment"]["n_front_donor_faces"]),
        "phase10_score": sc10,
        "phase11_score": sc11,
        "world_max_diff": float(np.max(np.linalg.norm(p11["world"] - p10["world"], axis=1))),
        "gallery_prepare_ms": float(gal11["prepare_ms"]),
        "gallery_4card_solve_ms": float(gal11["gallery_solve_ms"]),
    }


def run_v3_bvh_pdas_and_fengchi() -> Dict[str, Any]:
    """V3: High-res Eyeball BVH-PDAS speedup + Fengchi V21 dual-layer cold reopen."""
    import bpy  # type: ignore

    TMP11_DIR.mkdir(parents=True, exist_ok=True)
    CFG11_DIR.mkdir(parents=True, exist_ok=True)

    # 3A: Eyeball 41x41 (3,200-tri) obstacle PDAS speedup
    v_lid, f_lid = _make_grid_mesh(17, 17, width=2.0, height=2.0)
    r2 = v_lid[:, 0] ** 2 + v_lid[:, 1] ** 2
    v_lid[:, 2] = 0.15 * np.exp(-1.2 * r2)
    r = np.sqrt(r2)
    lic = r <= 0.72
    ring1, _ = expand_rings(lic, f_lid, rings=1)
    hard = ring1 & ~lic
    v_lid_pen = v_lid.copy()
    v_lid_pen[:, 2] -= np.where(r <= 0.35, 0.18 * np.exp(-(r ** 2) / (2.0 * 0.14 ** 2)), 0.0)

    obs_v, obs_f = _make_grid_mesh(41, 41, width=2.4, height=2.4)
    obs_r2 = obs_v[:, 0] ** 2 + obs_v[:, 1] ** 2
    obs_v[:, 2] = 0.17 - 0.35 * obs_r2

    cfg_pdas = ProductionM6Config(fold_increase_max_deg=25.0, obstacle_min_gap=0.004, obstacle_max_iters=10)
    p10_pdas = solve_production_m6(
        v_lid_pen, f_lid, lic, hard_protected_mask=hard, obstacle_vertices=obs_v, obstacle_faces=obs_f, config=cfg_pdas
    )
    p11_pdas = solve_fast_production_m6(
        v_lid_pen, f_lid, lic, hard_protected_mask=hard, obstacle_vertices=obs_v, obstacle_faces=obs_f, config=cfg_pdas
    )

    p10_ms = float(p10_pdas["diagnostics"]["obstacle_pdas"]["solve_ms"])
    p11_ms = float(p11_pdas["diagnostics"]["obstacle_pdas"]["solve_ms"])

    eyeball_res = {
        "phase10_pdas_ms": p10_ms,
        "phase11_bvh_pdas_ms": p11_ms,
        "pdas_speedup_x": float(p10_ms / max(p11_ms, 1e-6)),
        "phase11_pdas_diag": p11_pdas["diagnostics"]["obstacle_pdas"],
        "phase11_safety": p11_pdas["safety"],
        "hard_drift": float(np.max(np.linalg.norm(p11_pdas["world"][hard] - v_lid_pen[hard], axis=1))),
    }

    # 3B: Fengchi V21 dual-layer cold reopen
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

    p11_wind = solve_fast_production_m6(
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
    nf = p11_wind["normal_fairing"]

    if obj.data.shape_keys is None:
        obj.shape_key_add(name="Basis", from_mix=False)
    sk_name = "Human Eye · Phase11 Fast"
    kb = obj.shape_key_add(name=sk_name, from_mix=False)
    mw_inv = np.asarray(obj.matrix_world.inverted(), dtype=np.float64)
    target_m = p11_wind["world"] / 1000.0
    local_t = (target_m @ mw_inv[:3, :3].T) + mw_inv[:3, 3]
    kb.data.foreach_set("co", local_t.astype(np.float32).ravel())
    kb.value = 1.0
    bpy.context.view_layer.update()
    apply_isolated_custom_normals(
        obj, nf["vertex_normals"], nf["movable_mask"], orig_loop_n, orig_raw_custom, orig_sharp_e
    )

    out_blend = TMP11_DIR / "fengchi_phase11.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend))

    reopen_check = verify_dual_layer_cold_reopen(
        out_blend,
        obj_name,
        orig_raw_custom,
        orig_loop_n,
        nf["movable_mask"],
        BLENDER_EXE,
        TMP11_DIR,
        CFG11_DIR,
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

    return {
        "eyeball_bvh_pdas": eyeball_res,
        "fengchi_dual_layer": {
            "total_ms": float(p11_wind["diagnostics"]["timings_ms"]["total_ms"]),
            "safety": p11_wind["safety"],
            "hard_drift_mm": float(np.max(np.linalg.norm(p11_wind["world"][hard_union] - world_mm[hard_union], axis=1))),
            "normal_div_max_deg": float(div_lic.max()),
            "normal_div_median_deg": float(np.median(div_lic)),
            "cold_reopen": reopen_check,
        },
    }


def run_v4_core_zero_regression() -> Dict[str, Any]:
    """V4: Zero-regression verification across FaceCap healthy/med/wide and Lee dec55/cor25."""
    import bpy  # type: ignore

    fc_w, fc_f, ref_w, ref_f, lic, hard, vn, dist, pr = _load_facecap_squint_context()
    vn_avg = np.mean(vn[lic], axis=0)
    vn_avg /= max(float(np.linalg.norm(vn_avg)), 1e-12)
    patch_diam = 2.0 * pr

    p11_hlth = solve_fast_production_m6(
        fc_w, fc_f, lic, hard, ref_vertices=ref_w, ref_faces=ref_f, config=ProductionM6Config(fold_increase_max_deg=12.0)
    )
    fc_cases = {}
    for sname, sigma, depth in (
        ("medium_dent", 0.48 * pr, 0.08 * patch_diam),
        ("wide_dent", 0.75 * pr, 0.09 * patch_diam),
    ):
        dented = fc_w + np.where(lic, -depth * np.exp(-0.5 * (dist / sigma) ** 2), 0.0)[:, None] * vn_avg[None, :]
        rb = float(np.sqrt(np.mean(np.sum((dented[lic] - fc_w[lic]) ** 2, axis=1))))
        r = solve_fast_production_m6(
            dented, fc_f, lic, hard, ref_vertices=ref_w, ref_faces=ref_f, config=ProductionM6Config(fold_increase_max_deg=12.0)
        )
        ra = float(np.sqrt(np.mean(np.sum((r["world"][lic] - fc_w[lic]) ** 2, axis=1))))
        fc_cases[sname] = {
            "recovery_pct": float(100.0 * (rb - ra) / max(rb, 1e-12)),
            "extra_folds": int(r["safety"]["extra_folds_above_limit"]),
            "hard_drift": float(np.max(np.linalg.norm(r["world"][hard] - dented[hard], axis=1))),
            "ms": float(r["diagnostics"]["timings_ms"]["total_ms"]),
        }

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(LEE_GLB))
    obj = bpy.data.objects["LeePerrySmith"]
    hw, hf = _extract_blender_mesh_arrays(obj)
    r55w, r55f = _decimate_object(obj, ratio=0.55, apply_rigid=True)
    r25w, r25f = _decimate_object(obj, ratio=0.25, apply_rigid=True)
    rng = np.random.default_rng(123)
    r25nw = r25w + rng.normal(0.0, 0.04, size=r25w.shape)

    vnl = compute_vertex_normals(hw, hf)
    fl = (vnl[:, 1] < -0.55) & (hw[:, 0] > 0.35) & (hw[:, 0] < 1.8) & (hw[:, 2] > -0.6) & (hw[:, 2] < 0.5)
    cand = np.flatnonzero(fl)
    anc = cand[int(np.argmin(np.linalg.norm(hw[cand] - np.array([0.95, -2.2, 0.05]), axis=1)))]
    ap = hw[anc]
    lpr = 1.15
    ldist = np.linalg.norm(hw - ap, axis=1)
    llic = (ldist <= lpr) & (np.dot(vnl, vnl[anc]) > 0.35)
    lor, _ = expand_rings(llic, hf, rings=1)
    lhard = (lor & ~llic) | (llic & (hw[:, 2] > ap[2] + 0.60 * lpr))
    llic &= ~lhard
    lvna = np.mean(vnl[llic], axis=0)
    lvna /= max(float(np.linalg.norm(lvna)), 1e-12)
    ldiam = 2.0 * lpr

    lee_rows: List[Dict[str, Any]] = []
    for dtag, rw, rf in (
        ("decimated_055_rigid", r55w, r55f),
        ("corrupted_025_noise004", r25nw, r25f),
    ):
        for sname, sigma, depth in (
            ("narrow_dent", 0.25 * lpr, 0.06 * ldiam),
            ("medium_dent", 0.48 * lpr, 0.08 * ldiam),
            ("wide_dent", 0.75 * lpr, 0.09 * ldiam),
        ):
            dented = hw + np.where(llic, -depth * np.exp(-0.5 * (ldist / sigma) ** 2), 0.0)[:, None] * lvna[None, :]
            rb = float(np.sqrt(np.mean(np.sum((dented[llic] - hw[llic]) ** 2, axis=1))))
            res = solve_fast_production_m6(
                dented, hf, llic, lhard, ref_vertices=rw, ref_faces=rf, config=ProductionM6Config(fold_increase_max_deg=12.0)
            )
            ra = float(np.sqrt(np.mean(np.sum((res["world"][llic] - hw[llic]) ** 2, axis=1))))
            lee_rows.append(
                {
                    "donor": dtag,
                    "condition": sname,
                    "recovery_pct": float(100.0 * (rb - ra) / max(rb, 1e-12)),
                    "donor_rejected": bool(res["diagnostics"]["coherence_gate"]["donor_rejected"]),
                    "extra_folds": int(res["safety"]["extra_folds_above_limit"]),
                    "hard_drift": float(np.max(np.linalg.norm(res["world"][lhard] - dented[lhard], axis=1))),
                    "ms": float(res["diagnostics"]["timings_ms"]["total_ms"]),
                }
            )

    return {
        "facecap_healthy_drift": float(np.max(np.linalg.norm(p11_hlth["world"] - fc_w, axis=1))),
        "facecap_cases": fc_cases,
        "lee_cases": lee_rows,
    }


def main() -> None:
    t0 = perf_counter_ns()
    results = {
        "phase": "M6-VARIATIONAL-MANIFOLD-011 (Phase 11)",
        "V1_HighDensity_81x81_Speedup": run_v1_high_density_81x81(),
        "V2_Artec_300K_And_Gallery_Speedup": run_v2_artec_300k(),
        "V3_BVH_PDAS_Speedup_And_FengChi": run_v3_bvh_pdas_and_fengchi(),
        "V4_Core_Benchmarks_Zero_Regression": run_v4_core_zero_regression(),
        "suite_wall_ms": (perf_counter_ns() - t0) / 1e6,
    }
    OUT_JSON.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"WROTE {OUT_JSON} in {results['suite_wall_ms']:.1f} ms")


if __name__ == "__main__":
    main()
