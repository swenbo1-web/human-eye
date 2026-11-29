"""Run fixed-medium first-call experiment with the existing private direct Pro client."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import secrets
from time import time_ns
import traceback

HERE = Path(__file__).resolve().parent
VERIFY = HERE.parents[1]
RUNTIME_SOURCE = VERIFY / "m6_plugin_nearest_entry_002/consumer/run.py"
REFERENCE = Path("D:/HumanEye/runs/M6-PLUGIN-006-DESKTOP-ACTIVATION/consumer")
CYCLE = "M6-PLUGIN-FIRST-CALL-MODELS-008"
ROOT = Path("D:/HumanEye/runs") / CYCLE
RAW = ROOT / "runtime"
PLAN = ROOT / "inputs/PLAN.json"
GATE = RAW / "RUN_GATE.json"
FORMAL = RAW / "formal_001"
MODELS = ("gpt-5.6-sol", "gpt-5.6-terra", "gpt-5.6-luna")
EFFORT = "medium"
SOURCE = "3227b50f63de0af593184e9426b4afb437b879a13379e27e1e0168caac62ec8d"
ORDER = ((0, 1, 2), (0, 2, 1), (1, 2, 0), (2, 1, 0), (2, 0, 1), (1, 0, 2))
CASES = ("B02", "X3") * 3
ACTIVATION_CATALOG = REFERENCE / "live_001/VISIBLE_CATALOG.json"
ACTIVATION_PROOF = REFERENCE / "OFFICIAL_INSTALL.json"
ACTIVATION_RUN = REFERENCE / "live_001/RESULT.json"
ACTIVATION_APP_RX = REFERENCE / "live_001/app_protocol/RX.jsonl"
ACTIVATION_APP_TX = REFERENCE / "live_001/app_protocol/TX.jsonl"

spec = importlib.util.spec_from_file_location("model_first_call_008_reused", RUNTIME_SOURCE)
entry = importlib.util.module_from_spec(spec)
spec.loader.exec_module(entry)
r1, prior = entry.r1, entry.prior_consumer
need, pin, read, save, check, NOW = entry.need, entry.pin, entry.read, entry.save, entry.check, entry.NOW


def set_model(model):
    need(model in MODELS, "Unknown planned model")
    entry.MODEL = r1.MODEL = r1.old_app.MODEL = model


def activation_account_digest():
    requests = [json.loads(line) for line in ACTIVATION_APP_TX.read_bytes().splitlines()]
    reference = next(item["id"] for item in requests if item.get("method") == "account/read")
    replies = [json.loads(line) for line in ACTIVATION_APP_RX.read_bytes().splitlines()]
    account = next(item["result"]["account"] for item in replies
                   if item.get("id") == reference and "result" in item)
    return account_identity(account)


def account_identity(account):
    need(account["type"] == "chatgpt" and account["planType"].lower() == "pro", "Actual Pro login unavailable")
    visible = {name: account[name] for name in ("type", "planType", "email", "accountId")
               if name in account and isinstance(account[name], str)}
    canonical = json.dumps(visible, sort_keys=True, ensure_ascii=True).encode()
    identifiable = any(name in visible for name in ("email", "accountId"))
    return {"type":"chatgpt","planType":account["planType"],
            "same_visible_account_hash": hashlib.sha256(canonical).hexdigest() if identifiable else None}


def service(plan):
    installed = entry.previous.installed(ACTIVATION_PROOF)
    need(installed["source_sha256"] == SOURCE and installed["version"] == "9.7.2+k049ne002mm006"
         and installed["source_file_count"] == 145, "Wrong official 006 release")
    receipt = read(ACTIVATION_PROOF)
    need(check(receipt["desktop_config"]) and check(receipt["desktop_connector"]),
         "Official installation or project bindings changed")
    if plan is not None:
        need(all(installed[key] == plan["arm"][key] for key in
                 ("version","site_packages","source_sha256","command_prefix","source_file_count")),
             "Frozen plan is bound to another installation")
    cli = r1.old_app.CLI
    original = read(REFERENCE / "CONSUMER_PLAN_VERIFIED.json")
    need(pin(cli)["sha256"] == pin(check(original["codex_executable"]))["sha256"],
         "Historical accepted Pro client bytes changed")
    if plan is not None:
        need(pin(cli)["sha256"] == pin(check(plan["codex_executable"]))["sha256"],
             "Frozen plan binds another Pro client")
    return installed


def sample_clock(label):
    before = NOW()
    utc = time_ns()
    after = NOW()
    return {"stage":label,"perf_before_ns":before,"utc_ns":utc,"perf_after_ns":after}


def launches(folder, app, work, link, receipt):
    receipt["app_initialize"] = app.launch()
    receipt["app_pid"] = app.process.pid
    receipt["effective"] = entry.effective_config(app, work, link)
    expected = read(ACTIVATION_RUN)["effective"]
    before = receipt["effective"]
    for field in ("effort","sandbox_mode","approval_policy","features","tools"):
        need(before[field] == expected[field], "Historical 006 policy drift: " + field)
    current = before["server"]
    original = expected["server"]
    for key in ("command","required","startup_timeout_sec","tool_timeout_sec","enabled_tools","tools"):
        need(current.get(key) == original.get(key), "Historical 006 server policy drift: " + key)
    account = app.request("account/read", {"refreshToken": False})["account"]
    receipt["account"] = account_identity(account)
    need(receipt["account"] == activation_account_digest(), "Active Pro account differs from 006")
    directory = app.request("model/list", {"includeHidden": True, "limit": 100}, timeout_s=20)
    need(directory["nextCursor"] is None, "Incomplete model inventory")
    receipt["model_catalog"] = pin(folder / "MODELS.json") if (folder / "MODELS.json").exists() else None
    save(folder / "MODELS.json", directory)
    receipt["model_catalog"] = pin(folder / "MODELS.json")
    return directory


def availability(directory):
    rows = {}
    for model in MODELS:
        matches = [row for row in directory["data"] if row["id"] == model or row["model"] == model]
        need(len(matches) <= 1, "Ambiguous model inventory entry: " + model)
        rows[model] = (len(matches) == 1
                       and any(mode["reasoningEffort"] == EFFORT for mode in matches[0]["supportedReasoningEfforts"]))
    return rows


def opened_catalog(folder, app, work, arm, receipt):
    opened = r1.open_cell(app, work)
    expected = read(REFERENCE / "live_001/THREAD_START.json")
    for key in ("serviceTier","modelProvider","reasoningEffort","approvalPolicy","sandbox",
                "instructionSources","multiAgentMode","activePermissionProfile","approvalsReviewer"):
        need(opened.get(key) == expected.get(key), "Actual Pro thread differs from historical policy: " + key)
    need(opened["model"] == entry.MODEL and not opened["instructionSources"], "Actual model or instructions changed")
    need(opened["runtimeWorkspaceRoots"] == [str(work)], "Unexpected accessible workspace roots")
    need(opened.get("cwd") == str(work), "Unexpected consumer working directory")
    need(not list(work.iterdir()), "Consumer working directory is not empty")
    save(folder / "THREAD_START.json", opened)
    receipt.update(thread_id=opened["thread"]["id"], service_tier=opened["serviceTier"],
                   thread_model=opened["model"], model_provider=opened["modelProvider"],
                   model_reasoning_effort=opened["reasoningEffort"])
    catalog = entry.actual_catalog(app, receipt["thread_id"])
    need(catalog == read(ACTIVATION_CATALOG), "Model-visible tool definitions differ from official 006")
    receipt["catalog"] = pin(folder / "VISIBLE_CATALOG.json")
    receipt["initial_production_identity"] = entry.actual_identity(entry.audit_rows(folder), arm)


def app_preflight(folder, arm, mode, model=None):
    work = folder / "work"
    work.mkdir(parents=True, exist_ok=False)
    receipt = {"status":"fail","role":mode,"model":model,"effort":EFFORT,
               "model_turns_submitted":0,"blender_started":False,"began_ns":NOW()}
    app = None
    try:
        set_model(model or MODELS[0])
        link = entry.direct_link(folder, arm, "127.0.0.1", 9)
        app = r1.App(folder, work, link)
        directory = launches(folder, app, work, link, receipt)
        receipt["availability"] = availability(directory)
        if model is not None:
            need(receipt["availability"][model], "Matched model missing during zero-turn readiness")
            opened_catalog(folder, app, work, arm, receipt)
        receipt["status"] = "pass"
    except Exception:
        receipt["failure"] = traceback.format_exc()
    finally:
        if app is not None:
            try:
                receipt["app_closed"], okay = entry.close_app(app)
                need(okay and receipt["app_closed"]["readers_joined"], "Preflight processes remained open")
            except Exception:
                receipt["status"] = "fail"
                receipt["cleanup_failure"] = traceback.format_exc()
        receipt["ended_ns"] = NOW()
        tx = folder / "app_protocol/TX.jsonl"
        if tx.is_file():
            receipt["app_tx"] = pin(tx)
            need(not any(json.loads(line).get("method") == "turn/start" for line in tx.read_bytes().splitlines()),
                 "Preflight unexpectedly submitted a model turn")
        save(folder / "RESULT.json", receipt)
    return receipt


def preflight(generation):
    folder = RAW / generation
    folder.mkdir(parents=True, exist_ok=False)
    result = {"status":"fail","began_ns":NOW(),"clock":"perf_counter_ns",
              "model_turns_submitted":0,"paid_api_calls":0,"models":{}}
    try:
        arm = service(read(PLAN) if PLAN.is_file() else None)
        result["official_arm"] = arm
        result["source"] = pin(Path(__file__))
        result["historical_consumer"] = pin(RUNTIME_SOURCE)
        result["reference_catalog"] = pin(ACTIVATION_CATALOG)
        result["cli"] = pin(r1.old_app.CLI)
        origin = app_preflight(folder / "discovery", arm, "catalog_and_pro_account")
        result["discovery"] = pin(folder / "discovery/RESULT.json")
        need(origin["status"] == "pass", "Current model discovery did not complete")
        eligible = [model for model in MODELS if origin["availability"][model]]
        result["eligible_models"] = eligible
        result["omitted_models"] = [model for model in MODELS if model not in eligible]
        need(MODELS[0] in eligible and len(eligible) >= 2, "Need baseline and an available medium comparator")
        for model in eligible:
            leaf = folder / model.rsplit("-", 1)[1]
            receipt = app_preflight(leaf, arm, "actual_zero_turn_thread_and_installed_stdio", model)
            result["models"][model] = pin(leaf / "RESULT.json")
            need(receipt["status"] == "pass", "Zero-turn model/stdio readiness failed for " + model)
        result["status"] = "pass"
    except Exception:
        result["failure"] = traceback.format_exc()
    finally:
        result["ended_ns"] = NOW()
        save(folder / "RESULT.json", result)
    print(folder / "RESULT.json", result["status"], flush=True)
    return result["status"] == "pass"


def take_turn(app, thread, prompt, folder):
    """Keep first started attempts (even failures), app frame clocks and one submission."""
    out = folder / "turn_1"
    out.mkdir()
    request = {"threadId":thread,"input":[{"type":"text","text":prompt,"text_elements":[]}],
               "model":entry.MODEL,"effort":EFFORT}
    save(out / "PROMPT.json", request)
    lead = sample_clock("before_submission")
    deadline = NOW() + entry.SECONDS * 1_000_000_000
    save(folder / "FIRST_PROMPT_MARK.json", {"clock":"perf_counter_ns","before_submit_ns":NOW(),"deadline_ns":deadline})
    result = {"status":"fail","request_id":None,"turn_id":None,"posted_ns":None,"turn_ack_ns":None,
              "final":None,"final_ns":None,"tools":[],"embedded_tool_events":[],
              "token_usage_notifications":[],"model_changes":[],"errors":[]}
    starts = {}
    messages = []
    try:
        save(folder / "SUBMISSION_INTENT.json", {"stage":"one shot owns slot even if send is ambiguous",
                                                "prompt":pin(out / "PROMPT.json"),"at_ns":NOW()})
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
                result["turn_ack_ns"] = stamp
                if "error" in row:
                    result["turn_start_error"] = row["error"]
                    raise RuntimeError("turn/start rejected by host")
                result["turn_id"] = row["result"]["turn"]["id"]
                continue
            need(params.get("threadId") in (None, thread), "Foreign thread notification")
            if method in ("item/started", "item/completed"):
                item = params["item"]
                kind = item["type"]
                need(kind not in {"commandExecution","fileChange","webSearch","collabAgentToolCall","imageView"},
                     "Out-of-scope host action: " + kind)
                if kind == "mcpToolCall":
                    need(item["server"] == "current_scene" and item["tool"] in entry.TOOLS,
                         "Foreign scene action")
                    if method == "item/started":
                        starts[item["id"]] = {"tool":item["tool"],"at_ns":stamp,"item":item}
                        need(len(starts) <= entry.CAP, "Observed scene action cap exceeded")
                    else:
                        result["tools"].append({"item":item,"begin_ns":starts.get(item["id"],{}).get("at_ns"),
                                                "closed_ns":stamp})
                        need(item["tool"] not in entry.WRITE_CAPABLE or item.get("status") != "completed"
                             or not item.get("result"), "Write-capable MCP action reached completion")
                if kind == "dynamicToolCall":
                    result["embedded_tool_events"].append({"item":item,"at_ns":stamp,"method":method})
                elif kind == "agentMessage" and method == "item/completed":
                    messages.append((stamp, item))
            if method == "thread/tokenUsage/updated":
                result["token_usage_notifications"].append({"at_ns":stamp,**params})
            if method and (method.startswith("model/") or "serviceTier" in method or "rateLimit" in method):
                result["model_changes"].append({"at_ns":stamp,"method":method,"event":params})
            if method == "error":
                result["errors"].append({"at_ns":stamp,"event":params})
            if method == "turn/completed":
                terminal = params["turn"]
                result.update(terminal=terminal, turn_terminal_ns=stamp)
                break
        need(result["turn_id"] == terminal["id"], "Turn acknowledgment and terminal disagree")
        finals = [pair for pair in messages if pair[1].get("phase") == "final_answer"]
        explicit = bool(finals)
        if not explicit:
            finals = [pair for pair in messages if pair[1].get("phase") is None]
        if finals:
            stamp, message = finals[-1]
            final = out / "FINAL.txt"
            final.write_bytes(message["text"].encode("utf-8"))
            result["final"] = {"artifact":pin(final),"item_id":message["id"],"phase":message.get("phase")}
            result["final_ns"] = stamp if explicit else result["turn_terminal_ns"]
            result["wall_ns"] = result["final_ns"] - posted
        if terminal["status"] == "completed" and result["final"]:
            result["status"] = "pass"
    except Exception:
        result["failure"] = traceback.format_exc()
        if result["turn_id"] and "terminal" not in result:
            try:
                result["interrupt"] = app.request("turn/interrupt", {"threadId":thread,"turnId":result["turn_id"]},
                                                  timeout_s=5)
            except Exception:
                result["interrupt_failure"] = traceback.format_exc()
    finally:
        result["started_tool_attempts"] = list(starts.values())
        result["controller_end_ns"] = NOW()
        save(out / "TURN.json", result)
        save(folder / "CLOCK_BRIDGE.json", [lead, sample_clock("after_terminal_or_failure")])
    return result


def observed_transmit(folder):
    tx = folder / "app_protocol/TX.jsonl"
    if not tx.is_file():
        return []
    return [json.loads(line) for line in tx.read_bytes().splitlines()
            if json.loads(line).get("method") == "turn/start"]


def run_attempt(folder, row, case, plan, arm, geometry):
    work = folder / "work"
    work.mkdir(parents=True, exist_ok=False)
    native, gui, _, _, support = geometry
    asset = pin(check(case["asset"]))
    app = owner = before = None
    began = NOW()
    result = {"status":"fail","science_invocations":0,"turns":[],"began_ns":began,"asset":asset,
              "case":row["case"],"model":row["model"],"slot":row["slot"],"effort":EFFORT,
              "plan":pin(PLAN),"gate":pin(GATE),"installed":pin(ACTIVATION_PROOF),
              "source":pin(Path(__file__)),"failures":[],"blender_started":False,"native_read_tools_registered":False}
    stage = "create_owned_blender"
    try:
        set_model(row["model"])
        access = {"cycle_id":CYCLE,"status":"available","token":secrets.token_hex(16)}
        owner = gui.Owned(folder / "native", asset, support, access)
        result["blender_started"] = True
        result["GUI_ready_ns"] = NOW()
        stage = "native_geometry_preflight"
        before = native.loadsnap(owner, "BEFORE", folder)
        prior.fixture_bound(case, before)
        for key in ("frame","subframe","scale"):
            need(key not in case or before.get(key) == case[key], "Frozen native view changed: " + key)
        stage = "start_actual_app"
        link = entry.direct_link(folder, arm, owner.host, owner.port)
        app = r1.App(folder, work, link)
        directory = launches(folder, app, work, link, result)
        stage = "confirm_model_and_catalog"
        need(availability(directory)[row["model"]], "Planned model no longer supports medium")
        opened_catalog(folder, app, work, arm, result)
        result["ready_ns"] = NOW()
        stage = "turn"
        turn = take_turn(app, result["thread_id"], case["prompt"], folder)
        result["turns"].append(turn)
        result["status"] = turn["status"]
    except Exception:
        result["failures"].append({"stage":stage,"error":traceback.format_exc()})
    finally:
        if app is not None:
            try:
                result["app_closed"], closed = entry.close_app(app)
                need(closed and result["app_closed"]["readers_joined"], "App or MCP descendants cleanup incomplete")
            except Exception:
                result["failures"].append({"stage":"app_cleanup","error":traceback.format_exc()})
        try:
            requests = observed_transmit(folder)
            result["science_invocations"] = len(requests)
            result["slot_consumed"] = bool(requests) or (folder / "SUBMISSION_INTENT.json").is_file()
            need(len(requests) <= 1, "A second submission was attempted")
            if requests:
                need(requests[0]["params"]["input"][0]["text"] == case["prompt"]
                     and requests[0]["params"]["model"] == row["model"]
                     and requests[0]["params"]["effort"] == EFFORT, "Submitted prompt or model drifted")
            if (folder / "AUDIT.jsonl").is_file():
                result["production_audit"] = pin(folder / "AUDIT.jsonl")
            if result["turns"] and "production_audit" in result:
                turn = result["turns"][0]
                evidence = entry.correlate_turn(turn, entry.audit_rows(folder), arm)
                save(folder / "turn_1/CALL_EVIDENCE.json", evidence)
                result["call_evidence"] = pin(folder / "turn_1/CALL_EVIDENCE.json")
                need(not evidence["write_events"], "Production audit contains a write action")
                if turn["turn_id"]:
                    stream = prior.archive_stream(folder, turn)
                    save(folder / "turn_1/STREAM_BINDING.json", stream)
                    result["stream_binding"] = pin(folder / "turn_1/STREAM_BINDING.json")
        except Exception:
            result["failures"].append({"stage":"trace_or_clock_binding","error":traceback.format_exc()})
        if owner is not None:
            try:
                after = native.loadsnap(owner, "AFTER", folder)
                result["geometry_unchanged"] = before is not None and native.geokey(before) == native.geokey(after)
                need(result["geometry_unchanged"], "Isolated geometry changed")
            except Exception:
                result["failures"].append({"stage":"scene_comparison","error":traceback.format_exc()})
            finally:
                try:
                    result["GUI_closed"] = owner.close()
                    close = result["GUI_closed"]
                    need(close["status"] == "pass" and close["forced"] is None
                         and close["process_reaped"] and not close["released_port"]["any_listener"],
                         "Owned Blender cleanup incomplete")
                except Exception:
                    result["failures"].append({"stage":"gui_cleanup","error":traceback.format_exc()})
        if result["failures"]:
            result["status"] = "fail"
        result["ended_ns"] = NOW()
        result["wall_ns"] = result["ended_ns"] - began
        save(folder / "RESULT.json", result)
        print(row["slot"], row["case"], row["model"], folder.name, result["status"],
              "consumed=", result.get("slot_consumed"), flush=True)
    return result


def read_plan():
    plan = read(PLAN)
    need((plan["effort"], plan["session_seconds"], plan["tool_limit"]) == (EFFORT, entry.SECONDS, entry.CAP),
         "Frozen medium or original request budgets changed")
    expected = [{"slot":f"s{i+1:02d}","group":i//3+1,"position":i%3+1,"case":CASES[i//3],
                 "model":MODELS[ORDER[i//3][i%3]]} for i in range(18)]
    observed = [{"case":row["case_id"],**{key:row[key] for key in ("slot","group","position","model")}}
                for row in plan["slots"]]
    need(observed == expected, "Frozen six-group ordinal schedule differs")
    for row in plan["cases"].values():
        for key in ("asset","native"):
            check(row[key])
        need(hashlib.sha256(row["prompt"].encode("utf-8")).hexdigest() == row["prompt_sha256"], "Archived prompt changed")
    return plan, expected


def systemic(result):
    bad = {row["stage"] for row in result["failures"]} & {"app_cleanup","gui_cleanup","trace_or_clock_binding"}
    if bad:
        return sorted(bad)[0]
    if not result.get("slot_consumed"):
        return "pre_readiness"
    turn = result["turns"][0] if result["turns"] else {}
    if turn.get("route_failure"):
        return "required_tool_host"
    if turn.get("turn_start_error"):
        return "turn_start_rejected"
    if not turn.get("turn_id") or not (result.get("stream_binding") or turn.get("terminal")):
        return "unbound_turn_or_protocol"
    return None


def run_formal():
    grant = read(GATE)
    need(grant["status"] == "pass" and check(grant["plan"]) == PLAN.resolve()
         and check(grant["runner"]) == Path(__file__).resolve(), "Root gate did not bind runner and plan")
    native_ready = check(grant["geometry"])
    ready = check(grant["readiness"])
    need(read(native_ready)["status"] == read(ready)["status"] == "pass", "A zero-model readiness gate failed")
    qualified = read(ready)
    eligible = set(qualified["eligible_models"])
    need(qualified["model_turns_submitted"] == 0 and MODELS[0] in eligible and len(eligible) >= 2,
         "Invalid recorded cross-model eligibility")
    for ref in qualified["models"].values():
        need(read(check(ref))["status"] == "pass", "Model host readiness receipt broken")
    plan, rows = read_plan()
    arm = service(plan)
    need(arm == qualified["official_arm"], "Actual installed arm changed after readiness")
    FORMAL.mkdir(parents=True, exist_ok=False)
    native, gui, service_api, assets, support = entry.previous.geometry_settings()
    gui.PRIVATE = RAW
    gui.CYCLE = service_api.CYCLE = CYCLE
    gui.ASSET_SHAS = {row["asset"]["sha256"]: label for label,row in plan["cases"].items()}
    geometry = (native, gui, service_api, assets, support)
    result = {"status":"running","started_ns":NOW(),"gate":pin(GATE),"slots":[],
              "eligible_models":sorted(eligible),"original_slots":len(rows),
              "actual_enabled_slots":sum(row["model"] in eligible for row in rows),"paid_api_calls":0}
    save(FORMAL / "OPEN.json", result)
    stopped = None
    consecutive = None
    try:
        for row in rows:
            slot = {**row,"case_id":row["case"],"status":None,"receipt":None,"attempts":[]}
            result["slots"].append(slot)
            if row["model"] not in eligible:
                slot["status"] = "unavailable_before_first_turn"
            elif stopped:
                slot["status"] = "not_run_after_infrastructure_stop"
            else:
                for index in (1,2):
                    attempt = FORMAL / row["slot"] / f"attempt_{index:03d}"
                    receipt = run_attempt(attempt, row, plan["cases"][row["case"]], plan, arm, geometry)
                    slot["attempts"].append(pin(attempt / "RESULT.json"))
                    slot["receipt"] = slot["attempts"][-1]
                    reason = systemic(receipt)
                    if receipt.get("slot_consumed") or index == 2 or reason != "pre_readiness":
                        break
                slot["status"] = receipt["status"]
                slot["science_invocations"] = receipt["science_invocations"]
                slot["slot_consumed"] = receipt.get("slot_consumed", False)
                slot["reason"] = reason
                if reason in {"app_cleanup","gui_cleanup","trace_or_clock_binding","pre_readiness"}:
                    stopped = reason
                elif reason and reason == consecutive:
                    stopped = reason
                consecutive = reason
            save(FORMAL / (row["slot"]+".json"), slot)
    except Exception:
        stopped = "controller"
        result["controller_error"] = traceback.format_exc()
    finally:
        attempted = {row["slot"] for row in result["slots"]}
        for row in rows:
            if row["slot"] not in attempted:
                result["slots"].append({**row,"case_id":row["case"],"status":"not_run_after_controller_failure",
                                        "receipt":None,"attempts":[]})
        result["ended_ns"] = NOW()
        result["stop"] = stopped
        result["status"] = "complete" if stopped is None else "stopped"
        result["submitted"] = sum(row.get("science_invocations", 0) for row in result["slots"])
        result["consumed"] = sum(bool(row.get("slot_consumed")) for row in result["slots"])
        result["by_status"] = dict(Counter(row["status"] for row in result["slots"]))
        save(FORMAL / "RESULT.json", result)
    print(FORMAL / "RESULT.json", result["status"], result["submitted"], flush=True)
    return result["status"] == "complete"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("preflight","formal"))
    parser.add_argument("--preflight-name", choices=("preflight_001","preflight_002"), default="preflight_001")
    args = parser.parse_args()
    return preflight(args.preflight_name) if args.stage == "preflight" else run_formal()


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
