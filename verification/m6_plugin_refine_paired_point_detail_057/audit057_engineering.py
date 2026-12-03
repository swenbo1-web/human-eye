"""Verify historical request parity and actual App detailed readback against native truth."""
from collections import Counter
import math
from pathlib import Path
import sys


from freeze057 import ARCHIVE, HERE, ROOT, pin, read, write
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_user_openable_originals_056"))
from audit056 import direct_app, draft_receipt, publication, wire
from open_originals056 import open_exact
from audit054_blind import require


OLDER = ROOT.with_name("M6-PLUGIN-REFINE-PAIRED-REVIEW-ENTRY-055")
TRUTH = ROOT / "geometry" / "POINT_TRUTH_001.json"
HISTORIES = {"s01_p05": ("S01", 5, "base_to_subtle"), "s02_p01": ("S02", 1, "base_to_subtle"),
             "s03_p01": ("S03", 1, "base_to_light")}


def reply(call):
    return wire._packet_body(call["reply"])


def expected_args(cell):
    prior, sequence, _ = HISTORIES[cell]
    record = read(OLDER / "audit" / f"{prior}_ASSOCIATED_001.json")
    raw, = [row for row in record["actual_calls"] if row["packet"]["sequence"] == sequence]
    return {name: value for name, value in raw["args"].items() if name not in {"session_id", "reference_ref"}}


def hold_inputs(leaf, packet, stage):
    cfg = read(leaf / "LIVE_SAVED_053.json")["local_refine"]
    sources = read(ARCHIVE / "intake" / "INPUTS.json")["inputs"]
    before, current = stage.split("_to_") if "_to_" in stage else (stage.removeprefix("same_"),)*2
    expected = tuple(sources[name]["source"]["sha256"] for name in (current, before))
    values = pin(Path(cfg["input_blend"]))["sha256"], pin(Path(cfg["review_file"]["path"]))["sha256"]
    require(values == (cfg["input_sha256"], cfg["review_file"]["sha256"]) == expected, "actual archived draft bytes differ from genuine configuration or frozen stage")
    if packet.get("binding") is not None:
        require(values == (packet["binding"]["current_file_sha256"], packet["binding"]["before_file_sha256"])
                and packet["binding"]["session_id"] == cfg["session_id"], "readback drafted/file/session identity lost")
    return values


def point_data(pair, truth):
    detail = pair["point_detail"]
    axes = truth["axes"]
    require(detail["toward_temple_mm"] == axes["toward_temple_mm"] and detail["up_mm"] == axes["up_mm"]
            and detail["unit"] == "mm" and detail["unknown_codes"] == {
                "V": "No common visible same-layer sample at this position.",
                "R": "The visible reference material point differs between the saved drafts.",
                "E": "The before and current comparisons lack verified same-row chord endpoints."},
            "actual axes, step, or orientation differ from independent registration")
    expected = truth["rows"]
    points = detail["rows"]
    require(len(points) == len(expected) == 13 and all(len(row) == 29 for row in points), "actual sampled point denominator drift")
    valid = Counter()
    unknown = Counter()
    error_mm = 0.0
    near_threshold = []
    zero = 0
    for iy, (wire_row, true_row) in enumerate(zip(points, expected, strict=True)):
        for ix, (value, native) in enumerate(zip(wire_row, true_row, strict=True)):
            if native["status"] == "unknown":
                require(isinstance(value, str) and value == native["code"],
                        f"unknown native witness changed or became a number at ({ix},{iy})")
                unknown[native["reason"]] += 1
                continue
            want = native["change_toward_reference_mm"]
            require(type(value) in (float, int) and math.isfinite(value) and abs(value - want) <= 1e-8,
                    f"signed actual value differs at ({ix},{iy})")
            error_mm = max(error_mm, abs(value - want))
            role = "closer" if value > .008 else "farther" if value < -.008 else "within_numeric_resolution"
            valid[role] += 1
            zero += value == 0.0
            if abs(abs(value) - .008) < .001:
                near_threshold.append({"x": ix, "y": iy, "mm": value, "bin": role})
    require(sum(valid.values()) == truth["counts"]["common"]["valid"]
            and dict(unknown) == {key: value for key, value in truth["counts"]["common"].items()
                                 if key.startswith("missing_") and value != 0}
            and all(valid[name] == count for name, count in truth["counts"]["nominal"].items())
            and all(pair["patch"]["nominal"][name] == val for name, val in truth["counts"]["nominal"].items()),
            "signed point detail does not reproduce the native/shared summary denominator")
    return {"known": dict(valid), "unknown": dict(unknown), "actual_numeric_zeros": zero,
            "max_abs_error_mm": error_mm, "threshold_neighbor_rows": near_threshold}


