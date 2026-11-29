"""Analyze real model receipt times separately from the blind judgment."""
from __future__ import annotations

import argparse
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path

from admit018 import case_roles
from setup018 import EYE_TOOL, RUNTIME, check, pin, read, save

# The claimed distinction needs facts for what changed and a comparison
# against the plausible alternate layer; unknown needs the bound visibility call.
REQUIRED = {
    "geometry": {"surface", "normals"},
    "normals": {"surface", "normals"},
    "light": {"surface", "normals", "lighting"},
    "normal": {"appearance", "surface", "normals"},
    "mixed": {"surface", "normals"},
    "hidden": {"surface"},
}


def observed(call):
    item = call["item"]
    response = item.get("result") or {}
    chunks = response.get("content") or []
    bodies, pictures = [], []
    for block in chunks:
        if block.get("type") == "text":
            bodies.append(block["text"])
        if block.get("type") == "image":
            data = b64decode(block["data"], validate=True)
            pictures.append({"sha256": sha256(data).hexdigest(), "bytes": len(data), "type":block.get("mimeType")})
    observed = {"tool":item["tool"],"server":item["server"],"id":item["id"],"status":item["status"],
                "args":item["arguments"],"first_attempt_ns":call["begin_ns"],"reply_visible_ns":call["closed_ns"],
                "text_bytes":sum(len(t.encode("utf8")) for t in bodies),"images":pictures,
                "facts":[],"error":item.get("error")}
    if item["tool"] != EYE_TOOL:
        return observed
    for body in bodies:
        try:
            value = json.loads(body)
        except json.JSONDecodeError:
            continue
        if value.get("status") == "organized_observation":
            observed["facts"] += value["sections"]
        elif value.get("status") in ("observation","snapshot_detail"):
            observed["facts"].append({k:value[k] for k in ("evidence","evidence_ref","facts")})
    return observed


def subtract_usage(before, after):
    if after is None:
        return None
    if before is None:
        return after
    return {key:after[key]-before.get(key,0) for key in after}


def measurements(turns, role, end):
    last_usage = None
    cumulative = set()
    rows = []
    for t in turns:
        start = t["posted_ns"]
        if start is None:
            rows.append({"not_posted":True})
            continue
        attempts = [c["at_ns"] for c in t["starts"]]
        calls = sorted((observed(c) for c in t["tools"]), key=lambda row:row["reply_visible_ns"])
        needed = start if REQUIRED[role]<=cumulative else None
        for call in calls:
            cumulative.update(val["evidence"] for val in call["facts"])
            if needed is None and REQUIRED[role]<=cumulative:
                needed = call["reply_visible_ns"]
        counts = (t["token_usage"][-1]["tokenUsage"].get("total") if t["token_usage"] else None)
        def elapsed(value):
            return None if value is None else (value-start)/1e9
        calls_by_tool = {}
        for call in calls:
            calls_by_tool[call["tool"]] = 1+calls_by_tool.get(call["tool"],0)
        rows.append({"status":t["status"],"posted_ns":start,"first_tool_s":elapsed(min(attempts) if attempts else None),
                     "first_completed_scene_read_s":elapsed(calls[0]["reply_visible_ns"]) if calls else None,
                     "required_evidence_all_present_s":elapsed(needed),"final_s":elapsed(t["final_ns"]),
                     "terminal_s":elapsed(t["turn_terminal_ns"]),"controller_end_s":elapsed(t["controller_end_ns"]),
                     "teardown_s":elapsed(end),"actual_tool_attempts":len(attempts),"actual_tool_replies":len(calls),
                     "calls_by_tool":calls_by_tool,"text_bytes":sum(c["text_bytes"] for c in calls),
                     "png_count":sum(len(c["images"]) for c in calls),
                     "png_bytes":sum(pic["bytes"] for c in calls for pic in c["images"]),
                     "usage":subtract_usage(last_usage,counts),"cumulative_usage":counts,
                     "errors":t["errors"],"model_notifications":t["model_notifications"],"calls":calls})
        if counts is not None:
            last_usage = counts
    return rows


def collect(formal, out):
    plan = read(check(formal["plan"]))
    roles = case_roles(plan)
    source_rows = {row["id"]:row for row in plan["slots"]}
    result = []
    for slot in formal["slots"]:
        source = source_rows[slot["id"]]
        row = {**slot, "family":source["family"], "condition":roles[slot["case"]],
               "initial_question":source["goal"],"followup_question":source["other"]}
        if slot.get("receipt"):
            actual = read(check(slot["receipt"]))
            path = Path(slot["receipt"]["path"]).parent
            turns = [read(check(t)) for t in actual["turns"]]
            row.update(wall_s=(actual["ended_ns"]-actual["began_ns"])/1e9,
                       turns=measurements(turns,row["condition"],actual["ended_ns"]),
                       actual_session_budget=actual.get("budget"),teardown={"app":actual.get("app_close"),
                                                                          "gui":actual.get("gui_close")},
                       app_cpu=pin(path/"APP_CPU.json") if (path/"APP_CPU.json").is_file() else None,
                       gui_cpu=pin(path/"native/GUI_CPU.json") if (path/"native/GUI_CPU.json").is_file() else None)
        result.append(row)
    save(out,{"slots":result,"session_count":formal["first_sessions"],"purpose_switch_count":formal["followup_turns"],
              "batch_wall_s":formal["wall_ns"]/1e9,
              "payload_scope":"original App MCP text bytes and decoded PNG bytes; image tokens not separately available"})


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    cli=p.parse_args()
    collect(read(RUNTIME/"formal_001/RESULT.json"),cli.out)
