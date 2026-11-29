"""Seal the completed 010 engineering gate and account for every live attempt."""
from __future__ import annotations

import importlib.util
from pathlib import Path


DRIVER = Path(__file__).resolve().with_name("engineering.py")
spec = importlib.util.spec_from_file_location("_m6_010_evidence", DRIVER)
e = importlib.util.module_from_spec(spec)
spec.loader.exec_module(e)
check, pin, need, read, save = e.check, e.pin, e.need, e.read, e.save


def main():
    raw = e.RAW
    attempt = read(raw / "attempt_001/RESULT.json")
    replay = read(raw / "comparison_001/RESULT.json")
    switch = read(raw / "switch_recovery_001/RESULT.json")
    opening = read(check(attempt["opening"]))
    for ref in (opening["fixture"], opening["A"], opening["B"], replay["original_attempt"],
                replay["original_driver"], replay["recheck_driver"], switch["recovery_driver"]):
        check(ref)
    need(replay["original_attempt"] == pin(raw / "attempt_001/RESULT.json") and replay["live_reruns"] == 0,
         "comparison does not bind the original Blender receipts")
    planned = set(e.prior.CASES) | {"protected"}
    passed = {k for k, v in replay["outcomes"].items() if v["status"] == "pass"}
    need(planned == passed and set(replay["outcomes"]) == planned | {"scene_identity"}
         and switch["status"] == "pass", "live engineering prerequisites did not pass")
    readouts, lanes = {}, []
    for key, ref in replay["outcomes"].items():
        new = read(check(ref["receipt"]))
        old = read(check(attempt["outcomes"][key]["receipt"]))
        need(old["lanes"] == new["lanes"], f"recheck substituted a live lane in {key}")
        if key != "scene_identity":
            readouts[key] = ref["receipt"]
        for lane in old["lanes"].values():
            lanes.append((key, lane))
    readouts["scene_identity"] = pin(raw / "switch_recovery_001/RESULT.json")
    need(switch["initial_linked_source_refusal"] == replay["outcomes"]["scene_identity"]["receipt"],
         "recovery does not bind the preserved original scene-switch refusal")
    for lane in switch["lanes"].values():
        lanes.append(("scene_identity_recovery", lane))
    observations = []
    for condition, ref in lanes:
        record = read(check(ref))
        need(record["status"] == "pass" and record["geometry_unchanged"]
             and read(check(record["stdio_close"]))["clean"]
             and record["GUI_close"]["process_reaped"] and record["GUI_close"]["forced"] is None,
             f"unreconciled lane or cleanup: {ref['path']}")
        posted = record["production"].values()
        encoded_ns = sum(p["wire_ns"] for p in posted)
        blocked = sum(r["wire"] is None for r in record["calls"].values())
        observations.append({
            "condition": condition, "arm": record["arm"], "lane": ref,
            "GUI_start_ns": record["GUI_ready_ns"],
            "additional_stdio_ready_ns": record["ready_ns"]-record["GUI_ready_ns"],
            "strict_schema_ns": sum(read(f)["elapsed_ns"] for f in check(ref).parent.glob("*_SCHEMA_RESULT.json")),
            "stdlib_process_and_test_window_ns": record["full_wall_ns"],
            "stdio_cleanup_ns": record["stdio_close_ns"], "GUI_cleanup_ns": record["GUI_close_ns"],
            "client_wire_ns": encoded_ns,
            "request_bytes": sum(p["tx_bytes"] for p in posted), "response_bytes": sum(p["rx_bytes"] for p in posted),
            "client_before_send_rejections": blocked, "sent_requests": len(posted),
            "business_Blender_reads": record["native_requests"]["business_native_request_count"],
            "solver_stages": sum(p["span_counts"]["observation.surface_nearest"] for p in posted),
            "narrow_phase_pairs": sum(p["narrow_phase_pairs"] for p in posted),
        })
    aggregate = {name: sum(row[name] for row in observations) for name in observations[0]
                 if name not in {"condition", "arm", "lane"}}
    receipt = save(raw / "QUALIFIED.json", {
        "status": "pass", "contract": "65c074ec89727bf68525e1a0a82b943178a7c9f3",
        "baseline": opening["A"], "candidate": opening["B"], "frozen_inputs": opening["fixture"],
        "gate_driver": pin(Path(__file__)),
        "original_attempt": pin(raw / "attempt_001/RESULT.json"),
        "same_raw_comparison": pin(raw / "comparison_001/RESULT.json"),
        "recovered_switch": pin(raw / "switch_recovery_001/RESULT.json"),
        "comparison_denominator": len(readouts), "outcomes": readouts,
        "operations": {"summation": aggregate, "per_lane": observations,
                       "original_stage_ns": attempt["elapsed_ns"], "offline_recheck_ns": replay["elapsed_ns"],
                       "case_switch_only_recovery_ns": switch["elapsed_ns"]},
        "failures_preserved": [
            "Initial catalog parity comparator disallowed the two fixed 'top-level focal_id' clarifications. "
            "The same raw lane receipts were rechecked with that exact allowance.",
            "Linked X2 data was correctly refused by A and B under the existing static-local source rule. "
            "Only the switch control re-executed with local-appended X2 and independent native geometry checks.",
        ],
        "new_model_turns": 0,
    })
    print(receipt)


if __name__ == "__main__":
    main()
