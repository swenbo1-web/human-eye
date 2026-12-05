"""Breakthrough Experimental Suite for M6 Protected Variational Surface Manifold.

Runs Experiments A, B, C, and D inside isolated Blender 5.2.1 LTS processes
and saves concise quantitative results + CAD diagnostic PNGs to the run folder
without modifying any existing repository files or interfering with M6 079.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from m6_variational_lab.cad_reflex_renderer import (  # noqa: E402
    compare_optical_amplification,
    compute_mesh_diagnostic_scalars,
    render_quad_diagnostic,
    save_rgba_png,
)
from m6_variational_lab.manifold_solver import (  # noqa: E402
    build_submesh_context,
    compute_continuous_manifold_ceiling,
    compute_vertex_normals,
    evaluate_safety_guard,
    expand_rings,
    generate_pareto_candidates,
    resolve_interpenetration,
    solve_biharmonic_fairing,
    solve_reference_guided_biharmonic,
)

BLENDER_EXE = Path(r"D:\Tools\blender5.2\blender.exe")
RUNS = Path(r"D:\HumanEye\runs")
OUT_RUN = RUNS / "M6-VARIATIONAL-MANIFOLD-001"
ARTIFACTS_DIR = OUT_RUN / "artifacts"
TMP_DIR = OUT_RUN / "tmp"

ARTEC_INPUT = RUNS / "M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/artec_input/INPUT.json"
ARTEC_BIND = RUNS / "M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/p/c02/continuous/CURRENT_BIND.json"
ARTEC_BLEND = RUNS / "M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/artec_input/CURRENT.blend"
GALLERY_JSON = RUNS / "M6-PLUGIN-MODEL-GUIDED-REFERENCE-077/gallery/GALLERY.json"

WIND_BLEND = RUNS / "M6-PLUGIN-DENT-REPAIR-022/fixture_wind/before.blend"
WIND_048_INPUT = RUNS / "M6-PLUGIN-REFINE-OPPOSITE-EYE-048/INPUTS.json"

FACECAP_GLB = RUNS / "M6-PLANNING-SKIN-TARGET-SOURCES/expression_001/facecap_geometry.glb"
LEE_GLB = RUNS / "M6-PLANNING-SKIN-TARGET-SOURCES/independent_001/LeePerrySmith.glb"


def _sha256_check(ref: Dict[str, Any]) -> Path:
    p = Path(ref["path"])
    h = hashlib.sha256(p.read_bytes()).hexdigest()
    if h != ref["sha256"]:
        raise ValueError(f"Frozen SHA-256 mismatch on {p}: {h} != {ref['sha256']}")
    return p


def _above_fraction(depth: np.ndarray) -> float:
    triangle = list(np.eye(3))
    clipped = []
    for x, y in zip(triangle, triangle[1:] + triangle[:1]):
        a, b = float(x @ depth), float(y @ depth)
        if a > 0.0:
            clipped.append(x)
        if (a > 0.0) != (b > 0.0):
            clipped.append(x + a / (a - b) * (y - x))
    if len(clipped) < 3:
        return 0.0
    u, v = np.asarray(clipped)[:, 1:].T
    return float(abs(np.sum(u * np.roll(v, -1) - v * np.roll(u, -1))))


def _boundary_angles(before: np.ndarray, after: np.ndarray, faces: np.ndarray, changed: np.ndarray, limit: float) -> Dict[str, Any]:
    affected = changed[faces].any(axis=1)
    if not affected.any():
        return {"status": "unchanged", "affected_triangles": 0, "max_fold_increase_deg": 0.0, "adjacent_normals_reversed": 0, "extra_folds_above_limit": 0}
    edges = np.sort(faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1)
    _, groups, counts = np.unique(edges, axis=0, return_inverse=True, return_counts=True)
    watching = np.isin(groups, groups[affected.repeat(3)])
    watch_groups = np.unique(groups[watching])
    if np.any(counts[watch_groups] != 2):
        return {"status": "unknown", "reason": "open_or_nonmanifold_adjacent_edge", "affected_triangles": int(affected.sum())}
    rows = np.flatnonzero(watching)
    ordered = rows[np.argsort(groups[rows], kind="stable")].reshape(-1, 2) // 3
    incident, indices = np.unique(ordered, return_inverse=True)
    normals = []
    for state in (before, after):
        p, q, r = state[faces[incident]].transpose(1, 0, 2)
        vectors = np.cross(q - p, r - p)
        lengths = np.linalg.norm(vectors, axis=1)
        if np.any(lengths <= 0.0):
            return {"status": "unknown", "reason": "degenerate_adjacent_triangle"}
        normals.append(vectors / lengths[:, None])
    prior, actual = normals
    count_flip = int(np.count_nonzero(np.einsum("ij,ij->i", prior, actual) <= 0.0))

    def angle(rows_n):
        a, b = rows_n[indices.reshape(-1, 2)].transpose(1, 0, 2)
        dot = np.einsum("ij,ij->i", a, b)
        cross = np.linalg.norm(np.cross(a, b), axis=1)
        return np.degrees(np.arctan2(cross, dot))

    shift = angle(actual) - angle(prior)
    increases = int(np.count_nonzero(shift > limit))
    return {
        "status": "failed" if increases or count_flip else "passed",
        "adjacent_normals_reversed": count_flip,
        "extra_folds_above_limit": increases,
        "max_fold_increase_deg": float(shift.max()),
    }


def _score_artec_exact(
    draft_mm: np.ndarray,
    baseline_mm: np.ndarray,
    original_mm: np.ndarray,
    faces: np.ndarray,
    direction: np.ndarray,
    allowed: np.ndarray,
    damaged: np.ndarray,
    hard: Dict[str, np.ndarray],
    patch: np.ndarray,
    tolerance_mm: float,
    fold_limit_deg: float,
) -> Dict[str, Any]:
    """Exact parity implementation of score078.py draft_score."""
    displacement = draft_mm - baseline_mm
    measured = np.linalg.norm(displacement, axis=1)
    changed = np.any(displacement != 0.0, axis=1)
    selected = faces[patch]
    a, b, c = original_mm[selected].transpose(1, 0, 2)
    areas = np.linalg.norm(np.cross(b - a, c - a), axis=1) / 2.0

    def region(values: np.ndarray) -> Dict[str, float]:
        depth = ((values - original_mm) @ direction)[selected]
        integrated = (np.square(depth.sum(axis=1)) + np.square(depth).sum(axis=1)) / 12.0
        excess = sum(area * _above_fraction(row - tolerance_mm) for area, row in zip(areas, depth))
        dents = sum(area * _above_fraction(-row - tolerance_mm) for area, row in zip(areas, depth))
        return {
            "rms_mm": float(np.sqrt(np.average(integrated, weights=areas))),
            "excess_outward_area_mm2": float(excess),
            "excess_inward_area_mm2": float(dents),
            "outside_tolerance_area_mm2": float(excess + dents),
        }

    clean = allowed & ~damaged
    prior, after = region(baseline_mm), region(draft_mm)
    return {
        "before_rms_mm": prior["rms_mm"],
        "after_rms_mm": after["rms_mm"],
        "rms_gain_mm": prior["rms_mm"] - after["rms_mm"],
        "rms_reduction_pct": 100.0 * (prior["rms_mm"] - after["rms_mm"]) / max(prior["rms_mm"], 1e-12),
        "before_outside_tol_mm2": prior["outside_tolerance_area_mm2"],
        "after_outside_tol_mm2": after["outside_tolerance_area_mm2"],
        "outside_tol_reduction_pct": 100.0 * (prior["outside_tolerance_area_mm2"] - after["outside_tolerance_area_mm2"]) / max(prior["outside_tolerance_area_mm2"], 1e-12),
        "dose_sum_mm": float(measured.sum()),
        "peak_mm": float(measured.max()),
        "moved_vertices": int(changed.sum()),
        "unlicensed_moved": int(np.count_nonzero(changed & ~allowed)),
        "clean_licensed_total": int(clean.sum()),
        "clean_licensed_moved": int(np.count_nonzero(changed & clean)),
        "clean_licensed_peak_mm": float(measured[clean].max()) if np.any(clean) else 0.0,
        "hard_protected_moves": {k: int(np.count_nonzero(changed & m)) for k, m in hard.items()},
        "adjacent_edge_evidence": _boundary_angles(baseline_mm, draft_mm, faces, changed, fold_limit_deg),
    }


def _cold_reopen_verify_shape_keys(blend_path: Path, obj_name: str, key_expectations: Dict[str, np.ndarray]) -> Dict[str, Any]:
    """Launch a fresh isolated Blender process to reopen blend_path and verify 0->1->0."""
    check_script = TMP_DIR / "_cold_reopen_check.py"
    expected_npz = TMP_DIR / "_cold_reopen_expected.npz"
    np.savez(expected_npz, **{k: v.astype(np.float64) for k, v in key_expectations.items()})

    code = f"""
