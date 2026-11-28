"""R1 execution while retaining the 002 app client, installations and relay."""
from __future__ import annotations

import argparse
from decimal import Decimal
import json
from pathlib import Path
import re
import secrets
import sys
import traceback
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
OLD = HERE.parents[1] / "m6_r3_nearest_answer_002/consumer"
sys.path.insert(0, str(OLD))
import app as old_app
import run as previous
from app import CLI, EFFORT, MODEL, NOW, TOOL_CAP, TURN_SECONDS, check, need, pin, read, save
from blind import collect
from relay import OBSERVE, TOOLS, tool_result

CYCLE = "M6-R3-NEAREST-ANSWER-002-R1"
ROOT = Path("D:/HumanEye/runs") / CYCLE
RAW = ROOT / "runtime"
SCOPE = ROOT / "SCOPE.json"
FIXTURE = ROOT / "fixture/PREFLIGHT_FIXTURE.json"
ARM_SHA = {
    "A": "7075c79b8aff6821e3cb37882b7123be2728cbf38972f34b93e05ef8afa8e50c",
    "B": "3cbff5e191efcd7ef58c9e154afd2780e64615f2e2637c25075b4d8dd8473be6",
}
PRECHECK = RAW / "qualification_002/RESULT.json"
PREFLIGHT = RAW / "preflight_001/SEALED_ANSWERS.json"
PREFLIGHT_ORDER = ("p01", "p02")
original_settings = old_app.frozen_settings


def child_settings(workspace, relay_config=None):
    """Exactly one child invocation setting; retain the original relay."""
    cfg = original_settings(workspace, relay_config)
    need(cfg["features.code_mode_host"] is False and cfg["features.code_mode"] is False,
         "unexpected original isolation settings")
    return {**cfg, "features.code_mode_host": True}


old_app.frozen_settings = child_settings


class CapturedStderr:
    def __init__(self, stream, diagnostics):
        self.stream, self.diagnostics = stream, diagnostics

    def readline(self):
        line = self.stream.readline()
        if line:
            self.diagnostics.append((NOW(), line))
        return line


class App(old_app.App):
    def __init__(self, *args):
        self.diagnostics = []
        super().__init__(*args)

    def _read(self, stream, leaf, listen):
        observed = stream if listen else CapturedStderr(stream, self.diagnostics)
        super()._read(observed, leaf, listen)

    def route_failure(self, since):
        markers = (b"code-mode host is disabled", b"failed to initialize required mcp",
                   b"mcp client startup failed", b"required mcp server failed")
        for stamp, line in self.diagnostics[:]:
            if stamp >= since and any(marker in line.lower() for marker in markers):
                return {"at_ns": stamp, "diagnostic": line.decode("utf8", errors="replace").rstrip()}
        return None


def validate_app_config(app, work):
    config = app.request("config/read", {"cwd": str(work), "includeLayers": False})["config"]
    need(config["model"] == MODEL and config["model_reasoning_effort"] == EFFORT, "effective model drift")
    need(config.get("approval_policy") == "never" and config.get("sandbox_mode") == "read-only",
         "original sandbox or approval changed")
    need(config.get("notify") == [] and config.get("web_search") == "disabled"
         and config.get("project_doc_max_bytes") == 0, "unexpected prompt or tool injection")
    expected = {name: name == "code_mode_host" for name in old_app.DENY_FEATURES}
    need(all(config["features"].get(key) is value for key, value in expected.items()), "effective feature boundary differs")
    servers = config["mcp_servers"]
    need(all(name == "current_scene" or item.get("enabled") is False for name, item in servers.items()),
         "a different MCP server is enabled")
    need(set(servers["current_scene"]["enabled_tools"]) == TOOLS, "effective tool allowlist differs")
    return {"model": MODEL, "effort": EFFORT, "approval_policy": config["approval_policy"],
            "sandbox_mode": config["sandbox_mode"], "features": {k: config["features"][k] for k in expected},
            "enabled_tools": sorted(servers["current_scene"]["enabled_tools"])}


