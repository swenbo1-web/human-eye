"""Lock the research-only A/S1/S2 window to the matched G508 receipts."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from residual_screen import RAW, read, reference


def verify(ref):
    checked = reference(Path(ref["path"]))
    if any(ref[k] != checked[k] for k in ("bytes", "sha256")):
        raise ValueError(f"changed before clearance: {ref['path']}")


def seal(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(value, handle, indent=2, ensure_ascii=False, allow_nan=False)
        handle.write("\n")
    return reference(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("generation", type=Path)
    args = parser.parse_args()
    folder = args.generation.resolve(strict=True)
    if not folder.is_relative_to((RAW / "spawn").resolve(strict=True)):
        raise ValueError("not an owned spawn generation")
    source = folder / "CLEARANCE_REQUEST.json"
    req = read(source)
    for ref in [req["bundle"], req["static_checks"], req["topology"], *req["sources"]]:
        verify(ref)
    screen_path, selection_path = RAW / "SCREEN_G508.json", RAW / "SELECTED_SCOPE.json"
    admission_path = RAW / "admission_049" / "RESULTS.json"
    certificate_path = RAW / "certificate" / "G508" / "attempt_001" / "RESULT.json"
    n = next(r for r in read(screen_path)["requests"] if r["request_label"] == "nearest")
    selection = read(selection_path)
    checks = (
        req["status"] == "ready_not_executed",
        req["requested_order"] == ["A", "S1", "S2"],
        req["kernel_calls"] == req["workers_started"] == 0,
        selection["second_family"] == "no_eligible_second_asset",
        selection["formal_live_authorized_pair_concurrency"] == 1,
        read(admission_path)["normal_unconditional_concurrently_admitted_pairs"] == 1,
        n["comparison"]["qualifies_for_small_offline_measurement"],
        n["comparison"]["static_extra_ns_headroom_at_twenty_percent"] > 0,
    )
    if not all(checks):
        raise ValueError("recorded eligibility or ordering does not match")
    bundle = read(Path(req["bundle"]["path"]))
    if ([x["task_id"] for x in bundle["tasks"]] != [x["task_id"] for x in n["pairs"]]
            or bundle["S2"]["estimated_load_ns"] != n["lpt"]["load_ns"]
            or list(bundle["S2"]["workers"].values()) != n["lpt"]["tasks"]):
        raise ValueError("frozen calls or allocation differs from the ordinary serial screen")
    gate = {
        **req["clearance_required"],
        "research_owned_window": True,
        "product_dispatch_allowed": False,
        "requested_order": req["requested_order"],
        "max_schedule_groups": 1,
        "host": "offline Windows spawn, no GUI or product process changes",
        "evidence": [reference(p) for p in (source, screen_path, selection_path, admission_path, certificate_path)],
    }
    plan = {**req["plan_required"], "clearance": seal(folder / "ROOT_CLEARANCE.json", gate)}
    print(json.dumps(seal(folder / "ROOT_PLAN.json", plan)))


if __name__ == "__main__":
    main()

