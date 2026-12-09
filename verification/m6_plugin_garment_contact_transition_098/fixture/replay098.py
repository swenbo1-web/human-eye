"""Reconstruct only the actual rolled-back B wire in an independent QA process."""
from pathlib import Path
from hashlib import sha256
import json
import os
import sys
import time

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
from score098 import coordinates, registry, cold, LAYER, open_asset, pin, save
from boundary098 import (at, set_frame, bits, exhaustive_finite, potentials,
                         certify_crossing, digest_array)


def author_from_actual_wire(actor, wire, scope):
    previous = actor.data.shape_keys
    basis = previous.reference_key
    assert previous.key_blocks.get(LAYER) is None
    layer = actor.shape_key_add(name=LAYER, from_mix=False)
    layer.relative_key = basis
    proposal = wire["proposal"]["displacements"]
    assert {int(s) for s in proposal} <= set(scope["sleeve_interior_vertices"])
    for source_position, offset in proposal.items():
        vertex = int(source_position)
        layer.data[vertex].co = tuple(a + b for a,b in zip(basis.data[vertex].co, offset, strict=True))
    record = wire["native_driver"]
    assert record["interpolation"] == "LINEAR" and record["extrapolation"] == "CONSTANT" and not record["modifiers"]
    curve = layer.driver_add("value")
    curve.driver.type = "SCRIPTED"
    curve.driver.expression = f"(frame - {record['origin_frame']!r}) * {record['driver_scale']}"
    curve.extrapolation = "CONSTANT"
    curve.keyframe_points.clear()
    for mod in list(curve.modifiers):
        curve.modifiers.remove(mod)
    for x, y in record["points"]:
        knot = curve.keyframe_points.insert(x, y, options={"FAST"})
        knot.interpolation = "LINEAR"
    curve.update()
    assert [list(point.co) for point in curve.keyframe_points] == record["points"]
    assert [(a-record["origin_frame"])*record["driver_scale"] for a,_ in wire["conditioned_knots"]] == [x for x,_ in record["points"]]
    actor.data.update()
    return layer


def sample_proof(scene, actor, frame, reg, sensitive):
    local, mat = at(scene, actor, frame)
    exact, total = exhaustive_finite(local, reg)
    recovered = []
    for sleeve, arm in sensitive:
        u, = np.flatnonzero(reg["sleeve_rows"] == sleeve)
        v, = np.flatnonzero(reg["arm_rows"] == arm)
        recovered.append({"triangle_rows": [sleeve,arm],
                          "sleeve_vertices": reg["sleeve_triangles"][u].tolist(),
                          "arm_vertices": reg["arm_triangles"][v].tolist()})
    branch = potentials(local, mat, reg, recovered) if recovered else []
    return {"actual_normalized_binary32_time_ticks": bits(frame) - bits(scene.frame_start),
            "local_pose_sha256": digest_array(local), "matrix_affine_sha256": digest_array(mat),
            "exact_aabb_candidate_pairs": total, "actual_exact_pair_count": len(exact),
            "encoded_pair_ids": [row["triangle_rows"] for row in exact],
            "ordinary_finite_sensitive_pairs": sensitive,
            "explicit_same_rounding_cell_effects": branch,
            "explicit_opposite_finite_geometry_inside_post_write_cells":
                 any(row["genuine_opposite_registered_geometric_outcome"] for row in branch)}


def audit_one(public, freeze, baseline, wire_file, out, case):
    began = time.perf_counter()
    bundle = json.loads(public.read_bytes())["cases"][case]
    assert pin(Path(bundle["blend"]["path"])) == bundle["blend"]
    data = json.loads(wire_file.read_bytes())["value"]
    assert data["status"] == "garment_trial_refused" and data["layer_created_temporarily"] and not data["saved"]
    assert data["exact_restoration_verified"]
    sample = data["preview_readback"]["samples"]
    assert sample and sample[-1]["finite_relation"]["passes"] is False
    reg = registry(bundle)
    scope = json.loads(Path(bundle["edit_scope"]["path"]).read_bytes())
    source = Path(bundle["blend"]["path"])
    out.mkdir()
    scene, actor, _, _ = open_asset(source, bundle, reg)
    moved_index = sorted(int(index) for index in data["proposal"]["displacements"])
    differences = []
    source_hashes = []
    for row in sample:
        local, mat, coords = coordinates(scene, actor, row["frame"])
        baseline_error = float(np.max(np.abs(coords[moved_index] - np.asarray(row["before_m"]))))
        differences.append({"frame": row["frame"], "whole_shape_source_coordinate_roundoff_m": baseline_error})
        source_hashes.append(digest_array(local))
    layer = author_from_actual_wire(actor, data, scope)
    for row, proof in zip(sample, differences, strict=True):
        native, mat, coords = coordinates(scene, actor, row["frame"])
        error = float(np.max(np.abs(coords[moved_index] - np.asarray(row["after_m"]))))
        proof["trial_world_coordinate_mismatch_m"] = error
        proof["weight_bit_equal"] = float(layer.value) == float(row["weight_readback"])
        proof["raw_expected_weight"] = row["weight_readback"]
        proof["actual_reconstructed_weight"] = float(layer.value)
    failed = sample[-1]
    chosen = sample_proof(scene, actor, failed["frame"], reg, failed["finite_relation"]["rounding_sensitive_pairs"])
    chosen.update({"failure_frame": failed["frame"], "failed_moved_vertices": moved_index,
                   "actual_motion_mm": failed["vertex_max_mm"],
                   "literal_reported_before_world_points_m": failed["before_m"], "literal_reported_after_world_points_m": failed["after_m"]})
    assert chosen["actual_exact_pair_count"] == len(failed["finite_relation"]["encoded_contact_pairs"])
    here = out / "ORACLE_RECONSTRUCTED_REFUSED.blend"
    set_frame(scene, bundle["initial_frame"])
    assert not here.exists()
    assert bpy.ops.wm.save_as_mainfile(filepath=str(here), compress=True) == {"FINISHED"}
    save(out / "BINDING.json", {"work_kind": "Read-only verification of a synthetic reproduction of an actual rolled-back candidate from its unchanged ordinary wire.",
                  "actual_ordinary_wire": pin(wire_file), "single_rebuilt_scratch_file": pin(here), "native_source": bundle["blend"],
                  "active_positive_slot_delivered": False,
                  "all_ordinary_readback_weights_bit_exact": all(row["weight_bit_equal"] for row in differences),
                  "max_original_world_point_mismatch_m": max(row["whole_shape_source_coordinate_roundoff_m"] for row in differences),
                  "max_updated_world_point_mismatch_m": max(row["trial_world_coordinate_mismatch_m"] for row in differences),
                  "per_actual_sample_world_and_weight": differences, "independent_first_failure_finite_result": chosen,
                  "pid": os.getpid(), "binding_wall_s": time.perf_counter()-began})
    cold(public, freeze, baseline, here, wire_file, out/"cold", mode=case)


if __name__ == "__main__":
    case, *paths = sys.argv[sys.argv.index("--") + 1:]
    audit_one(*[Path(x).resolve() for x in paths], case=case)