def open_cell(app, work):
    opened = app.request("thread/start", {"model": MODEL, "modelProvider": "nearest_study_chatgpt",
                         "approvalPolicy": "never", "sandbox": "read-only", "cwd": str(work),
                         "ephemeral": True, "allowProviderModelFallback": False, "experimentalRawEvents": False},
                         timeout_s=90)
    need(opened["model"] == MODEL and opened["reasoningEffort"] == EFFORT
         and opened["modelProvider"] == "nearest_study_chatgpt", "thread model scope differs")
    need(opened["thread"]["ephemeral"] is True and not opened["thread"]["turns"]
         and not opened["instructionSources"], "thread or instruction isolation differs")
    return opened


def account(app):
    raw = app.request("account/read", {"refreshToken": False})["account"]
    need(raw["type"] == "chatgpt" and raw["planType"].lower() == "pro", "actual Pro login unavailable")
    return {k: raw[k] for k in ("type", "planType")}


def runtime_receipts(folder, arm):
    links = []
    for link in sorted(folder.glob("scene_link_*")):
        identities = [read(path) for path in link.glob("rpc_*/IDENTITY.json")]
        if not identities:
            continue
        identity, = identities
        need(identity["source_sha256"] == arm["source_sha256"] and identity["production_mode"] is True,
             "actual installed runtime changed")
        close = link / "CLOSE.json"
        links.append({"relay": link.name, "identity": identity, "spawn": read(link / "SPAWN.json"),
                      "close": read(close) if close.is_file() else None})
    return links


def validate_frozen():
    scope = read(SCOPE)
    need(scope["cycle_id"] == CYCLE and scope["only_host_config_delta"] == {"features.code_mode_host": [False, True]}
         and set(scope["tools"]) == TOOLS and scope["tool_limit"] == TOOL_CAP
         and scope["task_deadline_seconds"] == TURN_SECONDS and scope["model"] == MODEL
         and scope["effort"] == EFFORT and scope["preflight_sessions_cap"] == 2
         and scope["formal_slots_cap"] == 8, "R1 frozen scope differs")
    need(pin(CLI)["sha256"] == pin(check(scope["codex_executable"]))["sha256"], "CLI binary changed")
    plan, tasks = previous.validate_gate()
    need(check(scope["original_question_plan"]) == previous.STUDY.resolve(), "original prompt freeze changed")
    arms = {name: previous.installed(path) for name, path in (("A", previous.A), ("B", previous.B))}
    need(all(arms[name]["source_sha256"] == digest for name, digest in ARM_SHA.items()), "wrong installed arm")
    return plan, tasks, arms


def qualify(arms):
    stage = PRECHECK.parent
    stage.mkdir(exist_ok=False)
    old_catalog = read(previous.CATALOG_SMOKE / "COMMON_CATALOG.json")
    index = {"model_turns": 0, "blender_started": 0, "cells": {}, "status": "fail"}
    for slot, name in zip(PREFLIGHT_ORDER, "AB"):
        folder = stage / slot
        work = folder / "work"
        work.mkdir(parents=True)
        receipt = {"arm": name, "status": "fail"}
        app = None
        try:
            cfg = previous.service_link(folder, SimpleNamespace(host="127.0.0.1", port=9), arms[name])
            app = App(folder, work, cfg)
            receipt["hello"] = app.launch()
            receipt["app_pid"] = app.process.pid
            receipt["effective"] = validate_app_config(app, work)
            receipt["account"] = account(app)
            models = app.request("model/list", {"includeHidden": True, "limit": 100}, timeout_s=20)
            model, = [item for item in models["data"] if item["id"] == MODEL or item["model"] == MODEL]
            need(any(row["reasoningEffort"] == EFFORT for row in model["supportedReasoningEfforts"]),
                 "frozen model effort unavailable")
            opened = open_cell(app, work)
            save(folder / "THREAD_START.json", opened)
            catalog = previous.public_catalog(app, opened["thread"]["id"])
            need(catalog == old_catalog, "current catalog differs from 002")
            save(folder / "VISIBLE_CATALOG.json", catalog)
            receipt["links"] = runtime_receipts(folder, arms[name])
            need(bool(receipt["links"]), "catalog has no real installed runtime")
            receipt["status"] = "pass"
        except Exception:
            receipt["failure"] = traceback.format_exc()
        finally:
            if app:
                receipt["cleanup"] = app.close()
                if receipt["cleanup"]["forced"] or receipt["cleanup"]["pids"]:
                    receipt["status"] = "fail"
        save(folder / "RESULT.json", receipt)
        index["cells"][name] = pin(folder / "RESULT.json")
        if receipt["status"] != "pass":
            break
    if set(index["cells"]) == set(ARM_SHA) and all(read(check(p))["status"] == "pass" for p in index["cells"].values()):
        index["status"] = "pass"
        save(stage / "COMMON_CATALOG.json", old_catalog)
    save(PRECHECK, index)
    print(pin(PRECHECK), index["status"], flush=True)
    return index["status"] == "pass"



