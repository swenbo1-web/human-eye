"""One-shot Pro controller for the eight fixed reference-contour slots."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import secrets
import sys
import traceback

HERE = Path(__file__).resolve().parent
CYCLE = "M6-PLUGIN-REFERENCE-CONTOUR-011"
CONTRACT = "9365bd43fa5989dc17056c2274290f76fbe6f2a6"
RAW = Path("D:/HumanEye/runs") / CYCLE
RUNTIME = RAW / "runtime"
PUBLIC = RAW / "fixtures/gen_002/published/PUBLIC.json"
PUBLIC_SHA = "d72f8e5838aad6e7a6c96edd253a01020937322ea405521eaab8777d83c77508"
PLAN = RUNTIME / "PLAN.json"
GATE = RUNTIME / "RUN_GATE.json"
FORMAL = RUNTIME / "formal_001"
SERVICE = HERE / "native_service.py"
USAGE = HERE / "pro_evidence.py"
APP_SOURCE = HERE.parent / "m6_plugin_first_call_models_008/runtime/run.py"
GUI_SOURCE = HERE.parent / "m6_post032_profile_036/gui.py"
OFFICIAL_PYTHON = Path("D:/hefe/.human-eye/releases/9.7.2+20261028.support.discovery.r1/.venv/Scripts/python.exe")
PROMPT = "请对照参照图检查肩袖，有局部轮廓偏离就纠正，已经吻合就保留，给出前后证据。"
MODEL, EFFORT, CAP, SECONDS = "gpt-5.6-sol", "medium", 18, 600
ORDER = ("AB", "BA", "AB", "BA")
COMMON = frozenset({"blender_reference", "blender_scene", "blender_compute", "blender_apply", "blender_deliver"})
ALLOWED = {"A": COMMON, "B": COMMON | {"find_reference_contour"}}


def load(name, source):
    spec = importlib.util.spec_from_file_location(name, source)
    value = importlib.util.module_from_spec(spec)
    sys.modules[name] = value
    spec.loader.exec_module(value)
    return value


prior = load("contour_prior_model_host", APP_SOURCE)
r1 = prior.r1
need, pin, read, check, save, now = prior.need, prior.pin, prior.read, prior.check, prior.save, prior.NOW
prior.set_model(MODEL)
original_settings = r1.old_app.frozen_settings


def service_command(work, bound):
    return {"command": str(OFFICIAL_PYTHON), "args": ["-I", "-B", "-X", "utf8", str(SERVICE),
            "--config", str(bound["config"])], "cwd": str(work), "required": True,
            "startup_timeout_sec": 90, "tool_timeout_sec": 100,
            "enabled_tools": sorted(ALLOWED[bound["arm"]]), "tools": {
                name: {"approval_mode": "approve"} for name in sorted(ALLOWED[bound["arm"]])}}


def child_settings(work, link=None):
    settings = original_settings(work, None)
    if link is not None:
        settings["mcp_servers.current_scene"] = service_command(work, read(link))
    return settings


r1.old_app.frozen_settings = child_settings


def schedule():
    need(pin(PUBLIC)["sha256"] == PUBLIC_SHA, "Public fixture manifest changed")
    source = read(PUBLIC)
    need(source["status"] == "ready" and len(source["slots"]) == 4, "Unexpected public fixture manifest")
    check(source["reference"])
    ids = set()
    slots = []
    for index, (row, order) in enumerate(zip(source["slots"], ORDER, strict=True), 1):
        need(re.fullmatch(r"[a-z0-9]{5}", row["id"]) and row["id"] not in ids, "Slot ID must be opaque and unique")
        need(check(row["blend"]).name == "current.blend", "Blinded fixture filename changed")
        ids.add(row["id"])
        for pos, arm in enumerate(order, 1):
            slots.append({"id": f"s{len(slots) + 1:02d}", "pair": index, "position": pos,
                          "fixture_id": row["id"], "input_blend": row["blend"], "arm": arm})
    return source, slots


def freeze():
    source, slots = schedule()
    RUNTIME.mkdir(parents=True, exist_ok=True)
    value = {"cycle_id": CYCLE, "contract_commit": CONTRACT, "public_fixture": pin(PUBLIC),
             "reference": source["reference"], "camera": source["camera"], "prompt": PROMPT,
             "slots": slots, "model": MODEL, "effort": EFFORT, "tool_cap": CAP, "model_seconds": SECONDS,
             "budget_formal_submissions": 8, "approval_policy": "never", "sandbox": "read-only",
             "identical_fixed_write_permissions": sorted(COMMON), "cli": pin(r1.old_app.CLI),
             "private_reviewer_resources_in_child": False,
             "desktop_config": pin(Path("D:/hefe/.codex/config.toml")),
             "desktop_hooks": pin(Path("D:/hefe/.codex/hooks.json"))}
    save(PLAN, value)
    print(pin(PLAN), flush=True)


def verified_plan():
    value = read(PLAN)
    public, slots = schedule()
    need(value["slots"] == slots and value["prompt"] == PROMPT and value["reference"] == public["reference"]
         and value["camera"] == public["camera"] and value["cli"] == pin(r1.old_app.CLI)
         and (value["model"], value["effort"], value["tool_cap"], value["model_seconds"],
              value["budget_formal_submissions"]) == (MODEL, EFFORT, CAP, SECONDS, 8),
         "Frozen model, prompt, or schedule changed")
    for field in ("public_fixture", "reference", "desktop_config", "desktop_hooks"):
        check(value[field])
    return value


def prepare_gui(plan):
    gui = load("contour_owned_gui", GUI_SOURCE)
    gui.PRIVATE = RUNTIME
    gui.CYCLE = CYCLE
    gui.ASSET_SHAS = {row["input_blend"]["sha256"]: "current" for row in plan["slots"]}
    return gui, gui.prepare()


def native_config(folder, owner, plan, arm):
    server = folder / "server"
    server.mkdir(exist_ok=False)
    scope = server / "CONFIG.json"
    save(scope, {"root": str(server.resolve()), "public_reference": plan["reference"],
                 "camera": plan["camera"], "host": owner.host, "port": owner.port,
                 "input_blend": pin(owner.workspace / "input.blend"), "arm": arm,
                 "tool_cap": CAP})
    link = folder / "LAUNCH_BINDING.json"
    save(link, {"arm": arm, "config": str(scope.resolve()), "config_pin": pin(scope)})
    return link


def open_app(folder, app, link, arm):
    hello = app.launch()
    actual = app.request("config/read", {"cwd": str(app.workspace), "includeLayers": False})["config"]
    need(actual.get("sandbox_mode") == "read-only" and actual.get("approval_policy") == "never"
         and actual.get("model") == MODEL and actual.get("model_reasoning_effort") == EFFORT
         and actual.get("notify") == [] and actual.get("web_search") == "disabled"
         and actual.get("project_doc_max_bytes") == 0, "Effective model or isolation drift")
    feature_locks = {name: name == "code_mode_host" for name in r1.old_app.DENY_FEATURES}
    need(all(actual["features"].get(key) is state for key, state in feature_locks.items()), "Effectively exposed host feature")
    servers = actual["mcp_servers"]
    need(all(name == "current_scene" or row.get("enabled") is False for name, row in servers.items()),
         "A nonstudy MCP server is enabled")
    expected = service_command(app.workspace, read(link))
    need(all(servers["current_scene"].get(key) == entry for key, entry in expected.items()),
         "Actual service launcher or approval mismatches")
    account = prior.account_identity(app.request("account/read", {"refreshToken": False})["account"])
    need(account == prior.activation_account_digest(), "Active Pro account differs from accepted account")
    models = app.request("model/list", {"includeHidden": True, "limit": 100}, timeout_s=20)
    need(models["nextCursor"] is None and prior.availability(models)[MODEL], "Fixed Sol medium model not available")
    save(folder / "MODEL_DIRECTORY.json", models)
    opened = r1.open_cell(app, app.workspace)
    need(opened["runtimeWorkspaceRoots"] == [str(app.workspace)] and opened.get("cwd") == str(app.workspace)
         and not list(app.workspace.iterdir()), "Child workspace not isolated and empty")
    save(folder / "THREAD_START.json", opened)
    thread = opened["thread"]["id"]
    reply = app.request("mcpServerStatus/list", {"threadId": thread, "detail": "toolsAndAuthOnly"}, timeout_s=90)
    need(reply["nextCursor"] is None, "Incomplete actual tool list")
    actual_service, = [row for row in reply["data"] if row["name"] == "current_scene"]
    catalog = actual_service["tools"]
    expected_resource = [{"uri": "reference://registered/front", "name": "Full character reference", "mimeType": "image/png"}]
    need(set(catalog) == ALLOWED[arm] and
         (actual_service["resources"] == expected_resource or not actual_service["resources"])
         and all((r["name"] == "current_scene" or (not r["tools"] and not r["resources"]))
                 and not r["resourceTemplates"] for r in reply["data"]), "Actual visible tool boundary mismatch")
    save(folder / "VISIBLE_RESOURCES.json", actual_service["resources"])
    save(folder / "VISIBLE_CATALOG.json", catalog)
    return {"hello": hello, "pid": app.process.pid, "account": account, "thread_id": thread,
            "features": feature_locks, "approval": expected["tools"], "catalog": pin(folder / "VISIBLE_CATALOG.json")}


def take_turn(app, opened, arm, folder, prompt):
    out = folder / "turn_1"
    out.mkdir()
    thread = opened["thread_id"]
    request = {"threadId": thread, "model": MODEL, "effort": EFFORT,
               "input": [{"type": "text", "text": prompt, "text_elements": []}]}
    save(out / "PROMPT.json", request)
    clock = prior.sample_clock("before_submission")
    result = {"status": "fail", "posted_ns": None, "turn_id": None, "ack_ns": None,
              "turn_terminal_ns": None, "final": None, "final_ns": None, "token_usage_notifications": [],
              "model_changes": [], "errors": [], "tools": []}
    starts, messages = {}, []
    try:
        save(folder / "SUBMISSION_INTENT.json", {"one_shot": True, "at_ns": now(), "prompt": pin(out / "PROMPT.json")})
        rid, posted = app.send_request("turn/start", request)
        result.update(request_id=rid, posted_ns=posted)
        deadline = posted + SECONDS * 1_000_000_000
        result["deadline_ns"] = deadline
        while True:
            if failure := app.route_failure(posted):
                result["route_failure"] = failure
                raise RuntimeError("deterministic tool host route failure")
            try:
                stamp, row = app.read_before(min(deadline, now() + 500_000_000))
            except TimeoutError:
                if now() < deadline:
                    continue
                raise
            app.reject_server_request(row)
            method, params = row.get("method"), row.get("params") or {}
            if row.get("id") == rid:
                result["ack_ns"] = stamp
                if "error" in row:
                    result["turn_start_error"] = row["error"]
                    raise RuntimeError("turn/start rejected by host")
                result["turn_id"] = row["result"]["turn"]["id"]
                continue
            need(params.get("threadId") in (None, thread), "Unexpected foreign thread notification")
            if method in {"item/started", "item/completed"}:
                item = params["item"]
                kind = item["type"]
                need(kind not in {"commandExecution", "fileChange", "webSearch", "collabAgentToolCall", "imageView",
                                  "dynamicToolCall"}, "Out-of-scope host action " + kind)
                if kind == "mcpToolCall":
                    need(item["server"] == "current_scene" and item["tool"] in ALLOWED[arm], "Out-of-scope MCP action")
                    if method == "item/started":
                        starts[item["id"]] = {"tool": item["tool"], "at_ns": stamp, "item": item}
                        need(len(starts) <= CAP, "18-attempt cap exceeded")
                    else:
                        result["tools"].append({"item": item, "begin_ns": starts.get(item["id"], {}).get("at_ns"),
                                                "closed_ns": stamp})
                elif kind == "agentMessage" and method == "item/completed":
                    messages.append((stamp, item))
            if method == "thread/tokenUsage/updated":
                result["token_usage_notifications"].append({"at_ns": stamp, **params})
            if method and (method.startswith("model/") or "serviceTier" in method or "rateLimit" in method):
                result["model_changes"].append({"at_ns": stamp, "method": method, "params": params})
            if method == "error":
                result["errors"].append({"at_ns": stamp, "event": params})
            if method == "turn/completed":
                terminal = params["turn"]
                need(terminal["id"] == result["turn_id"], "Wrong turn terminal")
                result.update(terminal=terminal, turn_terminal_ns=stamp)
                break
        final = [row for row in messages if row[1].get("phase") == "final_answer"]
        if not final:
            final = [row for row in messages if row[1].get("phase") is None]
        if final:
            stamp, item = final[-1]
            target = out / "FINAL.txt"
            with target.open("xb") as handle:
                handle.write(item["text"].encode("utf8"))
            result.update(final={"item_id": item["id"], "phase": item.get("phase"), "artifact": pin(target)},
                          final_ns=stamp)
        if result["terminal"]["status"] == "completed" and result["final"]:
            result["status"] = "pass"
    except Exception:
        result["failure"] = traceback.format_exc()
        if result["turn_id"] and result["turn_terminal_ns"] is None:
            try:
                result["interrupt"] = app.request("turn/interrupt", {"threadId": thread,
                                                  "turnId": result["turn_id"]}, timeout_s=5)
            except Exception:
                result["interrupt_failure"] = traceback.format_exc()
    finally:
        result.update(started_tool_attempts=list(starts.values()), controller_end_ns=now())
        save(out / "TURN.json", result)
        save(folder / "CLOCK_BRIDGE.json", [clock, prior.sample_clock("after_terminal_or_failure")])
    return result


def cell(folder, row, plan, gui, support, *, submit, expected_catalog=None):
    folder.mkdir(parents=True, exist_ok=False)
    work = (folder / "work").resolve()
    work.mkdir()
    result = {"slot": row["id"], "pair": row["pair"], "arm": row["arm"], "fixture_id": row["fixture_id"],
              "input_blend": row["input_blend"], "began_ns": now(), "status": "fail", "submit": submit}
    owner = app = turn = None
    stage = "create_owned_gui"
    try:
        owner = gui.Owned(folder / "native", row["input_blend"], support,
                          {"cycle_id": CYCLE, "status": "available", "token": secrets.token_hex(16)})
        result["gui_ready_ns"] = now()
        stage = "launch_and_confirm_tool_boundary"
        link = native_config(folder, owner, plan, row["arm"])
        result["launcher"] = pin(link)
        app = r1.App(folder, work, link)
        result["opened"] = open_app(folder, app, link, row["arm"])
        if expected_catalog is not None:
            need(read(check(result["opened"]["catalog"])) == expected_catalog,
                 "Formal catalog differs from audited zero-model catalog")
        result["ready_ns"] = now()
        if submit:
            stage = "one_shot_turn"
            turn = take_turn(app, result["opened"], row["arm"], folder, plan["prompt"])
            result["turn"] = pin(folder / "turn_1/TURN.json")
            result["status"] = turn["status"]
        else:
            result["status"] = "pass"
    except Exception:
        result.update(failure=traceback.format_exc(), failure_stage=stage)
    finally:
        if app is not None:
            try:
                done = result["app_close"] = app.close()
                need(not done["forced"] and not done["pids"] and done["readers_joined"] and done["exit_code"] == 0,
                     "Owned app and stdio children did not exit normally")
            except Exception:
                result.update(status="fail", app_cleanup_failure=traceback.format_exc())
        if owner is not None:
            try:
                result["gui_close"] = owner.close()
                need(result["gui_close"]["process_reaped"] and not result["gui_close"]["released_port"]["any_listener"],
                     "Private Blender still owns resources")
            except Exception:
                result.update(status="fail", gui_cleanup_failure=traceback.format_exc())
        raw_turns = prior.observed_transmit(folder)
        result["observed_turn_submissions"] = len(raw_turns)
        result["slot_consumed"] = bool(raw_turns) or (folder / "SUBMISSION_INTENT.json").is_file()
        if len(raw_turns) > 1 or (not submit and result["slot_consumed"]):
            result["status"] = "fail"
            result["submission_boundary_failure"] = True
        if turn and turn["turn_id"]:
            try:
                binding = prior.prior.archive_stream(folder, turn)
                save(folder / "turn_1/STREAM_BINDING.json", binding)
                result["stream"] = pin(folder / "turn_1/STREAM_BINDING.json")
            except Exception:
                result.update(trace_archive_failure=traceback.format_exc())
        evidence = load("contour_pro_evidence", USAGE)
        result["end_ns"] = now()
        try:
            evidence.build(folder, result, turn)
            result["operations"] = pin(folder / "OPERATIONS.json")
        except Exception:
            result.update(cost_reconciliation_failure=traceback.format_exc())
        save(folder / "RESULT.json", result)
        print(row["id"], "pass" if result["status"] == "pass" else "fail", result["observed_turn_submissions"], flush=True)
    return result


def readiness(generation):
    plan = verified_plan()
    destination = RUNTIME / generation
    destination.mkdir(exist_ok=False)
    gui, support = prepare_gui(plan)
    began = now()
    data = []
    opened = {}
    for arm in "AB":
        row = {**plan["slots"][0], "id": arm, "arm": arm}
        item = cell(destination / arm, row, plan, gui, support, submit=False)
        data.append(item)
        if item["status"] == "pass":
            opened[arm] = read(check(item["opened"]["catalog"]))
        if item.get("app_cleanup_failure") or item.get("gui_cleanup_failure"):
            break
    paired = set(opened) == {"A", "B"} and all(opened["A"][tool] == opened["B"][tool] for tool in COMMON)
    receipt = {"status": "pass" if paired else "fail", "began_ns": began, "end_ns": now(),
               "plan": pin(PLAN), "service": pin(SERVICE), "runner": pin(Path(__file__)), "support": support,
               "operations": pin(USAGE), "model_turns_submitted": sum(x["observed_turn_submissions"] for x in data),
               "model_catalog_symmetric_except_candidate": paired,
               "arms": {x["arm"]: pin(destination / x["arm"] / "RESULT.json") for x in data}}
    save(destination / "RESULT.json", receipt)
    print(pin(destination / "RESULT.json"), receipt["status"], flush=True)


def gate(qualification, preflight):
    plan = verified_plan()
    for source in qualification, preflight:
        need(source.resolve().is_relative_to(RAW.resolve()), "Qualification outside local run scope")
    qualified = read(qualification)
    ready = read(preflight)
    need(qualified["status"] == "pass", "Engineering quality is not accepted")
    need(ready["status"] == "pass" and ready["model_turns_submitted"] == 0
         and ready["plan"] == pin(PLAN) and ready["service"] == pin(SERVICE)
         and ready["runner"] == pin(Path(__file__)) and ready["operations"] == pin(USAGE),
         "Missing zero-model exact-runner readiness")
    receipt = {"status": "pass", "cycle_id": CYCLE, "plan": pin(PLAN), "engineering": pin(qualification),
               "readiness": pin(preflight), "service": pin(SERVICE), "runner": pin(Path(__file__)),
               "operations": pin(USAGE), "cli": plan["cli"], "maximum_new_submissions": 8,
               "isolated_window_confirmed_by_authorizer": True, "authorized_ns": now()}
    save(GATE, receipt)
    print(pin(GATE), flush=True)


def run_formal():
    plan = verified_plan()
    signed = read(GATE)
    need(signed["status"] == "pass" and signed["cycle_id"] == CYCLE
         and signed["maximum_new_submissions"] == 8 and signed["isolated_window_confirmed_by_authorizer"] is True,
         "No fixed authorization for this formal generation")
    for field in ("plan", "engineering", "readiness", "service", "runner", "operations", "cli"):
        check(signed[field])
    need(signed["runner"] == pin(Path(__file__)) and signed["service"] == pin(SERVICE), "Runner differs from gate")
    ready = read(check(signed["readiness"]))
    catalogs = {key: read(check(read(check(ref))["opened"]["catalog"])) for key, ref in ready["arms"].items()}
    FORMAL.mkdir(exist_ok=False)
    began = now()
    save(FORMAL / "OPEN.json", {"gate": pin(GATE), "plan": pin(PLAN), "began_ns": began,
                               "slot_order": [row["id"] for row in plan["slots"]]})
    all_rows = []
    halt = None
    try:
        gui, support = prepare_gui(plan)
        for row in plan["slots"]:
            folder = FORMAL / row["id"]
            if halt:
                all_rows.append({**row, "status": "not_run_after_unresolved_resource_or_submission_boundary",
                                 "observed_turn_submissions": 0})
                continue
            item = cell(folder, row, plan, gui, support, submit=True, expected_catalog=catalogs[row["arm"]])
            all_rows.append({**row, "status": item["status"], "receipt": pin(folder / "RESULT.json"),
                             "slot_consumed": item["slot_consumed"],
                             "observed_turn_submissions": item["observed_turn_submissions"]})
            if item.get("app_cleanup_failure") or item.get("gui_cleanup_failure") or item.get("submission_boundary_failure"):
                halt = row["id"]
    except Exception:
        halt = traceback.format_exc()
    finally:
        sealed = {row["id"] for row in all_rows}
        all_rows.extend({**r, "status": "not_run_after_controller_failure", "observed_turn_submissions": 0}
                        for r in plan["slots"] if r["id"] not in sealed)
        finished = {"status": "stopped" if halt else "complete", "halt": halt, "gate": pin(GATE),
                    "plan": pin(PLAN), "began_ns": began, "end_ns": now(), "slots": all_rows,
                    "model_turns_submitted": sum(row["observed_turn_submissions"] for row in all_rows),
                    "paid_api_calls": 0}
        for field in ("desktop_config", "desktop_hooks"):
            finished[field + "_unchanged"] = pin(plan[field]["path"]) == plan[field]
        save(FORMAL / "RESULT.json", finished)
        print(pin(FORMAL / "RESULT.json"), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("freeze")
    ready = sub.add_parser("preflight")
    ready.add_argument("--generation", choices=("preflight_001", "preflight_002"), required=True)
    authorize = sub.add_parser("authorize")
    authorize.add_argument("--engineering", type=Path, required=True)
    authorize.add_argument("--preflight", type=Path, required=True)
    sub.add_parser("formal")
    args = parser.parse_args()
    if args.action == "freeze":
        freeze()
    elif args.action == "preflight":
        readiness(args.generation)
    elif args.action == "authorize":
        gate(args.engineering, args.preflight)
    else:
        run_formal()


if __name__ == "__main__":
    main()
