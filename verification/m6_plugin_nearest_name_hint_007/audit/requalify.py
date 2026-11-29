"""Close the comparison from the original receipts without rerunning a test."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from run import RAW, pin, save


MISSING_STATE = "test_03_one_actual_packet_reaches_real_summary_and_no_history"
OLD_CATALOG = "test_tool_list_preserves_three_tools_and_adds_bounded_goal"
KNOWN = {MISSING_STATE: "error", OLD_CATALOG: "fail"}


def normalize(case_id, row):
    case_name = case_id.rsplit(".", 1)[-1]
    if case_name == MISSING_STATE and row["status"] == "error":
        original = row["original"]
        if "FileNotFoundError: [Errno 2] No such file or directory:" in original:
            # The two original tracebacks differ only in the per-case
            # TemporaryDirectory suffix, which neither release controls.
            fixed, n = re.subn(r"offline-entry-[a-z0-9_]{8}(?=\\\\state\.json)", "offline-entry-<tmp>", original)
            if n == 1:
                return dict(row, original=fixed)
    return row


def result_body(packet):
    return json.loads(packet["result"]["content"][0]["text"])


def compare(dest):
    original = dest / "RESULT.json"
    first = json.loads(original.read_bytes())
    receipts = {arm: json.loads((dest / arm / "RESULT.json").read_bytes()) for arm in "AB"}
    original_ran = receipts["A"]["groups"].keys() == receipts["B"]["groups"].keys()
    findings = []
    for group in receipts["A"]["groups"]:
        seq_a = receipts["A"]["groups"][group]["cases"]
        seq_b = receipts["B"]["groups"][group]["cases"]
        same = seq_a.keys() == seq_b.keys()
        original_ran &= same
        for case, old in seq_a.items():
            new = seq_b[case]
            equal = normalize(case, old) == normalize(case, new)
            expected = KNOWN.get(case.rsplit(".", 1)[-1], "pass")
            verdict = equal and old["status"] == expected
            findings.append({"id": case, "group": group, "A": old["status"], "B": new["status"],
                             "matching_original_or_known_control": verdict, "same_raw_case_record": old == new})
    refs = {arm: pin(dest / arm / "FRAMES.json") for arm in "AB"}
    old, new = (json.loads(Path(ref["path"]).read_bytes()) for ref in refs.values())
    absent_before = [
        (label, i) for label, case in old.items() for i, row in enumerate(case.get("responses", []))
        if row["result"]["isError"] and "correction" in result_body(row)
    ]
    annotated = set()
    negative_comparisons = []
    fields = ("result_kind", "status", "scope", "focal", "nearest_objects", "best_known_objects",
              "distance_m", "best_known_distance_m", "coverage", "unresolved", "measurement_semantics",
              "unit", "execution_authority", "best_known_evidence")
    success_comparisons = []
    for label, before in old.items():
        if "responses" not in before:
            continue
        after = new[label]
        if before["requests"] != after["requests"]:
            raise ValueError(f"Ordinary request mismatch in {label}")
        for left, right in zip(before["responses"], after["responses"], strict=True):
            if left["result"]["isError"] != right["result"]["isError"]:
                raise ValueError(f"Tool error state changed in {label}")
            x, y = result_body(left), result_body(right)
            if left["result"]["isError"]:
                if "correction" in y:
                    annotated.add((label, right["id"]))
                    y.pop("correction")
                negative_comparisons.append({"case": label, "id": left["id"],
                                             "original_reply_unchanged": x == y})
            else:
                success_comparisons.append({"case": label, "id": left["id"],
                                             "stable_business_fields_equal": all(x[k] == y[k] for k in fields)})
    expected_annotations = {("direct", 101), ("scene_replacement", 2), ("tcp_envelope", 1)}
    passed = (original_ran and first["original_name_error_unchanged_except_correction"] and not absent_before
              and annotated == expected_annotations and all(row["matching_original_or_known_control"] for row in findings)
              and all(row["original_reply_unchanged"] for row in negative_comparisons)
              and all(row["stable_business_fields_equal"] for row in success_comparisons))
    report = {"status": "pass" if passed else "fail", "whole_tests_per_arm": len(findings),
              "passing_tests_per_arm": {arm: sum(r[arm] == "pass" for r in findings) for arm in receipts},
              "known_unchanged_controls": {OLD_CATALOG: "The old assertion expects five tools; 006 and candidate expose six.",
                                            MISSING_STATE: "The old assertion tries to open an action state file not created by either read-only execution."},
              "test_results": findings, "error_reply_comparisons": negative_comparisons,
              "success_publication_comparisons": success_comparisons,
              "candidate_added_correction": sorted(annotated), "existing_tests_rerun": 0,
              "sources": first["sources"], "first_comparison": pin(original), "frames": refs,
              "original_receipts": first["records"], "blender_sessions": 0, "model_turns": 0}
    save(dest / "REQUALIFIED.json", report)
    print(json.dumps({key: report[key] for key in ("status", "whole_tests_per_arm", "passing_tests_per_arm",
                                                  "candidate_added_correction", "sources")}))
    return passed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", type=Path, default=RAW / "attempt_001")
    args = parser.parse_args()
    raise SystemExit(0 if compare(args.dest) else 1)