def fixture_input():
    data = read(FIXTURE)
    for key in ("asset", "public_spec", "truth", "native_readback"):
        check(data[key])
    need(data["nearest"] not in data["prompt"] and data["expected_distance_mm"] not in data["prompt"],
         "private answer leaked into prompt")
    return data


def snap_matches(prior, native, family, service, fixture):
    if family != "preflight":
        return prior.check_input(family, native, service)
    expected = fixture["native_geometry"]
    actual = {name: row for name, row in native["geometry"].items() if row["type"] == "MESH"}
    return (set(actual) == set(expected)
            and all(actual[name][field] == v for name, row in expected.items() for field, v in row.items())
            and native["frame"] == fixture["scene_frame"] and native["subframe"] == fixture["scene_subframe"]
            and native["scale"] == fixture["scene_scale"])


def nearest_body(packet):
    result = packet.get("result", {})
    if result.get("isError"):
        return None
    for block in result.get("content", []):
        if block["type"] == "text":
            try:
                value = json.loads(block["text"])
            except (TypeError, ValueError):
                continue
            if isinstance(value, dict) and value.get("result_kind") == "surface_nearest":
                return value
    return None


def collect_calls(folder, start, stop, arm):
    """Bind each archived relay request to the real installed service."""
    calls, faults = [], []
    for link in sorted(folder.glob("scene_link_*")):
        audit = link / "AUDIT.jsonl"
        lines = [json.loads(x) for x in audit.read_bytes().splitlines() if x] if audit.is_file() else []
        for stamp in sorted(link.glob("rpc_*/TIMING.json")):
            info = read(stamp)
            if info["method"] != "tools/call" or not start <= info["monotonic_received_ns"] <= stop:
                continue
            rpc = stamp.parent
            request, public = read(rpc / "RELAY_TX.bin"), read(rpc / "RELAY_RX.bin")
            name = request.get("params", {}).get("name")
            need(name in TOOLS and public.get("id") == request["id"], "foreign relay tool or reply")
            call = {"tool": name, "relay": link.name, "arguments": request["params"].get("arguments", {}),
                    "at_ns": info["monotonic_received_ns"], "sent_ns": info["monotonic_sent_ns"],
                    "timing": pin(stamp), "tx": pin(rpc / "RELAY_TX.bin"), "rx": pin(rpc / "RELAY_RX.bin"),
                    "failed": info["failed"], "ordinary": info["ordinary"]}
            if info["failed"]:
                faults.append({"location": pin(stamp), "diagnostic": info.get("private_error", "relay failed")})
            if name == OBSERVE and info["ordinary"] and not info["failed"]:
                ordinary_tx, raw = read(rpc / "ORDINARY_TX.bin"), read(rpc / "ORDINARY_RX.bin")
                need(ordinary_tx == request and raw.get("id") == request["id"], "ordinary request/reply did not match relay")
                need(public["result"] == tool_result(raw.get("result", {"isError": True})), "public reply changed")
                traces = [x for x in lines if x.get("event") == "request_trace"
                          and str(x["trace"]["annotations"].get("mcp_request_id")) == str(request["id"])]
                call["trace_bound"] = (len(traces) == 1 and traces[0]["identity_check"]["actual"]["source_sha256"]
                                       == arm["source_sha256"] and traces[0]["identity_check"]["compatible"] is True)
                call["trace"] = traces[0]["trace"] if call["trace_bound"] else None
                call["service_application_pid"] = traces[0]["pid"] if call["trace_bound"] else None
                call["ordinary_tx"], call["ordinary_rx"] = pin(rpc / "ORDINARY_TX.bin"), pin(rpc / "ORDINARY_RX.bin")
                raw_nearest, public_nearest = nearest_body(raw), nearest_body(public)
                if raw_nearest:
                    binding = raw_nearest.get("binding", {})
                    need(call["trace_bound"] and binding.get("runtime_source_sha256") == arm["source_sha256"]
                         and raw_nearest["trace_id"] == call["trace"]["trace_id"] and public_nearest is not None,
                         "nearest result has no confirmed installed source")
                    call["nearest"], call["bound_scene"] = public_nearest, binding
            calls.append(call)
    return sorted(calls, key=lambda v: v["at_ns"]), faults


