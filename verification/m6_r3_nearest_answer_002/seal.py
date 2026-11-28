"""Seal local run data and pin key review artifacts to the validation branch."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from study import BASE_SHA, CONTRACT, CYCLE, HERE, PARENT, RAW, SCORE_SHA, file_pin, read, save

RAW_INDEX = RAW / "RAW_INVENTORY.json"
SHARED_ARTIFACTS = {
    "study": "STUDY_PLAN.json",
    "pretiming_freeze": "PRE_TIMING_FREEZE.json",
    "candidate_installation": "candidate/PINS.json",
    "candidate_fraction_audit": "candidate/LIVE_CERTIFICATE_AUDIT.json",
    "candidate_preedit_fraction_audit": "candidate/CONTROL_FIRST_CERTIFICATE_AUDIT.json",
    "formal_ordinary_entry": "live/main_001/RESULTS.json",
    "ordinary_summary": "live/SUMMARY.json",
    "ordinary_control_readback": "live/controls_readback_002/RESULTS.json",
    "ordinary_resources_released": "live/RELEASE.json",
    "ordinary_gate": "LIVE_GATE.json",
    "consumer_Policy_and_Pro": "consumer/preflight_003/RESULT.json",
    "consumer_catalog": "consumer/catalog_only_003/RESULT.json",
    "consumer_scoring_protocol": "BLIND_SCORING_RULES.json",
}


def list_files():
    data = {}
    for file in sorted(RAW.rglob("*")):
        if file == RAW_INDEX or not file.is_file():
            continue
        ref = file_pin(file)
        if not Path(ref["path"]).is_relative_to(RAW.resolve()):
            raise ValueError("artifact resolves outside owned evidence")
        data[file.relative_to(RAW).as_posix()] = {k: ref[k] for k in ("bytes", "sha256")}
    return data


def seal():
    data = list_files()
    ref = save(RAW_INDEX, {
        "cycle_id": CYCLE, "root": RAW.as_posix(), "file_count": len(data),
        "bytes": sum(item["bytes"] for item in data.values()), "files": data,
    })
    return ref


def verify():
    if read(RAW_INDEX)["files"] != list_files():
        raise ValueError("complete raw inventory no longer matches disk")
    return file_pin(RAW_INDEX)


def evidence(optional_consumer):
    raw = read(RAW_INDEX)
    refs = dict(SHARED_ARTIFACTS)
    for label, relative_path in optional_consumer.items():
        refs[label] = relative_path
    from_inventory = {k: {"path": (RAW / v).as_posix(), **raw["files"][v]} for k, v in refs.items()}
    check = read(RAW / "LIVE_GATE.json")
    arm = read(RAW / "candidate" / "PINS.json")
    d = {
        "cycle_id": CYCLE, "contract": CONTRACT, "parent": PARENT, "A_source_sha256": BASE_SHA,
        "B_source_sha256": arm["source_sha256"], "private_score_sha256": SCORE_SHA,
        "ordinary_gate": check["status"],
        "median_tool_cold_savings_by_asset": {k: v["cold_median_fraction_saved"] for k, v in check["families"].items()},
        "artifacts": from_inventory,
        "local_private_raw_inventory": {**file_pin(RAW_INDEX), "file_count": raw["file_count"]},
    }
    path = HERE / "EVIDENCE.json"
    with path.open("x", encoding="utf8", newline="\n") as out:
        json.dump(d, out, indent=2, ensure_ascii=False, allow_nan=False)
        out.write("\n")
    return file_pin(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("seal", "verify", "evidence"))
    parser.add_argument("--consumer", type=Path, help="labels and private-root-relative paths of terminal consumer evidence")
    args = parser.parse_args()
    if args.action == "seal":
        print(seal())
    elif args.action == "verify":
        print(verify())
    else:
        print(evidence(read(args.consumer) if args.consumer else {}))