import json, bpy, numpy as np
bpy.ops.wm.open_mainfile(filepath=r"{blend_path}")
obj = bpy.data.objects[r"{obj_name}"]
exp = np.load(r"{expected_npz}", allow_pickle=False)
n = len(obj.data.vertices)
buf = np.empty(n * 3, dtype=np.float32)

def eval_world():
    dg = bpy.context.evaluated_depsgraph_get()
    eo = obj.evaluated_get(dg)
    m = eo.to_mesh()
    m.vertices.foreach_get("co", buf)
    eo.to_mesh_clear()
    local = buf.reshape((n, 3)).astype(np.float64)
    mw = np.asarray(obj.matrix_world, dtype=np.float64)
    return (local @ mw[:3, :3].T) + mw[:3, 3]

for kb in obj.data.shape_keys.key_blocks:
    kb.value = 0.0
bpy.context.view_layer.update()
zero_0 = eval_world()

res = {{"reopened_vertices": n, "keys": {{}}}}
for kname in exp.files:
    kb = obj.data.shape_keys.key_blocks[kname]
    kb.value = 1.0
    bpy.context.view_layer.update()
    w1 = eval_world()
    diff_exp = float(np.max(np.linalg.norm(w1 - exp[kname], axis=1)))
    kb.value = 0.0
    bpy.context.view_layer.update()
    w0 = eval_world()
    diff_zero = float(np.max(np.linalg.norm(w0 - zero_0, axis=1)))
    res["keys"][kname] = {{
        "max_diff_vs_expected_unit": diff_exp,
        "max_diff_after_revert_to_zero": diff_zero,
        "reversible": diff_zero < 1e-6,
    }}
