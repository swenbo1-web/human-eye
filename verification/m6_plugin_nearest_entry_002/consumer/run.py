"""One actual Pro turn against the private candidate's original production stdio."""

from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import secrets
import traceback


HERE = Path(__file__).resolve().parent
PFA = HERE.parents[1] / "m6_plugin_first_answer_001/runtime/run.py"
spec = importlib.util.spec_from_file_location("plugin_nearest_prior_consumer", PFA)
prior_consumer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior_consumer)
r1, previous = prior_consumer.r1, prior_consumer.previous
check, need, pin, read, save = r1.check, r1.need, r1.pin, r1.read, r1.save
NOW = r1.NOW

CYCLE = "M6-PLUGIN-NEAREST-ENTRY-002"
ROOT = Path("D:/HumanEye/runs") / CYCLE
RAW = ROOT / "consumer"
PLAN = ROOT / "CONSUMER_PLAN.json"
GATE = ROOT / "CONSUMER_RUN_GATE.json"
CANDIDATE = ROOT / "candidate/PINS.json"
SCOPE = ROOT / "SCOPE.json"
MODEL, EFFORT, CAP, SECONDS = r1.MODEL, r1.EFFORT, r1.TOOL_CAP, r1.TURN_SECONDS
READS = frozenset({"human_eye_scene_observe", "human_eye_connection_status",
                   "human_eye_arm_twist_observe", "human_eye_surface_nearest"})
WRITE_CAPABLE = frozenset({"human_eye_transform", "human_eye_clearance_segment"})
TOOLS = READS | WRITE_CAPABLE
PERMISSIONS = {tool: "approve" if tool in READS else "prompt" for tool in sorted(TOOLS)}


def child_settings(work, link=None):
    settings = r1.child_settings(work, None)
    if link is not None:
        bound = read(link)
        prefix = bound["command_prefix"]
        settings["mcp_servers.current_scene"] = {
            "command": prefix[0], "args": [*prefix[1:], "serve", "--config", bound["config"]],
            "cwd": str(work), "required": True, "startup_timeout_sec": 90, "tool_timeout_sec": 45,
            "enabled_tools": sorted(TOOLS), "tools": {
                tool: {"approval_mode": authority} for tool, authority in PERMISSIONS.items()
            },
        }
    return settings


r1.old_app.frozen_settings = child_settings


def direct_link(folder, arm, host, port):
    config = folder / "LIVE_SERVICE.json"
    save(config, {"schema_version": "1.0", "enabled": True, "observe_on_prompt": False,
                  "project_root": arm["site_packages"], "quad_size": 128, "max_sessions": 4,
                  "request_budget_s": 30.0, "expected_identity": {"source_sha256": arm["source_sha256"]},
                  "blender": {"host": host, "port": port, "timeout_s": 30.0},
                  "state_file": str(folder / "STATE.json"), "audit_file": str(folder / "AUDIT.jsonl")})
    link = folder / "LAUNCH_BINDING.json"
    save(link, {"command_prefix": arm["command_prefix"], "config": str(config), "config_pin": pin(config)})
    return link


def effective_config(app, work, link):
    config = app.request("config/read", {"cwd": str(work), "includeLayers": False})["config"]
    locks = {name: name == "code_mode_host" for name in r1.old_app.DENY_FEATURES}
    need(all(config["features"].get(name) is value for name, value in locks.items()),
         "effective R2 capability restrictions changed")
    need(config.get("approval_policy") == "never" and config.get("sandbox_mode") == "read-only"
         and config.get("notify") == [] and config.get("web_search") == "disabled"
         and config.get("project_doc_max_bytes") == 0 and config["model"] == MODEL
         and config["model_reasoning_effort"] == EFFORT, "effective policy or model changed")
    servers = config["mcp_servers"]
    need(all(name == "current_scene" or row.get("enabled") is False for name, row in servers.items()),
         "foreign tool server enabled")
    server = servers["current_scene"]
    prefix = read(link)["command_prefix"]
    need(server["command"] == prefix[0]
         and server["args"] == [*prefix[1:], "serve", "--config", read(link)["config"]],
         "effective tool transport is not the controlled production launcher")
    permission = {name: row.get("approval_mode") for name, row in server["tools"].items()}
    need(set(server["enabled_tools"]) == TOOLS and permission == PERMISSIONS
         and server.get("disabled_tools") in ([], None) and server["required"] is True,
         "actual tools or write authority changed")
    managed = app.request("configRequirements/read", {})
    policy = (managed.get("requirements") or {}).get("allowedApprovalPolicies")
    need(policy is None or "never" in policy, "managed policy blocks isolated consumer")
    save(app.folder / "MANAGED_REQUIREMENTS.json", managed)
    return {"model": MODEL, "effort": EFFORT, "sandbox_mode": config["sandbox_mode"],
            "approval_policy": config["approval_policy"], "features": locks, "tools": permission,
            "server": server, "managed": pin(app.folder / "MANAGED_REQUIREMENTS.json")}