def terminal_tools(known, calls, posted, final):
    """Use actual relay timing even when app presentation nests the call."""
    signatures = {(row["item"]["tool"], json.dumps(row["item"]["arguments"], sort_keys=True)) for row in known}
    for call in calls:
        signature = call["tool"], json.dumps(call["arguments"], sort_keys=True)
        if signature not in signatures:
            known.append({"item": {"tool": call["tool"], "arguments": call["arguments"],
                                   "status": "failed" if call["failed"] else "completed",
                                   "type": "relayObservedCall"}, "begin_ns": call["at_ns"], "closed_ns": call["sent_ns"],
                          "provenance": "actual relay files"})
    total, through = 0, posted
    for row in calls:
        left, right = max(posted, row["at_ns"]), min(final, row["sent_ns"])
        total += max(0, right - max(through, left))
        through = max(through, right)
    return total


def turn(app, thread, prompt, folder, number, deadline, arm):
    body = {"threadId": thread, "input": [{"type": "text", "text": prompt, "text_elements": []}],
            "model": MODEL, "effort": EFFORT}
    out = folder / f"turn_{number}"
    out.mkdir()
    save(out / "PROMPT.json", body)
    if number == 1:
        save(folder / "FIRST_PROMPT_MARK.json", {"clock": "perf_counter_ns", "before_submit_ns": NOW(),
                                                "deadline_ns": deadline})
    else:
        need((folder / "turn_1/FINAL.txt").is_file(), "first final required before follow-up")
    rid, posted = app.send_request("turn/start", body)
    events, messages, tools, usage, embedded = [], [], [], [], []
    starts = {}
    record = dict(status="fail", posted_ns=posted, request_id=rid, turn_id=None, final=None, final_ns=None)
    finish = None
    try:
        while finish is None:
            failure = app.route_failure(posted)
            if failure:
                record["infrastructure_error"] = failure
                raise RuntimeError("deterministic app host tool failure")
            try:
                stamp, row = app.read_before(min(deadline, NOW() + 500_000_000))
            except TimeoutError:
                if NOW() < deadline:
                    continue
                raise
            app.reject_server_request(row)
            method, params = row.get("method"), row.get("params") or {}
            if row.get("id") == rid:
                need("error" not in row, "turn submission failed: " + json.dumps(row.get("error")))
                record["turn_id"] = row["result"]["turn"]["id"]
                continue
            need(params.get("threadId") in (None, thread), "foreign thread event")
            if method in ("item/started", "item/completed"):
                item = params["item"]
                kind = item["type"]
                need(kind not in {"commandExecution", "fileChange", "webSearch", "collabAgentToolCall", "imageView"},
                     "out-of-scope app event: " + kind)
                if kind == "mcpToolCall":
                    need(item["server"] == "current_scene" and item["tool"] in TOOLS, "out-of-scope MCP call")
                    if method == "item/started":
                        starts[item["id"]] = stamp
                    else:
                        tools.append(dict(item=item, begin_ns=starts.get(item["id"]), closed_ns=stamp))
                if kind == "dynamicToolCall":
                    embedded.append(dict(item=item, at_ns=stamp, method=method))
                if kind == "agentMessage" and method == "item/completed":
                    messages.append((stamp, item))
            if method == "thread/tokenUsage/updated":
                usage.append({"at_ns": stamp, **params})
            if method in ("model/rerouted", "model/changed"):
                record.setdefault("model_change", []).append({"at_ns": stamp, "event": params})
            if method == "turn/completed":
                finish = params["turn"]
                record["turn_terminal_ns"] = stamp
            if method == "error":
                record.setdefault("app_errors", []).append({"at_ns": stamp, "event": params})
            if method:
                events.append({"at_ns": stamp, "row": row})
        need(record["turn_id"] == finish["id"] and finish["status"] == "completed", "unbound/incomplete turn")
        need(not record.get("model_change"), "actual model changed")
        explicit = [row for row in messages if row[1].get("phase") == "final_answer"]
        finals = explicit or [row for row in messages if row[1].get("phase") is None]
        need(bool(finals), "completed turn has no final assistant message")
        stamp, final = finals[-1]
        (out / "FINAL.txt").write_bytes(final["text"].encode("utf8"))
        record.update(final={"artifact": pin(out / "FINAL.txt"), "item_id": final["id"], "phase": final.get("phase")},
                      final_ns=stamp if explicit else record["turn_terminal_ns"], terminal=finish)
        record["wall_ns"] = record["final_ns"] - posted

        calls, faults = collect_calls(folder, posted, record["turn_terminal_ns"], arm)
        record["relay_calls_this_turn"] = calls
        if embedded:
            relay_tools = {row["tool"] for row in calls if not row["failed"]}
            need(all(data["item"].get("tool") in relay_tools
                     and data["item"].get("namespace") in (None, "current_scene", "mcp__current_scene")
                     for data in embedded), "unbound embedded tool event")
        failure = app.route_failure(posted)
        if faults or failure:
            record["infrastructure_error"] = {"relay": faults, "app": failure}
            raise RuntimeError("deterministic tool infrastructure failure")
        total = terminal_tools(tools, calls, posted, record["final_ns"])
        record.update(status="pass", mcp_tool_wait_union_ns=total,
                      wall_minus_tool_wait_ns=record["wall_ns"] - total,
                      wall_minus_tool_wait_scope="visible wait minus actual logged relay intervals")
    except Exception:
        record["failure"] = traceback.format_exc()
        record.setdefault("infrastructure_error", app.route_failure(posted) or {"diagnostic": record["failure"]})
    finally:
        record.update(tools=tools, embedded_tool_events=embedded, token_usage_notifications=usage,
                      events=events, controller_end_ns=NOW())
        save(out / "TURN.json", record)
    return record


