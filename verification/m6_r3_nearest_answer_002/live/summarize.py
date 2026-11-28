"""Read-only summary of ordinary tool timing, absolute cost and receipts."""
from __future__ import annotations

from statistics import median

import run as live


def row_stats(row):
    work = row["telemetry"]["work"] or {}
    proof = work.get("preproof", {})
    pairs = work.get("pairs", {})
    coverage = row["result"]["coverage"]
    return {
        "business_ns": row["business_ns"], "response_bytes": row["timing"]["rx_bytes"],
        "capture_spans": [span for span in row["telemetry"]["spans"] if span[0].startswith("host.")],
        "reducer_spans": [span for span in row["telemetry"]["spans"] if span[0] == "observation.surface_nearest"],
        "delivery_spans": [span for span in row["telemetry"]["spans"] if span[0].startswith("mcp.")],
        "kernel_calls": int(work.get("kernel_calls", 0)), "result_cache_hit": work.get("result_cache_hit"),
        "coverage": coverage, "proof_elapsed_ns": proof.get("elapsed_ns"),
        "proof_work_units": proof.get("work_units"), "proof_deferrals": proof.get("deferrals"),
        "catalog_strictly_excluded": proof.get("catalog_strictly_excluded"),
        "certified_strictly_excluded": proof.get("certified_strictly_excluded"),
        "distance_pair_elapsed_ns": sum(p["pair_elapsed_ns"] for p in pairs.values())
        if pairs and all("pair_elapsed_ns" in p for p in pairs.values()) else None,
        "distance_pair_work_units": sum(p.get("surface_work", {}).get("work_units", 0) for p in pairs.values()),
        "rank_elapsed_ns": work.get("rank_elapsed_ns"), "binding": row["result"]["binding"],
    }


def main():
    raw = live.RAW
    main_ref = raw / "main_001/RESULTS.json"
    control_ref = raw / "controls_readback_002/RESULTS.json"
    study, controls = live.read(main_ref), live.read(control_ref)
    families = {}
    for source, family in study["families"].items():
        groups = []
        for group in family["groups"]:
            parsed = {}
            for arm, ref in group["cells"].items():
                cell = live.read(live.check(ref))
                info = cell["lifecycle_audit"]
                parsed[arm] = {"ref": ref, "controller_window_ns": cell.get("workflow_ns"),
                               "actual_os_lifetime_ns": info.get("os_survival_ns"),
                               "startup_and_readiness_ns": info.get("phases", {}).get("client_to_first_write_ns"),
                               "close_and_log_ns": info.get("phases", {}).get("last_decode_to_client_end_ns"),
                               "CPU_total_100ns": info.get("CPU_total_100ns"),
                               "go": {row["label"]: row_stats(row) for row in cell["rows"]}}
            groups.append({"group": group["group"], "order": group["order"], "timed_window": group.get("scene"),
                           "A": parsed.get("A"), "B": parsed.get("B"), "paired_cold": group.get("cold"),
                           "paired_warm": group.get("warm"), "valid": group["valid"]})
        referenced_workflows = [group for group in groups if group["valid"]]
        workflow_cuts = [1 - group["B"]["controller_window_ns"] / group["A"]["controller_window_ns"]
                         for group in referenced_workflows]
        families[source] = {"valid": family["valid"], "groups": groups, "paired": family.get("paired"),
                            "workflow_paired_median_saving": median(workflow_cuts) if workflow_cuts else None,
                            "workflow_B_faster": sum(value > 0 for value in workflow_cuts),
                            "gui_close": family.get("gui_close")}
    result = {
        "status": study["status"], "g508_technical_timing_signal": study["g508_technical_timing_signal"],
        "main_refs": [live.pin(main_ref), live.pin(control_ref)], "families": families,
        "controls": controls["status"],
        "named_initial_and_edit": controls["cases"]["actual_edit_and_named"]["verification"]["named"],
        "nested_phase_rule": "capture, reducer and delivery are stock spans; proof/solve/rank subdivide the B reducer only",
        "caches": "fresh service cold; natural warm from same service after first reply; system and Blender residency retained",
        "model_sessions": "separate stage",
    }
    print(live.dump(raw / "SUMMARY.json", result), flush=True)


if __name__ == "__main__":
    main()