def actual_catalog(app, thread):
    status = app.request("mcpServerStatus/list", {"threadId": thread, "detail": "toolsAndAuthOnly"}, timeout_s=90)
    need(status["nextCursor"] is None, "partial actual tool list")
    current, = [row for row in status["data"] if row["name"] == "current_scene"]
    need(set(current["tools"]) == TOOLS, "visible catalog does not match all six production tools")
    need(all(not row["resources"] and not row["resourceTemplates"] and
             (row["name"] == "current_scene" or not row["tools"]) for row in status["data"]),
         "unexpected MCP surface")
    short = current["tools"]["human_eye_surface_nearest"]["inputSchema"]
    need(set(short["properties"]) == {"target"} and short["required"] == ["target"],
         "actual short descriptor differs")
    save(app.folder / "VISIBLE_CATALOG.json", current["tools"])
    return current["tools"]


def audit_rows(folder):
    return [json.loads(line) for line in (folder / "AUDIT.jsonl").read_bytes().splitlines()]


def actual_identity(rows, arm):
    source = arm["source_sha256"]
    starts = [row for row in rows if row["event"] == "request_trace"
              and row["trace"]["operation"] == "startup.service_construct"]
    need(starts, "no actual production stdio startup audit")
    need(all(row["trace"]["outcome"] == "configured"
             and row["identity_check"]["compatible"] is True
             and row["identity_check"]["actual"]["source_sha256"] == source
             and row["runtime_identity"]["build_id"] == "sha256:" + source for row in starts),
         "production startup is not authenticated for candidate")
    return starts


def effective_session(folder, app, work, link, receipt, arm):
    receipt["app_initialize"] = app.launch()
    receipt["app_pid"] = app.process.pid
    receipt["effective"] = effective_config(app, work, link)
    receipt["account"] = r1.account(app)
    models = app.request("model/list", {"includeHidden": True, "limit": 100}, timeout_s=20)
    model, = [row for row in models["data"] if row["id"] == MODEL or row["model"] == MODEL]
    need(any(row["reasoningEffort"] == EFFORT for row in model["supportedReasoningEfforts"]),
         "fixed model/effort are unavailable")
    opened = r1.open_cell(app, work)
    save(folder / "THREAD_START.json", opened)
    receipt["thread_id"] = opened["thread"]["id"]
    current = actual_catalog(app, receipt["thread_id"])
    receipt["catalog"] = pin(folder / "VISIBLE_CATALOG.json")
    receipt["initial_production_identity"] = actual_identity(audit_rows(folder), arm)
    return current


def close_app(app):
    cleanup = app.close()
    return cleanup, not cleanup["forced"] and not cleanup["pids"] and cleanup.get("exit_code", 0) == 0


def qualify(folder, arm, cli):
    work = folder / "work"
    work.mkdir(parents=True, exist_ok=False)
    result = {"status": "fail", "science_invocations": 0, "blender_started": 0,
              "installed": pin(CANDIDATE), "source": pin(Path(__file__)), "cli": pin(cli),
              "native_read_tools_registered": False, "private_loopback": ["127.0.0.1", 9],
              "transport": "direct controlled launcher, ordinary production stdio"}
    app = None
    try:
        link = direct_link(folder, arm, "127.0.0.1", 9)
        app = r1.App(folder, work, link)
        effective_session(folder, app, work, link, result, arm)
        result["status"] = "pass"
    except Exception:
        result["failure"] = traceback.format_exc()
    finally:
        if app is not None:
            try:
                result["app_closed"], closed = close_app(app)
                result["production_audit"] = pin(folder / "AUDIT.jsonl")
                need(closed, "app or owned descendants did not close normally")
            except Exception:
                result["status"] = "fail"
                result["closure_failure"] = traceback.format_exc()
        save(folder / "RESULT.json", result)
    print(folder / "RESULT.json", result["status"], flush=True)
    return result["status"] == "pass"




