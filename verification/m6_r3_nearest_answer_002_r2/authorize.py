"""Gate R2 turns against real effective configuration and sealed Blender evidence."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from freeze import RAW, R1, TOOLS, file_pin, read, save, verify


def need(condition, message):
    if not condition:
        raise ValueError(message)


def config_gate():
    path = RAW / "runtime/qualification_001/RESULT.json"
    q = read(path)
    need(q["status"] == "pass" and q["model_turns"] == q["blender_started"] == 0,
         "configuration-only stage not qualified")
    need(set(q["cells"]) == {"A", "B"}, "both runtime configurations required")
    scope = read(RAW / "SCOPE.json")
    for arm, ref in q["cells"].items():
        r = read(verify(ref)["path"])
        cfg = r["effective"]
        f = cfg["features"]
        need(r["arm"] == arm and r["status"] == "pass" and not r["cleanup"]["forced"]
             and not r["cleanup"]["pids"], "wrong owned runtime")
        need(cfg["approval_policy"] == "never" and cfg["sandbox_mode"] == "read-only"
             and f["code_mode_host"] is True and f["code_mode"] is False and f["shell_tool"] is False
             and cfg["model"] == "gpt-5.6-sol" and cfg["effort"] == "medium"
             and sorted(cfg["enabled_tools"]) == list(TOOLS), "effective restrictions changed")
        need(cfg["exact_approved_tools"] == {n: "approve" for n in TOOLS}, "per-tool approvals differ")
        verify(cfg["managed_requirements"])
        need(r["links"] and all(item["identity"]["source_sha256"]
                               == scope["installation_bindings"][arm]["source_sha256"]
                               and item["identity"]["production_mode"] is True for item in r["links"]),
             "actual installed A/B identity changed")
    return file_pin(path)


def actual_fixture_body(wire):
    result = read(verify(wire)["path"])["result"]
    need(not result.get("isError"), "ordinary server returned an error")
    return next(json.loads(block["text"]) for block in result["content"]
                if block["type"] == "text" and json.loads(block["text"]).get("result_kind") == "surface_nearest")


def check_live_preflights():
    path = RAW / "runtime/preflight_001/SEALED_ANSWERS.json"
    stage = read(path)
    need(stage["qualification_pass"] and stage["unrun"] == []
         and stage["model_sessions_started"] == stage["model_turn_requests"] == 2,
         "two genuine preflight model sessions required")
    need([r["slot"] for r in stage["slots"]] == ["p01", "p02"], "preflight order changed")
    scope = read(RAW / "SCOPE.json")
    prompt = read(verify(scope["preflight_prompt"])["path"])["prompt"]
    fixture = read(R1 / "fixture/FREEZE.json")
    truth = read(verify(fixture["driver_truth"])["path"])
    expected_names = sorted(truth["nearest_all"])
    thread_ids = set()
    for arm, ref in zip(("A", "B"), stage["slots"]):
        path_cell = Path(verify(ref["result"])["path"])
        cell = read(path_cell)
        need(cell["status"] == "pass" and cell["geometry_unchanged"]
             and not cell["app_closed"]["pids"] and cell["GUI_closed"]["status"] == "pass",
             "preflight result or process closure not qualified")
        turns = cell["turns"]
        need(len(turns) == 1 and turns[0]["status"] == "pass" and cell["thread_id"]
             and cell["thread_id"] not in thread_ids, "did not use two separate preflight threads")
        thread_ids.add(cell["thread_id"])
        sent = read(path_cell.parent / "turn_1/PROMPT.json")
        need(sent["input"][0]["text"] == prompt, "received prompt differs")
        q = cell["fixture_gate"]
        need(q["status"] == "pass" and q["answer_matches_winner"] and q["answer_matches_rounded_distance"],
             "actual final answer or grounding failed")
        pin_final = turns[0]["final"]["artifact"]
        final_text = Path(verify(pin_final)["path"]).read_text(encoding="utf8")
        need(all(name in final_text for name in expected_names), "final lacks frozen exact name")
        for wire in q["actual_bound_ordinary_replies"]:
            body = actual_fixture_body(wire)
            need(body["focal"]["name"] == truth["focal"]
                 and sorted(v["name"] for v in body["nearest_objects"]) == expected_names
                 and body["status"] == "complete" and body["unit"] == "m"
                 and body["coverage"]["unresolved"] == 0
                 and body["binding"]["runtime_source_sha256"] == scope["installation_bindings"][arm]["source_sha256"]
                 and body["distance_m"].hex() == float(truth["distance_m"]).hex(),
                 "actual ordinary measurement does not match the independently frozen triangle property")
        need(q["actual_bound_ordinary_replies"], "no actual forwarded geometry")
    return file_pin(path)


def authorize(phase, relay_check):
    relay_check = relay_check.resolve(strict=True)
    need(relay_check.is_relative_to((RAW / "relay_check").resolve()), "wrong independent relay check")
    need(read(relay_check)["status"] == "pass", "real original private relay did not qualify")
    gate = {"status": "pass", "phase": phase, "scope": file_pin(RAW / "SCOPE.json"),
            "qualification": config_gate(), "relay_check": file_pin(relay_check)}
    if phase == "formal":
        gate["preflight"] = check_live_preflights()
    name = "PRE_FLIGHT_RUN_GATE.json" if phase == "preflight" else "FORMAL_RUN_GATE.json"
    return save(RAW / name, gate)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("preflight", "formal"))
    parser.add_argument("relay_check", type=Path)
    args = parser.parse_args()
    print(authorize(args.phase, args.relay_check))