def stable_pair(pair):
    if isinstance(pair, list):
        return [stable_pair(v) for v in pair]
    if isinstance(pair, dict):
        return {key: stable_pair(val) for key, val in pair.items()
                if not key.endswith("_ns") and key not in {"reference_ref", "session_id", "point_detail"}}
    return pair


def cell_reads(folder):
    actual = read(folder / "RESULT.json")
    state = wire.stable_native(folder, actual)
    calls = direct_app(folder, actual)
    steps = actual.get("actual_reads", {})
    if steps and len(steps) == len(calls):
        labels = list(steps)
    else:
        labels = [row[0].get("label", f"call_{idx+1}") for idx, row in enumerate(calls)]
    return actual, state, dict(zip(labels, calls, strict=True))


def baseline_controls(root, out):
    rows = {}
    for name, (_, _, stage) in HISTORIES.items():
        folder = root / name
        _, source, reads = cell_reads(folder)
        mistake, attempted = reads["original"]
        normal, later = reads["without_points"]
        require(expected_args(name) == {key: value for key, value in mistake["arguments"].items()
                                      if key not in {"session_id", "reference_ref"}}
                and normal["arguments"] == {key: value for key, value in mistake["arguments"].items() if key != "measurement_detail"},
                "actual archived original request changed beyond required new route and deliberate payload drop")
        require(mistake["reply"]["isError"] and reply(mistake).get("error") == "local_refine_operation_arguments_invalid"
                and not normal["reply"]["isError"], "legacy reproduction did not actually reject then return summary")
        measured = reply(normal)["bilateral_change"]
        require("point_detail" not in measured and measured["status"] == "sampled", "legacy genuine summary unexpectedly has explicit paired readings")
        identity = hold_inputs(folder, measured, stage)
        alternatives = {label: {"args": call["arguments"], "body": reply(call), "actual_app": receipt}
                        for label, (call, receipt) in reads.items() if label in {"single_side", "legacy_measure"}}
        rows[name] = {"same_real_pair": stage, "source_sha256_current_before": identity,
                      "actual_app_original_rejection": attempted, "actual_app_summary_after_drop": later,
                      "summary_selected_representatives": measured["representatives"], "summary_coverage": measured["patch"]["common"],
                      "checked_old_alternative_routes": alternatives, "asset_unchanged_after_cleanup": source["unchanged_after"]}
    write(out, {"status": "pass_legacy_reproduced", "legacy_historical_refusals": len(rows), "distinct_actual_pairs": 2,
                "baseline_specified_lower_point_available_in_actual_reads": False, "cases": rows})