def take_turn(app, thread, prompt, folder):
    out = folder / "turn_1"
    out.mkdir()
    request = {"threadId": thread, "input": [{"type": "text", "text": prompt, "text_elements": []}],
               "model": MODEL, "effort": EFFORT}
    save(out / "PROMPT.json", request)
    deadline = NOW() + SECONDS * 1_000_000_000
    save(folder / "FIRST_PROMPT_MARK.json", {"clock": "perf_counter_ns", "before_submit_ns": NOW(),
                                            "deadline_ns": deadline})
    result = {"status": "fail", "request_id": None, "turn_id": None, "posted_ns": None,
              "final": None, "final_ns": None, "tools": [], "embedded_tool_events": [],
              "token_usage_notifications": [], "model_changes": [], "errors": []}
    starts, messages = {}, []
    try:
        request_id, posted = app.send_request("turn/start", request)
        result.update(request_id=request_id, posted_ns=posted)
        while True:
            if failure := app.route_failure(posted):
                result["route_failure"] = failure
                raise RuntimeError("deterministic tool host error")
            try:
                stamp, row = app.read_before(min(deadline, NOW() + 500_000_000))
            except TimeoutError:
                if NOW() < deadline:
                    continue
                raise
            app.reject_server_request(row)
            method, params = row.get("method"), row.get("params") or {}
            if row.get("id") == request_id:
                need("error" not in row, "turn rejected: " + json.dumps(row.get("error")))
                result["turn_id"] = row["result"]["turn"]["id"]
                continue
            need(params.get("threadId") in (None, thread), "foreign thread notification")
            if method in ("item/started", "item/completed"):
                item = params["item"]
                kind = item["type"]
                need(kind not in {"commandExecution", "fileChange", "webSearch", "collabAgentToolCall",
                                  "imageView"}, "out-of-scope host action: " + kind)
                if kind == "mcpToolCall":
                    need(item["server"] == "current_scene" and item["tool"] in TOOLS, "out-of-scope MCP action")
                    if method == "item/started":
                        starts[item["id"]] = {"tool": item["tool"], "at_ns": stamp, "item": item}
                        need(len(starts) <= CAP, "observed tool action cap exceeded")
                    else:
                        result["tools"].append({"item": item, "begin_ns": starts.get(item["id"], {}).get("at_ns"),
                                                "closed_ns": stamp})
                        if item["tool"] in WRITE_CAPABLE:
                            need(item.get("status") != "completed" or not item.get("result"),
                                 "write-capable MCP action reached completion")
                if kind == "dynamicToolCall":
                    result["embedded_tool_events"].append({"item": item, "at_ns": stamp, "method": method})
                if kind == "agentMessage" and method == "item/completed":
                    messages.append((stamp, item))
            if method == "thread/tokenUsage/updated":
                result["token_usage_notifications"].append({"at_ns": stamp, **params})
            if method in ("model/rerouted", "model/changed"):
                result["model_changes"].append({"at_ns": stamp, "event": params})
            if method == "error":
                result["errors"].append({"at_ns": stamp, "event": params})
            if method == "turn/completed":
                terminal = params["turn"]
                result.update(terminal=terminal, turn_terminal_ns=stamp)
                break
        need(result["turn_id"] == terminal["id"] and terminal["status"] == "completed", "turn did not complete")
        need(not result["model_changes"], "provider changed actual model")
        finals = [event for event in messages if event[1].get("phase") == "final_answer"]
        explicit = bool(finals)
        if not explicit:
            finals = [event for event in messages if event[1].get("phase") is None]
        need(bool(finals), "no final assistant item")
        stamp, message = finals[-1]
        final = out / "FINAL.txt"
        final.write_bytes(message["text"].encode("utf8"))
        result["final"] = {"artifact": pin(final), "item_id": message["id"], "phase": message.get("phase")}
        result["final_ns"] = stamp if explicit else result["turn_terminal_ns"]
        result["wall_ns"] = result["final_ns"] - posted
        result["status"] = "pass"
    except Exception:
        result["failure"] = traceback.format_exc()
        if result["turn_id"] and "terminal" not in result:
            try:
                result["interrupt"] = app.request("turn/interrupt", {"threadId": thread, "turnId": result["turn_id"]},
                                                  timeout_s=5)
            except Exception:
                result["interrupt_failure"] = traceback.format_exc()
    finally:
        result["started_tool_attempts"] = list(starts.values())
        result["controller_end_ns"] = NOW()
        save(out / "TURN.json", result)
    return result


