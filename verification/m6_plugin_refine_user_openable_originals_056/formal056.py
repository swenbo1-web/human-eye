"""Lock actual ordinary handoff evidence before the two fixed 056 Pro slots."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
from unittest.mock import patch

from candidate056 import ROOT, app, checked, configured_owned, driver, need, pin, previous, put, read, scene
from gate055 import check_native_rasters, stable_body

FROZEN_OUT = ROOT / "preflight" / "FORMAL_GATE_003.json"
CANDIDATE = "d97baaebf2398c9a0d1c40da42271f50a811ce0e"
SOURCE = "49c8041aac70709978e33b234c6253ccf9931e46a1e5fdb803f36600df7d29d2"
SCORE_SHA = "2f193d4716731f876281c145e8da9ac6afec834487fa9194787d2c69df9c76ab"


def normalize_result(actual, expected):
    qa = []
    lhs, rhs = [previous.body(row) for row in (actual, expected)]
    lhs.pop("originals_delivery", None)
    for side, body in (("candidate", lhs), ("baseline", rhs)):
        for index, image in enumerate(body["images"]):
            native = image["native_full_render"]
            qa.append({"side": side, "field": ["images", index, "native_full_render", "bytes"],
                       "value": native.pop("bytes")})
    return stable_body(lhs, qa, "candidate", None), stable_body(rhs, qa, "baseline", None), qa


def preflight_gate(baseline, candidate, output, rubric):
    base, proposal = map(read, (baseline, candidate))
    need(base["status"] == proposal["status"] == "pass" and base["models"] == proposal["models"] == 0,
         "Both baseline and candidate actual ordinary receipts are required")
    approved_scoring = read(rubric)
    desktop = ROOT / "client/DESKTOP_PATH_SOURCE_001.json"
    first_exact = ROOT / "client/CANDIDATE_DESKTOP_SYNTAX_001.json"
    actual_exact = {
        "photos": ROOT / "client/CANDIDATE_DESKTOP_SYNTAX_002.json",
        "mixed": ROOT / "client/CANDIDATE_DESKTOP_SYNTAX_LIGHT_002.json",
    }
    independent = ROOT / "audit/CANDIDATE_INDEPENDENT_002.json"
    original = ROOT / "audit/BASELINE_INDEPENDENT_001.json"
    candidate_source = ROOT / "candidate_link/PRODUCT.json"
    immutable = read(candidate_source)
    need(immutable["commit"] == CANDIDATE and immutable["product"] == proposal["product"]["product"]
         and immutable["product"]["identity"]["source_sha256"] == SOURCE
         and Path(proposal["product"]["path"]).resolve() == ROOT / "candidate_link/src"
         and checked(immutable["archive"]).is_file(), "Ordinary evidence not from exact approved candidate package")
    baseline_audit = read(original)
    need(read(independent)["status"] == "pass" and set(baseline_audit) == {slot for slot, _ in driver.ORDER}
         and all(slot["status"] == "actual_app_png_and_private_file_open_but_no_exposed_link"
                 for slot in baseline_audit.values())
         and read(desktop)["status"] == "pass_installed_client_local_path_and_file_open",
         "Independent actual caller/path/source proofs did not qualify")
    need(pin(rubric)["sha256"] == SCORE_SHA and approved_scoring["contract"] == driver.CONTRACT
         and list(approved_scoring["ordered_slots"]) == [slot for slot, name in driver.ORDER]
         and all(approved_scoring["ordered_slots"][slot]["prompt"] == app.PROMPTS[name]
                 for slot, name in driver.ORDER), "The independent scoring freeze does not match the formal task")
    proof = {}
    for task in driver.CASES:
        a = base["cases"][task]
        b = proposal["cases"][task]
        a_receipt, b_receipt = read(checked(a["direct"])), read(checked(b["actual"]))
        earlier = a_receipt["actual_reads"]["view"]
        current = b_receipt["actual_reads"]["first_publish" if task == "photos" else "plain_view"]
        same_request = {**read(checked(current["artifact"]))["arguments"]}
        same_request.pop("deliver_originals", None)
        baseline_call, current_call = (read(checked(row["artifact"])) for row in (earlier, current))
        need(baseline_call["arguments"] == same_request
             and baseline_call["reply"]["content"][1:] == current_call["reply"]["content"][1:],
             "Original ordinary images changed in the candidate")
        actual, expected, ignored = normalize_result(current_call["reply"], baseline_call["reply"])
        need(actual == expected, "Original view reply changed beyond optional originals and verified clock/path/hash fields")
        old_view, new_view = (read(checked(row["image_evidence"])) for row in (earlier, current))
        rows = check_native_rasters(old_view, new_view)
        verified_open = b["after_close"]
        need(verified_open["after_app_relay_blender_exit"] and read(checked(verified_open["actual_open"]["receipt"]))["status"] == "pass"
             and verified_open["actual_publish_count"] == 2 and not read(checked(a["persistence"]))["actual_public_resources"],
             "A returned candidate image link did not survive actual owned process cleanup")
        proof[task] = {"baseline": a["direct"], "candidate": b["actual"], "original_typed_pngs_byte_exact": True,
                       "native_original_decode_equal": rows, "normalized_clocks_and_source_metadata": ignored,
                       "actual_candidate_link_open_after_shutdown": verified_open}
    old_tokens = [row for row in read(first_exact)["opened"] if row["syntax"] == "product_exact"]
    need(len(old_tokens) == 2 and all(not row["bytesMatch"] for row in old_tokens), "Initial installed-parser failure changed")
    for task, file in actual_exact.items():
        fixed = read(file)
        tokens = {row["role"]: row for row in fixed["opened"] if row["syntax"] == "product_exact"}
        links = proof[task]["actual_candidate_link_open_after_shutdown"]["images"]
        need(fixed["status"] == "pass_installed_client_local_path_and_file_open"
             and set(tokens) == set(links)
             and all(tokens[role]["local"] and tokens[role]["bytesMatch"] and tokens[role]["markdown"] == item["markdown"]
                     and Path(tokens[role]["resolved"]).resolve(strict=True) == Path(item["path"]).resolve(strict=True)
                     for role, item in links.items()), "Exact emitted Markdown did not resolve to both real current originals")
        proof[task]["desktop_actual_emitted_links"] = pin(file)
    need(proposal["both_real_sources_still_open"] and set(proposal["cases"]) == {"photos", "mixed", "missing", "invalid"}
         and all(row["status"] == "pass" for row in proposal["cases"].values()), "Missing/reuse/source control was not qualified")
    record = {"status": "pass", "models": 0, "baseline": pin(baseline), "candidate": pin(candidate),
              "product": proposal["product"], "original_normal_transport_and_actual_user_path_open_verified": True,
              "cases": proof, "rubric": pin(rubric), "intake": pin(ROOT / "intake/PLAN.json"),
              "candidate_source": pin(candidate_source), "desktop_path_proof": pin(desktop),
              "desktop_rejected_initial_links": pin(first_exact),
              "independent_candidate": pin(independent), "independent_original": pin(original)}
    put(output, record)
    return record


def formal(generation, gate_file):
    gate = read(gate_file)
    need(gate["status"] == "pass" and gate["models"] == 0
         and gate["original_normal_transport_and_actual_user_path_open_verified"]
         and set(gate["cases"]) == set(driver.CASES) and checked(gate["intake"]) == ROOT / "intake/PLAN.json",
         "Actual local recipient link must pass before any Pro prompt")
    plan = read(checked(gate["intake"]))
    counter_file = checked(plan["counter_gate"])
    signed = read(counter_file)
    need(signed["status"] == "pass" and
         checked(signed["counter"]) == driver.r1.HERE / "counter054_r1.py" and
         checked(signed["relay"]) == driver.r1.HERE / "relay054_r1.py", "Original wall clock and combined cap not sealed")
    evidence = {key: pin(checked(plan[key])) for key in ("actual_original_geometry", "original_geometry_inputs", "original_source_register")}
    gate_pins = {key: pin(checked(gate[key])) for key in ("candidate_source", "desktop_path_proof", "desktop_rejected_initial_links",
                 "independent_candidate", "independent_original")}
    gate_pins["desktop_exact_link_proofs"] = {task: pin(checked(gate["cases"][task]["desktop_actual_emitted_links"]))
                                                    for task in driver.CASES}
    candidate = gate["product"]["product"]
    need(candidate["commit"] == CANDIDATE and candidate["identity"]["source_sha256"] == SOURCE
         and gate["rubric"]["sha256"] == SCORE_SHA, "Formal source identity or rubric not frozen")
    folder = ROOT / "formal" / generation
    folder.mkdir(parents=True, exist_ok=False)
    claim = {"intake": gate["intake"], "rubric": pin(checked(gate["rubric"])), "engineering": pin(gate_file),
             "private_evidence": evidence, "independent_preflight": gate_pins, "product": gate["product"], "order": driver.ORDER,
             "claimed_ns": driver.now(), "counter": pin(counter_file), "runner": pin(Path(__file__))}
    with (folder.parent / "FORMAL_CLAIM.json").open("x", encoding="utf8") as out:
        json.dump(claim, out, ensure_ascii=False, indent=2)
    put(folder / "EXCLUSIVE_CLAIM.json", claim)
    finished = {}
    for name, task in driver.ORDER:
        leaf = folder / name
        direct = checked(gate["cases"][task]["candidate"]).parent
        with patch.object(scene, "owned", configured_owned(scene.owned)):
            result = app.case(leaf, "B", gate["product"], task, prompt=app.PROMPTS[task], direct_leaf=direct)
        finished[name] = pin(leaf / "RESULT.json")
        if not previous.safe(result) or result.get("counter_observer_failure") or result["observed_turn_submissions"] != 1:
            break
    complete = len(finished) == len(driver.ORDER)
    put(folder / "RESULT.json", {"complete": complete, "order": driver.ORDER, "cells": finished, "no_replacement": True})
    return complete


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("gate", "formal"))
    cli.add_argument("--generation")
    cli.add_argument("--baseline", type=Path)
    cli.add_argument("--candidate", type=Path)
    cli.add_argument("--rubric", type=Path)
    cli.add_argument("--gate", type=Path, default=FROZEN_OUT)
    opts = cli.parse_args()
    driver.prepare()
    if opts.mode == "gate":
        need(opts.baseline and opts.candidate and opts.rubric, "Specify actual engineering and independent scorer inputs")
        preflight_gate(opts.baseline, opts.candidate, opts.gate, opts.rubric)
        return True
    need(opts.generation and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", opts.generation), "Invalid new formal generation")
    return formal(opts.generation, opts.gate)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)