def controls(baseline, contender, out):
    rows = {}
    for name, (_, _, stage) in HISTORIES.items():
        old_leaf, new_leaf = baseline / name, contender / name
        old, old_native, old_calls = cell_reads(old_leaf)
        new, new_native, new_calls = cell_reads(new_leaf)
        expected = expected_args(name)
        def is_history(row):
            return {key: value for key, value in row[0]["arguments"].items() if key not in {"session_id", "reference_ref"}} == expected

        (old_fail, old_err), = [row for row in old_calls.values() if is_history(row)]
        (fresh, fresh_proof), = [row for row in new_calls.values() if is_history(row)]
        require(old_fail["reply"]["isError"] and reply(old_fail).get("error") == "local_refine_operation_arguments_invalid"
                and not fresh["reply"]["isError"], "one actual historical rejection did not recover")
        summary_args = {key: value for key, value in expected.items() if key != "measurement_detail"}
        (summary, summary_proof), = [row for row in old_calls.values()
                                    if {key: value for key, value in row[0]["arguments"].items()
                                        if key not in {"session_id", "reference_ref"}} == summary_args]
        legacy = reply(summary)["bilateral_change"]
        paired = reply(fresh)["bilateral_change"]
        newer_summary, newer_proof = new_calls["without_points"]
        regular = reply(newer_summary)["bilateral_change"]
        require(stable_pair(legacy) == stable_pair(paired) == stable_pair(regular)
                and not any("point_detail" in pack for pack in (legacy, regular)),
                "candidate explicit points changed ordinary paired result or scene workload")
        require(paired["source_work"]["current_native_scene_captures"] == regular["source_work"]["current_native_scene_captures"] == 1
                and paired["source_work"]["before_native_scene_captures"] == regular["source_work"]["before_native_scene_captures"] == 0
                and paired["work"] == regular["work"], "explicit detail actually changed original native capture or rays")
        truth = read(TRUTH)["cases"][stage]
        checked = point_data(paired, truth)
        require(old_native["unchanged_before"]["sha256"] == new_native["unchanged_before"]["sha256"],
                "historical request A/B current archived native baseline differs")
        old_identity, new_identity = hold_inputs(old_leaf, legacy, stage), hold_inputs(new_leaf, paired, stage)
        require(old_identity == new_identity, "paired detailed normal route is from another draft")
        rows[name] = {"original_055": expected, "pair": stage, "open_after_both": new_identity, "actual_old_refusal": old_err,
                      "actual_baseline_summary": summary_proof, "actual_new_detail": fresh_proof, "actual_native_scoring": checked,
                      "actual_new_summary": newer_proof, "candidate_summary_ordinary_bytes": len(newer_summary["reply"]["content"][0]["text"].encode()),
                      "body_bytes_baseline_summary": len(summary["reply"]["content"][0]["text"].encode()),
                      "body_bytes_candidate_points": len(fresh["reply"]["content"][0]["text"].encode()),
                      "point_formatter_ns": paired["point_detail_format_wall_ns"],
                      "original_native_work": paired.get("work"), "same_default_pair_scope_and_work": True}
    write(out, {"historical_recoveries": len(rows), "distinct_actual_pairs": 2, "independent_truth": pin(TRUTH),
                "native_detail_cells_per_distinct_pair": 377, "readback": rows})