print("COLD_REOPEN_JSON:" + json.dumps(res))
"""
    check_script.write_text(code, encoding="utf-8")
    env = os.environ.copy()
    env["TEMP"] = str(TMP_DIR)
    env["TMP"] = str(TMP_DIR)
    env["BLENDER_USER_CONFIG"] = str(OUT_RUN / "blender_cfg")
    proc = subprocess.run(
        [str(BLENDER_EXE), "--background", "--factory-startup", "--python", str(check_script)],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    for line in proc.stdout.splitlines():
        if line.startswith("COLD_REOPEN_JSON:"):
            return json.loads(line[len("COLD_REOPEN_JSON:"):])
    raise RuntimeError(f"Cold reopen verification failed to emit JSON:\n{proc.stdout}\n{proc.stderr}")


def _write_shape_keys_to_blend(
    blend_src: Path,
    blend_dst: Path,
    obj_name: str,
    targets_world: Dict[str, np.ndarray],
) -> None:
    import bpy  # type: ignore

    bpy.ops.wm.open_mainfile(filepath=str(blend_src))
    obj = bpy.data.objects[obj_name]
    mesh = obj.data
    if mesh.shape_keys is None:
        obj.shape_key_add(name="Basis", from_mix=False)
    mw_inv = np.asarray(obj.matrix_world.inverted(), dtype=np.float64)
    for key_name, world_arr in targets_world.items():
        kb = obj.shape_key_add(name=key_name, from_mix=False)
        local_arr = (world_arr @ mw_inv[:3, :3].T) + mw_inv[:3, 3]
        kb.data.foreach_set("co", local_arr.astype(np.float32).ravel())
        kb.value = 0.0
    blend_dst.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_dst))


def run_experiment_a_artec() -> Dict[str, Any]:
    """Experiment A: Frozen Artec 524-face head-to-head benchmark vs 078."""
    import bpy  # type: ignore

    fixed = json.loads(ARTEC_INPUT.read_bytes())
    bind = json.loads(ARTEC_BIND.read_bytes())["value"]
    staged = json.loads(_sha256_check(fixed["input_details"]).read_bytes())["real_arrays"]
    history_ref = fixed["expression_repair"]["references"][0]
    with np.load(_sha256_check(staged), allow_pickle=False) as cur, np.load(_sha256_check(history_ref), allow_pickle=False) as old:
        baseline_mm = cur["current_mesh_xyz"].astype(np.float64) * 1000.0
        original_mm = old["world_mm"].astype(np.float64)
        faces = cur["current_faces"].astype(np.int64)
        assert np.array_equal(old["faces"], faces)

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
    assert int(patch.sum()) == 524

    def score(draft: np.ndarray) -> Dict[str, Any]:
        return _score_artec_exact(
            draft, baseline_mm, original_mm, faces, direction, allowed, damaged, hard_dict, patch, tol_mm, fold_limit
        )

    results: Dict[str, Any] = {
        "baseline_078_frozen": {
            "before_rms_mm": 0.30515,
            "after_rms_mm": 0.27684,
            "rms_gain_mm": 0.02831,
            "rms_reduction_pct": 100.0 * 0.02831 / 0.30515,
            "before_outside_tol_mm2": 59.699,
            "after_outside_tol_mm2": 59.470,
            "outside_tol_reduction_pct": 100.0 * (59.699 - 59.470) / 59.699,
            "moved_vertices": 64,
            "dose_sum_mm": 7.840,
            "clean_licensed_moved": 0,
            "hard_protected_moves": {"lower_lid": 0, "contralateral_eye": 0},
        }
    }

    # Tier-0A & Tier-1 (No gating, full licensed region, zero reference)
    out_full = generate_pareto_candidates(
        baseline_mm, faces, allowed, hard_union, fold_increase_max_deg=fold_limit, use_anomaly_gating=False
    )
    results["tier_0a_fairing_full_solve_ms"] = out_full["solve_ms"]
    results["tier_0a_fairing_full"] = score(out_full["candidates"]["C0_fair"]["world"])
    full_cands = {k: score(v["world"]) for k, v in out_full["candidates"].items()}
    best_full_name = max(full_cands, key=lambda k: full_cands[k]["rms_gain_mm"])
    results["tier_1_gallery_full"] = {k: {**v, "alpha": out_full["candidates"][k]["alpha"]} for k, v in full_cands.items()}
    results["tier_1_gallery_full_best"] = {"name": best_full_name, **full_cands[best_full_name]}

    ceil_full = compute_continuous_manifold_ceiling(
        baseline_mm, original_mm, out_full["submesh_context"], out_full["spectral"], fold_increase_max_deg=fold_limit
    )
    results["tier_1_continuous_ceiling_full"] = {
        "coeffs": ceil_full["coeffs"],
        "alpha": ceil_full["alpha"],
        **score(ceil_full["world"]),
    }

    # Tier-0B & Tier-1 Gated (Curvature-Anomaly Auto-Gated, zero reference)
    out_gated = generate_pareto_candidates(
        baseline_mm, faces, allowed, hard_union, fold_increase_max_deg=fold_limit, use_anomaly_gating=True
    )
    results["tier_0b_gating_info"] = out_gated["gating_info"]
    results["tier_0b_fairing_gated_solve_ms"] = out_gated["solve_ms"]
    if out_gated["status"] == "solved":
        results["tier_0b_fairing_gated"] = score(out_gated["candidates"]["C0_fair"]["world"])
        gated_cands = {k: score(v["world"]) for k, v in out_gated["candidates"].items()}
        best_gated_name = max(gated_cands, key=lambda k: gated_cands[k]["rms_gain_mm"])
        results["tier_1_gallery_gated"] = {k: {**v, "alpha": out_gated["candidates"][k]["alpha"]} for k, v in gated_cands.items()}
        results["tier_1_gallery_gated_best"] = {"name": best_gated_name, **gated_cands[best_gated_name]}

        ceil_gated = compute_continuous_manifold_ceiling(
            baseline_mm, original_mm, out_gated["submesh_context"], out_gated["spectral"], fold_increase_max_deg=fold_limit
        )
        results["tier_1_continuous_ceiling_gated"] = {
            "coeffs": ceil_gated["coeffs"],
            "alpha": ceil_gated["alpha"],
            **score(ceil_gated["world"]),
        }

    # Tier-2: Reference-Guided Biharmonic Transfer (same historical asset as 078)
    ref_full = solve_reference_guided_biharmonic(
        baseline_mm, original_mm, faces, allowed, hard_union, lap_weight=20.0, pos_weight=1.0, fold_increase_max_deg=fold_limit
    )
    results["tier_2_ref_transfer_full"] = {
        "solve_ms": ref_full["solve_ms"],
        "alpha": ref_full["alpha"],
        **score(ref_full["world"]),
    }
    if out_gated["status"] == "solved":
        gated_mask = np.zeros(n_verts, dtype=bool)
        gated_mask[out_gated["submesh_context"].sub_vertex_ids[out_gated["submesh_context"].internal_local_mask]] = True
        ref_gated = solve_reference_guided_biharmonic(
            baseline_mm, original_mm, faces, gated_mask, hard_union, lap_weight=20.0, pos_weight=1.0, fold_increase_max_deg=fold_limit
        )
        results["tier_2_ref_transfer_gated"] = {
            "solve_ms": ref_gated["solve_ms"],
            "alpha": ref_gated["alpha"],
            **score(ref_gated["world"]),
        }

    # Healthy Negative Control: run Tier-0A and Tier-0B on UN-DAMAGED Artec mesh
    healthy_full = generate_pareto_candidates(
        original_mm, faces, allowed, hard_union, fold_increase_max_deg=fold_limit, use_anomaly_gating=False
    )
    healthy_gated = generate_pareto_candidates(
        original_mm, faces, allowed, hard_union, fold_increase_max_deg=fold_limit, use_anomaly_gating=True
    )
    h_full_disp = np.linalg.norm(healthy_full["candidates"]["C0_fair"]["world"] - original_mm, axis=1)
    h_gated_cand = next(iter(healthy_gated["candidates"].values()))
    h_gated_disp = np.linalg.norm(h_gated_cand["world"] - original_mm, axis=1)
    results["healthy_negative_control"] = {
        "tier_0a_full_unwanted_peak_mm": float(h_full_disp.max()),
        "tier_0a_full_unwanted_rms_mm": float(np.sqrt(np.mean(h_full_disp[allowed] ** 2))),
        "tier_0a_full_moved_vertices": int(np.count_nonzero(h_full_disp > 1e-6)),
        "tier_0b_gated_status": healthy_gated["status"],
        "tier_0b_gated_info": healthy_gated["gating_info"],
        "tier_0b_gated_unwanted_peak_mm": float(h_gated_disp.max()),
        "tier_0b_gated_moved_vertices": int(np.count_nonzero(h_gated_disp > 1e-6)),
    }

    # Blender Shape Key Save + Cold Reopen + CAD Quad-Reflex Optical Amplification
    best_zeroref_world_m = out_full["candidates"][best_full_name]["world"] / 1000.0
    ref_world_m = ref_full["world"] / 1000.0
    delivered_blend = TMP_DIR / "artec_variational_delivered.blend"
    _write_shape_keys_to_blend(
        ARTEC_BLEND,
        delivered_blend,
        "Registered surface",
        {
            "Human Eye · ZeroRef Best": best_zeroref_world_m,
            "Human Eye · Manifold RefTransfer": ref_world_m,
        },
    )
    reopen_res = _cold_reopen_verify_shape_keys(
        delivered_blend,
        "Registered surface",
        {
            "Human Eye · ZeroRef Best": best_zeroref_world_m,
            "Human Eye · Manifold RefTransfer": ref_world_m,
        },
    )
    results["cold_reopen_verification"] = reopen_res

    # Render CAD Quad-Reflex Before vs After (RefTransfer & ZeroRef) on front camera
    gallery = json.loads(GALLERY_JSON.read_bytes())
    front_cam = gallery["cases"]["artec"]["sources"]["current"]["views"]["front"]
    roi_full = tuple(int(round(v)) for v in settings["box"])

    bpy.ops.wm.open_mainfile(filepath=str(delivered_blend))
    obj = bpy.data.objects["Registered surface"]
    for kb in obj.data.shape_keys.key_blocks:
        kb.value = 0.0
    bpy.context.view_layer.update()
    stats_before = render_quad_diagnostic(
        obj,
        front_cam["world_camera"],
        front_cam["scale"],
        ARTIFACTS_DIR / "artec_before_quad.png",
        TMP_DIR,
        panel_size=720,
        stripe_freq=22.0,
        roi_box_full=roi_full,
        full_res=1440,
    )

    obj.data.shape_keys.key_blocks["Human Eye · ZeroRef Best"].value = 1.0
    bpy.context.view_layer.update()
    stats_after_zero = render_quad_diagnostic(
        obj,
        front_cam["world_camera"],
        front_cam["scale"],
        ARTIFACTS_DIR / "artec_after_zeroref_quad.png",
        TMP_DIR,
        panel_size=720,
        stripe_freq=22.0,
        roi_box_full=roi_full,
        full_res=1440,
    )
    obj.data.shape_keys.key_blocks["Human Eye · ZeroRef Best"].value = 0.0
    obj.data.shape_keys.key_blocks["Human Eye · Manifold RefTransfer"].value = 1.0
    bpy.context.view_layer.update()
    stats_after_ref = render_quad_diagnostic(
        obj,
        front_cam["world_camera"],
        front_cam["scale"],
        ARTIFACTS_DIR / "artec_after_ref_quad.png",
        TMP_DIR,
        panel_size=720,
        stripe_freq=22.0,
        roi_box_full=roi_full,
        full_res=1440,
    )

    roi_panel = tuple(stats_before["roi_pixel_box_panel"])
    results["optical_amplification_zeroref"] = compare_optical_amplification(
        stats_before["panel_arrays"], stats_after_zero["panel_arrays"], roi_panel
    )
    results["optical_amplification_ref_transfer"] = compare_optical_amplification(
        stats_before["panel_arrays"], stats_after_ref["panel_arrays"], roi_panel
    )
    return results


def run_experiment_b_fengchi() -> Dict[str, Any]:
    """Experiment B: Fengchi V21 zero-reference Pareto manifold & CAD diagnostic."""
    import bpy  # type: ignore

    inp048 = json.loads(WIND_048_INPUT.read_bytes())
    gallery = json.loads(GALLERY_JSON.read_bytes())
    wind_src = gallery["cases"]["wind"]["sources"]["current"]
    obj_name = inp048["registration"]["object_name"]
    skin_slots = set(wind_src["skin_material_slots"])

    bpy.ops.wm.open_mainfile(filepath=str(WIND_BLEND))
    obj = bpy.data.objects[obj_name]
    mesh = obj.data
    mesh.calc_loop_triangles()

    n_v = len(mesh.vertices)
    local_co = np.empty(n_v * 3, dtype=np.float32)
    mesh.vertices.foreach_get("co", local_co)
    local_co = local_co.reshape((n_v, 3)).astype(np.float64)
    mw = np.asarray(obj.matrix_world, dtype=np.float64)
    world_m = (local_co @ mw[:3, :3].T) + mw[:3, 3]
    world_mm = world_m * 1000.0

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

    # Licensed region: skin vertices within 12.5 mm around registered point, excluding hard regions
    licensed = skin_verts & (dist_mm <= 12.5) & ~hard_union

    diag_before = compute_mesh_diagnostic_scalars(obj)

    out_full = generate_pareto_candidates(
        world_mm, faces, licensed, hard_union, fold_increase_max_deg=8.0, use_anomaly_gating=False
    )
    out_gated = generate_pareto_candidates(
        world_mm, faces, licensed, hard_union, fold_increase_max_deg=8.0, use_anomaly_gating=True
    )

    cand_stats: Dict[str, Any] = {}
    shape_keys_world_m: Dict[str, np.ndarray] = {}
    for cname, cinfo in out_full["candidates"].items():
        disp_mm = np.linalg.norm(cinfo["world"] - world_mm, axis=1)
        cand_stats[cname] = {
            "alpha": cinfo["alpha"],
            "peak_mm": float(disp_mm.max()),
            "dose_sum_mm": float(disp_mm.sum()),
            "moved_vertices": cinfo["moved_vertices"],
            "hard_moves": {k: int(np.count_nonzero(disp_mm[m] > 0.0)) for k, m in hard_dict.items()},
            "unlicensed_moves": int(np.count_nonzero(disp_mm[~licensed] > 0.0)),
            "safety": cinfo["safety"],
        }
        shape_keys_world_m[f"Human Eye · {cname}"] = cinfo["world"] / 1000.0

    delivered_wind = TMP_DIR / "fengchi_variational_delivered.blend"
    _write_shape_keys_to_blend(WIND_BLEND, delivered_wind, obj_name, shape_keys_world_m)
    reopen_res = _cold_reopen_verify_shape_keys(delivered_wind, obj_name, shape_keys_world_m)

    # Render CAD Quad-Reflex at right_near view for before & C2_balanced_dome
    right_near = wind_src["views"]["right_near"]
    bpy.ops.wm.open_mainfile(filepath=str(delivered_wind))
    obj = bpy.data.objects[obj_name]
    for kb in obj.data.shape_keys.key_blocks:
        kb.value = 0.0
    bpy.context.view_layer.update()
    stats_before = render_quad_diagnostic(
        obj,
        right_near["world_camera"],
        right_near["scale"],
        ARTIFACTS_DIR / "fengchi_before_quad.png",
        TMP_DIR,
        panel_size=720,
        stripe_freq=22.0,
        roi_box_full=(320, 320, 1120, 1120),
        full_res=1440,
    )

    obj.data.shape_keys.key_blocks["Human Eye · C2_balanced_dome"].value = 1.0
    bpy.context.view_layer.update()
    stats_after = render_quad_diagnostic(
        obj,
        right_near["world_camera"],
        right_near["scale"],
        ARTIFACTS_DIR / "fengchi_after_c2_quad.png",
        TMP_DIR,
        panel_size=720,
        stripe_freq=22.0,
        roi_box_full=(320, 320, 1120, 1120),
        full_res=1440,
    )

    # Save side-by-side Clay & Zebra comparison strip for visual inspection
    b_clay = stats_before["panel_arrays"]["clay"]
    a_clay = stats_after["panel_arrays"]["clay"]
    b_zeb = stats_before["panel_arrays"]["zebra"]
    a_zeb = stats_after["panel_arrays"]["zebra"]
    top_strip = np.concatenate([b_clay, a_clay], axis=1)
    bot_strip = np.concatenate([b_zeb, a_zeb], axis=1)
    strip = np.concatenate([top_strip, bot_strip], axis=0) / 255.0
    save_rgba_png(strip, ARTIFACTS_DIR / "fengchi_clay_zebra_compare.png")

    optical_amp = compare_optical_amplification(
        stats_before["panel_arrays"],
        stats_after["panel_arrays"],
        tuple(stats_before["roi_pixel_box_panel"]),
    )

    return {
        "vertex_count": n_v,
        "licensed_count": int(licensed.sum()),
        "hard_counts": {k: int(m.sum()) for k, m in hard_dict.items()},
        "before_shading_normal_divergence": {
            "max_deg_whole_mesh": float(diag_before["normal_div_deg"].max()),
            "p99_deg_whole_mesh": float(np.percentile(diag_before["normal_div_deg"], 99)),
            "gt_3deg_in_licensed": int(np.count_nonzero(diag_before["normal_div_deg"][licensed] > 3.0)),
            "max_deg_in_licensed": float(diag_before["normal_div_deg"][licensed].max()),
        },
        "full_solve_ms": out_full["solve_ms"],
        "gating_info": out_gated["gating_info"],
        "candidates": cand_stats,
        "cold_reopen_verification": reopen_res,
        "optical_amplification_c2": optical_amp,
    }


def _extract_blender_mesh_arrays(obj) -> Tuple[np.ndarray, np.ndarray]:
    import bpy  # type: ignore

    dg = bpy.context.evaluated_depsgraph_get()
    eo = obj.evaluated_get(dg)
    mesh = eo.to_mesh()
    try:
        mesh.calc_loop_triangles()
        n_v = len(mesh.vertices)
        co = np.empty(n_v * 3, dtype=np.float32)
        mesh.vertices.foreach_get("co", co)
        co = co.reshape((n_v, 3)).astype(np.float64)
        mw = np.asarray(obj.matrix_world, dtype=np.float64)
        world = (co @ mw[:3, :3].T) + mw[:3, 3]
        n_tris = len(mesh.loop_triangles)
        tris = np.empty(n_tris * 3, dtype=np.int32)
        mesh.loop_triangles.foreach_get("vertices", tris)
        return world, tris.reshape((n_tris, 3)).astype(np.int64)
    finally:
        eo.to_mesh_clear()


def run_experiment_c_cross_asset() -> Dict[str, Any]:
    """Experiment C: Multi-scale feasibility & ceiling boundaries on unseen assets."""
    import bpy  # type: ignore

    cases_specs = []

    # 1. FaceCap Neutral + Active Expression
    for mode in ("neutral", "expression_squint"):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(FACECAP_GLB))
        obj = bpy.data.objects["Mesh_2"]
        if mode == "expression_squint" and obj.data.shape_keys:
            for kname, val in (("cheekSquint_L", 0.85), ("eyeSquint_L", 0.65), ("mouthSmile_L", 0.4)):
                if kname in obj.data.shape_keys.key_blocks:
                    obj.data.shape_keys.key_blocks[kname].value = val
            bpy.context.view_layer.update()
        world, faces = _extract_blender_mesh_arrays(obj)
        # Left under-eye / upper cheek target anchor on FaceCap (front is -Y, +X is subject left)
        vn = compute_vertex_normals(world, faces)
        front_mask = (vn[:, 1] < -0.55) & (world[:, 0] > 0.15) & (world[:, 0] < 0.65) & (world[:, 2] > -0.25) & (world[:, 2] < 0.10)
        cand_ids = np.flatnonzero(front_mask)
        # Anchor near center of cheek patch
        anchor_target = np.array([0.36, -0.75, -0.05])
        anchor = cand_ids[int(np.argmin(np.linalg.norm(world[cand_ids] - anchor_target, axis=1)))]
        cases_specs.append((f"facecap_{mode}", world, faces, anchor, 0.28))

    # 2. LeePerrySmith
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(LEE_GLB))
    obj_lee = bpy.data.objects["LeePerrySmith"]
    world_lee, faces_lee = _extract_blender_mesh_arrays(obj_lee)
    vn_lee = compute_vertex_normals(world_lee, faces_lee)
    # LeePerrySmith front is -Y; select clean left under-eye cheek zone
    front_lee = (vn_lee[:, 1] < -0.55) & (world_lee[:, 0] > 0.35) & (world_lee[:, 0] < 1.8) & (world_lee[:, 2] > -0.6) & (world_lee[:, 2] < 0.5)
    cand_lee = np.flatnonzero(front_lee)
    anchor_lee_target = np.array([0.95, -2.2, 0.05])
    anchor_lee = cand_lee[int(np.argmin(np.linalg.norm(world_lee[cand_lee] - anchor_lee_target, axis=1)))]
    cases_specs.append(("lee_perry_smith", world_lee, faces_lee, anchor_lee, 1.15))

    report: List[Dict[str, Any]] = []
    for label, healthy_world, faces, anchor_idx, patch_radius in cases_specs:
        anchor_pos = healthy_world[anchor_idx]
        dist = np.linalg.norm(healthy_world - anchor_pos, axis=1)
        vn = compute_vertex_normals(healthy_world, faces)
        # Restrict to local smooth connected surface around anchor
        licensed = (dist <= patch_radius) & (np.dot(vn, vn[anchor_idx]) > 0.35)
        outer_ring, _ = expand_rings(licensed, faces, rings=1)
        hard = outer_ring & ~licensed
        # Also lock upper boundary (z > anchor_pos[2] + 0.65 * patch_radius) to mimic eyelid protection
        hard |= licensed & (healthy_world[:, 2] > anchor_pos[2] + 0.60 * patch_radius)
        licensed &= ~hard

        patch_diam = 2.0 * patch_radius
        vn_avg = np.mean(vn[licensed], axis=0)
        vn_avg /= max(float(np.linalg.norm(vn_avg)), 1e-12)

        # Estimate local curvature radius of healthy patch
        edge_lens = np.linalg.norm(
            healthy_world[faces[np.all(licensed[faces], axis=1)][:, 0]]
            - healthy_world[faces[np.all(licensed[faces], axis=1)][:, 1]],
            axis=1,
        )
        median_edge = float(np.median(edge_lens)) if len(edge_lens) else patch_radius * 0.1

        # Test 4 conditions: healthy (0), narrow (0.25*R), medium (0.48*R), wide (0.75*R)
        scales = [
            ("healthy_control", 0.0, 0.0),
            ("narrow_dent", 0.25 * patch_radius, 0.06 * patch_diam),
            ("medium_dent", 0.48 * patch_radius, 0.08 * patch_diam),
            ("wide_dent", 0.75 * patch_radius, 0.09 * patch_diam),
        ]
        for sname, sigma, depth in scales:
            dented = healthy_world.copy()
            if depth > 0.0:
                profile = np.where(licensed, -depth * np.exp(-0.5 * (dist / sigma) ** 2), 0.0)
                dented += profile[:, None] * vn_avg[None, :]

            rms_before = float(np.sqrt(np.mean(np.sum((dented[licensed] - healthy_world[licensed]) ** 2, axis=1))))

            out_0a = generate_pareto_candidates(
                dented, faces, licensed, hard, fold_increase_max_deg=12.0, use_anomaly_gating=False
            )
            out_0b = generate_pareto_candidates(
                dented, faces, licensed, hard, fold_increase_max_deg=12.0, use_anomaly_gating=True
            )

            c0a = out_0a["candidates"]["C0_fair"]["world"]
            rms_0a = float(np.sqrt(np.mean(np.sum((c0a[licensed] - healthy_world[licensed]) ** 2, axis=1))))

            c0b_key = "C0_fair" if "C0_fair" in out_0b["candidates"] else "C0_keep"
            c0b = out_0b["candidates"][c0b_key]["world"]
            rms_0b = float(np.sqrt(np.mean(np.sum((c0b[licensed] - healthy_world[licensed]) ** 2, axis=1))))

            entry: Dict[str, Any] = {
                "asset": label,
                "condition": sname,
                "licensed_vertices": int(licensed.sum()),
                "dent_sigma_over_patch_radius": round(sigma / patch_radius, 3),
                "median_edge_len": median_edge,
                "rms_before": rms_before,
                "tier_0a_rms_after": rms_0a,
                "tier_0b_rms_after": rms_0b,
                "tier_0b_status": out_0b["status"],
                "tier_0b_solve_ms": out_0b["solve_ms"],
                "hard_protected_max_drift": float(np.max(np.linalg.norm(c0a[hard] - dented[hard], axis=1))),
            }
            if depth > 0.0:
                ceil_0a = compute_continuous_manifold_ceiling(
                    dented, healthy_world, out_0a["submesh_context"], out_0a["spectral"], fold_increase_max_deg=12.0
                )
                rms_ceil = float(np.sqrt(np.mean(np.sum((ceil_0a["world"][licensed] - healthy_world[licensed]) ** 2, axis=1))))
                best_gal_rms = min(
                    float(np.sqrt(np.mean(np.sum((c["world"][licensed] - healthy_world[licensed]) ** 2, axis=1))))
                    for c in out_0a["candidates"].values()
                )
                entry.update(
                    {
                        "tier_0a_recovery_pct": 100.0 * (rms_before - rms_0a) / max(rms_before, 1e-12),
                        "tier_0b_recovery_pct": 100.0 * (rms_before - rms_0b) / max(rms_before, 1e-12),
                        "tier_1_gallery_best_recovery_pct": 100.0 * (rms_before - best_gal_rms) / max(rms_before, 1e-12),
                        "tier_1_continuous_ceiling_pct": 100.0 * (rms_before - rms_ceil) / max(rms_before, 1e-12),
                        "tier_0a_safety_passed": out_0a["candidates"]["C0_fair"]["safety"]["passed"],
                    }
                )
            else:
                entry.update(
                    {
                        "tier_0a_unwanted_peak": float(np.max(np.linalg.norm(c0a[licensed] - healthy_world[licensed], axis=1))),
                        "tier_0b_unwanted_peak": float(np.max(np.linalg.norm(c0b[licensed] - healthy_world[licensed], axis=1))),
                    }
                )
            report.append(entry)

    return {"cases": report}


def _make_curved_shell_pair(
    nx: int = 23, ny: int = 23, span: float = 20.0, pen_depth: float = 0.6, sigma2: float = 14.0
):
    xs = np.linspace(-span / 2.0, span / 2.0, nx)
    ys = np.linspace(-span / 2.0, span / 2.0, ny)
    gx, gy = np.meshgrid(xs, ys, indexing="ij")
    r2 = gx ** 2 + gy ** 2
    faces = []
    for i in range(nx - 1):
        for j in range(ny - 1):
            a = i * ny + j
            b = (i + 1) * ny + j
            c = (i + 1) * ny + (j + 1)
            d = i * ny + (j + 1)
            faces.append([a, b, c])
            faces.append([a, c, d])
    faces_arr = np.asarray(faces, dtype=np.int64)

    # Inner curved torso/shoulder dome
    z_inner = 0.012 * (gx ** 2 - 0.3 * gy ** 2) + pen_depth * np.exp(-r2 / sigma2)
    v_inner = np.stack([gx.ravel(), gy.ravel(), z_inner.ravel()], axis=1)

    # Outer draped cloth shell following low-frequency torso curvature with 0.20 > min_gap=0.12 outer clearance
    z_outer = 0.012 * (gx ** 2 - 0.3 * gy ** 2) + 0.20
    v_outer = np.stack([gx.ravel(), gy.ravel(), z_outer.ravel()], axis=1)
    return v_inner, faces_arr, v_outer, faces_arr.copy()


def run_experiment_d_interpenetration() -> Dict[str, Any]:
    """Experiment D: Cross-family Protected Active-Set Biharmonic De-Interpenetration."""
    from m6_variational_lab.manifold_solver import _point_to_triangles_signed_distance

    cases_out = []
    min_gap = 0.12
    scenarios = (
        ("broad_shallow_0.35", 0.35, 14.0),
        ("broad_deep_1.15", 1.15, 14.0),
        ("localized_poke_0.70", 0.70, 2.2),
        ("localized_poke_1.15", 1.15, 2.2),
    )
    for label, pen_depth, sigma2 in scenarios:
        v_in, f_in, v_out, f_out = _make_curved_shell_pair(
            nx=23, ny=23, span=20.0, pen_depth=pen_depth, sigma2=sigma2
        )
        r = np.linalg.norm(v_out[:, :2], axis=1)
        licensed = r <= 7.5
        hard = r > 7.5

        # Build biharmonic energy matrix to measure cloth drape smoothness (lower = cleaner drape)
        ctx = build_submesh_context(v_out, f_out, licensed, hard)
        I = ctx.internal_local_mask
        A_II = ctx.biharmonic_matrix[np.ix_(I, I)]

        # Baseline: Naive per-vertex push along closest surface normal to min_gap
        iv0, iv1, iv2 = v_in[f_in[:, 0]], v_in[f_in[:, 1]], v_in[f_in[:, 2]]
        ifn = np.cross(iv1 - iv0, iv2 - iv0)
        ifn = np.divide(ifn, np.maximum(np.linalg.norm(ifn, axis=1, keepdims=True), 1e-15))
        ivn = compute_vertex_normals(v_in, f_in)
        sd_init, push_n = _point_to_triangles_signed_distance(v_out[licensed], v_in, f_in, ifn, ivn)
        naive_out = v_out.copy()
        viol = sd_init < min_gap
        lic_ids = np.flatnonzero(licensed)
        naive_out[lic_ids[viol]] += (min_gap - sd_init[viol] + 1e-5)[:, None] * push_n[viol]

        naive_sd, _ = _point_to_triangles_signed_distance(naive_out[licensed], v_in, f_in, ifn, ivn)
        naive_angles = _boundary_angles(v_out, naive_out, f_out, np.any(naive_out != v_out, axis=1), 8.0)
        u_naive = (naive_out[ctx.sub_vertex_ids] - v_out[ctx.sub_vertex_ids])[I]
        naive_bend_energy = float(np.sum(u_naive * (A_II @ u_naive)))

        # Variational Active-Set Biharmonic De-Interpenetration
        var_res = resolve_interpenetration(
            v_out, f_out, v_in, f_in, licensed, hard, min_gap=min_gap, max_iters=8, fold_increase_max_deg=45.0
        )
        var_out = var_res["world"]
        u_var = (var_out[ctx.sub_vertex_ids] - v_out[ctx.sub_vertex_ids])[I]
        var_bend_energy = float(np.sum(u_var * (A_II @ u_var)))

        cases_out.append(
            {
                "case": label,
                "penetration_depth": pen_depth,
                "min_gap_target": min_gap,
                "initial_penetrating_count": var_res["initial_penetrating_count"],
                "initial_min_signed_dist": var_res["initial_min_signed_dist"],
                "naive_push": {
                    "final_penetrating_count": int(np.count_nonzero(naive_sd < 0.0)),
                    "final_min_signed_dist": float(naive_sd.min()),
                    "max_fold_increase_deg": naive_angles.get("max_fold_increase_deg", 0.0),
                    "flipped_faces": naive_angles.get("adjacent_normals_reversed", 0),
                    "bending_energy": naive_bend_energy,
                },
                "variational_active_set": {
                    "final_penetrating_count": var_res["final_penetrating_count"],
                    "final_below_gap_count": var_res["final_below_gap_count"],
                    "final_min_signed_dist": var_res["final_min_signed_dist"],
                    "max_fold_increase_deg": var_res["safety"]["max_fold_increase_deg"],
                    "flipped_faces": var_res["safety"]["flipped_faces"],
                    "hard_border_moved": int(np.count_nonzero(np.any(var_out[hard] != v_out[hard], axis=1))),
                    "bending_energy": var_bend_energy,
                    "bending_energy_reduction_pct": 100.0 * (naive_bend_energy - var_bend_energy) / max(naive_bend_energy, 1e-12),
                    "iterations": var_res["iterations"],
                    "solve_ms": var_res["solve_ms"],
                },
            }
        )
    return {"cases": cases_out}


def main() -> None:
    OUT_RUN.mkdir(parents=True, exist_ok=True)
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)

    t_all = perf_counter_ns()
    exp_a = run_experiment_a_artec()
    exp_b = run_experiment_b_fengchi()
    exp_c = run_experiment_c_cross_asset()
    exp_d = run_experiment_d_interpenetration()

    summary = {
        "experiment_a_artec_524": exp_a,
        "experiment_b_fengchi_v21": exp_b,
        "experiment_c_cross_asset_boundaries": exp_c,
        "experiment_d_interpenetration": exp_d,
        "total_suite_wall_s": (perf_counter_ns() - t_all) / 1e9,
    }
    out_json = REPO_ROOT / "m6_variational_lab" / "RESULTS.json"
    out_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (ARTIFACTS_DIR / "RESULTS.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("SUITE_DONE_JSON:", str(out_json))


if __name__ == "__main__":
    main()