NUMBER_WITH_UNIT = re.compile(r"(?<![A-Za-z0-9_.])([+-]?(?:\d+(?:\.\d+)?|\.\d+))\s*(毫米|mm|米|m)(?![A-Za-z])", re.I)


def fixture_gate(receipt, fixture):
    row, = receipt["turns"]
    if row["status"] != "pass":
        return {"status": "fail", "reason": "preflight turn did not pass"}
    target = fixture["target"]
    winner = fixture["nearest"]
    sources = []
    for call in row.get("relay_calls_this_turn", []):
        nearest = call.get("nearest")
        if (not nearest or call["sent_ns"] > row["final_ns"] or not call.get("trace_bound")
                or nearest["status"] != "complete" or nearest.get("focal", {}).get("name") != target):
            continue
        coverage = nearest.get("coverage", {})
        if (coverage.get("targets_excluding_focal") != fixture["expected_other_objects"]
                or coverage.get("unresolved") != 0
                or [item["name"] for item in nearest.get("nearest_objects", [])] != [winner]):
            continue
        if abs(nearest["distance_m"] - fixture["expected_distance_m"]) <= 1e-14:
            sources.append(call["ordinary_rx"])
    answer = check(row["final"]["artifact"]).read_text(encoding="utf8")
    distances = [Decimal(amount) * (1000 if unit.lower() in ("m", "米") else 1)
                 for amount, unit in NUMBER_WITH_UNIT.findall(answer)]
    name_ok = re.search(r"(?<![\w])" + re.escape(winner) + r"(?![\w])", answer) is not None
    distance_ok = Decimal(fixture["expected_distance_mm"]) in distances
    return {"status": "pass" if sources and name_ok and distance_ok else "fail",
            "actual_bound_ordinary_replies": sources, "answer_matches_winner": name_ok,
            "answer_matches_rounded_distance": distance_ok}