def special_controls(baseline, contender, out):
    expected = {"foreground": {"points": "historical_live_reopen_does_not_match_pinned_draft"},
                "foreign": {"foreign_ref": "opposite_eye_reference_mismatch_or_expired", "wrong_session": "opposite_eye_session_mismatch"},
                "invalid": {"other_summary": "local_refine_operation_arguments_invalid", "other_current": "local_refine_operation_arguments_invalid",
                            "explicit_summary_value": "local_refine_operation_arguments_invalid"}}
    verdicts = {}
    for case, requests in expected.items():
        leaf = contender / case
        _, scope, reads = cell_reads(leaf)
        catalog = read(leaf / "VISIBLE_CATALOG.json")["human_eye"][wire.LOCAL]
        reference = catalog["inputSchema"]["properties"]["reference_ref"]["const"]
        launch = read(leaf / "LIVE_SAVED_053.json")["local_refine"]
        classified = {}
        for call, proof in reads.values():
            args = call["arguments"]
            if case == "foreground":
                label = "points"
            elif case == "foreign":
                require((args["session_id"] != launch["session_id"]) != (args["reference_ref"] != reference), "foreign request changed both custody fields")
                label = "wrong_session" if args["session_id"] != launch["session_id"] else "foreign_ref"
            else:
                label = {"summary": "other_summary", "opposite_eye": "other_current"}.get(args["profile_detail"], "explicit_summary_value")
            require(label not in classified, "independent negative request duplicated")
            classified[label] = call, proof
        require(set(classified) == set(requests), "candidate refused-case working denominator changed")
        reasons = {}
        for label, (call, proof) in classified.items():
            body = reply(call)
            side = body.get("bilateral_change") or {}
            reason = side.get("reason") or body.get("reason") or body.get("error")
            require(call["reply"]["isError"] and reason == requests[label] and "point_detail" not in side
                    and not body.get("originals_delivery"), "unknown scope gained false numeric detail or files")
            reasons[label] = {"reason": reason, "actual_app": proof}
        if case == "foreground":
            observation = read(leaf / "ACTUAL_FOREGROUND.json")
            require(observation["with_foreground"]["reference"]["object"] != observation["initial"]["reference"]["object"]
                    and observation["with_foreground"]["target"] == observation["initial"]["target"], "physical foreground control not independently witnessed")
        verdicts[case] = {"actual_custody": scope, "genuine_stop_reasons": reasons}
    old, _, earlier = cell_reads(baseline / "s03_p01")
    new, _, present = cell_reads(contender / "s03_p01")
    for label in ("single_side", "legacy_measure"):
        old_body = reply(earlier[label][0])
        new_body = reply(present[label][0])
        difference = stable_pair(old_body) == stable_pair(new_body)
        if not difference and label == "legacy_measure":
            allowed = {"scope_ref", "work", "next_requests"}
            difference = stable_pair({key: value for key, value in old_body.items() if key not in allowed}) == stable_pair({
                key: value for key, value in new_body.items() if key not in allowed})
        require(difference and earlier[label][0]["reply"]["isError"] == present[label][0]["reply"]["isError"], f"legacy read regression at {label}")
        verdicts[label] = {"actual_A": earlier[label][1], "actual_B": present[label][1], "status": new_body["status"]}
    leaf = contender / "same"
    _, stable, reads = cell_reads(leaf)
    (call, receipt), = [row for row in reads.values()]
    paired = reply(call)["bilateral_change"]
    hold_inputs(leaf, paired, "same_light")
    checked = point_data(paired, read(TRUTH)["cases"]["same_light"])
    require(checked["actual_numeric_zeros"] == 251, "same-draft unknown positions misreported as zeros or other values")
    verdicts["same"] = {"native_unchanged": stable, "actual_read": receipt, "point_details": checked}
    write(out, {"status": "pass", "controls": verdicts})


def photo(leaf, out):
    actual, shape, reads = cell_reads(leaf)
    visible = [(call, receipt) for call, receipt in reads.values()
               if reply(call).get("originals_delivery", {}).get("files")]
    (call, app_trace), = visible
    info = draft_receipt(leaf, "s02")
    raw = (leaf / "review-originals").resolve(strict=True)
    delivered = publication({"provider_reply": call["reply"]}, info,
                            {row["sha256"]: row for row in shape["private_render_artifacts"]}, raw)
    reopened = {row["role"]: open_exact(row["markdown_target"], row, raw,
                 closed_ns=shape["resources_observed_released_ns"], fresh_receipt_dir=out.parent / "photo_reopen_001") for row in delivered}
    require(set(reopened) == {"target_angle_preview", "portrait_preview"}
            and all(record["status"] == "opened_exact_png" for record in reopened.values()), "056 genuine originals didn't open after 057 regression")
    write(out, {"status": "pass", "app_trace": app_trace, "actual_current_056_originals": reopened,
                "actual_nonwriting_custody": shape, "draft": info, "returned_genuine_publication": delivered,
                "desktop_actually_displayed": None, "personally_clicked": None})


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("baseline", "history", "photo", "controls"))
    cli.add_argument("--baseline", type=Path)
    cli.add_argument("--candidate", type=Path)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    if args.phase == "baseline":
        baseline_controls(args.baseline, args.out)
    elif args.phase == "history":
        controls(args.baseline, args.candidate, args.out)
    elif args.phase == "controls":
        special_controls(args.baseline, args.candidate, args.out)
    else:
        photo(args.candidate, args.out)
