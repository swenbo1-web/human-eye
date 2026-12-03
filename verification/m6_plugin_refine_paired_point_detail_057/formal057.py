"""Gate exactly one ordered live A/B paired point-detail model comparison."""
from __future__ import annotations

import argparse
from pathlib import Path
import json
import re
from unittest.mock import patch

import run057 as runner
from candidate057 import B_CASES, TRUTH
from formal056 import normalize_result
from gate055 import check_native_rasters, stable_body

ROOT, app, scene, previous = runner.ROOT, runner.app, runner.scene, runner.previous
need, read, put, pin, checked = runner.need, runner.read, runner.put, runner.pin, runner.checked
CANDIDATE = "1ea56fdb1f6eb4be3fe18ec086cecca577aa9e78"
B_SHA = "d5042b9516edd1d53461b878e88a6ed50070d983dc65cc6662bc6709741715bc"
TRUTH_SHA = "987a81b26bf1881b4415c3e61041a2f76730fecfb8d3483d158948d80337f103"
BASELINE = ROOT / "preflight/base_001/RESULT.json"
PROPOSED = ROOT / "preflight/recovery_001/RESULT.json"
GATE = ROOT / "preflight/FORMAL_GATE_001.json"


def compare_catalogue(a, b):
    tables = [read(checked(x["opened"]["catalog"]))[runner.SERVER] for x in (a, b)]
    first, second = tables
    need(set(first) == set(second) == previous.ALLOW and
         all(first[name] == second[name] for name in first if name != runner.TOOL),
         "The genuine seven-item provider changed an unrelated tool")
    descriptions = []
    refs = []
    for table in tables:
        item = table[runner.TOOL]
        fields = item["inputSchema"]["properties"]
        refs.append(fields["reference_ref"].pop("const"))
        descriptions.append({"tool": item.pop("description"), "measurement_detail": fields["measurement_detail"].pop("description", None)})
    need(first == second and all(isinstance(value, str) and value.startswith("opposite-eye:") for value in refs)
         and descriptions[0]["measurement_detail"] != descriptions[1]["measurement_detail"]
         and descriptions[0]["tool"] != descriptions[1]["tool"]
         and "measurement_detail=points" in descriptions[1]["tool"]
         and "profile_detail=opposite_eye_change" in descriptions[1]["measurement_detail"],
         "Production App exposed an unexpected catalog difference")
    return {"only_tool_and_parameter_descriptions_changed": True, "refs": refs, "descriptions": descriptions}


def closed_case(aggregate, case):
    lane = aggregate["cases"][case]
    source = checked(lane["actual"])
    record = read(source)
    need(lane["status"] == "pass" and previous.safe(record) and record["observed_turn_submissions"] == 0
         and record["direct_wire"]["native"]["owned_exit_receipts"]["all_owned_closed"],
         "A real ordinary case, actual read-only native snapshot or cleanup missed its gate")
    return source, record


def clean_body(record, key, ref):
    packet = read(checked(record["actual_reads"][key]["artifact"]))
    return packet, stable_body(previous.body(packet["reply"]), [], key, ref)


