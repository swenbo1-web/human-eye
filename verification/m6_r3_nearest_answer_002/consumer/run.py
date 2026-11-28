"""Execute the frozen eight real Pro conversations on private Blender and ordinary MCP."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import secrets
import sys
import traceback

from app import App, CLI, DENY_FEATURES, EFFORT, HERE, MODEL, NOW, RAW, ROOT, TOOL_CAP, TURN_SECONDS
from app import check, json_bytes, module, need, pin, read, save
from relay import TOOLS
from blind import collect

CYCLE = "M6-R3-NEAREST-ANSWER-002"
STUDY = ROOT / "STUDY_PLAN.json"
STUDY_SHA = "f9ee0971160e81ea6b703e790fe2715328f2c8387327ee953f9208677033cee5"
GATE = ROOT / "LIVE_GATE.json"
A = ROOT.parent / "M6-049-R3-FINAL-REPLACEMENT/candidate/PINS.json"
B = ROOT / "candidate/PINS.json"
PREVIOUS_LIVE = ROOT.parent / "M6-R3-PAIR-PARALLEL-001/serial/PLAN_02.json"
PREVIOUS_GUI = ROOT.parent / "M6-041-KERNEL-HOOK/s1/s1.py"
QUALIFIED_PRO = RAW / "preflight_003/RESULT.json"
CATALOG_SMOKE = RAW / "catalog_only_003"
WEAK_EXTERNAL_FAILURES = ("rate limit", "usage limit", "quota", "not supported", "model unavailable",
                          "not available on your plan", "authentication", "invalid model")


def validate_gate():
    frozen = read(STUDY)
    need(pin(STUDY)["sha256"] == STUDY_SHA and frozen["cycle_id"] == CYCLE, "different study plan")
    pass_doc = read(GATE)
    need(pass_doc["status"] == "pass" and pass_doc["allow_confirmed_eight_Pro_consumers"] is True,
         "ordinary live gate did not pass; no Pro invocation")
    need(pin(check(pass_doc["study_plan"]))["sha256"] == STUDY_SHA, "gate uses another study")
    need(check(pass_doc["candidate_pins"]).resolve() == B.resolve(), "gate uses another candidate")
    need(pass_doc["candidate_source_sha256"] == read(B)["arm"]["source_sha256"], "gate source differs")
    for k in ("pre_timing_freeze", "quality_controls"):
        check(pass_doc[k])
    trial = read(QUALIFIED_PRO)
    check(trial["cli"])
    need(trial["status"] == "pass" and trial["requested_model"] == MODEL and trial["effort"] == EFFORT
         and trial["tool_limit_per_session"] == TOOL_CAP and trial["session_budget_seconds"] == TURN_SECONDS,
         "app-server local model preflight not current")
    expected = [("G508", "A"), ("G508", "B"), ("B02", "B"), ("B02", "A"),
                ("D48", "B"), ("D48", "A"), ("G508", "A"), ("G508", "B")]
    tasks = frozen["consumer"]["slots"]
    need([(row["family"], row["arm"]) for row in tasks] == expected and
         [row["neutral_slot"] for row in tasks] == [f"s{i:02d}" for i in range(1, 9)], "slot order changed")
    need(all(bool(row["followup_after_real_first_final"]) == (row["pair"] == 4) for row in tasks), "follow-up order")
    return frozen, tasks


def installed(path):
    p = read(path)
    arm = dict(p["arm"])
    arm.setdefault("binding", p.get("binding"))
    binding = read(check(arm["binding"]))
    sources = binding["source_files"]
    arm.setdefault("source_file_count", len(sources))
    need(arm["source_file_count"] == len(sources), "runtime identity count")
    for row in sources:
        full = Path(arm["site_packages"]) / row["path"]
        need(pin(full)["sha256"] == row["sha256"], "runtime source changed")
    need(pin(arm["command_prefix"][-1])["sha256"] == binding["launcher_sha256"], "runtime launcher changed")
    return arm


def geometry_settings():
    baseline = read(PREVIOUS_LIVE)
    prior = module("_nearest002_consumer_gui", PREVIOUS_GUI)
    gui, service = prior.api()
    gui.PRIVATE = RAW
    gui.CYCLE = service.CYCLE = CYCLE
    support = {k: pin(check(v)) for k, v in baseline["support"].items()}
    assets = {name: pin(prior.ASSETS[name]) for name in ("G508", "D48", "B02")}
    gui.ASSET_SHAS = {ref["sha256"]: k for k, ref in assets.items()}
    return prior, gui, service, assets, support


def service_link(slot, host, arm):
    relay = slot / "scene_link.json"
    config = {"schema_version": "1.0", "enabled": True, "observe_on_prompt": False,
              "project_root": arm["site_packages"], "quad_size": 128, "max_sessions": 4,
              "request_budget_s": 30.0, "expected_identity": {"source_sha256": arm["source_sha256"]},
              "blender": {"host": host.host, "port": host.port, "timeout_s": 30.0}}
    save(relay, {"slot": str(slot), "installed": arm, "service_config": config, "tool_cap": TOOL_CAP})
    (slot / "call_counter.txt").write_bytes(b"0000\n")
    return relay


def public_catalog(app, thread):
    inventory = app.request("mcpServerStatus/list", {"threadId": thread, "detail": "toolsAndAuthOnly"},
                            timeout_s=90)
    need(inventory["nextCursor"] is None, "MCP inventory not all read")
    rows = [x for x in inventory["data"] if x["name"] == "current_scene"]
    need(len(rows) == 1 and set(rows[0]["tools"]) == TOOLS, "unexpected model tools")
    need(all(not row["resources"] and not row["resourceTemplates"] and
             (row["name"] == "current_scene" or not row["tools"]) for row in inventory["data"]),
         "other tool or resource accessible")
    return {name: {key: item[key] for key in ("name", "description", "inputSchema")}
            for name, item in sorted(rows[0]["tools"].items())}


def validate_app_config(app, workspace):
    config = app.request("config/read", {"cwd": str(workspace), "includeLayers": False})["config"]
    need(config["model"] == MODEL and config["model_reasoning_effort"] == EFFORT, "effective model or effort differs")
    need(config.get("approval_policy") == "never" and config.get("sandbox_mode") == "read-only",
         "ordinary app sandbox differs")
    need(config.get("notify") == [] and config.get("web_search") == "disabled"
         and config.get("project_doc_max_bytes") == 0, "unexpected prompt/tool injection")
    need(all(config["features"].get(key) is False for key in DENY_FEATURES), "dangerous app feature")
    need(all(name == "current_scene" or row.get("enabled") is False
             for name, row in config["mcp_servers"].items()), "other MCP not disabled")


def turn(app, thread, prompt, slot, turn_no, deadline):
    body = {"threadId": thread, "input": [{"type": "text", "text": prompt, "text_elements": []}],
            "model": MODEL, "effort": EFFORT}
    attempt = slot / f"turn_{turn_no}"
    attempt.mkdir()
    save(attempt / "PROMPT.json", body)
    if turn_no == 1:
        save(slot / "FIRST_PROMPT_MARK.json", {"clock": "perf_counter_ns", "before_submit_ns": NOW(),
                                              "deadline_ns": deadline})
    else:
        need((slot / "turn_1/FINAL.txt").is_file(), "first final required before second prompt")
    rid, posted = app.send_request("turn/start", body)
    events, messages, tools, usage = [], [], [], []
    record = dict(status="fail", posted_ns=posted, request_id=rid, turn_id=None, final=None, final_ns=None)
    begin_by_tool = {}
    finish = None
    try:
        while finish is None:
            stamp, row = app.read_before(deadline)
            app.reject_server_request(row)
            method = row.get("method")
            p = row.get("params") or {}
            if row.get("id") == rid:
                if "error" in row:
                    raise RuntimeError(json.dumps(row["error"], ensure_ascii=False))
                record["turn_id"] = row["result"]["turn"]["id"]
                continue
            if p.get("threadId") not in (None, thread):
                raise RuntimeError("foreign thread event in isolated app-server")
            if method in ("item/started", "item/completed"):
                item = p["item"]
                item_type = item["type"]
                if item_type in {"commandExecution", "fileChange", "webSearch", "collabAgentToolCall", "imageView",
                                 "dynamicToolCall"}:
                    raise RuntimeError("unexpected tool item " + item_type)
                if item_type == "mcpToolCall":
                    need(item["server"] == "current_scene" and item["tool"] in TOOLS, "out-of-scope tool")
                    if method == "item/started":
                        begin_by_tool[item["id"]] = stamp
                    else:
                        tools.append(dict(item=item, begin_ns=begin_by_tool.get(item["id"]), closed_ns=stamp))
                if item_type == "agentMessage" and method == "item/completed":
                    messages.append((stamp, item))
            if method == "thread/tokenUsage/updated":
                usage.append({"at_ns": stamp, **p})
            if method in ("model/rerouted", "model/changed"):
                record.setdefault("model_change", []).append({"at_ns": stamp, "event": p})
            if method == "turn/completed":
                finish = p["turn"]
                record["turn_terminal_ns"] = stamp
            if method == "error":
                record.setdefault("app_errors", []).append({"at_ns": stamp, "event": p})
            if method in ("turn/started", "turn/completed", "thread/tokenUsage/updated", "item/started",
                          "item/completed", "model/rerouted", "model/changed", "error"):
                events.append({"at_ns": stamp, "row": row})
        rec_id = record["turn_id"]
        need(rec_id is not None and rec_id == finish["id"], "terminal turn does not bind submission")
        record["terminal"] = finish
        need(finish["status"] == "completed", "app turn ended " + json.dumps(finish, ensure_ascii=False))
        need(not record.get("model_change"), "actual model changed")
        explicit = [row for row in messages if row[1].get("phase") == "final_answer"]
        eligible = explicit or [row for row in messages if row[1].get("phase") is None]
        need(bool(eligible), "completed turn has no assistant final")
        stamp, final = eligible[-1]
        (attempt / "FINAL.txt").write_bytes(final["text"].encode("utf8"))
        record.update(status="pass", final={"artifact": pin(attempt / "FINAL.txt"), "item_id": final["id"],
                      "phase": final.get("phase")}, final_ns=stamp if explicit else record["turn_terminal_ns"])
        record["wall_ns"] = record["final_ns"] - posted
        closed_tools = [row for row in tools if row["begin_ns"] is not None and row["closed_ns"] <= record["final_ns"]]
        intervals = sorted((max(posted, row["begin_ns"]), row["closed_ns"]) for row in closed_tools)
        total, through = 0, posted
        for left, right in intervals:
            total += max(0, right - max(through, left))
            through = max(through, right)
        record["mcp_tool_wait_union_ns"] = total
        record["wall_minus_tool_wait_ns"] = record["wall_ns"] - total
        record["wall_minus_tool_wait_scope"] = "visible turn wall minus bracketed tool windows; includes model/transport, not pure inference"
    except BaseException:
        record["failure"] = traceback.format_exc()
    finally:
        record.update(tools=tools, token_usage_notifications=usage, events=events, controller_end_ns=NOW())
        save(attempt / "TURN.json", record)
    return record


def actual_relay(slot):
    links = []
    for folder in sorted(slot.glob("scene_link_*")):
        requests = [read(p) for p in sorted(folder.glob("rpc_*/TIMING.json"))]
        if any(item["method"] == "tools/call" for item in requests):
            startup = read(folder / "SPAWN.json")
            links.append(dict(relay=folder.name, startup=startup,
                  source_config=pin(folder / "service.json"), business=[
                     row for row in requests if row["method"] == "tools/call"],
                  close=read(folder / "CLOSE.json") if (folder / "CLOSE.json").is_file() else None))
    return links


def cell(task, output, assets, support, apis, expected_catalog, install):
    prior, gui, service = apis
    folder = output / task["neutral_slot"]
    folder.mkdir()
    work = folder / "work"
    work.mkdir()
    receipt = dict(slot=task["neutral_slot"], pair=task["pair"], family=task["family"], status="fail",
                   turns=[], began_ns=NOW(), science_invocations=0)
    host = app = None
    result_thread = None
    before = None
    try:
        asset = task["family"]
        window = dict(cycle_id=CYCLE, status="available", token=secrets.token_hex(16))
        host = gui.Owned(folder / "native", assets[asset], support, window)
        receipt["GUI_ready_ns"] = NOW()
        before = prior.loadsnap(host, "BEFORE", folder)
        need(prior.check_input(asset, before, service), "unfrozen current scene")
        relay = service_link(folder, host, install)
        app = App(folder, work, relay)
        receipt["app_initialize"] = app.launch()
        validate_app_config(app, work)
        opened = app.request("thread/start", {"model": MODEL, "modelProvider": "nearest_study_chatgpt",
                             "approvalPolicy": "never", "sandbox": "read-only", "cwd": str(work),
                             "ephemeral": True, "allowProviderModelFallback": False, "experimentalRawEvents": False},
                             timeout_s=90)
        save(folder / "THREAD_START.json", opened)
        need(opened["model"] == MODEL and opened["reasoningEffort"] == EFFORT
             and opened["modelProvider"] == "nearest_study_chatgpt", "thread model scope differs")
        need(opened["thread"]["ephemeral"] is True and not opened["thread"]["turns"]
             and not opened["instructionSources"], "fresh ephemeral/no prior instruction source required")
        result_thread = opened["thread"]["id"]
        catalog = public_catalog(app, result_thread)
        save(folder / "VISIBLE_CATALOG.json", catalog)
        if expected_catalog is not None:
            need(catalog == expected_catalog, "model-facing catalog/schema differs across slots")
        receipt["catalog"] = pin(folder / "VISIBLE_CATALOG.json")
        receipt["ready_ns"] = NOW()
        budget = NOW() + TURN_SECONDS * 1_000_000_000
        receipt["science_invocations"] += 1
        initial = turn(app, result_thread, task["initial_prompt"], folder, 1, budget)
        receipt["turns"].append(initial)
        if initial["status"] == "pass" and task["followup_after_real_first_final"]:
            receipt["science_invocations"] += 1
            followup = turn(app, result_thread, task["followup_after_real_first_final"], folder, 2, budget)
            receipt["turns"].append(followup)
        receipt["status"] = "pass" if all(row["status"] == "pass" for row in receipt["turns"]) else "fail"
        if receipt["status"] == "pass":
            progress = receipt["turns"]
            receipt["user_first_ns"] = progress[0]["wall_ns"]
            receipt["full_original_ns"] = progress[-1]["final_ns"] - progress[0]["posted_ns"]
            receipt["between_turn_driver_ns"] = ([progress[1]["posted_ns"] - progress[0]["final_ns"]]
                                                  if len(progress) == 2 else [])
            receipt["full_minus_driver_gap_ns"] = sum(row["wall_ns"] for row in progress)
        else:
            errors = " ".join(row.get("failure", "") for row in receipt["turns"])
            receipt["plausible_provider_unavailable"] = any(key in errors.lower() for key in WEAK_EXTERNAL_FAILURES)
    except BaseException:
        receipt["failure"] = traceback.format_exc()
    finally:
        if app is not None:
            try:
                receipt["app_closed"] = app.close()
                links = actual_relay(folder)
                receipt["business_relay_links"] = links
                receipt["same_service_across_all_tools"] = len(links) == 1 if links else None
                if receipt["status"] == "pass":
                    need(not receipt["app_closed"]["forced"] and not receipt["app_closed"]["pids"],
                         "application Job not clean")
                    need(len(links) <= 1, "service changed during the same conversation")
            except BaseException:
                receipt["status"] = "fail"
                receipt["close_failure"] = traceback.format_exc()
        if host is not None:
            try:
                after = prior.loadsnap(host, "AFTER", folder)
                receipt["geometry_unchanged"] = before is not None and prior.geokey(before) == prior.geokey(after)
            except BaseException:
                receipt["snapshot_failure"] = traceback.format_exc()
            finally:
                try:
                    receipt["GUI_closed"] = host.close()
                    if receipt["status"] == "pass":
                        need(receipt.get("geometry_unchanged") and receipt["GUI_closed"]["status"] == "pass"
                             and receipt["GUI_closed"]["forced"] is None, "scene/lifecycle validation failed")
                except BaseException:
                    receipt["status"] = "fail"
                    receipt["GUI_close_failure"] = traceback.format_exc()
        receipt.update(thread_id=result_thread, ended_ns=NOW())
        save(folder / "RESULT.json", receipt)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("attempt", type=Path)
    args = parser.parse_args()
    out = args.attempt.resolve()
    need(out.parent == RAW.resolve(), "attempt must be in the owned consumer root")
    plan, tasks = validate_gate()
    prior, gui, svc, assets, support = geometry_settings()
    for name, ref in assets.items():
        need(ref["sha256"] == plan["ordinary"]["families"][name]["asset_sha256"], "asset signature changed")
    arms = {"A": installed(A), "B": installed(B)}
    out.mkdir()
    save(out / "FREEZE.json", {"entry": "actual private GUI + ordinary stage stdio through matched tool filter",
         "study": pin(STUDY), "ordinary_gate": pin(GATE), "CLI": pin(CLI), "model": MODEL, "effort": EFFORT,
         "tool_limit": TOOL_CAP, "session_seconds": TURN_SECONDS, "Pro_preflight": pin(QUALIFIED_PRO),
         "arms": {"A": pin(A), "B": pin(B)}, "assets": assets, "support": support,
         "sources": [pin(p) for p in (HERE / "app.py", HERE / "relay.py", HERE / "blind.py", Path(__file__))]})
    slots = []
    need(read(CATALOG_SMOKE / "RESULT.json")["status"] == "pass", "symmetric real stdio catalog not validated")
    catalog = read(CATALOG_SMOKE / "COMMON_CATALOG.json")
    for task in tasks:
        row = cell(task, out, assets, support, (prior, gui, svc), catalog, arms[task["arm"]])
        slots.append({"slot": task["neutral_slot"], "status": row["status"], "turn_requests": row["science_invocations"],
                      "result": pin(out / task["neutral_slot"] / "RESULT.json")})
        print(slots[-1], flush=True)
        if catalog is None and "catalog" in row:
            catalog = read(check(row["catalog"]))
        if row.get("plausible_provider_unavailable") or ("failure" in row and not row["science_invocations"]):
            break
    used = {row["slot"] for row in slots}
    remaining = [row["neutral_slot"] for row in tasks if row["neutral_slot"] not in used]
    blind_index = collect(out, slots, remaining)
    save(out / "SEALED_ANSWERS.json", {"blind_index": blind_index, "status": "all_slots_recorded" if not remaining else "partial_with_blocker",
         "slots": slots, "unrun": remaining, "scores_accessed": False, "confidence": "descriptive frozen four-pair study",
         "fee_scope": "ChatGPT Pro only; per-request dollar charge unreported by app-server"})


if __name__ == "__main__":
    main()

