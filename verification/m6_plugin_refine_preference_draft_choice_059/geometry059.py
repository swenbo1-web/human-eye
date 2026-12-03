"""Independent original-mesh evidence for the two fixed 059 draft preferences."""
from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path
import sys
from time import perf_counter_ns

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_section_crest_058"))
from geometry058 import ROOT as SECTION_ARCHIVE, RESOLUTION, assets, check_pin, exact_scene_line, pin, put, read, require
from audit051 import ortho_registration, same_fields
from audit053 import compare_patch, correspondence_check

ROOT = SECTION_ARCHIVE.with_name("M6-PLUGIN-REFINE-PREFERENCE-DRAFT-CHOICE-059")
CONTRACT = "ae81e3d0d3bc0ca1629ce57e28a379fda43d5720"
CONTRACT_BLOB = "a2cde9504f387b16e833594ed596e6a158b55863"
CONTROL_PRODUCT = "a3e5d32f8a7038c196ceac1831bf3fa0ae393049"
POSE_FIELDS = ("triangles", "triangle_loops", "polygons", "material_slots", "matrix", "native_base")
STAGES = ("light", "balanced")
ALLOWED_INPUTS = {
    "light": "48ace74abc9a7ef09a8c9014755f116806686ad74baf2a96695b425b31b4b5f8",
    "balanced": "4ff33d440fd49d3987bb9a38663b7a8a1d814d35c31b6c6cf5b327091a53266c",
}
LAYOUT = {"forward": ("light", "balanced"), "swapped": ("balanced", "light"),
          "same_light": ("light", "light"), "same_balanced": ("balanced", "balanced")}


def verify_native_source(fixed, original):
    pins = {}
    for stage in STAGES:
        scene, arrays, meta, _ = fixed[stage]
        sealed = original[stage]
        bundle = {key: sealed[key] for key in ("source", "native", "array")}
        for known in bundle.values():
            check_pin(known)
        require(meta["source"] == bundle["source"] and meta["array_file"] == bundle["array"]
                and meta["source"]["sha256"] == ALLOWED_INPUTS[stage]
                and not meta["uncaptured_surface_reasons"],
                "deformed subject or native source has changed since the fixed 058 archive")
        pins[stage] = {**bundle, "independent_blender_pid": meta["pid"], "frame": meta["frame"],
                       "scene": meta["scene"], "view_layer": meta["view_layer"], "object": meta["object"],
                       "material_binding": meta["material_binding"], "registered_triangle": meta["registered_triangle"],
                       "registered_polygon": meta["registered_polygon"], "shape_keys": meta["shape_keys"],
                       "source_triangle_count": len(scene["subject"]["triangles"]),
                       "source_vertex_count": len(arrays["world"]),
                       "evaluated_world_sha256": sha256(arrays["world"].tobytes()).hexdigest(),
                       "source_topology_sha256": sha256(arrays["triangles"].tobytes()).hexdigest()}
    require(pins["light"]["independent_blender_pid"] != pins["balanced"]["independent_blender_pid"],
            "each saved state requires independent Blender evidence")
    return pins


def subject_facts(stage, scene, reg, old):
    result = {side: exact_scene_line(reg, scene, side, old[stage][side]["center"]["source"]["source_triangle"])
              for side in ("target", "reference")}
    for side, line in result.items():
        require(line == old[stage][side], "new exact section differs from the sealed 058 source")
    target, reference = (result[side] for side in ("target", "reference"))
    height_target, height_reference = (eye["nasal_half_maximum"]["height_mm"] for eye in (target, reference))
    return {"both_eyes": result, "center_excess_sag_mm": target["center_sag_mm"] - reference["center_sag_mm"],
            "height_gap_toward_other_mm": abs(height_target - height_reference)}


def protection(reg, light, balanced):
    source = correspondence_check(light, balanced, reg)
    earlier, later = light[1], balanced[1]
    require(same_fields(earlier, later, POSE_FIELDS), "saved pose, mapping or topology differs")
    direct = later["world"] - earlier["world"]
    changed = np.any(direct != 0., axis=1)
    valid_region = np.isin(np.arange(len(direct)), reg.reg["transition_vertices"])
    hard = np.isin(np.arange(len(direct)), sorted(set().union(*reg.reg["hard_regions"].values())))
    ref_side = earlier["world"][:, 1] <= reg.inputs["reference_side_motion_only_world_y_cut"]
    require(not np.any(changed & (~valid_region | hard | ref_side)), "saved pair moved protected or opposite skin")
    same_others = light[0]["occluders"].keys() == balanced[0]["occluders"].keys() and all(
        same_fields(scene, balanced[0]["occluders"][owner], scene)
        for owner, scene in light[0]["occluders"].items())
    require(same_others and light[2]["shape_keys"][0] == balanced[2]["shape_keys"][0]
            and np.array_equal(earlier["shape_key_0"], later["shape_key_0"]),
            "saved pair changed original basis or another first-layer participant")
    return {**source, "native_vertices_total": len(direct),
            "different_evaluated_vertices": int(changed.sum()), "outside_allowed_or_hard_moved": 0,
            "reference_side_positions_exact": int(ref_side.sum()), "original_basis_exact": True,
            "foreground_sets_and_geometry_exact": same_others, "difference_from_light_mm": {
                "max_norm": float(np.linalg.norm(direct, axis=1).max() * reg.scale),
                "sum_norm": float(np.linalg.norm(direct, axis=1).sum() * reg.scale),
            },
            "scope": "Differences already present in the saved files. This comparison is read only."}


