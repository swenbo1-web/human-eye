"""Seal completed independent 037 truth; reads immutable numeric receipts only."""
import importlib.util
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("_037_final_oracle", HERE / "oracle.py")
oracle = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = oracle
spec.loader.exec_module(oracle)


def run():
    names = ("d48_actual_cold", "d48_actual_edited", "assembly_rotated_cold", "assembly_rotated_edited")
    rows, cost, features, proved, obligations = [], {}, 0, 0, 0
    for name in names:
        path = oracle.OUT / name / "RESULT.json"
        doc = oracle.read(path)
        assert doc["status"] == "pass"
        value = doc.get("winner_fraction_oracle", doc.get("oracle"))
        assert value["full_pair_count"] == value["exact_feature_pairs"]+value["independent_AABB_proved_pairs"]
        obligations += value["full_pair_count"]
        features += value["exact_feature_pairs"]
        proved += value["independent_AABB_proved_pairs"]
        cost[name] = {"internal_wall_s": doc["wall_s"], "internal_CPU_s": doc["CPU_s"]}
        rows.append({"case": name, "result": oracle.artifact(path), "source": doc["source"],
            "distance_squared_exact": value["distance_squared"], "distance_m": value["correctly_rounded_distance_m"],
            "canonical_native_rows": value["canonical_native_triangle_rows"],
            "primitive_pair_coverage": value["full_pair_count"],
            "candidate_coverage": doc.get("candidate_count", 1),
            "strict_unique_global_winner": doc.get("strict_unique_global_winner")})
    binding = oracle.read(oracle.OUT/"NATIVE_BINDING.json")
    assert binding["status"] == "pass"
    control_path = oracle.OUT/"controls_01/RESULT.json"
    assert oracle.read(control_path)["status"] == "pass"
    native_input = oracle.artifact(oracle.OUT.parent/"native/INPUTS.json")
    assert native_input["sha256"] == "22d680f66f48ab3b9b405cf74ac96d1c8b1a69c38545c4dd0a2d90781ff6e7f7"
    source_refs = []
    for name in ("oracle.py", "oracle_controls.py", "oracle_binding.py", "oracle_finalize.py"):
        path = HERE/name
        source_refs.append({"source": oracle.artifact(path),
                            "immutable_copy": oracle.save(oracle.OUT/"source_final"/name, raw=path.read_bytes())})
    return oracle.save(oracle.OUT/"RESULTS.json", {"schema": "m6-037-independent-oracle-seal-v1", "status": "pass",
        "native_inputs": native_input, "sources": source_refs, "cases": rows,
        "native_custody": oracle.artifact(oracle.OUT/"NATIVE_BINDING.json"),
        "small_exact_oracle_controls": oracle.artifact(control_path),
        "actual_exact_pair_obligations": obligations, "actual_exact_feature_pairs": features,
        "actual_independent_strict_AABB_proved_pairs": proved, "D48_candidate_interval_certificates": 94,
        "measured_internal_costs": cost,
        "measured_actual_four_case_total_wall_s": sum(v["internal_wall_s"] for v in cost.values()),
        "measured_actual_four_case_total_CPU_s": sum(v["internal_CPU_s"] for v in cost.values()),
        "additional_archive_cold_receipt": oracle.artifact(oracle.OUT/"d48_archive_cold/RESULT.json"),
        "cost_limit": "per-call internal timers include input/proof IO and proof work, but exclude interpreter startup and orchestration; archive repeat, binding and synthetic controls separately recorded",
        "canonical_point_limit": "independent lexicographic exact feature representative is geometrically valid; product tie representative must also match frozen A",
        "new_Blender_runs": 0, "candidate_imports": 0, "production_geometry_calls": 0})


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False))