def correlate_turn(turn, rows, arm):
    startup_pids = {entry["pid"] for entry in actual_identity(rows, arm)}
    traces = {entry["trace_id"]: entry for entry in rows if entry["event"] == "request_trace"}
    calls = []
    for observed in turn["tools"]:
        item = observed["item"]
        content = (item.get("result") or {}).get("content", [])
        records = []
        for part in content:
            if part.get("type") != "text":
                continue
            try:
                body = json.loads(part["text"])
            except (TypeError, ValueError):
                continue
            if not isinstance(body, dict):
                continue
            trace = traces.get(body.get("trace_id"))
            if trace:
                need(trace["pid"] in startup_pids
                     and trace["identity_check"]["actual"]["source_sha256"] == arm["source_sha256"],
                     "tool reply binds wrong production identity")
            records.append({"body": body, "trace": trace})
        calls.append({"tool": item["tool"], "item_id": item["id"], "status": item["status"],
                      "arguments": item.get("arguments"), "result": item.get("result"),
                      "error": item.get("error"), "body_trace_pairs": records,
                      "begin_ns": observed["begin_ns"], "closed_ns": observed["closed_ns"]})
    actions = turn["started_tool_attempts"]
    return {"calls": calls, "first_observed_attempt": actions[0] if actions else None,
            "first_production_traced_call": next((call for call in calls if any(
                record["trace"] is not None for record in call["body_trace_pairs"])), None),
            "started_attempt_count": len(actions), "production_pids": sorted(startup_pids),
            "write_events": [row for row in rows if row.get("event") in
                             {"transform", "commit", "execute", "clearance_execution", "transaction_commit"}]}




def authorize(gate, qualification):
    grant = read(gate)
    need(grant["status"] == "pass" and check(grant["plan"]) == PLAN.resolve()
         and check(grant["candidate"]) == CANDIDATE.resolve()
         and check(grant["qualification"]) == qualification.resolve(),
         "one-shot gate did not bind the fixed plan, installation and actual catalog")
    evidence = check(grant["engineering"])
    need(evidence.is_relative_to(ROOT.resolve()) and read(evidence)["status"] == "pass",
         "real independent engineering qualification absent")
    qualified = read(qualification)
    need(qualified["status"] == "pass" and qualified["science_invocations"] == 0
         and qualified["blender_started"] == 0 and check(qualified["source"]) == Path(__file__).resolve(),
         "actual zero-model qualification unavailable or consumer source changed")
    need(check(qualified["installed"]) == CANDIDATE.resolve(), "qualified a different candidate")
    return qualified