def ask_pair(reg, assets_by_name, measurements, original, current):
    _, _, signed, valid, outline, _ = compare_patch(reg, None, None,
        [assets_by_name[role][0] for role in (original,current)])
    a, b = (measurements[role] for role in (original,current))
    center_difference = b["center_excess_sag_mm"] - a["center_excess_sag_mm"]
    height_deltas = {side: b["both_eyes"][side]["nasal_half_maximum"]["height_mm"] -
                           a["both_eyes"][side]["nasal_half_maximum"]["height_mm"]
                     for side in ("target", "reference")}
    rows = [[float(reading) if keep else None for reading, keep in zip(line, ok, strict=True)]
            for line, ok in zip(signed, valid, strict=True)]
    require(outline["common_valid"] == 251 and outline["nominal_total"] == 377
            and outline["whole_patch_status"] == "unknown", "unexpected common patch domain")
    return {"comparison": original, "current": current, "change_convention": "Current minus comparison for section heights and gaps.",
            "center_excess_sag_delta_mm": center_difference,
            "nasal_half_maxima_delta_mm": height_deltas,
            "height_gap_delta_mm": b["height_gap_toward_other_mm"]-a["height_gap_toward_other_mm"],
            "patch": outline, "patch_positive_means_closer": rows}


def freeze(out):
    start = perf_counter_ns()
    source = SECTION_ARCHIVE / "geometry/SECTION_TRUTH_001.json"
    require(pin(source)["sha256"] == "e214865d5d972a50eb3de9f613d58e1fc26bc1f6699b4b07d6b929ad904bdcf8",
            "058 native oath did not survive")
    original = read(source)
    fixed = assets()
    stages = verify_native_source(fixed, original["native_sources"])
    reg = ortho_registration()
    profiles = {stage: subject_facts(stage, fixed[stage][0], reg, original["sections"]) for stage in STAGES}
    proven = protection(reg, *(fixed[stage] for stage in STAGES))
    results = {key: ask_pair(reg, fixed, profiles, original, current)
               for key, (original, current) in LAYOUT.items()}
    f, r = (results[key] for key in ("forward", "swapped"))
    for role in ("comparison", "current"):
        require(f[role] == r["current" if role == "comparison" else "comparison"], "swap source assignment inverted")
    for key in ("center_excess_sag_delta_mm", "height_gap_delta_mm"):
        require(f[key] == -r[key], "swapped signed comparison failed")
    require(all(f["nasal_half_maxima_delta_mm"][eye] == -r["nasal_half_maxima_delta_mm"][eye]
                for eye in ("target", "reference")), "swapped height signs disagree")
    require(all((a is None and b is None) or (a is not None and b is not None and a == -b)
                for row, rev in zip(f["patch_positive_means_closer"],r["patch_positive_means_closer"],strict=True)
                for a, b in zip(row,rev,strict=True)), "swapped nominal patch signs disagree")
    for same_name in ("same_light", "same_balanced"):
        same = results[same_name]
        require(same["center_excess_sag_delta_mm"] == same["height_gap_delta_mm"] == 0.
                and all(value == 0. for value in same["nasal_half_maxima_delta_mm"].values())
                and all(cell is None or cell == 0. for row in same["patch_positive_means_closer"] for cell in row),
                "same draft has a nonzero change")
    tol = float(RESOLUTION)
    require(f["center_excess_sag_delta_mm"] == f["nasal_half_maxima_delta_mm"]["reference"] == 0.
            and f["nasal_half_maxima_delta_mm"]["target"] < -tol and f["height_gap_delta_mm"] > tol
            and profiles["light"]["height_gap_toward_other_mm"] < tol,
            "observed draft preference or known resolution contradicts the frozen question")
    result = {"status":"pass", "contract": CONTRACT, "contract_blob": CONTRACT_BLOB, "baseline":CONTROL_PRODUCT,
              "source_snapshot_truth": pin(source), "registered_geometry_camera": original["registered_geometry_camera"],
              "dossier": original["registration_dossier"], "native_source_pins": stages, "protection": proven,
              "stages": profiles, "comparisons": results, "full_chord_mm": [-3.5, 3.5], "nasal_half_mm": [-3.5, 0.],
              "coordinate_axis": "Negative offsets are toward the nose of that specific eye. The opposite eye is mirrored.",
              "resolution_mm": tol, "private_preference_checks": {
                  "lower_nasal_maximum_with_center_tied":"balanced",
                  "closer_to_reference_height_with_center_tied":"light",
                  "limits": "Whole patch, all alignments, appearance and anatomical symmetry are unresolved. Peak locations differ between the drafts and the reference. A nominal gap smaller than the resolution is not proof of exact equality.",
              },
              "wall_ns":perf_counter_ns()-start, "new_app_blender_model_writes":0}
    out.mkdir(parents=True, exist_ok=True)
    put(out / "DRAFT_TRUTH_001.json", result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "geometry")
    freeze(parser.parse_args().out)
