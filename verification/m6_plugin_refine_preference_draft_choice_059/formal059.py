"""Bind ordinary source egress and run both frozen preferences in order, if approved."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
from unittest.mock import patch

import candidate059 as candidate
import run059 as run
from gate055 import stable_body

ROOT, app, scene, previous = run.ROOT, run.app, run.scene, run.previous
need, read, checked, pin, put = run.need, run.read, run.checked, run.pin, run.put
GATE = ROOT / "preflight/FORMAL_GATE_001.json"
BASELINE = ROOT / "preflight/base_recovery_001/RESULT.json"
CANDIDATE = ROOT / "preflight/candidate_001/RESULT.json"
PRODUCT_COMMIT = "1e0ecce5604be8af1b61c3426a8c66f1be8a370a"
SOURCE = "29757569e15d910fae4ce1b6af8ac92e124349b620c4a0bdcfd8008a9dd6fdac"
TRUTH = "4483d24cbc684db14bc75ea4c060803f92bef420b95ef8e8cfa73155dd95be29"
RUBRIC = "f17e097878b874078c988d3fc84b14cf5122b626c17235afc8a1b23bbdeb55ed"


def proof_for(case):
    path = checked(case)
    x = read(path)
    need(previous.safe(x) and x["native_unchanged"] and x["observed_turn_submissions"] == 0
         and x["direct_wire"]["native"]["owned_exit_receipts"]["all_owned_closed"], "Actual App independent control did not close")
    return x


def compare_catalog(a, b):
    tables = [read(checked(x["opened"]["catalog"]))[run.SERVER] for x in (a, b)]
    orig, newer = tables
    need(set(orig) == set(newer) == previous.ALLOW
         and all(orig[name] == newer[name] for name in orig if name != run.TOOL), "An unrelated ordinary tool changed")
    refs, desc, choices = [], [], []
    for table in tables:
        item = table[run.TOOL]
        fields = item["inputSchema"]["properties"]
        refs.append(fields["reference_ref"].pop("const"))
        desc.append({"tool": item.pop("description"), "field": fields["measurement_detail"].pop("description")})
        choices.append(fields["measurement_detail"].pop("enum"))
    need(orig == newer and choices[1] == choices[0] + ["sections"] and
         "measurement_detail=sections" in desc[1]["tool"] and "nasal-half maxima" in desc[1]["field"],
         "Live App changed schema outside one opt-in or omitted its guidance")
    return {"exact_other_fields": True, "reference_refs": refs, "descriptions": desc, "options": choices}


def readable(x, label):
    receipt = read(checked(x["actual_reads"][label]["artifact"]))
    return receipt, previous.body(receipt["reply"])


def native_body(body, ref=None):
    if "bilateral_change" in body:
        body["bilateral_change"].pop("point_detail_format_wall_ns", None)
    if "opposite_eye_comparison" in body:
        body["opposite_eye_comparison"]["work"].pop("nasal_half_wall_ns", None)
    return stable_body(body, [], "case", ref)


def base_non_opt_in(a, b, fields):
    proof = {}
    for tag in ("current_section", "paired_summary", "paired_point_grid"):
        first, left = readable(a, tag)
        second, right = readable(b, tag)
        for x, ref in zip((first, second), fields["reference_refs"], strict=True):
            need(x["arguments"]["reference_ref"] == ref, "Actual old metric escaped opaque registration")
        need(native_body(left, fields["reference_refs"][0]) == native_body(right, fields["reference_refs"][1]),
             "One original 057/058 path changed after optional sections")
        proof[tag] = {"A": a["actual_reads"][tag]["artifact"], "B": b["actual_reads"][tag]["artifact"], "same": True}
    first, visible = readable(b, "sections")
    second, default = readable(b, "paired_summary")
    expanded, base = [body["bilateral_change"] for body in (visible, default)]
    section = expanded.pop("section_comparison")
    work = expanded["work"]
    unchanged = base["work"]
    need(all(work[name] == unchanged[name] + section["work"][name] for name in unchanged)
         and expanded["source_work"]["current_native_scene_captures"] == base["source_work"]["current_native_scene_captures"] == 1
         and expanded["source_work"]["before_native_scene_captures"] == base["source_work"]["before_native_scene_captures"] == 0,
         "Optional sections changed current/before capture or actual common work")
    expanded["work"] = unchanged
    need(native_body(visible) == native_body(default), "Explicit section changed old core reply outside its attached payload and work")
    proof["actual_increment"] = {"text_bytes": len(first["reply"]["content"][0]["text"].encode("utf8")) -
                                              len(second["reply"]["content"][0]["text"].encode("utf8")),
                                 "ordinary_explicit_ns": first["end_ns"]-first["begin_ns"],
                                 "ordinary_default_ns": second["end_ns"]-second["begin_ns"],
                                 "opt_in_native_work": section["work"], "default_work": unchanged, "explicit_work": work}
    return proof


def gate(independent):
    a, b = map(read, (BASELINE, CANDIDATE))
    truth = candidate.TRUTH
    rubric = ROOT / "audit/FROZEN_059_RUBRIC.json"
    prev_audit = ROOT / "audit/BASELINE_059_INDEPENDENT_001.json"
    package = ROOT / "candidate_B/PRODUCT.json"
    exported, scoring, private = map(read, (package, rubric, independent))
    need(a["status"] == b["status"] == private["status"] == "pass" and a["models"] == b["models"] == 0
         and not a["supports_both_same_frame_section_maxima"]
         and exported["commit"] == PRODUCT_COMMIT and exported["product"]["identity"]["source_sha256"] == SOURCE
         and exported["product"] == b["product"]["product"] and checked(exported["archive"]).is_file()
         and pin(truth)["sha256"] == TRUTH and pin(rubric)["sha256"] == RUBRIC
         and all(prompt in json.dumps(scoring, ensure_ascii=False) for prompt in run.PROMPTS.values()),
         "Actual fixed source, engineering or independent measurements not qualified")
    need(set(b["cases"]) == set(candidate.CASES), "Incomplete ordinary control denominator")
    initial = proof_for(a["actual"])
    resolved = {}
    for name, case in b["cases"].items():
        need(case["status"] == "pass", "Ordinary fixed control failed")
        resolved[name] = proof_for(case["actual"])
    new = resolved["paired"]
    app_parity = compare_catalog(initial, new)
    unchanged = base_non_opt_in(initial, new, app_parity)
    files = b["cases"]["photo_regression"]["literal_056_links_reopened"]
    old_photos = run.earlier.earlier.ARCHIVE056 / "preflight/candidate_002/photos/CANDIDATE_PERSISTENCE.json"
    archived = read(old_photos)["images"]
    need(files["status"] == "pass" and files["after_app_relay_blender_exit"]
         and set(files["images"]) == set(archived) and
         all(files["images"][role]["sha256"] == archived[role]["sha256"] for role in archived),
         "Actual 056 source current PNGs changed")
    pins = {"A": pin(BASELINE), "B": pin(CANDIDATE), "rubric": pin(rubric), "native_truth": pin(truth),
            "independent_new": pin(independent), "independent_baseline": pin(prev_audit),
            "source_product": pin(package), "input_plan": pin(ROOT/"intake/PLAN.json"),
            "unchanged_056_current_links": pin(old_photos)}
    put(GATE, {"status": "pass", "models": 0, "product": b["product"], "ordinary_direct": b["cases"]["paired"]["actual"],
               "app_catalog": app_parity, "legacy_regressions": unchanged, "pins": pins})


def formal(generation):
    permit = read(GATE)
    source = permit["product"]["product"]
    need(permit["status"] == "pass" and permit["models"] == 0 and source["commit"] == PRODUCT_COMMIT
         and source["identity"]["source_sha256"] == SOURCE, "No verified ordinary two-draft result")
    inputs = {name: pin(checked(row)) for name, row in permit["pins"].items()}
    counter = checked(read(checked(inputs["input_plan"]))["counter"])
    ordinary_meter = read(counter)
    need(ordinary_meter["status"] == "pass" and checked(ordinary_meter["counter"]) == run.r1.HERE / "counter054_r1.py"
         and checked(ordinary_meter["relay"]) == run.r1.HERE / "relay054_r1.py", "Same real cap/deadline not in use")
    out = ROOT / "formal" / generation
    out.mkdir(parents=True, exist_ok=False)
    claim = {"gate": pin(GATE), "inputs": inputs, "order": run.ORDER, "runner": pin(Path(__file__)),
             "counter": pin(counter), "claimed_ns": run.now(), "once_per_slot": True}
    with (out.parent/"FORMAL_CLAIM.json").open("x", encoding="utf8") as handle:
        json.dump(claim, handle, ensure_ascii=False, indent=2)
    put(out/"EXCLUSIVE_CLAIM.json", claim)
    results = {}
    direct = checked(permit["ordinary_direct"]).parent
    pairing = {"paired": ("balanced", "light", True, ())}
    for slot in run.ORDER:
        leaf = out / slot
        with (patch.object(app, "CONTROLS", pairing), patch.object(scene, "owned", candidate.mounted(scene.owned))):
            result = app.case(leaf, "B", permit["product"], "paired", prompt=run.PROMPTS[slot], direct_leaf=direct)
        results[slot] = pin(leaf/"RESULT.json")
        if not previous.safe(result) or result.get("counter_observer_failure") or result["observed_turn_submissions"] != 1:
            break
    full = len(results) == len(run.ORDER)
    put(out/"RESULT.json", {"order": run.ORDER, "complete": full, "cells": results, "no_replacement": True})
    return full


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("gate", "formal"))
    cli.add_argument("--generation")
    cli.add_argument("--independent", type=Path)
    opts = cli.parse_args()
    run.prepare()
    if opts.mode == "gate":
        need(opts.independent is not None, "Missing independent engineering receipt")
        gate(opts.independent)
        return True
    need(opts.generation and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", opts.generation), "Invalid new formal generation")
    return formal(opts.generation)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)