def cell(task, stage, apis, asset, support, catalog, arm, fixture):
    prior, gui, service = apis
    folder = stage / task["neutral_slot"]
    work = folder / "work"
    work.mkdir(parents=True)
    family = task["family"]
    rec = {"slot": task["neutral_slot"], "family": family, "pair": task["pair"], "status": "fail",
           "turns": [], "began_ns": NOW(), "science_invocations": 0}
    app = host = before = thread = None
    try:
        window = {"cycle_id": CYCLE, "status": "available", "token": secrets.token_hex(16)}
        host = gui.Owned(folder / "native", asset, support, window)
        rec["GUI_ready_ns"] = NOW()
        before = prior.loadsnap(host, "BEFORE", folder)
        need(snap_matches(prior, before, family, service, fixture), "current native geometry does not match freeze")
        relay = previous.service_link(folder, host, arm)
        app = App(folder, work, relay)
        rec["app_initialize"] = app.launch()
        rec["app_pid"], rec["effective"], rec["account"] = app.process.pid, validate_app_config(app, work), account(app)
        opened = open_cell(app, work)
        save(folder / "THREAD_START.json", opened)
        thread = opened["thread"]["id"]
        current = previous.public_catalog(app, thread)
        need(current == catalog, "current model-visible tool catalog differs")
        save(folder / "VISIBLE_CATALOG.json", current)
        rec["catalog"] = pin(folder / "VISIBLE_CATALOG.json")
        rec["initial_installed_services"] = runtime_receipts(folder, arm)
        need(bool(rec["initial_installed_services"]), "no verified installed service available")
        rec["ready_ns"] = NOW()
        deadline = NOW() + TURN_SECONDS * 1_000_000_000
        rec["science_invocations"] = 1
        first = turn(app, thread, task["initial_prompt"], folder, 1, deadline, arm)
        rec["turns"].append(first)
        if first["status"] == "pass" and task["followup_after_real_first_final"]:
            rec["science_invocations"] += 1
            rec["turns"].append(turn(app, thread, task["followup_after_real_first_final"], folder, 2, deadline, arm))
        rounds = rec["turns"]
        rec["status"] = "pass" if all(row["status"] == "pass" for row in rounds) else "fail"
        error = next((row["infrastructure_error"] for row in rounds if "infrastructure_error" in row), None)
        if error:
            rec["infrastructure_error"] = error
        if rec["status"] == "pass":
            rec["user_first_ns"] = rounds[0]["wall_ns"]
            rec["full_original_ns"] = rounds[-1]["final_ns"] - rounds[0]["posted_ns"]
            rec["between_turn_driver_ns"] = [rounds[1]["posted_ns"] - rounds[0]["final_ns"]] if len(rounds) == 2 else []
            rec["full_minus_driver_gap_ns"] = sum(row["wall_ns"] for row in rounds)
            if family == "preflight":
                rec["fixture_gate"] = fixture_gate(rec, fixture)
                rec["status"] = rec["fixture_gate"]["status"]
    except Exception:
        rec["infrastructure_error"] = {"diagnostic": traceback.format_exc()}
        rec["status"] = "fail"
    finally:
        if app is not None:
            try:
                rec["app_closed"] = app.close()
                links = previous.actual_relay(folder)
                rec["business_relay_links"] = links
                rec["same_service_across_all_tools"] = len(links) == 1 if links else None
                rec["installed_services_after"] = runtime_receipts(folder, arm)
                need(not rec["app_closed"]["forced"] and not rec["app_closed"]["pids"], "application job not clean")
            except Exception:
                rec["status"] = "fail"
                rec["infrastructure_error"] = {"close_failure": traceback.format_exc(), "earlier": rec.get("infrastructure_error")}
        if host is not None:
            try:
                after = prior.loadsnap(host, "AFTER", folder)
                rec["geometry_unchanged"] = before is not None and prior.geokey(before) == prior.geokey(after)
                need(rec["geometry_unchanged"], "scene geometry changed during model cell")
            except Exception:
                rec["status"] = "fail"
                rec["infrastructure_error"] = {"native_failure": traceback.format_exc(), "earlier": rec.get("infrastructure_error")}
            finally:
                try:
                    rec["GUI_closed"] = host.close()
                    need(rec["GUI_closed"]["status"] == "pass" and rec["GUI_closed"]["forced"] is None,
                         "private Blender cleanup failed")
                except Exception:
                    rec["status"] = "fail"
                    rec["infrastructure_error"] = {"GUI_close_failure": traceback.format_exc(),
                                                   "earlier": rec.get("infrastructure_error")}
        rec.update(thread_id=thread, ended_ns=NOW())
        save(folder / "RESULT.json", rec)
    return rec