def gate(out, independent, rubric):
    a, b = map(read, (BASELINE, PROPOSED))
    need(a["status"] == b["status"] == "pass" and a["models"] == b["models"] == 0
         and set(a["cases"]) == set(runner.A_CASES) and set(b["cases"]) == set(B_CASES),
         "Actual A and B engineering exits are incomplete")
    evidence = ROOT / "candidate_B/PRODUCT.json"
    candidate = read(evidence)
    need(candidate["commit"] == CANDIDATE and candidate["product"] == b["product"]["product"]
         and candidate["product"]["identity"]["source_sha256"] == B_SHA and checked(candidate["archive"]).is_file()
         and a["product"]["product"]["commit"] == runner.A_COMMIT and pin(TRUTH)["sha256"] == TRUTH_SHA,
         "Formal baseline, production package, or frozen private geometry changed")
    compare = {}
    for case in runner.HISTORY:
        a_path, before = closed_case(a, case)
        b_path, after = closed_case(b, case)
        catalogue = compare_catalogue(before, after)
        first, original = clean_body(before, "without_points", catalogue["refs"][0])
        second, newer = clean_body(after, "without_points", catalogue["refs"][1])
        args_a, args_b = (dict(q["arguments"]) for q in (first, second))
        need(args_a.pop("reference_ref") == catalogue["refs"][0]
             and args_b.pop("reference_ref") == catalogue["refs"][1]
             and args_a == args_b and original == newer,
             "Only the registered reference identity may differ between ordinary default A/B")
        compare[case] = {"A": pin(a_path), "B": pin(b_path), "same_legacy_summary_and_work": True,
                         "catalog": catalogue, "actual_point_work": b["cases"][case]["incremental"]}
    _, legacy_a = closed_case(a, "s03_p01")
    _, legacy_b = closed_case(b, "s03_p01")
    need(all(clean_body(legacy_a, label, compare["s03_p01"]["catalog"]["refs"][0])[1] ==
             clean_body(legacy_b, label, compare["s03_p01"]["catalog"]["refs"][1])[1]
             for label in ("single_side", "legacy_measure"))
         and not legacy_a["actual_reads"]["legacy_measure"]["ordinary_error"],
         "Legacy ordinary measure(points) or current-only observation changed")
    for case in set(B_CASES)-set(runner.HISTORY):
        closed_case(b, case)
    photo = b["cases"]["photo_regression"]["persistent_056"]
    need(photo["status"] == "pass" and photo["after_app_relay_blender_exit"] and len(photo["images"]) == 2
         and read(checked(photo["actual_open"]["receipt"]))["status"] == "pass", "Existing 056 current original links did not really open")
    original_photo = runner.ARCHIVE056 / "preflight/candidate_002/mixed/RESULT.json"
    previous_read = read(original_photo)["actual_reads"]["plain_view"]
    _, latest = closed_case(b, "photo_regression")
    current_read = latest["actual_reads"]["first_publish"]
    old_call, new_call = (read(checked(row["artifact"])) for row in (previous_read, current_read))
    old_picture, new_picture = (read(checked(row["image_evidence"])) for row in (previous_read, current_read))
    need(old_call["reply"]["content"][1:] == new_call["reply"]["content"][1:],
         "The existing 056 ordinary original emitted pixels changed with the point update")
    latest_fact, prior_fact, ignored = normalize_result(new_call["reply"], old_call["reply"])
    for body, call in ((latest_fact, new_call), (prior_fact, old_call)):
        session = call["arguments"]["session_id"]
        for label, request in body["next_requests"].items():
            need(request.pop("session_id") == session, "The photo follow-up request lost its actual ordinary session")
            ignored.append({"field": ["next_requests", label, "session_id"], "value": session})
    need(latest_fact == prior_fact, "Ordinary visual reply changed beyond original delivery and render clocks")
    raster = check_native_rasters(old_picture, new_picture)
    independent_data = read(independent)
    need(independent_data["status"] == "pass"
         and pin(independent)["sha256"] == "64cfd5acd4b4ed861f9b486292b167730b83cb10dd1f7f2e94449cf620d81d49",
         "Independent audited ordinary/protection/numeric gates failed")
    frozen = read(rubric)
    need(runner.PROMPT in json.dumps(frozen, ensure_ascii=False), "Independent scorer did not bind exact natural task")
    output = {"status": "pass", "models": 0, "A": a["product"], "B": b["product"], "historical_exact_paths": compare,
              "A_preflight": pin(BASELINE), "B_preflight": pin(PROPOSED), "independent": pin(independent),
              "rubric": pin(rubric), "geometry": pin(TRUTH), "source_export": pin(evidence),
              "legacy_current_and_measure_unchanged": True, "existing_picture_links_open_after_exit": photo,
              "original_056_photo": pin(original_photo), "old_056_photo_outgoing_bytes_match": True,
              "old_056_source_raster_exact": raster, "old_056_nondeterministic_photo_envelope": ignored,
              "paired_sources": {"A": compare["s03_p01"]["A"], "B": compare["s03_p01"]["B"]},
              "intake": pin(ROOT / "intake/PLAN.json")}
    put(out, output)
    return output


def formal(generation, release):
    intake = read(release)
    need(intake["status"] == "pass" and intake["models"] == 0 and intake["A"]["product"]["commit"] == runner.A_COMMIT
         and intake["B"]["product"]["commit"] == CANDIDATE and intake["B"]["product"]["identity"]["source_sha256"] == B_SHA
         and intake["geometry"]["sha256"] == TRUTH_SHA and intake["legacy_current_and_measure_unchanged"],
         "Full authentic engineering prerequisites have not passed")
    artifacts = {key: pin(checked(intake[key])) for key in ("geometry", "A_preflight", "B_preflight", "rubric",
                                                           "source_export", "intake", "independent")}
    counter = checked(read(checked(intake["intake"]))["counter"])
    approved = read(counter)
    need(approved["status"] == "pass" and checked(approved["counter"]) == runner.r1.HERE / "counter054_r1.py"
         and checked(approved["relay"]) == runner.r1.HERE / "relay054_r1.py", "Ordinary combined counter byte source changed")
    out = ROOT / "formal" / generation
    out.mkdir(parents=True, exist_ok=False)
    claim = {"intake": pin(release), "order": runner.FORMAL_ORDER, "once_per_slot": True,
             "sources": {"A": intake["A"], "B": intake["B"]}, "counter": pin(counter), "frozen": artifacts,
             "claimed_ns": runner.now(), "runner": pin(Path(__file__))}
    with (out.parent / "FORMAL_CLAIM.json").open("x", encoding="utf8") as handle:
        json.dump(claim, handle, ensure_ascii=False, indent=2)
    put(out / "EXCLUSIVE_CLAIM.json", claim)
    proof = {}
    for name, arm in runner.FORMAL_ORDER:
        leaf = out / name
        direct = checked(intake["paired_sources"][arm]).parent
        with patch.object(scene, "owned", runner.configured_owned(scene.owned)):
            result = app.case(leaf, arm, intake[arm], "mixed", prompt=runner.PROMPT, direct_leaf=direct)
        proof[name] = pin(leaf / "RESULT.json")
        if not previous.safe(result) or result.get("counter_observer_failure") or result["observed_turn_submissions"] != 1:
            break
    complete = len(proof) == len(runner.FORMAL_ORDER)
    put(out / "RESULT.json", {"order": runner.FORMAL_ORDER, "complete": complete, "cells": proof, "no_replacement": True})
    return complete


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("gate", "formal"))
    cli.add_argument("--gate", type=Path, default=GATE)
    cli.add_argument("--independent", type=Path)
    cli.add_argument("--rubric", type=Path)
    cli.add_argument("--generation")
    opts = cli.parse_args()
    runner.prepare()
    if opts.mode == "gate":
        need(opts.independent and opts.rubric, "Specify both sealed independent engineering and scoring")
        gate(opts.gate, opts.independent, opts.rubric)
        return True
    need(opts.generation and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", opts.generation), "Invalid formal generation")
    return formal(opts.generation, opts.gate)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)

