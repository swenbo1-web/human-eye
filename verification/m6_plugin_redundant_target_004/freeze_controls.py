"""Pin pre-reviewed historic misplacements and the five planned boundary controls."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("entry_evidence_support",
    HERE.parent / "m6_plugin_nearest_entry_002/prepare.py")
support = importlib.util.module_from_spec(spec)
spec.loader.exec_module(support)
pin, checked, read, require, save, git = (support.pin, support.checked, support.read,
                                         support.require, support.save, support.git)
RUNS = Path("D:/HumanEye/runs")
RAW = RUNS / "M6-PLUGIN-REDUNDANT-TARGET-004"
CONTRACT = "6f6a26f2dfaf8453f9b879cceb90772c0d2e4969"
BASE = "528ba16648855b9b04aa6cce124eafd670dd6eed"
INSTALL = RUNS / "M6-PLUGIN-NEAREST-ENTRY-002/candidate/PINS.json"
REVIEW = "verification/m6_plugin_nearest_guidance_003_review/RESULTS.json"
OBSERVE = "human_eye_scene_observe"


def class_of(query):
    suspect, explicit = query["focal_id"], query.get("objects", [])
    if isinstance(suspect, str) and explicit == [{"name": suspect}]:
        return "same_explicit_name"
    if explicit:
        return "id_and_separate_name"
    if isinstance(suspect, dict):
        return "nested_object"
    return "nested_id_only" if re.fullmatch(r"blender:[0-9a-f]{64}", suspect) else "nested_plain_name_only"


def archived_row(row):
    slot = RUNS / row["batch"] / "runtime/formal_001" / row["slot"]
    actual = []
    for path in sorted(slot.glob("scene_link_*/rpc_*/RELAY_TX.bin")):
        request = read(path)
        if request["method"] == "tools/call":
            actual.append((path, request))
    idx = row["business_call"] - 1
    model_path, model = actual[idx]
    raw_paths = {
        "model_request": model_path, "model_reply": model_path.with_name("RELAY_RX.bin"),
        "source_product_request": model_path.with_name("ORDINARY_TX.bin"),
        "source_product_reply": model_path.with_name("ORDINARY_RX.bin"),
        "relay_clock": model_path.with_name("TIMING.json"),
    }
    refs = {k: pin(v) for k, v in raw_paths.items()}
    product = read(raw_paths["source_product_request"])
    model_reply = read(raw_paths["model_reply"])
    product_reply = read(raw_paths["source_product_reply"])
    params = model["params"]
    arguments = params["arguments"]
    require(params["name"] == OBSERVE and product["params"]["name"] == OBSERVE,
            "historical selected tool differs")
    require(class_of(arguments["query"]) == row["shape"] and
            product["params"]["arguments"]["query"] == arguments["query"],
            "archived original wrong-position shape changed")
    require(model_reply["result"]["isError"] is True and product_reply["result"]["isError"] is True,
            "historical rejects incomplete")
    require(model["id"] == model_reply["id"] and product["id"] == product_reply["id"],
            "request and response IDs do not correspond")
    arrival = read(raw_paths["relay_clock"])["monotonic_received_ns"]
    observed_order = sorted((read(p.with_name("TIMING.json"))["monotonic_received_ns"], p)
                            for p, _ in actual)
    return {**row, "case_id": f'{row["batch"]}/{row["slot"]}/{idx + 1}',
            "tool": OBSERVE, "arguments": arguments,
            "historic_product_arguments": product["params"]["arguments"],
            "historic_model_relay_received_ns": arrival,
            "historic_actual_arrival_ordinal": next(i for i,(t,p) in enumerate(observed_order,1) if p == model_path),
            "refs": refs, "expected": "unchanged request to stock validator, unchanged error and no geometry read"}


def minimal():
    target = "Asha_886"
    legal = {"session_id": "004-controls-original-session", "include_image": False,
             "query": {"mode": "surface_nearest", "objects": [{"name": target}]}}
    duplicate = {**legal, "query": {**legal["query"], "focal_id": target}}
    entries = [
        ("different_names", OBSERVE, {**duplicate, "query": {**duplicate["query"], "focal_id": "Liri_421"}}, "reject"),
        ("already_legal", OBSERVE, legal, "stock nearest"),
        ("missing_required_session", OBSERVE, {k:v for k,v in duplicate.items() if k != "session_id"}, "reject"),
        ("unexpected_query_field", OBSERVE, {**duplicate, "query": {**duplicate["query"], "unexpected": True}}, "reject"),
        ("different_tool_same_payload", "human_eye_connection_status", duplicate, "stock rejection"),
    ]
    return [{"case_id": name, "tool": tool, "arguments": args, "expected": goal}
            for name, tool, args, goal in entries]


def freeze():
    require(git("rev-parse","HEAD").decode().strip() == BASE, "wrong implementation base")
    agreed = git("show", f"{CONTRACT}:{REVIEW}")
    rows = json.loads(agreed)["previous_errors"]
    scoped = [row for row in rows if row["shape"] != "same_explicit_name"]
    require(len(rows) == 17 and len(scoped) == 13, "pre-reviewed control denominator changed")
    data = [archived_row(row) for row in scoped]
    require(len({r["case_id"] for r in data}) == 13 and all(r["historic_actual_arrival_ordinal"] == r["business_call"]
                                                               for r in data), "archive slot order or identity differs")
    return save(RAW / "CONTROLS.json", {
        "cycle_id": RAW.name, "base": BASE, "contract": CONTRACT, "review_git_path": REVIEW,
        "accepted_installation": pin(INSTALL), "freeze_source": pin(__file__),
        "historical": data, "minimal": minimal(), "historical_replay_input_layer": "exact client-side model relay arguments",
        "expected_edits_in_controls": 0, "model_sessions": 0,
    })


if __name__ == "__main__":
    print(freeze())