def experiment(phase, plan, original_tasks, arms):
    q = read(PRECHECK)
    need(q["status"] == "pass" and q["model_turns"] == 0, "R1 zero-turn qualification must pass")
    for ref in q["cells"].values():
        need(read(check(ref))["status"] == "pass", "bad qualified arm")
    catalog = read(PRECHECK.parent / "COMMON_CATALOG.json")
    stage = RAW / f"{phase}_001"
    prior, gui, service, assets, support = previous.geometry_settings()
    gui.PRIVATE = RAW
    gui.CYCLE = service.CYCLE = CYCLE
    fixture = fixture_input()
    if phase == "preflight":
        tasks = [{"neutral_slot": slot, "family": "preflight", "pair": 0, "arm": arm,
                  "initial_prompt": fixture["prompt"], "followup_after_real_first_final": None}
                 for slot, arm in zip(PREFLIGHT_ORDER, "AB")]
        assets = {"preflight": pin(check(fixture["asset"]))}
        gui.ASSET_SHAS = {assets["preflight"]["sha256"]: "preflight"}
    else:
        passed = read(PREFLIGHT)
        need(passed["status"] == "all_slots_recorded" and passed["qualification_pass"] is True
             and [x["slot"] for x in passed["slots"]] == list(PREFLIGHT_ORDER)
             and all(read(check(x["result"])).get("fixture_gate", {}).get("status") == "pass" for x in passed["slots"]),
             "two grounded live preflights are required before any formal turn")
        tasks = original_tasks
        for name, ref in assets.items():
            need(ref["sha256"] == plan["ordinary"]["families"][name]["asset_sha256"], "pre-existing asset changed")

    stage.mkdir(exist_ok=False)
    save(stage / "FREEZE.json", {"cycle_id": CYCLE, "phase": phase, "scope": pin(SCOPE), "spec": pin(FIXTURE),
         "qualification": pin(PRECHECK), "study": pin(previous.STUDY), "ordinary_gate": pin(previous.GATE),
         "CLI": pin(CLI), "model": MODEL, "effort": EFFORT, "tool_limit": TOOL_CAP, "session_seconds": TURN_SECONDS,
         "A": pin(previous.A), "B": pin(previous.B), "assets": assets, "support": support,
         "sources": [pin(p) for p in (Path(__file__), OLD / "app.py", OLD / "run.py", OLD / "relay.py", OLD / "blind.py")]})
    slots, reason = [], None
    for task in tasks:
        name = task["neutral_slot"]
        row = cell(task, stage, (prior, gui, service), assets[task["family"]], support, catalog,
                   arms[task["arm"]], fixture)
        slots.append({"slot": name, "status": row["status"], "turn_requests": row["science_invocations"],
                      "result": pin(stage / name / "RESULT.json")})
        print(name, row["status"], row["science_invocations"], flush=True)
        if row.get("infrastructure_error"):
            reason = {"slot": name, "kind": "tool_or_session_infrastructure_failure", "finding": row["infrastructure_error"]}
            break
        if phase == "preflight" and row["status"] != "pass":
            reason = {"slot": name, "kind": "live_answer_or_tool_grounding_failed", "finding": row.get("fixture_gate")}
            break
    remaining = [row["neutral_slot"] for row in tasks[len(slots):]]
    try:
        blind = collect(stage, slots, remaining)
    except Exception:
        blind = None
        save(stage / "BLIND_COLLECTION_FAILURE.json", {"failure": traceback.format_exc()})
    result = {"blind_index": blind, "status": "all_slots_recorded" if not remaining else "partial_with_blocker",
              "phase": phase, "slots": slots, "unrun": remaining, "stop_reason": reason, "scores_accessed": False,
              "model_sessions_started": sum(row["turn_requests"] > 0 for row in slots),
              "model_turn_requests": sum(row["turn_requests"] for row in slots),
              "fee_scope": "ChatGPT Pro only; no per-request dollar charge field"}
    if phase == "preflight":
        result["qualification_pass"] = len(slots) == 2 and all(row["status"] == "pass" for row in slots)
    save(stage / "SEALED_ANSWERS.json", result)
    print(pin(stage / "SEALED_ANSWERS.json"), flush=True)
    return reason is None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("qualify", "preflight", "formal"))
    args = parser.parse_args()
    RAW.mkdir(parents=True, exist_ok=True)
    plan, tasks, arms = validate_frozen()
    return qualify(arms) if args.stage == "qualify" else experiment(args.stage, plan, tasks, arms)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)

