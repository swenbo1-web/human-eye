"""Rehash the complete sealed 010 inventory and fixed historical outcome."""

import argparse
from collections import Counter
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from runtime import BASELINE, CYCLE, HERE, PRIOR, VERIFICATION, digest, frozen, identity, read, write

MANIFEST_SHA = "a2552f7e6e0045da2f52be3ba05bb0acf4b4c4384fa2053715a7e01cdfcf2422"


def audit():
    started = time.perf_counter()
    root = VERIFICATION / Path(PRIOR).name
    manifest_path = root / "MANIFEST.json"
    if manifest_path.read_bytes() != frozen("MANIFEST.json") or identity(manifest_path)["sha256"] != MANIFEST_SHA:
        raise ValueError("historical_manifest_not_at_fixed_baseline")
    manifest = read(manifest_path)
    actual = {path.relative_to(root).as_posix() for path in root.rglob("*")
              if path.is_file() and path.name not in {"MANIFEST.json", "HANDOFF.json"}}
    if actual != {row["path"] for row in manifest["files"]}:
        raise ValueError("historical_inventory_membership_changed")
    for row in manifest["files"]:
        path = (root / row["path"]).resolve()
        if not path.is_relative_to(root):
            raise ValueError("historical_inventory_path_outside_010")
        data = path.read_bytes()
        if len(data) != row["bytes"] or digest(data) != row["sha256"]:
            raise ValueError("historical_inventory_member_changed_" + row["path"])
    subprocess.run(["git", "diff", "--exit-code", BASELINE, "--", PRIOR],
                   cwd=VERIFICATION.parent, check=True, capture_output=True)
    sealed = read(root / "ALL_DECISIONS_FREEZE.json")
    cost = read(root / "COSTS.json")
    old_first = read(root / "private/consumers/c01/bridge/tool_01/PRIVATE_ERROR.json")
    decision = read(root / "private/consumers/c01/FINAL_DECISION.json")
    calls = Counter()
    for cell in cost["cells"]:
        calls.update(cell["tool_status_counts"])
    checks = dict(members=len(actual) == 2708, total_bytes=manifest["bytes"] == 343131989,
        sealed_cells=len(sealed["cells"]) == 8, launches=cost["started_model_consumers"] == 8,
        actual_saves=sum(row["actual_saved"] for row in cost["cells"]) == 7,
        N=cost["totals"]["N"]["success"] == 3, P=cost["totals"]["P"]["success"] == 2,
        retained_first_failure=decision["status"] == "failed" and decision["actual_saved"] is False,
        private_error=old_first["message"] == "session_state_artifact_outside_cell",
        tool_counts=calls == {"completed": 37, "tool_error": 5, "failed": 4})
    if not all(checks.values()):
        raise ValueError("historical_result_invariant_failed")
    anchors = {name: identity(root / name) for name in (
        "MANIFEST.json", "ALL_DECISIONS_FREEZE.json", "EXECUTION_FREEZE.json",
        "private/release_revision/EXECUTION_FREEZE_before_c02.json",
        "private/consumers/c01/FINAL_DECISION.json", "private/consumers/c01/bridge/tool_01/PRIVATE_ERROR.json",
    )}
    return dict(cycle_id=CYCLE, prior_commit=BASELINE, status="pass", verified_members=len(actual),
        verified_bytes=manifest["bytes"], git_diff_empty=True, anchors=anchors, checks=checks,
        historical_results=cost["totals"], historical_tool_counts=dict(calls), wall_s=time.perf_counter() - started)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("before", "after"), required=True)
    args = parser.parse_args()
    report = audit()
    write(HERE / "private" / ("history_" + args.phase + ".json"), report)
    print({key: report[key] for key in ("status", "verified_members", "verified_bytes", "wall_s")})


if __name__ == "__main__":
    main()