def live(folder, arm, gate, qualification):
    qualified = authorize(gate, qualification)
    plan = read(PLAN)
    need((plan["model"], plan["effort"], plan["session_seconds"], plan["tool_limit"]) == (MODEL, EFFORT, SECONDS, CAP),
         "prompt plan changes model settings or limits")
    expected_catalog = read(check(qualified["catalog"]))
    asset = pin(check(plan["asset"]))
    prior_consumer.fixture_spec(plan)
    need(plan["prompt"].strip(), "empty natural question")
    work = folder / "work"
    work.mkdir(parents=True, exist_ok=False)
    prior, gui, service, _, support = previous.geometry_settings()
    gui.PRIVATE = RAW
    gui.CYCLE = service.CYCLE = CYCLE
    gui.ASSET_SHAS[asset["sha256"]] = "one-shot"
    result = {"status": "fail", "science_invocations": 0, "turns": [], "began_ns": NOW(), "asset": asset,
              "plan": pin(PLAN), "gate": pin(gate), "installed": pin(CANDIDATE), "source": pin(Path(__file__)),
              "native_read_tools_registered": False, "blender_started": False, "failures": []}
    owner = app = before = None
    try:
        access = {"cycle_id": CYCLE, "status": "available", "token": secrets.token_hex(16)}
        owner = gui.Owned(folder / "native", asset, support, access)
        result["blender_started"] = True
        result["GUI_ready_ns"] = NOW()
        before = prior.loadsnap(owner, "BEFORE", folder)
        prior_consumer.fixture_bound(plan, before)
        link = direct_link(folder, arm, owner.host, owner.port)
        app = r1.App(folder, work, link)
        visible = effective_session(folder, app, work, link, result, arm)
        need(visible == expected_catalog, "actual live catalog differs from direct-host qualification")
        result["ready_ns"] = NOW()
        result["science_invocations"] = 1
        turn = take_turn(app, result["thread_id"], plan["prompt"], folder)
        result["turns"].append(turn)
        result["status"] = turn["status"]
    except Exception:
        result["failures"].append({"stage": "setup_or_execution", "error": traceback.format_exc()})
    finally:
        if app is not None:
            try:
                result["app_closed"], closed = close_app(app)
                result["production_audit"] = pin(folder / "AUDIT.jsonl")
                need(closed, "app or owned descendants did not close normally")
                if result["turns"]:
                    turn = result["turns"][0]
                    correlation = correlate_turn(turn, audit_rows(folder), arm)
                    save(folder / "turn_1/CALL_EVIDENCE.json", correlation)
                    result["call_evidence"] = pin(folder / "turn_1/CALL_EVIDENCE.json")
                    need(not correlation["write_events"], "write event in actual production audit")
                    if turn["turn_id"] and turn["final"]:
                        stream = prior_consumer.archive_stream(folder, turn)
                        save(folder / "turn_1/STREAM_BINDING.json", stream)
                        result["stream_binding"] = pin(folder / "turn_1/STREAM_BINDING.json")
            except Exception:
                result["failures"].append({"stage": "app_and_trace", "error": traceback.format_exc()})
        if owner is not None:
            try:
                after = prior.loadsnap(owner, "AFTER", folder)
                result["geometry_unchanged"] = before is not None and prior.geokey(before) == prior.geokey(after)
                need(result["geometry_unchanged"], "isolated geometry or scene revision changed")
            except Exception:
                result["failures"].append({"stage": "scene_comparison", "error": traceback.format_exc()})
            finally:
                try:
                    result["GUI_closed"] = owner.close()
                    close = result["GUI_closed"]
                    need(close["status"] == "pass" and close["forced"] is None, "owned GUI cleanup failed")
                except Exception:
                    result["failures"].append({"stage": "gui_cleanup", "error": traceback.format_exc()})
        if result["failures"]:
            result["status"] = "fail"
        result["ended_ns"] = NOW()
        save(folder / "RESULT.json", result)
    print(folder / "RESULT.json", result["status"], flush=True)
    return result["status"] == "pass"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("qualify", "live"))
    parser.add_argument("--qualification-dir", default="qualification_001")
    parser.add_argument("--gate", type=Path, default=GATE)
    args = parser.parse_args()
    need(args.qualification_dir in {"qualification_001", "qualification_002"},
         "qualification directory is not a run generation")
    scope = read(SCOPE)
    cli = check(scope["codex_executable"])
    need(pin(r1.old_app.CLI)["sha256"] == scope["codex_executable"]["sha256"],
         "actual CLI differs from the frozen configuration")
    need(scope["cycle_id"] == CYCLE and scope["model"] == MODEL and scope["effort"] == EFFORT
         and scope["pro_sessions_cap"] == 1 and scope["paid_api_sessions"] == 0, "wrong experiment scope")
    arm = previous.installed(CANDIDATE)
    need(arm["version"] == "9.7.2+k049ne002", "wrong candidate edition")
    qualification = RAW / args.qualification_dir
    if args.stage == "qualify":
        return qualify(qualification, arm, r1.old_app.CLI)
    return live(RAW / "live_001", arm, args.gate, qualification / "RESULT.json")


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)

