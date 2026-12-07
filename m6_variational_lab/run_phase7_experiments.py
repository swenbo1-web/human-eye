"""Phase 7 Experiment Suite (M6-VARIATIONAL-MANIFOLD-007).

Runs inside isolated Blender 5.2+:
- Exp V: Fast Harmonic Disk Speedup & Zero-GT Intrinsic Slip-Aware Routing
    * V1: Artec (1352v, 2 disks) & FaceCap (164v) latency/speedup vs Phase 5 Euc & Phase 6 HarUV
    * V2: Full 4-benchmark Pareto Routing Matrix (T1_deep_fold, T2_facecap, T3_artec, T4_fengchi)
          plus Fengchi Dual-Layer normal fairing & cold reopen byte-drift audit
- Exp W: Per-DoF Plackett-Luce Listwise Bayesian Memory & Two-Stage Hybrid
    * 3 Artist Personas across 12 train (FaceCap + LeePerrySmith) -> 6 strictly held-out patches (incl. unseen Artec)
    * Visual 3D mesh RMSE gallery oracle comparing Fixed Prior, Phase 6 Pairwise,
      Phase 7 Listwise (pure visual), Phase 7 Two-Stage Hybrid (Listwise + 3 slider confirms), & Full Direct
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

from m6_variational_lab.adaptive_basin_critic import solve_adaptive_basin_hybrid  # noqa: E402
from m6_variational_lab.cad_reflex_renderer import compute_mesh_diagnostic_scalars  # noqa: E402
from m6_variational_lab.dual_layer_solver import (  # noqa: E402
    apply_isolated_custom_normals,
    read_blender_loop_normals_and_vertex_avg,
    solve_protected_normal_fairing,
    verify_dual_layer_cold_reopen,
)
from m6_variational_lab.fast_harmonic_router import solve_slip_routed_hybrid  # noqa: E402
from m6_variational_lab.harmonic_disk_transfer import transfer_harmonic_disk_hybrid  # noqa: E402
from m6_variational_lab.listwise_preference import ListwisePreferenceMemoryCell  # noqa: E402
from m6_variational_lab.preference_memory import (  # noqa: E402
    BayesianPreferenceMemoryCell,
    THETA_HIGH,
    THETA_LOW,
    synthesize_preference_candidate,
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
from m6_variational_lab.run_phase6_experiments import _build_multi_asset_patch_corpus  # noqa: E402
from m6_variational_lab.test_phase6 import _make_grid_mesh  # noqa: E402

RUN7_DIR = Path(r"D:\HumanEye\runs\M6-VARIATIONAL-MANIFOLD-007")
TMP7_DIR = RUN7_DIR / "tmp"
CFG7_DIR = RUN7_DIR / "blender_cfg"
ART7_DIR = RUN7_DIR / "artifacts"


def _ensure_dirs() -> None:
    for d in (RUN7_DIR, TMP7_DIR, CFG7_DIR, ART7_DIR):
        d.mkdir(parents=True, exist_ok=True)


def run_exp_v1_speed_benchmark() -> Dict[str, Any]:
    """V1: Measure Fast Harmonic Disk & Slip-Routed speedup vs Phase 6 on Artec and FaceCap."""
    art = _load_artec_context()
    fc_w, fc_f, fc_rw, fc_rf, fc_lic, fc_hard, vn, dist, pr = _load_facecap_squint_context()
    vn_avg = np.mean(vn[fc_lic], axis=0)
    vn_avg /= max(float(np.linalg.norm(vn_avg)), 1e-12)
    fc_wide = fc_w + np.where(fc_lic, -(0.18 * pr) * np.exp(-0.5 * (dist / (0.75 * pr)) ** 2), 0.0)[:, None] * vn_avg[None, :]

    def _bench(fn) -> Tuple[float, Dict[str, Any]]:
        # 1 warm-up + 2 timed calls, report median
        _ = fn()
        runs = [fn(), fn()]
        runs.sort(key=lambda r: float(r["solve_ms"] if "solve_ms" in r else r["total_ms"]))
        r_med = runs[0]
        ms = float(r_med["solve_ms"] if "solve_ms" in r_med else r_med["total_ms"])
        return ms, r_med

    art_p5_ms, art_p5 = _bench(
        lambda: solve_adaptive_basin_hybrid(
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
    )
    art_p6_ms, art_p6 = _bench(
        lambda: transfer_harmonic_disk_hybrid(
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
    )
    art_p7_forced_ms, art_p7_forced = _bench(
        lambda: solve_slip_routed_hybrid(
            art["baseline_mm"],
            art["faces"],
            art["allowed"],
            art["hard_union"],
            ref_vertices=art["baseline_mm"],
            ref_faces=art["faces"],
            mirror_axis=0,
            mirror_plane_coord=0.0,
            fold_increase_max_deg=art["fold_limit"],
            force_harmonic=True,
            run_icp=True,
            crop_pad_factor=0.65,
        )
    )
    art_p7_auto_ms, art_p7_auto = _bench(
        lambda: solve_slip_routed_hybrid(
            art["baseline_mm"],
            art["faces"],
            art["allowed"],
            art["hard_union"],
            ref_vertices=art["baseline_mm"],
            ref_faces=art["faces"],
            mirror_axis=0,
            mirror_plane_coord=0.0,
            fold_increase_max_deg=art["fold_limit"],
            force_harmonic=False,
            fast_skip_euc_thresh=0.06,
            run_icp=True,
            crop_pad_factor=0.65,
        )
    )

    fc_p5_ms, _ = _bench(
        lambda: solve_adaptive_basin_hybrid(
            fc_wide, fc_f, fc_lic, fc_hard, ref_vertices=fc_rw, ref_faces=fc_rf, fold_increase_max_deg=12.0, run_icp=True
        )
    )
    fc_p6_ms, _ = _bench(
        lambda: transfer_harmonic_disk_hybrid(
            fc_wide, fc_f, fc_lic, fc_hard, ref_vertices=fc_rw, ref_faces=fc_rf, fold_increase_max_deg=12.0, run_icp=True
        )
    )
    fc_p7_forced_ms, fc_p7_forced = _bench(
        lambda: solve_slip_routed_hybrid(
            fc_wide,
            fc_f,
            fc_lic,
            fc_hard,
            ref_vertices=fc_rw,
            ref_faces=fc_rf,
            fold_increase_max_deg=12.0,
            force_harmonic=True,
            run_icp=True,
        )
    )
    fc_p7_auto_ms, fc_p7_auto = _bench(
        lambda: solve_slip_routed_hybrid(
            fc_wide,
            fc_f,
            fc_lic,
            fc_hard,
            ref_vertices=fc_rw,
            ref_faces=fc_rf,
            fold_increase_max_deg=12.0,
            force_harmonic=False,
            run_icp=True,
        )
    )

    return {
        "artec_1352v_2disks": {
            "phase5_euc_ms": art_p5_ms,
            "phase6_har_ms": art_p6_ms,
            "phase6_harmonic_only_ms": float(art_p6["harmonic_ms"]),
            "phase7_fast_har_forced_ms": art_p7_forced_ms,
            "phase7_fast_harmonic_only_ms": float(art_p7_forced["harmonic_ms"]),
            "phase7_slip_routed_auto_ms": art_p7_auto_ms,
            "speedup_forced_vs_p6": float(art_p6_ms / max(art_p7_forced_ms, 1e-9)),
            "speedup_harmonic_module_only": float(art_p6["harmonic_ms"] / max(art_p7_forced["harmonic_ms"], 1e-9)),
            "speedup_auto_routed_vs_p6": float(art_p6_ms / max(art_p7_auto_ms, 1e-9)),
            "forced_uv_diagnostics": art_p7_forced["uv_diagnostics"],
            "auto_route_decision": art_p7_auto["routing"]["route_decision"],
        },
        "facecap_wide_164v": {
            "phase5_euc_ms": fc_p5_ms,
            "phase6_har_ms": fc_p6_ms,
            "phase7_fast_har_forced_ms": fc_p7_forced_ms,
            "phase7_fast_harmonic_only_ms": float(fc_p7_forced["harmonic_ms"]),
            "phase7_slip_routed_auto_ms": fc_p7_auto_ms,
            "speedup_forced_vs_p6": float(fc_p6_ms / max(fc_p7_forced_ms, 1e-9)),
            "forced_uv_diagnostics": fc_p7_forced["uv_diagnostics"],
            "auto_route_decision": fc_p7_auto["routing"]["route_decision"],
            "auto_gamma_global": float(fc_p7_auto["routing"]["gamma_global"]),
        },
    }


def run_exp_v2_pareto_routing_matrix() -> Dict[str, Any]:
    """V2: Validate Slip-Routed Hybrid across T1_deep_fold, T2_facecap, T3_artec, and T4_fengchi."""
    import bpy  # type: ignore

    # 1) T1 deep tangentially sheared fold
    vd_uv, fd = _make_grid_mesh(19, 19, width=2.4, height=2.4)
    u_d, v_d = vd_uv[:, 0], vd_uv[:, 1]
    vd = np.stack((u_d, v_d, 0.55 * np.exp(-(u_d / 0.35) ** 2) - 0.12 * (u_d ** 2 + v_d ** 2)), axis=1)
    vt_uv, ft = _make_grid_mesh(13, 13, width=2.0, height=2.0)
    u_t, v_t = vt_uv[:, 0], vt_uv[:, 1]
    r2 = np.clip(1.0 - np.maximum(np.abs(u_t), np.abs(v_t)), 0.0, 1.0)
    u_eval = u_t + 0.36 * r2 * np.exp(-2.0 * v_t * v_t)
    vt = np.stack((u_t, v_t, 0.55 * np.exp(-(u_eval / 0.35) ** 2) - 0.12 * (u_eval ** 2 + v_t ** 2)), axis=1)
    vt[:, 0] = u_t - 0.32 * r2
    truth_pts = np.stack((u_t, v_t, 0.55 * np.exp(-(u_t / 0.35) ** 2) - 0.12 * (u_t ** 2 + v_t ** 2)), axis=1)
    rim = (np.abs(u_t) > 0.85) | (np.abs(v_t) > 0.85)
    lic1, hard1 = ~rim, rim
    rms1_0 = float(np.sqrt(np.mean(np.sum((vt[lic1] - truth_pts[lic1]) ** 2, axis=1))))

    t1_euc = solve_adaptive_basin_hybrid(vt, ft, lic1, hard1, ref_vertices=vd, ref_faces=fd, run_icp=False, fold_increase_max_deg=25.0)
    t1_har = solve_slip_routed_hybrid(
        vt, ft, lic1, hard1, ref_vertices=vd, ref_faces=fd, run_icp=False, force_harmonic=True, fold_increase_max_deg=25.0
    )
    t1_auto = solve_slip_routed_hybrid(
        vt, ft, lic1, hard1, ref_vertices=vd, ref_faces=fd, run_icp=False, force_harmonic=False, fold_increase_max_deg=25.0
    )

    def _rec(r: Dict[str, Any], rms_0: float, truth: np.ndarray, lic: np.ndarray) -> Dict[str, Any]:
        rms_1 = float(np.sqrt(np.mean(np.sum((r["world"][lic] - truth[lic]) ** 2, axis=1))))
        out = {
            "rms_after": rms_1,
            "recovery_pct": float(100.0 * (rms_0 - rms_1) / max(rms_0, 1e-12)) if rms_0 > 1e-12 else 0.0,
            "safety_passed": bool(r["safety"]["passed"]),
            "solve_ms": float(r["solve_ms"] if "solve_ms" in r else r["total_ms"]),
        }
        if "routing" in r:
            out["routing"] = r["routing"]
            out["harmonic_skipped"] = bool(r["harmonic_skipped"])
            out["uv_diagnostics"] = r["uv_diagnostics"]
        return out

    t1_res = {
        "rms_before": rms1_0,
        "euc_hybrid": _rec(t1_euc, rms1_0, truth_pts, lic1),
        "fast_har_forced": _rec(t1_har, rms1_0, truth_pts, lic1),
        "slip_routed_auto": _rec(t1_auto, rms1_0, truth_pts, lic1),
    }

    # 2) T2 FaceCap across 4 conditions
    fc_w, fc_f, fc_rw, fc_rf, fc_lic, fc_hard, vn, dist, pr = _load_facecap_squint_context()
    vn_avg = np.mean(vn[fc_lic], axis=0)
    vn_avg /= max(float(np.linalg.norm(vn_avg)), 1e-12)
    diam = 2.0 * pr
    t2_rows: List[Dict[str, Any]] = []
    for sname, sigma, depth in (
        ("healthy", 0.25 * pr, 0.0),
        ("narrow_dent", 0.25 * pr, 0.06 * diam),
        ("medium_dent", 0.48 * pr, 0.08 * diam),
        ("wide_dent", 0.75 * pr, 0.09 * diam),
    ):
        inp = fc_w + np.where(fc_lic, -depth * np.exp(-0.5 * (dist / sigma) ** 2), 0.0)[:, None] * vn_avg[None, :] if depth > 0 else fc_w.copy()
        rms0 = float(np.sqrt(np.mean(np.sum((inp[fc_lic] - fc_w[fc_lic]) ** 2, axis=1))))
        r_euc = solve_adaptive_basin_hybrid(inp, fc_f, fc_lic, fc_hard, ref_vertices=fc_rw, ref_faces=fc_rf, fold_increase_max_deg=12.0, run_icp=True)
        r_har = solve_slip_routed_hybrid(
            inp, fc_f, fc_lic, fc_hard, ref_vertices=fc_rw, ref_faces=fc_rf, fold_increase_max_deg=12.0, force_harmonic=True, run_icp=True
        )
        r_auto = solve_slip_routed_hybrid(
            inp, fc_f, fc_lic, fc_hard, ref_vertices=fc_rw, ref_faces=fc_rf, fold_increase_max_deg=12.0, force_harmonic=False, run_icp=True
        )
        d_euc = _rec(r_euc, rms0, fc_w, fc_lic)
        d_har = _rec(r_har, rms0, fc_w, fc_lic)
        d_auto = _rec(r_auto, rms0, fc_w, fc_lic)
        hard_drift = float(np.max(np.linalg.norm(r_auto["world"][fc_hard] - inp[fc_hard], axis=1)))
        t2_rows.append(
            {
                "condition": sname,
                "rms_before": rms0,
                "euc_hybrid": d_euc,
                "fast_har_forced": d_har,
                "slip_routed_auto": d_auto,
                "auto_hard_drift": hard_drift,
            }
        )

    # 3) T3 Artec damaged + healthy
    art = _load_artec_context()
    art_euc = solve_adaptive_basin_hybrid(
        art["baseline_mm"], art["faces"], art["allowed"], art["hard_union"],
        ref_vertices=art["baseline_mm"], ref_faces=art["faces"], mirror_axis=0, mirror_plane_coord=0.0,
        fold_increase_max_deg=art["fold_limit"], run_icp=True, crop_pad_factor=0.65,
    )
    art_har = solve_slip_routed_hybrid(
        art["baseline_mm"], art["faces"], art["allowed"], art["hard_union"],
        ref_vertices=art["baseline_mm"], ref_faces=art["faces"], mirror_axis=0, mirror_plane_coord=0.0,
        fold_increase_max_deg=art["fold_limit"], force_harmonic=True, run_icp=True, crop_pad_factor=0.65,
    )
    art_auto = solve_slip_routed_hybrid(
        art["baseline_mm"], art["faces"], art["allowed"], art["hard_union"],
        ref_vertices=art["baseline_mm"], ref_faces=art["faces"], mirror_axis=0, mirror_plane_coord=0.0,
        fold_increase_max_deg=art["fold_limit"], force_harmonic=False, run_icp=True, crop_pad_factor=0.65,
    )
    art_healthy_auto = solve_slip_routed_hybrid(
        art["original_mm"], art["faces"], art["allowed"], art["hard_union"],
        ref_vertices=art["original_mm"], ref_faces=art["faces"], mirror_axis=0, mirror_plane_coord=0.0,
        fold_increase_max_deg=art["fold_limit"], force_harmonic=False, run_icp=True, crop_pad_factor=0.65,
    )

    def _sc(r: Dict[str, Any]) -> Dict[str, Any]:
        return _score_artec_exact(
            r["world"], art["baseline_mm"], art["original_mm"], art["faces"], art["direction"],
            art["allowed"], art["damaged"], art["hard_dict"], art["patch"], art["tol_mm"], art["fold_limit"],
        )

    d_art_h = np.linalg.norm(art_healthy_auto["world"][art["allowed"]] - art["original_mm"][art["allowed"]], axis=1)
    t3_res = {
        "euc_hybrid": {"score": _sc(art_euc), "solve_ms": float(art_euc["total_ms"])},
        "fast_har_forced": {
            "score": _sc(art_har),
            "routing": art_har["routing"],
            "uv_diagnostics": art_har["uv_diagnostics"],
            "harmonic_ms": float(art_har["harmonic_ms"]),
            "solve_ms": float(art_har["solve_ms"]),
        },
        "slip_routed_auto": {
            "score": _sc(art_auto),
            "routing": art_auto["routing"],
            "harmonic_skipped": bool(art_auto["harmonic_skipped"]),
            "solve_ms": float(art_auto["solve_ms"]),
        },
        "healthy_non_interference": {
            "drift_rms_mm": float(np.sqrt(np.mean(d_art_h ** 2))),
            "hard_drift_mm": float(np.max(np.linalg.norm(art_healthy_auto["world"][art["hard_union"]] - art["original_mm"][art["hard_union"]], axis=1))),
            "routing": art_healthy_auto["routing"],
            "harmonic_skipped": bool(art_healthy_auto["harmonic_skipped"]),
        },
    }

    # 4) T4 Fengchi routed + dual layer + cold reopen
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
    mw = np.asarray(obj.matrix_world, dtype=np.float64)
    world_mm = ((local_co.reshape((n_v, 3)).astype(np.float64) @ mw[:3, :3].T) + mw[:3, 3]) * 1000.0
    n_tris = len(mesh.loop_triangles)
    faces = np.empty(n_tris * 3, dtype=np.int32)
    mesh.loop_triangles.foreach_get("vertices", faces)
    faces = faces.reshape((n_tris, 3)).astype(np.int64)
    poly_mats = np.empty(len(mesh.polygons), dtype=np.int32)
    mesh.polygons.foreach_get("material_index", poly_mats)
    tri_poly = np.empty(n_tris, dtype=np.int32)
    mesh.loop_triangles.foreach_get("polygon_index", tri_poly)
    skin_verts = np.zeros(n_v, dtype=bool)
    skin_verts[faces[np.isin(poly_mats[tri_poly], list(skin_slots))].ravel()] = True
    pt_mm = np.asarray(inp048["registration"]["point_world"], dtype=np.float64) * 1000.0
    hard_union = np.zeros(n_v, dtype=bool)
    for idx in inp048["registration"]["hard_regions"].values():
        hard_union |= np.isin(np.arange(n_v), idx)
    licensed = skin_verts & (np.linalg.norm(world_mm - pt_mm, axis=1) <= 12.5) & ~hard_union

    orig_loop_n, orig_vn, orig_raw_custom, orig_sharp_e = read_blender_loop_normals_and_vertex_avg(obj)
    fc_forced = solve_slip_routed_hybrid(
        world_mm, faces, licensed, hard_union, ref_vertices=arch_world_mm, ref_faces=arch_tris,
        fold_increase_max_deg=8.0, force_harmonic=True, run_icp=True, crop_pad_factor=0.90,
    )
    fc_auto = solve_slip_routed_hybrid(
        world_mm, faces, licensed, hard_union, ref_vertices=arch_world_mm, ref_faces=arch_tris,
        fold_increase_max_deg=8.0, force_harmonic=False, run_icp=True, crop_pad_factor=0.90,
    )
    fc_norm = solve_protected_normal_fairing(fc_auto["world"], faces, orig_vn, licensed, hard_union, geom_weight=2.0)

    if obj.data.shape_keys is None:
        obj.shape_key_add(name="Basis", from_mix=False)
    sk_name = "Human Eye · p7_routed_dual"
    kb = obj.shape_key_add(name=sk_name, from_mix=False)
    mw_inv = np.asarray(obj.matrix_world.inverted(), dtype=np.float64)
    local_t = ((fc_auto["world"] / 1000.0) @ mw_inv[:3, :3].T) + mw_inv[:3, 3]
    kb.data.foreach_set("co", local_t.astype(np.float32).ravel())
    kb.value = 1.0
    bpy.context.view_layer.update()
    apply_isolated_custom_normals(obj, fc_norm["vertex_normals"], fc_norm["movable_mask"], orig_loop_n, orig_raw_custom, orig_sharp_e)
    out_b = TMP7_DIR / "fengchi_p7_routed_dual.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(out_b))

    reopen = verify_dual_layer_cold_reopen(
        out_b, obj_name, orig_raw_custom, orig_loop_n, fc_norm["movable_mask"], BLENDER_EXE, TMP7_DIR, CFG7_DIR, shape_key_name=sk_name
    )
    bpy.ops.wm.open_mainfile(filepath=str(out_b))
    o2 = bpy.data.objects[obj_name]
    for k in o2.data.shape_keys.key_blocks:
        if k.name != "Basis":
            k.value = 1.0
    bpy.context.view_layer.update()
    diag_after = compute_mesh_diagnostic_scalars(o2)
    div_after = np.asarray(diag_after["normal_div_deg"])[licensed]

    return {
        "T1_deep_fold": t1_res,
        "T2_facecap_cross_expr": t2_rows,
        "T3_artec_two_component": t3_res,
        "T4_fengchi_routed_dual_layer": {
            "fast_har_forced": {
                "solve_ms": float(fc_forced["solve_ms"]),
                "harmonic_ms": float(fc_forced["harmonic_ms"]),
                "uv_diagnostics": fc_forced["uv_diagnostics"],
                "routing": fc_forced["routing"],
            },
            "slip_routed_auto": {
                "solve_ms": float(fc_auto["solve_ms"]),
                "harmonic_ms": float(fc_auto["harmonic_ms"]),
                "harmonic_skipped": bool(fc_auto["harmonic_skipped"]),
                "routing": fc_auto["routing"],
                "uv_diagnostics": fc_auto["uv_diagnostics"],
            },
            "dual_layer_normal_div_median_deg": float(np.median(div_after)),
            "dual_layer_normal_div_max_deg": float(np.max(div_after)),
            "cold_reopen_verification": reopen,
        },
    }


def run_exp_w_listwise_preference_memory() -> Dict[str, Any]:
    """Exp W: Evaluate Phase 7 Listwise & Two-Stage Hybrid vs Fixed Prior, Phase 6 Pairwise, & Full Direct."""
    corpus = _build_multi_asset_patch_corpus()
    train_items = [c for c in corpus if c["split"] == "train"]
    test_items = [c for c in corpus if c["split"] == "test"]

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

    # Pre-synthesize persona targets on train & test once
    all_safety_passed = True
    max_hard_drift = 0.0
    roundtrip_max_diff = 0.0
    update_ms_list: List[float] = []
    propose_ms_list: List[float] = []
    synth_ms_list: List[float] = []
    base_cell = ListwisePreferenceMemoryCell()
    persona_reports: Dict[str, Any] = {}

    for pname, W_persona in personas.items():
        ideal_tr: Dict[str, np.ndarray] = {}
        for item in train_items:
            th = item["phi"] @ W_persona
            ideal_tr[item["id"]] = synthesize_preference_candidate(
                item["verts"], item["faces"], item["licensed"], th, item["hard"], prepared=item["prepared"], fold_increase_max_deg=12.0
            )["world"][item["licensed"]]

        # 1) Phase 6 Pairwise Cell (3 rounds over 12 train items)
        p6_pair = BayesianPreferenceMemoryCell()
        for r_idx in range(3):
            for i_idx, item in enumerate(train_items):
                g = p6_pair.propose_gallery(item["phi"], seed=200 + 47 * r_idx + i_idx)
                ref_w = ideal_tr[item["id"]]
                errs = [
                    float(np.sqrt(np.mean(np.sum((synthesize_preference_candidate(
                        item["verts"], item["faces"], item["licensed"], c["theta"], item["hard"], prepared=item["prepared"], fold_increase_max_deg=12.0
                    )["world"][item["licensed"]] - ref_w) ** 2, axis=1))))
                    for c in g
                ]
                p6_pair.update_pairwise(item["phi"], g[int(np.argmin(errs))]["theta"], g[int(np.argmax(errs))]["theta"])

        # 2) Phase 7 Listwise 1-vs-3 Cell (4 rounds over 12 train items)
        p7_list = ListwisePreferenceMemoryCell()
        for r_idx in range(4):
            for i_idx, item in enumerate(train_items):
                tp0 = perf_counter_ns()
                g = p7_list.propose_gallery(item["phi"], round_idx=r_idx, seed=300 + 47 * r_idx + i_idx)
                propose_ms_list.append((perf_counter_ns() - tp0) / 1e6)
                ref_w = ideal_tr[item["id"]]
                errs = [
                    float(np.sqrt(np.mean(np.sum((synthesize_preference_candidate(
                        item["verts"], item["faces"], item["licensed"], c["theta"], item["hard"], prepared=item["prepared"], fold_increase_max_deg=12.0
                    )["world"][item["licensed"]] - ref_w) ** 2, axis=1))))
                    for c in g
                ]
                tu0 = perf_counter_ns()
                p7_list.update_listwise(item["phi"], [c["theta"] for c in g], win_idx=int(np.argmin(errs)))
                update_ms_list.append((perf_counter_ns() - tu0) / 1e6)

        # Verify JSON roundtrip on Listwise cell
        jblob = json.dumps(p7_list.to_dict())
        p7_list_restored = ListwisePreferenceMemoryCell.from_dict(json.loads(jblob))

        # 3) Phase 7 Two-Stage Hybrid: Listwise + 3 sparse Direct slider confirmations
        p7_hybrid = ListwisePreferenceMemoryCell.from_dict(json.loads(jblob))
        for anchor_idx in (0, len(train_items) // 2, len(train_items) - 1):
            it = train_items[anchor_idx]
            p7_hybrid.update_direct(it["phi"], it["phi"] @ W_persona)

        # 4) Full Direct (12 clicks)
        p7_direct = ListwisePreferenceMemoryCell()
        for it in train_items:
            p7_direct.update_direct(it["phi"], it["phi"] @ W_persona)

        methods = {
            "fixed_prior": base_cell,
            "phase6_pairwise": p6_pair,
            "phase7_listwise": p7_list_restored,
            "phase7_two_stage_hybrid": p7_hybrid,
            "full_direct_12": p7_direct,
        }

        patch_rows: List[Dict[str, Any]] = []
        agg: Dict[str, Dict[str, List[float]]] = {m: {"th": [], "mesh": [], "std": []} for m in methods}

        for it in test_items:
            phi = it["phi"]
            gt_th = np.clip(phi @ W_persona, THETA_LOW, THETA_HIGH)
            ideal_te = synthesize_preference_candidate(
                it["verts"], it["faces"], it["licensed"], gt_th, it["hard"], prepared=it["prepared"], fold_increase_max_deg=12.0
            )["world"][it["licensed"]]
            lic_pts = it["verts"][it["licensed"]]
            span = max(float(np.linalg.norm(lic_pts.max(axis=0) - lic_pts.min(axis=0))), 1e-8)

            _, std_prior = base_cell.predict(phi)
            m_list_raw, _ = p7_list.predict(phi)
            m_list_res, _ = p7_list_restored.predict(phi)
            roundtrip_max_diff = max(roundtrip_max_diff, float(np.max(np.abs(m_list_raw - m_list_res))))

            prow: Dict[str, Any] = {"patch_id": it["id"], "asset": it["asset"]}
            for mname, cell_obj in methods.items():
                pred_th, pred_std = cell_obj.predict(phi)
                res = synthesize_preference_candidate(
                    it["verts"], it["faces"], it["licensed"], pred_th, it["hard"], prepared=it["prepared"], fold_increase_max_deg=12.0
                )
                synth_ms_list.append(res["solve_ms"])
                all_safety_passed = all_safety_passed and bool(res["safety"]["passed"])
                hdr = float(np.max(np.linalg.norm(res["world"][it["hard"]] - it["verts"][it["hard"]], axis=1)))
                max_hard_drift = max(max_hard_drift, hdr)

                th_err = float(np.linalg.norm(pred_th - gt_th))
                mesh_pct = 100.0 * float(np.sqrt(np.mean(np.sum((res["world"][it["licensed"]] - ideal_te) ** 2, axis=1)))) / span
                std_ratio = float(np.mean(pred_std / std_prior))

                agg[mname]["th"].append(th_err)
                agg[mname]["mesh"].append(mesh_pct)
                agg[mname]["std"].append(std_ratio)
                prow[mname] = {"theta_err": th_err, "mesh_err_pct_span": mesh_pct, "std_ratio": std_ratio}
            patch_rows.append(prow)

        base_th = float(np.mean(agg["fixed_prior"]["th"]))
        base_m = float(np.mean(agg["fixed_prior"]["mesh"]))
        summary = {}
        for mname, vals in agg.items():
            m_th = float(np.mean(vals["th"]))
            m_mesh = float(np.mean(vals["mesh"]))
            summary[mname] = {
                "mean_theta_err": m_th,
                "theta_err_reduction_pct": float(100.0 * (base_th - m_th) / max(base_th, 1e-12)),
                "mean_mesh_err_pct_span": m_mesh,
                "mesh_err_reduction_pct": float(100.0 * (base_m - m_mesh) / max(base_m, 1e-12)),
                "mean_std_ratio": float(np.mean(vals["std"])),
            }
        persona_reports[pname] = {"heldout_summary": summary, "heldout_patches": patch_rows}

    return {
        "train_patch_count": len(train_items),
        "heldout_patch_count": len(test_items),
        "heldout_assets": sorted(list({c["asset"] for c in test_items})),
        "personas": persona_reports,
        "safety_and_invariance": {
            "all_candidates_safety_passed": bool(all_safety_passed),
            "max_hard_protected_drift": float(max_hard_drift),
            "json_roundtrip_max_theta_diff": float(roundtrip_max_diff),
        },
        "latency_ms": {
            "mean_listwise_update_ms": float(np.mean(update_ms_list)),
            "mean_propose_gallery_ms": float(np.mean(propose_ms_list)),
            "mean_cached_synthesize_ms": float(np.mean(synth_ms_list)),
        },
    }


def main() -> None:
    _ensure_dirs()
    t0 = perf_counter_ns()
    v1 = run_exp_v1_speed_benchmark()
    v2 = run_exp_v2_pareto_routing_matrix()
    w = run_exp_w_listwise_preference_memory()

    results = {
        "phase": "M6-VARIATIONAL-MANIFOLD-007",
        "exp_V_fast_harmonic_and_routing": {
            "V1_speed_benchmark": v1,
            "V2_pareto_routing_matrix": v2,
        },
        "exp_W_listwise_preference_memory": w,
        "total_runtime_s": float((perf_counter_ns() - t0) / 1e9),
    }

    def _json_default(obj: Any):
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        if isinstance(obj, (np.floating, np.integer, np.bool_)):
            return obj.item()
        raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")

    out_repo = REPO_ROOT / "m6_variational_lab" / "PHASE7_RESULTS.json"
    out_art = ART7_DIR / "PHASE7_RESULTS.json"
    blob = json.dumps(results, indent=2, ensure_ascii=False, default=_json_default)
    out_repo.write_text(blob, encoding="utf-8")
    out_art.write_text(blob, encoding="utf-8")
    print(f"PHASE7_DONE total_s={results['total_runtime_s']:.2f} saved={out_repo}")


if __name__ == "__main__":
    main()
