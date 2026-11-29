"""Freeze and execute the four independent 016 formal native modeling sessions."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from types import SimpleNamespace
import traceback

from audit_capture import capture
from runtime016 import (ACCOUNTING, CAP, CONTRACT, CYCLE, EFFORT, HERE, MODEL, NATIVE, NATIVE_TOOLS, OBSERVE, OBSERVER,
                        OBSERVATION_TOOL, ORDER, PUBLIC, RELAY, ROOT, RUNTIME, SECONDS, accounting, actual_native,
                        check, configure, core, ctl, isolated_blender, launcher_receipts, need, now, open_app, pin,
                        prepare_cell, prepare_gui, public, read, save)


PLAN = RUNTIME / "PLAN.json"
GATE = RUNTIME / "RUN_GATE.json"
FORMAL = RUNTIME / "formal_001"
FORMAL_SECONDS = min(540, SECONDS)
TEARDOWN_NS = 10_000_000_000
SEND_MARGIN_NS = 1_000_000_000


def slot_order():
    return [{"id": f"s{2 * pair + position + 1:02}", "pair": pair + 1, "position": position + 1, "arm": arm}
            for pair, order in enumerate(ORDER) for position, arm in enumerate(order)]


def source_files(extra):
    names = ("model016.py", "runtime016.py", "preflight016.py", "native_relay016.py", "observe016.py", "native016.py",
             "render_common.py", "audit_capture.py", "audit_native_snapshot.py")
    return core.pinned_runtime_sources([ACCOUNTING, *(HERE / file for file in names), *extra])


def readiness(preflight, reopen):
    refs = {"preflight": pin(preflight), "independent_reopen": pin(reopen)}
    plain = read(check(refs["preflight"]))
    independent = read(check(refs["independent_reopen"]))
    need(check(refs["preflight"]).is_relative_to(RUNTIME.resolve()) and check(refs["independent_reopen"]).is_relative_to(
         ROOT.resolve()), "Real engineering receipts outside this cycle")
    need(plain["status"] == "pass" and plain["contract"] == CONTRACT and plain["model_submissions"] == 0
         and plain["fixture"] == pin(PUBLIC) and plain["native"] == actual_native() and plain["native_catalogs_equal"]
         and set(plain["arms"]) == {"A", "B"} and independent["status"] == "pass", "Real native/observer gate missing")
    for item in (*core.contained_pins(plain), *core.contained_pins(independent)):
        check(item)
    catalogs = {name: read(check(ref)) for name, ref in plain["catalogs"].items()}
    need(catalogs["A"][NATIVE] == catalogs["B"][NATIVE] and set(catalogs["A"]) == {NATIVE}
         and set(catalogs["B"]) == {NATIVE, OBSERVE} and set(catalogs["B"][OBSERVE]) == {OBSERVATION_TOOL},
         "B must only add the read-only observation")
    return refs, plain["catalogs"]


def freeze(preflight, reopen, extra):
    fixture = public()
    gates, catalogs = readiness(preflight, reopen)
    save(PLAN, {"cycle_id": CYCLE, "contract": CONTRACT, "public_fixture": pin(PUBLIC), "prompt": fixture["prompt"],
                "asset": fixture["current_blend"], "guide": fixture["guide"], "view": fixture["view_config"],
                "slots": slot_order(), "model": MODEL, "effort": EFFORT, "operation_seconds": FORMAL_SECONDS,
                "owned_teardown_reserve_ns": TEARDOWN_NS, "send_margin_ns": SEND_MARGIN_NS,
                "tool_cap": CAP, "model_submissions_cap": 4, "same_native_tools": sorted(NATIVE_TOOLS),
                "gates": gates, "catalogs": catalogs, "native": actual_native(), "sources": source_files(extra),
                "cli": pin(ctl.r1.old_app.CLI), "shell_sandbox": "read-only", "approval_policy": "never",
                "desktop_config": pin(Path("D:/hefe/.codex/config.toml")),
                "desktop_hooks": pin(Path("D:/hefe/.codex/hooks.json"))})
    print(pin(PLAN), flush=True)


def verify():
    plan = read(PLAN)
    for p in core.contained_pins(plan):
        check(p)
    fixture = public(check(plan["public_fixture"]))
    refs, catalogs = readiness(check(plan["gates"]["preflight"]), check(plan["gates"]["independent_reopen"]))
    need(plan["cycle_id"] == CYCLE and plan["contract"] == CONTRACT and plan["slots"] == slot_order()
         and plan["prompt"] == fixture["prompt"] and plan["asset"] == fixture["current_blend"]
         and plan["guide"] == fixture["guide"] and plan["view"] == fixture["view_config"]
         and plan["gates"] == refs and plan["catalogs"] == catalogs and plan["native"] == actual_native()
         and plan["model_submissions_cap"] == 4 and plan["tool_cap"] == CAP
         and plan["operation_seconds"] == FORMAL_SECONDS and plan["owned_teardown_reserve_ns"] == TEARDOWN_NS
         and plan["send_margin_ns"] == SEND_MARGIN_NS
         and (plan["model"], plan["effort"]) == (MODEL, EFFORT) and plan["same_native_tools"] == sorted(NATIVE_TOOLS)
         and all(p in plan["sources"] for p in source_files([])), "Formal study inputs changed")
    return plan, fixture


def authorize(confirm):
    need(confirm, "Explicit coordinator authorization required")
    plan, _ = verify()
    need(not FORMAL.exists(), "Formal batch already opened")
    save(GATE, {"status": "pass", "cycle_id": CYCLE, "plan": pin(PLAN), "runner": pin(Path(__file__)),
                "independent_reopen": plan["gates"]["independent_reopen"], "maximum_new_submissions": 4,
                "coordinator_release_confirmed": True, "at_ns": now()})
    print(pin(GATE), flush=True)


def allowed_tool_events(arm):
    return {NATIVE: NATIVE_TOOLS, **({OBSERVE: {OBSERVATION_TOOL}} if arm == "B" else {})}


def take_turn(app, opened, owner, folder, guide, plan, arm):
    thread = opened["thread_id"]
    out = folder / "turn_1"
    out.mkdir()
    request = {"threadId": thread, "model": MODEL, "effort": EFFORT, "input": [
        {"type": "text", "text": plan["prompt"]["text"], "text_elements": []},
        {"type": "localImage", "path": str(guide.resolve())}]}
    save(out / "PROMPT.json", request)
    clock = ctl.prior.sample_clock("before_submission")
    turn = {"status": "fail", "posted_ns": None, "turn_id": None, "ack_ns": None,
            "turn_terminal_ns": None, "final": None, "final_ns": None, "token_usage_notifications": [],
            "model_changes": [], "errors": [], "tools": []}
    starts, messages = {}, []
    try:
        available = owner.deadline_ns - now()
        turn["native_remaining_before_submission_ns"] = available
        need(available >= FORMAL_SECONDS * 10**9 + TEARDOWN_NS + SEND_MARGIN_NS,
             "Owned GUI does not leave the entire fixed prompt window before submission")
        save(folder / "SUBMISSION_INTENT.json", {"one_shot": True, "at_ns": now(),
             "prompt": pin(out / "PROMPT.json"), "guide": pin(guide)})
        rid, posted = app.send_request("turn/start", request)
        absolute = posted + FORMAL_SECONDS * 10**9
        turn.update(posted_ns=posted, request_id=rid, deadline_ns=absolute, native_deadline_ns=owner.deadline_ns)
        need(owner.deadline_ns >= absolute + TEARDOWN_NS, "Unexpected send overrun after submission")
        while True:
            if failure := app.route_failure(posted):
                turn["route_failure"] = failure
                raise RuntimeError("Actual tool host route failed")
            try:
                stamp, row = app.read_before(min(absolute, now() + 500_000_000))
            except TimeoutError:
                if now() < absolute:
                    continue
                raise
            app.reject_server_request(row)
            method, args = row.get("method"), row.get("params") or {}
            if row.get("id") == rid:
                turn["ack_ns"] = stamp
                if "error" in row:
                    turn["start_error"] = row["error"]
                    raise RuntimeError("turn/start rejected by actual App Server")
                turn["turn_id"] = row["result"]["turn"]["id"]
                continue
            need(args.get("threadId") in (None, thread), "Observed another thread event")
            if method in {"item/started", "item/completed"}:
                item = args["item"]
                kind = item["type"]
                need(kind not in {"commandExecution", "fileChange", "webSearch", "collabAgentToolCall", "imageView",
                                  "dynamicToolCall"}, "Unauthorized operation in the actual model route")
                if kind == "mcpToolCall":
                    known = allowed_tool_events(arm)
                    need(item["tool"] in known.get(item["server"], ()), "Out-of-scope actual MCP action")
                    if method == "item/started":
                        starts[item["id"]] = {"tool": item["tool"], "server": item["server"], "at_ns": stamp, "item": item}
                        need(len(starts) <= CAP, "Frozen 30-attempt cap exceeded")
                    else:
                        turn["tools"].append({"item": item, "begin_ns": starts.get(item["id"], {}).get("at_ns"),
                                              "closed_ns": stamp})
                elif kind == "agentMessage" and method == "item/completed":
                    messages.append((stamp, item))
            if method == "thread/tokenUsage/updated":
                turn["token_usage_notifications"].append({"at_ns": stamp, **args})
            if method and (method.startswith("model/") or "serviceTier" in method or "rateLimit" in method):
                turn["model_changes"].append({"at_ns": stamp, "method": method, "params": args})
            if method == "error":
                turn["errors"].append({"at_ns": stamp, "event": args})
            if method == "turn/completed":
                terminal = args["turn"]
                need(terminal["id"] == turn["turn_id"], "Incorrect turn terminal")
                turn.update(terminal=terminal, turn_terminal_ns=stamp)
                break
        final = [entry for entry in messages if entry[1].get("phase") == "final_answer"]
        if not final:
            final = [entry for entry in messages if entry[1].get("phase") is None]
        if final:
            stamp, message = final[-1]
            artifact = out / "FINAL.txt"
            with artifact.open("xb") as stream:
                stream.write(message["text"].encode("utf8"))
            turn.update(final={"item_id": message["id"], "phase": message.get("phase"), "artifact": pin(artifact)},
                        final_ns=stamp)
        if turn["terminal"]["status"] == "completed" and turn["final"]:
            turn["status"] = "pass"
    except Exception:
        turn["failure"] = traceback.format_exc()
        if turn.get("turn_id") and turn["turn_terminal_ns"] is None:
            try:
                turn["interrupt"] = app.request("turn/interrupt", {"threadId": thread, "turnId": turn["turn_id"]},
                                                timeout_s=5)
            except Exception:
                turn["interrupt_failure"] = traceback.format_exc()
    finally:
        turn.update(started_tool_attempts=list(starts.values()), controller_end_ns=now())
        save(out / "TURN.json", turn)
        save(folder / "CLOCK_BRIDGE.json", [clock, ctl.prior.sample_clock("after_terminal_or_failure")])
    return turn


def audit(owner, folder, phase):
    path = folder / "audit" / phase
    result = capture(owner.host, owner.port, owner.pid, path, phase=phase)
    return {"receipt": pin(path / "RESULT.json"), "status": result["status"]}


def close_owned(owner, unused_mode):
    return owner.close()


def run_attempt(folder, row, plan, fixture, gui, support, common):
    folder.mkdir(parents=True, exist_ok=False)
    result = {"status": "fail", "slot": row["id"], "arm": row["arm"], "pair": row["pair"], "began_ns": now(),
              "model": MODEL, "effort": EFFORT, "current_blend": fixture["current_blend"], "guide": fixture["guide"]}
    stage = "own_private_gui"
    owner = app = turn = None
    try:
        work, owner, guide = prepare_cell(folder, fixture, gui, support)
        result.update(gui_ready_ns=now(), owned_blender_pid=owner.pid, owned_blender_port=owner.port,
                      owned_input=pin(owner.workspace / "input.blend"))
        result["guard"] = isolated_blender(owner)
        result["audit_initial"] = audit(owner, folder, "initial")
        need(result["audit_initial"]["status"] == "captured", "No actual initial native context to support editing")
        stage = "actual_native_app"
        link = configure(folder, work, owner, row["arm"])
        result["launcher"] = pin(link)
        app = ctl.r1.App(folder, work.resolve(), link)
        opened = result["opened"] = open_app(app, link, guide.resolve())
        need(read(check(opened["catalog"])) == common, "Formal tool specifications differ from zero-model qualification")
        result["ready_ns"] = now()
        stage = "formal_once"
        turn = take_turn(app, opened, owner, folder, guide, plan, row["arm"])
        result.update(turn=pin(folder / "turn_1/TURN.json"), status=turn["status"])
        saved = owner.workspace / fixture["owned_delivery_relative"]
        result["delivery"] = pin(saved) if saved.is_file() else None
        result["delivery_observed_ns"] = now() if saved.is_file() else None
        result["audit_final"] = audit(owner, folder, "terminal")
    except Exception:
        result.update(failure=traceback.format_exc(), failure_stage=stage)
    finally:
        if app:
            try:
                closed = result["app_close"] = app.close()
                need(not closed["forced"] and not closed["pids"] and closed["readers_joined"] and
                     closed["exit_code"] == 0, "Owned application did not stop")
            except Exception:
                result.update(status="fail", app_cleanup_failure=traceback.format_exc())
            try:
                result["connectors"] = launcher_receipts(folder, result["app_close"], owner.identity_tools)
            except Exception:
                result.update(status="fail", connector_receipt_failure=traceback.format_exc())
        if owner:
            try:
                closed = result["blender_close"] = client_account.close_owned(owner, "edit")
                need(closed["process_reaped"] and closed["source_unchanged"] and not closed["released_port"]["any_listener"]
                     and closed["owned_copy_unchanged"], "Original or private input was overwritten or GUI was not reaped")
                quit_cache = owner.workspace / "temp/quit.blend"
                result["ordinary_private_quit_cache"] = pin(quit_cache) if quit_cache.is_file() else None
            except Exception:
                result.update(status="fail", gui_cleanup_failure=traceback.format_exc())
        elif (folder / "native").exists():
            closed = core.recovered_gui_startup(folder / "native", gui, support)
            result["known_reaped_startup_failure" if closed else "gui_cleanup_failure"] = closed or "Missing startup teardown"
        observed = ctl.prior.observed_transmit(folder)
        result["observed_turn_submissions"] = len(observed)
        result["slot_consumed"] = bool(observed) or (folder / "SUBMISSION_INTENT.json").is_file()
        if observed:
            expected = read(folder / "turn_1/PROMPT.json")
            if len(observed) != 1 or observed[0]["params"] != expected:
                result.update(status="fail", submission_boundary_failure="Unexpected actual prompt, attachment or cardinality")
        if turn and turn.get("turn_id"):
            try:
                stream = ctl.prior.prior.archive_stream(folder, turn)
                path = folder / "turn_1/STREAM_BINDING.json"
                save(path, stream)
                result["streams"] = pin(path)
            except Exception:
                result.update(status="fail", stream_failure=traceback.format_exc())
        result["private_blender_outputs"] = [pin(path) for path in sorted((folder / "native").rglob("*.blend*"))
             if path.is_file() and path.name != "input.blend"]
        result["end_ns"] = now()
        save(folder / "RESULT.json", result)
    print(row["id"], folder.name, result["status"], result["observed_turn_submissions"], flush=True)
    return result


client_account = SimpleNamespace(close_owned=close_owned)
metered = SimpleNamespace(attempt=run_attempt)


def one_slot(folder, row, plan, fixture, gui, support, catalog):
    folder.mkdir()
    attempts = []
    for offset in (1, 2):
        leaf = folder / f"attempt_{offset:03}"
        result = metered.attempt(leaf, row, plan, fixture, gui, support, catalog)
        attempts.append(pin(leaf / "RESULT.json"))
        halt = any(result.get(key) for key in ("gui_cleanup_failure", "app_cleanup_failure",
                                              "submission_boundary_failure"))
        if result["slot_consumed"] or halt:
            break
    value = {**row, "status": result["status"], "attempts": attempts, "receipt": attempts[-1],
             "observed_turn_submissions": result["observed_turn_submissions"],
             "slot_consumed": result["slot_consumed"], "halt": halt}
    save(folder / "RESULT.json", value)
    return value


def formal():
    plan, fixture = verify()
    gate = read(GATE)
    need(gate["status"] == "pass" and gate["cycle_id"] == CYCLE and gate["plan"] == pin(PLAN)
         and gate["coordinator_release_confirmed"] and gate["runner"] == pin(Path(__file__))
         and gate["maximum_new_submissions"] == 4, "No coordinator-authorized exact run")
    FORMAL.mkdir(exist_ok=False)
    save(FORMAL / "OPEN.json", {"gate": pin(GATE), "plan": pin(PLAN), "controller_pid": os.getpid(),
                               "at_ns": now(), "slot_order": [row["id"] for row in plan["slots"]]})
    accounting.install(metered, ctl, client_account, save)
    began, results, failure = now(), [], None
    try:
        gui, support = prepare_gui(fixture)
        for row in plan["slots"]:
            if failure:
                results.append({**row, "status": "not_run_after_unresolved_boundary", "observed_turn_submissions": 0})
                continue
            item = one_slot(FORMAL / row["id"], row, plan, fixture, gui, support,
                            read(check(plan["catalogs"][row["arm"]])))
            results.append(item)
            if item["halt"]:
                failure = "Owned cleanup or actual one-shot boundary could not be proven"
    except Exception:
        failure = traceback.format_exc()
    finally:
        finished = {row["id"] for row in results}
        for row in plan["slots"]:
            if row["id"] in finished:
                continue
            attempts = list((FORMAL / row["id"]).glob("attempt_*"))
            used = [p for p in attempts if (p / "SUBMISSION_INTENT.json").exists() or ctl.prior.observed_transmit(p)]
            count = sum(len(ctl.prior.observed_transmit(p)) for p in used)
            results.append({**row, "status": "unknown_partial_attempt" if used else "not_run",
                            "observed_turn_submissions": count, "slot_consumed": bool(used)})
        ending = {"status": "stopped" if failure else "complete", "failure": failure, "plan": pin(PLAN),
                  "gate": pin(GATE), "slots": results, "begin_ns": began, "end_ns": now(),
                  "model_turns_submitted": sum(row["observed_turn_submissions"] for row in results),
                  "paid_api_calls": 0,
                  "desktop_config_unchanged": pin(plan["desktop_config"]["path"]) == plan["desktop_config"],
                  "desktop_hooks_unchanged": pin(plan["desktop_hooks"]["path"]) == plan["desktop_hooks"]}
        save(FORMAL / "RESULT.json", ending)
        print(pin(FORMAL / "RESULT.json"), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    stage = cli.add_subparsers(dest="stage", required=True)
    draft = stage.add_parser("freeze")
    draft.add_argument("--preflight", type=Path, required=True)
    draft.add_argument("--reopen", type=Path, required=True)
    draft.add_argument("--source", type=Path, action="append", default=[])
    permit = stage.add_parser("authorize")
    permit.add_argument("--confirm-model-launch", action="store_true")
    stage.add_parser("formal")
    args = cli.parse_args()
    if args.stage == "freeze":
        freeze(args.preflight, args.reopen, args.source)
    elif args.stage == "authorize":
        authorize(args.confirm_model_launch)
    else:
        formal()
