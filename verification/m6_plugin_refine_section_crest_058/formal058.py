"""Seal qualified crest/legacy evidence and run the fixed natural A then B question."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
from unittest.mock import patch

import candidate058 as suite
import run058 as run
from gate055 import stable_body

ROOT, app, previous, scene = run.ROOT, run.app, run.previous, run.scene
need, read, checked, pin, put = run.need, run.read, run.checked, run.pin, run.put
BASELINE = ROOT / "preflight/base_001/RESULT.json"
PROPOSED = ROOT / "preflight/recovery_001/RESULT.json"
FOREGROUND = ROOT / "preflight/paired_foreground_001/RESULT.json"
GATE = ROOT / "preflight/FORMAL_GATE_001.json"
CANDIDATE = "a3e5d32f8a7038c196ceac1831bf3fa0ae393049"
SOURCE_SHA = "8126202ac78f7d8fca03d42dda45e561ba42c775b00e17a39d0e9f4536194cd8"


def body_value(record, label):
    call = read(checked(record["actual_reads"][label]["artifact"]))
    return call, previous.body(call["reply"])


def closed(proof):
    return (proof["observed_turn_submissions"] == 0 and previous.safe(proof)
            and proof["direct_wire"]["native"]["owned_exit_receipts"]["all_owned_closed"])


def catalog(first, second):
    tables = [read(checked(report["opened"]["catalog"]))[run.SERVER] for report in (first, second)]
    original, current = tables
    need(set(original) == set(current) == previous.ALLOW
         and all(original[tool] == current[tool] for tool in original if tool != run.TOOL),
         "An unrelated original tool changed")
    descriptions = []
    refs = []
    for table in tables:
        tool = table[run.TOOL]
        fields = tool["inputSchema"]["properties"]
        descriptions.append({"tool": tool.pop("description"), "profile_detail": fields["profile_detail"].pop("description")})
        refs.append(fields["reference_ref"].pop("const"))
    need(original == current and descriptions[0]["tool"] != descriptions[1]["tool"]
         and descriptions[0]["profile_detail"] != descriptions[1]["profile_detail"]
         and "nasal_half_maximum" in descriptions[1]["profile_detail"]
         and "nasal_crest" in descriptions[1]["profile_detail"],
         "Native App differences are not simply the two crest-related descriptions")
    return {"unchanged_apart_from_descriptions": True, "descriptions": descriptions, "private_scope_refs": refs}


def old_section_equal(a, b, refs):
    old_call, prior = body_value(a, "old_bilateral")
    new_call, current = body_value(b, "section")
    work = {}
    meaning = current["opposite_eye_comparison"]["section"].pop("nasal_half_meaning")
    need("nasal_half_meaning" not in prior["opposite_eye_comparison"]["section"]
         and "nasal endpoint and center" in meaning and "interior peak" in meaning,
         "New measured semantics didn't bind the residual scope")
    target = [data["opposite_eye_comparison"]["section"]["target"]["nasal_crest"] for data in (prior, current)]
    need({key: target[1][key] for key in target[0]} == target[0], "Old true interior peak or chosen native source changed")
    for key, value in zip(("A", "B"), (prior, current), strict=True):
        comparison = value["opposite_eye_comparison"]
        work[key] = comparison.pop("work")
        for side in ("reference", "target"):
            shape = comparison["section"][side]
            shape.pop("nasal_crest", None)
            shape.pop("nasal_half_maximum", None)
    for call, ref in zip((old_call, new_call), refs, strict=True):
        need(call["arguments"]["reference_ref"] == ref, "Actual ordinary request used wrong catalog reference")
    need(stable_body(prior, [], "A", refs[0]) == stable_body(current, [], "B", refs[1]),
         "Unrelated original saved section, source, or coverage fields changed")
    return {"all_other_existing_fields_match": True, "legacy_target_exact": target[0],
            "old_new_native_work": work, "new_nasal_half_meaning": meaning, "point_body_utf8_bytes": [len(x["reply"]["content"][0]["text"].encode("utf8"))
                                                                 for x in (old_call, new_call)]}


def gate():
    base, proposal, front = (read(path) for path in (BASELINE, PROPOSED, FOREGROUND))
    proof = ROOT / "audit/PREFLIGHT_058_INDEPENDENT_001.json"
    rubric = ROOT / "audit/FROZEN_058_RUBRIC.json"
    consumers = ROOT / "geometry/ARCHIVED_CONSUMERS_001.json"
    ordinary_geom = ROOT / "geometry/ORDINARY_GEOMETRY_001.json"
    original_052 = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052/ordinary/candidate_001/BALANCED_OPPOSITE_EYE.json")
    export = ROOT / "candidate_B/PRODUCT.json"
    record = read(export)
    need(base["status"] == proposal["status"] == front["status"] == "pass"
         and base["models"] == proposal["models"] == front["models"] == 0
         and read(proof)["status"] == read(consumers)["status"] == "pass"
         and pin(proof)["sha256"] == "32a3e99673dc77167d4013ba642b59d0afcad5d1e1d68be1179869ecb9bf3782"
         and read(rubric)["prompt"] == run.QUESTION
         and record["commit"] == CANDIDATE and record["product"]["identity"]["source_sha256"] == SOURCE_SHA
         and record["product"] == proposal["product"]["product"]
         and front["product"] == proposal["product"] and checked(record["archive"]).is_file()
         and pin(suite.SECTION_TRUTH)["sha256"] == suite.SECTION_TRUTH_SHA,
         "Release does not bind all ordinary/solver/private gates to the fixed cohort")
    need(set(suite.CASES) == set(proposal["cases"])
         and all(row["status"] == "pass" and closed(read(checked(row["actual"]))) for row in proposal["cases"].values())
         and closed(read(checked(base["actual"]))) and closed(read(checked(front["actual"]))),
         "A necessary exact host did not close")
    first = read(checked(base["actual"]))
    second = read(checked(proposal["cases"]["light"]["actual"]))
    catalog_receipt = catalog(first, second)
    semantic = old_section_equal(first, second, catalog_receipt["private_scope_refs"])
    balanced = read(checked(proposal["cases"]["balanced"]["actual"]))
    original_peak = read(original_052)["body"]["opposite_eye_comparison"]["section"]["target"]["nasal_crest"]
    peak = balanced["actual_reads"]["section"]["sides"]["target"]["interior_crest"]
    need({key: peak[key] for key in original_peak} == original_peak and balanced["audit_recovery"]["shared_edge"] == [27779,28111],
         "Legacy ordinary 052 same native source wasn't preserved")
    proof_inputs = {"A": pin(BASELINE), "B": pin(PROPOSED), "paired_foreground": pin(FOREGROUND), "independent": pin(proof),
                    "geometry": pin(suite.SECTION_TRUTH), "rubric": pin(rubric), "archived_consumers": pin(consumers),
                    "stage_052_same_crest_source": pin(original_052), "candidate_export": pin(export),
                    "independent_ordinary_geometry": pin(ordinary_geom),
                    "intake": pin(ROOT / "intake/PLAN.json")}
    put(GATE, {"status": "pass", "models": 0, "proof_inputs": proof_inputs, "products": {"A":base["product"], "B":proposal["product"]},
               "parity": {"A": base["actual"], "B": proposal["cases"]["light"]["actual"]},
               "semantic": semantic, "native_catalogue": catalog_receipt})


def formal(generation):
    frozen = read(GATE)
    source = frozen["products"]["B"]["product"]
    need(frozen["status"] == "pass" and frozen["models"] == 0 and source["commit"] == CANDIDATE
         and source["identity"]["source_sha256"] == SOURCE_SHA, "Engineering gate did not fix exact B")
    inputs = {name: pin(checked(flow)) for name, flow in frozen["proof_inputs"].items()}
    plan = read(checked(inputs["intake"]))
    counter = checked(plan["counter"])
    meter = read(counter)
    need(meter["status"] == "pass" and checked(meter["counter"]) == run.r1.HERE / "counter054_r1.py"
         and checked(meter["relay"]) == run.r1.HERE / "relay054_r1.py", "Original cap/deadline code changed")
    out = ROOT / "formal" / generation
    out.mkdir(parents=True, exist_ok=False)
    claim = {"gate": pin(GATE), "inputs": inputs, "order": run.ORDER, "model": previous.MODEL, "effort": previous.EFFORT,
             "counter": pin(counter), "claimed_ns": run.now(), "runner": pin(Path(__file__)), "once_per_slot": True}
    with (out.parent / "FORMAL_CLAIM.json").open("x", encoding="utf8") as handle:
        json.dump(claim, handle, ensure_ascii=False, indent=2)
    put(out / "EXCLUSIVE_CLAIM.json", claim)
    results = {}
    for name, arm in run.ORDER:
        destination = out / name
        direct = checked(frozen["parity"][arm]).parent
        with patch.object(scene, "owned", run.earlier.configured_owned(scene.owned)):
            result = app.case(destination, arm, frozen["products"][arm], "mixed", prompt=run.QUESTION, direct_leaf=direct)
        results[name] = pin(destination/"RESULT.json")
        if not previous.safe(result) or result.get("counter_observer_failure") or result["observed_turn_submissions"] != 1:
            break
    complete = len(results) == len(run.ORDER)
    put(out / "RESULT.json", {"order": run.ORDER, "complete": complete, "cells": results, "no_replacement": True})
    return complete


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("gate", "formal"))
    cli.add_argument("--generation")
    opts = cli.parse_args()
    run.prepare()
    if opts.mode == "gate":
        gate()
        return True
    need(opts.generation and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", opts.generation), "Invalid private formal generation")
    return formal(opts.generation)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)

