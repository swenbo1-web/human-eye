"""Compute the frozen full-replay gates and per-arm costs from raw sequence receipts."""
from __future__ import annotations

import argparse
import json
from collections import Counter
from statistics import median
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gate import CYCLE, HERE, read, ref


ARMS = ("A", "B", "C", "D")
SCENES = ("base027", "rail21", "assembly28")
ORDERS = ("ABCD", "BADC", "CDAB", "DCBA", "ACDB", "BDCA")


def checked(reference):
    record = ref(reference["path"])
    assert record == reference
    return read(record["path"])


def per_wave(wave, arm, audited_uses):
    seqs = [checked(wave["sequences"][detail][arm]) for detail in ("brief", "full")]
    assert all(seq["status"] == "pass" and seq["arm"] == arm for seq in seqs)
    out = Counter()
    for seq in seqs:
        cost = seq["cost"]
        replay = seq["replay"]
        out.update({key: cost[key] for key in ("complete_sequence_ns", "full_lifecycle_ns", "parent_CPU_ns", "child_CPU_s")})
        out["rss_peak"] = max(out["rss_peak"], cost["rss_peak"])
        out["kernel_calls"] += seq["total_kernel_calls"]
        stats = seq["rows"][-1]["work"]["measurement_cache_after"]
        out["cache_bytes"] += stats["accounted_bytes"]
        out["cache_entries"] += stats["measurement_entries"]
        out.update(seq["total_operations"])
        for record in replay["records"]:
            out.update({key: record[key] for key in ("read_ns", "hash_and_decode_ns",
                                                     "arrays_broadphase_packet_ns", "decoder_budget_ns", "total_ns")})
        for row in seq["rows"]:
            work = row["work"]
            if row["logical_stage"] >= 2:
                out["upper_stages_kernel_calls"] += work["kernel_calls"]
            out["all_threshold_capture_pair_checks"] += row["result"]["coverage"]["total_pairs"]
            for status in ("unknown", "deferred"):
                out[status] += row["result"]["coverage"].get(status, 0)
            for pair, info in work["pairs"].items():
                if arm == "D" and info.get("surface_lower_bound_cache_hit"):
                    use = (seq["scene"], seq["detail"], row["threshold_m"],
                           tuple(json.loads(pair)), tuple(info["surface_lower_bound_key"]))
                    assert use in audited_uses, use
                for indicator in ("surface_lower_bound_cache_hit", "surface_lower_bound_issued",
                                  "surface_negative_cache_hit"):
                    out[indicator] += info.get(indicator, False)
                reason = info.get("surface_work", {}).get("scan_lower_bound_fallback_reason")
                if reason:
                    out["proof_status_" + reason] += 1
    assert out["complete_sequence_ns"] == wave["complete_ns"][arm]
    return dict(out)


def measurements(raw, audited_uses):
    output = {}
    for scene in SCENES:
        waves = [wave for wave in raw["waves"] if wave["scene"] == scene]
        assert tuple(wave["order"] for wave in waves) == ORDERS
        rows = [{arm: per_wave(wave, arm, audited_uses) for arm in ARMS} for wave in waves]
        keys = set().union(*(cost.keys() for row in rows for cost in row.values()))
        summary = {arm: {key: median(row[arm].get(key, 0) for row in rows) for key in sorted(keys)} for arm in ARMS}
        gains = {arm: [1 - row["D"]["complete_sequence_ns"] / row[arm]["complete_sequence_ns"] for row in rows]
                 for arm in ("A", "B", "C")}
        paired = {arm: {"median_gain": median(values), "faster": sum(value > 0 for value in values),
                        "waves": values} for arm, values in gains.items()}
        joint = sum(a > 0 and b > 0 for a, b in zip(gains["A"], gains["B"]))
        saved = [row["B"]["upper_stages_kernel_calls"] - row["D"]["upper_stages_kernel_calls"] for row in rows]
        passed = all(value > 0 for value in saved) and joint >= 5 and all(paired[arm]["median_gain"] > 0 for arm in "AB")
        output[scene] = {"passed": passed, "paired_D_over": paired, "joint_faster_vs_AB": joint,
                         "D_minus_B_upper_stage_solve_savings": saved, "medians": summary, "waves": rows}
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("gate", "measure", "fixed", "live"):
        parser.add_argument("--" + name, type=Path)
    args = parser.parse_args()
    receipts = {name: ref(path) for name, path in vars(args).items() if path}
    stages = {name: read(receipt["path"]) for name, receipt in receipts.items()}
    gate = stages.get("gate", {}).get("status", "unrun")
    replay = stages.get("measure", {}).get("status", "unrun")
    data = {}
    if replay == "pass":
        assert gate == "pass"
        independent = checked(stages["gate"]["refs"]["independent_bounds"])
        assert independent["status"] == "pass"
        tested_reuses = checked(independent["inputs"])["rows"]
        audited_uses = {(row["scene"], row["detail"], row["threshold_m"],
                         tuple(row["pair_ids"]), tuple(row["lower_key"])) for row in tested_reuses}
        data = measurements(stages["measure"], audited_uses)
    eligible = gate == "pass" and bool(data) and any(data[scene]["passed"] for scene in ("assembly28", "base027"))
    live_eligible = eligible and data["assembly28"]["passed"]
    live = stages.get("live", {}).get("status", "unrun")
    result = {"cycle_id": CYCLE, "refs": receipts, "numerical_gate": gate, "offline_matrix": replay,
              "offline_net_gate": "pass" if eligible else "fail" if replay == "pass" else "unrun",
              "fixed_threshold_control": stages.get("fixed", {}).get("status", "unrun"),
              "live_assembly_eligible": live_eligible, "live_assembly": live,
              "recommend_continue_D": live_eligible and live == "pass",
              "measurements": data, "model_sessions": 0, "training": 0, "paid_calls": 0, "deployment": 0}
    with (HERE / "RESULTS.json").open("x", encoding="utf8", newline="\n") as stream:
        json.dump(result, stream, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False)
        stream.write("\n")
    print({key: value for key, value in result.items() if key not in ("refs", "measurements")})


if __name__ == "__main__":
    main()
