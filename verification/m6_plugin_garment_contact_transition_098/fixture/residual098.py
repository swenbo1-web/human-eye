"""Independently certify every remaining strict finite pair in a matched postmortem."""
from pathlib import Path
import json
import os
import sys
import time

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
from score098 import registry
from boundary098 import (at, open_asset, exhaustive_finite, certify_crossing, save, pin)


def compare_shift(original_data, shifted):
    x = json.loads(original_data.read_bytes())
    y = json.loads(shifted.read_bytes())
    rows = []
    for a,b in zip(x["native_pose_rows"], y["native_pose_rows"], strict=True):
        assert b["frame"] - a["frame"] == 8.
        assert a["actual_trial_native_sha256"] == b["actual_trial_native_sha256"]
        assert a["gates"] == b["gates"]
        assert a["after_pair_ids"] == b["after_pair_ids"]
        rows.append({"original_actual_time": a["frame"], "shifted_actual_time": b["frame"],
                     "native_world_bytes_sha256": a["actual_trial_native_sha256"],
                     "strict_encoded_pairs": len(a["after_pair_ids"])})
    return rows


def certify(public, current_run, shifted_run, output):
    began = time.perf_counter()
    actual_source = json.loads(public.read_bytes())["cases"]["midpose"]
    bind = json.loads((current_run/"BINDING.json").read_bytes())
    shifted_bind = json.loads((shifted_run/"BINDING.json").read_bytes())
    assert all(not v[k] for v in (bind,shifted_bind) for k in
               ("max_original_world_point_mismatch_m","max_updated_world_point_mismatch_m"))
    current_data, shifted_data = (folder/"cold/COLD.json" for folder in (current_run, shifted_run))
    translated = compare_shift(current_data, shifted_data)
    stamp = bind["single_rebuilt_scratch_file"]
    actual_file = Path(stamp["path"])
    assert pin(actual_file) == stamp
    reg = registry(actual_source)
    scene, actor, _, _ = open_asset(actual_file, actual_source, reg)
    expected = json.loads(current_data.read_bytes())
    failures = []
    for rec in expected["native_pose_rows"]:
        if not rec["after_pair_ids"]:
            continue
        local, _ = at(scene,actor,rec["frame"])
        pairs, _ = exhaustive_finite(local,reg)
        assert sorted(tuple(x["triangle_rows"]) for x in pairs) == [tuple(x) for x in rec["after_pair_ids"]]
        memo = {}
        certified, not_certified = [], []
        for cross in pairs:
            result = certify_crossing(local,cross,memo)
            data = {"native_triangle_pair": cross["triangle_rows"], **result}
            if result["full_finite_edge_certified_under_rounding"]:
                certified.append(data)
            else:
                not_certified.append(data)
        failures.append({"source_frame": rec["frame"], "shifted_frame": rec["frame"]+8.,
                         "current_ordinary_producer_saw_this_frame": not rec["not_run_by_current_producer"],
                         "has_real_active_wire_sample": any(r["frame"] == rec["frame"] for r in
                                                          bind["per_actual_sample_world_and_weight"]),
                         "independent_certified_pairs": certified,
                         "as_encoded_exact_without_full_rounding_witness": not_certified,
                         "new_exact_pair_ids": sorted(set(map(tuple,rec["after_pair_ids"])) - set(map(tuple,rec["prior_pair_ids"]))),
                         "new_other_mesh_adjacent_excluded_exact_augmented": bool(
                             rec["nonadjacent_native_crossing_comparison"] and
                             rec["nonadjacent_native_crossing_comparison"]["added_pairs"])})
    save(output, {"schema_scope": "Scientific reconstruction after ordinary rollback only. Neither scratch has product standing.",
                  "current_evidence": pin(current_data), "shifted_evidence": pin(shifted_data),
                  "native_first_all_rounding_certified": next(r for r in failures if r["independent_certified_pairs"]),
                  "before_source_reference": actual_source["blend"], "paired_native_times": translated,
                  "all_actually_encoded_residual_rows": failures, "summary": {
                      "matched_current_shifted_native_world_rows": len(translated),
                      "residual_pose_count_any_strict_encoded": len(failures),
                      "residual_pose_count_full_quantization_certified": sum(bool(row["independent_certified_pairs"]) for row in failures),
                      "residual_total_certified_pairs": sum(len(row["independent_certified_pairs"]) for row in failures),
                      "residual_pose_count_only_unverified_after_rounding": sum(not row["independent_certified_pairs"] for row in failures),
                      "spatial_registered_pair_added_pose_count_as_encoded": sum(bool(row["new_exact_pair_ids"]) for row in failures),
                      "spatial_registered_pair_added_pose_count_as_rounding_certified": sum(any(
                          tuple(pair["native_triangle_pair"]) in row["new_exact_pair_ids"]
                          for pair in row["independent_certified_pairs"]) for row in failures),
                      "new_nonincident_same_subject_mesh_pose_count": len(expected["all_gates"]["new_nonadjacent_mesh_crossing"]),
                  }, "pid": os.getpid(),"elapsed_s": time.perf_counter()-began})


if __name__ == "__main__":
    certify(*[Path(p).resolve() for p in sys.argv[sys.argv.index("--")+1:]])
