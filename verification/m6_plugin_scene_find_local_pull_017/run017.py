"""Actual isolated 017 client, with one admitted turn per frozen slot."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from types import SimpleNamespace
import traceback

from budget import DURATION_NS, arm, close, snapshot
from runtime017 import (CAP, EFFORT, HERE, MODEL, NATIVE, RAW, SECONDS, check, configure, ctl, model_gui,
                        need, now, old, open_actual, pin, prepare_cell, read, save)


def route_tools(binding):
    routes = read(binding)["routes"]
    return {name: set(config["enabled_tools"]) for name, config in routes.items()}


def take_turn(app, actual, owner, leaf, guide, task, ledger, allowed):
    out = leaf / "turn_1"
    out.mkdir()
    thread = actual["thread_id"]
    input_parts = [{"type": "text", "text": task, "text_elements": []}]
    if guide:
        input_parts.append({"type": "localImage", "path": str(guide)})
    request = {"threadId": thread, "model": MODEL, "effort": EFFORT, "input": input_parts}
    save(out / "PROMPT.json", request)
    turn = {"status": "fail", "posted_ns": None, "turn_id": None, "ack_ns": None, "turn_terminal_ns": None,
            "final": None, "final_ns": None, "tools": [], "errors": [], "token_usage_notifications": [],
            "model_changes": []}
    starts, messages = {}, []
    try:
        begin = now()
        deadline = begin + DURATION_NS
        need(deadline + 11_000_000_000 <= owner.deadline_ns, "No complete common 540 s tool window")
        arm(ledger, begin, deadline)
        save(leaf / "SUBMISSION_INTENT.json", {"time_ns": begin, "prompt": pin(out / "PROMPT.json")})
        ident, stamp = app.send_request("turn/start", request)
        turn.update(posted_ns=stamp, request_id=ident, absolute_tool_deadline_ns=deadline)
        while True:
            failure = app.route_failure(stamp)
            if failure:
                turn["route_failure"] = failure
                raise RuntimeError("Actual model host reported a tool route issue")
            try:
                t, frame = app.read_before(min(deadline, now() + 500_000_000))
            except TimeoutError:
                if now() >= deadline:
                    raise
                continue
            app.reject_server_request(frame)
            method, body = frame.get("method"), frame.get("params") or {}
            if frame.get("id") == ident:
                turn["ack_ns"] = t
                if "error" in frame:
                    turn["start_error"] = frame["error"]
                    raise RuntimeError("Actual turn/start rejected")
                turn["turn_id"] = frame["result"]["turn"]["id"]
                continue
            need(body.get("threadId") in (None, thread), "Different source thread at actual receive")
            if method in ("item/started", "item/completed"):
                item = body["item"]
                kind = item["type"]
                need(kind not in {"commandExecution", "fileChange", "webSearch", "collabAgentToolCall",
                                  "dynamicToolCall"}, "Unexpected untethered tool action")
                if kind == "mcpToolCall":
                    need(item["tool"] in allowed.get(item["server"], ()), "Out-of-scope service or tool")
                    if method == "item/started":
                        starts[item["id"]] = {"tool": item["tool"], "server": item["server"], "at_ns": t, "item": item}
                    else:
                        turn["tools"].append({"item": item, "begin_ns": starts.get(item["id"], {}).get("at_ns"),
                                              "closed_ns": t})
                elif kind == "agentMessage" and method == "item/completed":
                    messages.append((t, item))
            if method == "thread/tokenUsage/updated":
                turn["token_usage_notifications"].append({"at_ns": t, **body})
            if method and (method.startswith("model/") or "serviceTier" in method or "rateLimit" in method):
                turn["model_changes"].append({"at_ns": t, "method": method, "params": body})
            if method == "error":
                turn["errors"].append({"at_ns": t, "event": body})
            if method == "turn/completed":
                terminal = body["turn"]
                need(turn["turn_id"] == terminal["id"], "Different terminal turn")
                turn.update(terminal=terminal, turn_terminal_ns=t)
                break
        finals = [(t, item) for t, item in messages if item.get("phase") == "final_answer"]
        if not finals:
            finals = [(t, item) for t, item in messages if item.get("phase") is None]
        if finals:
            time, msg = finals[-1]
            text_file = out / "FINAL.txt"
            text_file.write_text(msg["text"], encoding="utf-8")
            turn.update(final={"item_id": msg["id"], "artifact": pin(text_file)}, final_ns=time)
        if turn["terminal"]["status"] == "completed" and turn["final"]:
            turn["status"] = "pass"
    except Exception:
        turn["failure"] = traceback.format_exc()
        if turn["turn_id"] and turn["turn_terminal_ns"] is None:
            try:
                turn["interrupt"] = app.request("turn/interrupt", {"threadId": thread, "turnId": turn["turn_id"]},
                                                timeout_s=5)
            except Exception:
                turn["interrupt_failure"] = traceback.format_exc()
    finally:
        turn.update(started_tool_attempts=list(starts.values()), completed_messages=len(messages),
                    controller_end_ns=now())
        save(out / "TURN.json", turn)
    return turn


def host_cell(leaf, row, plan, gui, support, requests=None):
    owner = app = ledger = turn = None
    result = {"slot": row["id"], "arm": row["arm"], "began_ns": now(), "status": "fail"}
    try:
        work, owner, guide, owned = prepare_cell(leaf, row["asset"], gui, support, plan.get("guide"))
        result.update(owned_input=owned, owned_blender_pid=owner.pid, owned_blender_port=owner.port,
                      gui_ready_ns=now(), guard=old.isolated_blender(owner))
        if plan.get("wind_object_mode"):
            from wind.wind_setup import prime_object_mode
            mode = leaf / "COMMON_OBJECT_MODE.json"
            save(mode, prime_object_mode(owner))
            result["common_object_mode"] = pin(mode)
        binding, ledger = configure(leaf, work, owner, plan["services"][row["arm"]])
        result["launcher"] = pin(binding)
        app = ctl.r1.App(leaf, work.resolve(), binding)
        actual = result["opened"] = open_actual(app, binding, guide)
        result["ready_ns"] = now()
        if requests is not None:
            start = now()
            arm(ledger, start, start + min(DURATION_NS, owner.deadline_ns - start - 10_000_000_000))
            calls = []
            public = None
            for probe in requests:
                arguments = dict(probe.get("args", {}))
                if witness_at := probe.get("bind_wind_witness"):
                    matches = [witness["witness"] for witness in public["witnesses"]
                               if witness["view"] == witness_at["view"] and witness["pixel"] == witness_at["pixel"]
                               and witness["status"] == "principal_transition_observed"]
                    need(len(matches) == 1, "No unique resolved current source witness")
                    arguments["witness"] = matches[0]
                reply = old.invoke(app, actual, probe["server"], probe["tool"], arguments, calls)
                need(not reply.get("isError"), "Actual preflight tool rejected the fixed request")
                if expected_status := probe.get("expected_status"):
                    texts, images = old.blocks(reply)
                    public = json.loads(texts[0])
                    need(public["status"] == expected_status, "Wind preflight business status: " + str(public))
                    if probe.get("require_image"):
                        need(bool(images), "Actual Wind preflight image did not reach the client")
                if probe.get("expand_scene_refs"):
                    texts, _ = old.blocks(reply)
                    summary = json.loads(texts[0])
                    rows = summary.get("candidates", []) + summary.get("additional_region_refs", [])
                    refs = list(dict.fromkeys(row["evidence_ref"] for row in rows))
                    for ref in refs[:CAP - len(calls)]:
                        detail = old.invoke(app, actual, probe["server"], probe["tool"],
                            {"evidence_ref": ref, "include_image": True}, calls)
                        need(not detail.get("isError"), "Actual scene evidence detail failed")
                    result["scene_detail_refs"] = {"reported": len(refs), "requested": len(calls) - 2}
            result.update(calls=calls, status="pass")
        else:
            expected = check(plan["catalogs"][row["arm"]])
            need(read(check(actual["catalog"])) == read(expected), "Formal tool catalog drift")
            turn = take_turn(app, actual, owner, leaf, guide, plan["prompt"], ledger, route_tools(binding))
            result.update(turn=pin(leaf / "turn_1/TURN.json"), status=turn["status"])
        if owner:
            result["candidate_saves"] = [pin(p) for p in (owner.workspace/"result.blend", work/"result.blend") if p.is_file()]
    except Exception:
        result["failure"] = traceback.format_exc()
    finally:
        if ledger:
            try:
                close(ledger)
            except Exception:
                result["budget_close_failure"] = traceback.format_exc()
        if app:
            try:
                stats = result["app_close"] = app.close()
                need(not stats["forced"] and not stats["pids"] and stats["readers_joined"] and
                     stats["exit_code"] == 0, "Owned App closure unverified")
            except Exception:
                result.update(status="fail", app_cleanup_failure=traceback.format_exc())
        if owner:
            try:
                stats = result["gui_close"] = client_account.close_owned(owner, "edit")
                need(stats["process_reaped"] and stats["source_unchanged"] and stats["owned_copy_unchanged"]
                     and not stats["released_port"]["any_listener"], "Owned GUI closure or input custody failed")
            except Exception:
                result.update(status="fail", gui_cleanup_failure=traceback.format_exc())
        elif (leaf / "native").exists():
            proof = old.core.recovered_gui_startup(leaf / "native", gui, support)
            if proof:
                result["known_reaped_startup_failure"] = proof
            else:
                result["gui_cleanup_failure"] = "Owned startup cleanup proof missing"
        if turn and turn.get("turn_id"):
            try:
                path = leaf / "turn_1/STREAM_BINDING.json"
                save(path, ctl.prior.prior.archive_stream(leaf, turn))
                result["streams"] = pin(path)
            except Exception:
                result["stream_failure"] = traceback.format_exc()
        if ledger:
            try:
                proof = snapshot(ledger)
                dest = leaf / "BUDGET.json"
                save(dest, proof)
                result["budget"] = pin(dest)
            except Exception:
                result["budget_audit_failure"] = traceback.format_exc()
        actual = ctl.prior.observed_transmit(leaf)
        result["observed_turn_submissions"] = len(actual)
        result["slot_consumed"] = bool(actual) or (leaf/"SUBMISSION_INTENT.json").is_file()
        if actual and (len(actual) != 1 or actual[0]["params"] != read(leaf / "turn_1/PROMPT.json")):
            result.update(status="fail", submission_boundary_failure="Unverified actual user prompt")
        result["end_ns"] = now()
        save(leaf / "RESULT.json", result)
    print(row["id"], result["status"], result["observed_turn_submissions"], flush=True)
    return result


client_account = SimpleNamespace(close_owned=lambda owner, _: owner.close())
metered = SimpleNamespace(attempt=host_cell)


def preflight(lane, spec, generation):
    doc = read(spec)
    root = RAW / lane / "runtime" / generation
    root.mkdir(parents=True, exist_ok=False)
    started = now()
    gui, support = model_gui(lane, list({r["asset"]["sha256"]: r["asset"] for r in doc["slots"]}.values()))
    receipts, catalogs = {}, {}
    for role in "AB":
        row = next(r for r in doc["slots"] if r["arm"] == role)
        leaf = root / role
        outcome = metered.attempt(leaf, row, doc, gui, support, doc["requests"][role])
        receipts[role] = pin(leaf / "RESULT.json")
        if outcome.get("opened"):
            catalogs[role] = outcome["opened"]["catalog"]
        if outcome.get("app_cleanup_failure") or outcome.get("gui_cleanup_failure"):
            break
    equal_stock = (len(catalogs) == 2 and
                   read(check(catalogs["A"]))[NATIVE] == read(check(catalogs["B"]))[NATIVE])
    ready = equal_stock and all(read(check(ref))["status"] == "pass" and
                               read(check(ref))["observed_turn_submissions"] == 0 for ref in receipts.values())
    save(root / "RESULT.json", {"status": "pass" if ready else "fail", "assets": pin(spec), "arms": receipts,
                                "catalogs": catalogs, "native_catalog_equal": equal_stock,
                                "wall_ns": now() - started, "models": 0})


def formal(lane, spec):
    plan = read(spec)
    gate = read(check(plan["engineering"]))
    need(gate["status"] == "pass" and read(check(plan["entry"]))["status"] == "pass",
         "Engine or actual App entry qualification missing")
    for source in plan["sources"]:
        check(source)
    need(len(plan["slots"]) == (4 if lane == "scene" else 2)
         and len({row["id"] for row in plan["slots"]}) == len(plan["slots"]), "Invalid frozen slot schedule")
    directory = RAW / lane / "runtime/formal_001"
    directory.mkdir(parents=True, exist_ok=False)
    started = now()
    records = []
    gui, support = model_gui(lane, list({r["asset"]["sha256"]: r["asset"] for r in plan["slots"]}.values()))
    failure = None
    try:
        for row in plan["slots"]:
            if failure:
                records.append({**row, "status": "unrun_boundary", "observed_turn_submissions": 0})
                continue
            leaf = directory / row["id"]
            result = metered.attempt(leaf, row, plan, gui, support)
            records.append({**row, "receipt": pin(leaf / "RESULT.json"),
                            "observed_turn_submissions": result["observed_turn_submissions"], "status": result["status"]})
            if any(result.get(key) for key in ("app_cleanup_failure", "gui_cleanup_failure",
                                                "submission_boundary_failure", "budget_audit_failure")):
                failure = "owned_lifetime_or_budget_boundary_unresolved"
    finally:
        save(directory / "RESULT.json", {"status": "stopped" if failure else "complete", "failure": failure,
              "plan": pin(spec), "slots": records, "wall_ns": now() - started,
              "actual_submissions": sum(row["observed_turn_submissions"] for row in records), "paid_api": 0})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("lane", choices=("scene", "wind"))
    p.add_argument("stage", choices=("preflight", "formal"))
    p.add_argument("spec", type=Path)
    p.add_argument("--generation", default="preflight_001")
    p.add_argument("--confirm", action="store_true")
    args = p.parse_args()
    old.accounting.install(metered, ctl, client_account, save)
    if args.stage == "preflight":
        preflight(args.lane, args.spec, args.generation)
    else:
        need(args.confirm, "Explicit owner release after independent engineering required")
        formal(args.lane, args.spec)
