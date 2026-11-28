"""Ten frozen Pro slots with a presentation-only description relay."""

from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import importlib.util
import json
from pathlib import Path
import secrets
import traceback


HERE = Path(__file__).resolve().parent
VERIFY = HERE.parents[1]
ENTRY = VERIFY / "m6_plugin_nearest_entry_002/consumer/run.py"
spec = importlib.util.spec_from_file_location("nearest_guidance_entry", ENTRY)
entry = importlib.util.module_from_spec(spec)
spec.loader.exec_module(entry)
previous, r1 = entry.previous, entry.r1
check, need, pin, read, save, NOW = entry.check, entry.need, entry.pin, entry.read, entry.save, entry.NOW
MODEL, EFFORT, CAP, SECONDS = entry.MODEL, entry.EFFORT, entry.CAP, entry.SECONDS
CYCLE = "M6-PLUGIN-NEAREST-GUIDANCE-003"
ROOT = Path("D:/HumanEye/runs") / CYCLE
RAW = ROOT / "runtime"
TRIAL = ROOT / "TRIAL_PLAN.json"
GATE = ROOT / "FORMAL_RUN_GATE.json"
RELAY = HERE.parent / "relay/relay.py"
DIRECT_002 = entry.RAW / "qualification_001/RESULT.json"
OBSERVE = "human_eye_scene_observe"
CASE_ORDER = ("X1", "B02_007", "X3", "B02_018", "X1_pair")
ARM_ORDER = ("AB", "BA", "BA", "AB", "AB")
HINT = ("For the nearest surfaces to one named mesh across the scene, call human_eye_surface_nearest "
        "with target.name (target.id for a directory ID).")


def launch_config(work, link):
    settings = r1.child_settings(work, None)
    if link is not None:
        bound = read(link)
        settings["mcp_servers.current_scene"] = {
            "command": str(r1.old_app.PYTHON),
            "args": ["-I", "-B", str(RELAY), "--arm", bound["arm"], "--audit-dir", bound["relay_archive"],
                     "--service-config", str(check(bound["config"]))],
            "cwd": str(work), "required": True, "startup_timeout_sec": 90, "tool_timeout_sec": 45,
            "enabled_tools": sorted(entry.TOOLS),
            "tools": {name: {"approval_mode": mode} for name, mode in entry.PERMISSIONS.items()},
        }
    return settings


r1.old_app.frozen_settings = launch_config


def make_link(folder, arm, edition, endpoint):
    # Retain the controlled 002 live service config, without using its direct app switch.
    link = entry.direct_link(folder, edition, endpoint[0], endpoint[1])
    final = folder / "GUIDANCE_BINDING.json"
    save(final, {"arm": arm, "config": read(link)["config_pin"], "relay_archive": str(folder / "relay")})
    return final


def effective(app, work, link):
    cfg = app.request("config/read", {"cwd": str(work), "includeLayers": False})["config"]
    expected = launch_config(work, link)
    scalar = ("model", "model_reasoning_effort", "model_provider", "approval_policy", "sandbox_mode",
              "notify", "web_search", "project_doc_max_bytes")
    need(all(cfg[name] == expected[name] for name in scalar), "effective Pro model or app authority differs")
    features = {name: expected[f"features.{name}"] for name in r1.old_app.DENY_FEATURES}
    need(all(cfg["features"].get(name) is value for name, value in features.items()),
         "effective R2 isolation differs")
    servers = cfg["mcp_servers"]
    need(all(key == "current_scene" or row.get("enabled") is False for key, row in servers.items()),
         "foreign tool server operating")
    seen, target = servers["current_scene"], expected["mcp_servers.current_scene"]
    need(all(seen[name] == target[name] for name in ("command", "args", "cwd", "required"))
         and set(seen["enabled_tools"]) == entry.TOOLS and seen.get("disabled_tools") in (None, []),
         "effective relay or production catalog selection differs")
    permission = {name: tool.get("approval_mode") for name, tool in seen["tools"].items()}
    need(permission == entry.PERMISSIONS, "effective tool approval differs")
    requirements = app.request("configRequirements/read", {})
    policies = (requirements.get("requirements") or {}).get("allowedApprovalPolicies")
    need(policies is None or "never" in policies, "managed policy blocks isolated consumer")
    save(app.folder / "MANAGED_REQUIREMENTS.json", requirements)
    return {"settings": {key: cfg[key] for key in scalar}, "features": features,
            "tool_permissions": permission, "server": seen,
            "managed_requirements": pin(app.folder / "MANAGED_REQUIREMENTS.json")}


def app_session(app, folder, work, link, receipt, edition):
    receipt["initialize"] = app.launch()
    receipt["app_pid"] = app.process.pid
    receipt["effective"] = effective(app, work, link)
    receipt["account"] = r1.account(app)
    models = app.request("model/list", {"includeHidden": True, "limit": 100}, timeout_s=20)
    model, = [entry for entry in models["data"] if entry["id"] == MODEL or entry["model"] == MODEL]
    need(any(row["reasoningEffort"] == EFFORT for row in model["supportedReasoningEfforts"]),
         "fixed Pro model or effort unavailable")
    opened = r1.open_cell(app, work)
    save(folder / "THREAD_START.json", opened)
    receipt["thread_id"] = opened["thread"]["id"]
    catalog = entry.actual_catalog(app, receipt["thread_id"])
    receipt["catalog"] = pin(folder / "VISIBLE_CATALOG.json")
    receipt["startup_identity"] = entry.actual_identity(entry.audit_rows(folder), edition)
    return catalog


def finish_app(folder, app, edition, receipt):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    kernel.GetExitCodeProcess.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel.CloseHandle.restype = wintypes.BOOL
    handles = {}
    launches = sorted((folder / "relay").glob("relay_*/LAUNCH.json"))
    processes = []
    try:
        owned_pids = set(app.job.pids()) if app.job else set()
        for path in launches:
            observed = read(path)
            for role, pid in (("relay", observed["relay_pid"]), ("production", observed["service_pid"])):
                record = {"role": role, "pid": pid, "launch": pin(path),
                          "in_job_before_close": pid in owned_pids}
                processes.append(record)
                if pid in owned_pids:
                    handle = kernel.OpenProcess(0x101000, False, pid)
                    if handle:
                        handles[pid] = handle
                    else:
                        record["open_process_error"] = ctypes.get_last_error()
    finally:
        try:
            receipt["app_closed"], closed = entry.close_app(app)
            for record in processes:
                handle = handles.get(record["pid"])
                if handle:
                    record["signalled_after_close"] = kernel.WaitForSingleObject(handle, 0) == 0
                    code = wintypes.DWORD()
                    if kernel.GetExitCodeProcess(handle, ctypes.byref(code)):
                        record["exit_code"] = code.value
        finally:
            for handle in handles.values():
                kernel.CloseHandle(handle)
            receipt["process_exits"] = processes
    need(closed and receipt["app_closed"]["readers_joined"], "owned app readers or processes did not close")
    need(all(record.get("signalled_after_close", True) for record in processes),
         "tracked relay or production process did not terminate")
    receipt["production_audit"] = pin(folder / "AUDIT.jsonl")
    receipt["relay_self_close"] = [pin(path) for path in sorted((folder / "relay").glob("relay_*/RESULT.json"))]
    directories = [path for path in (folder / "relay").glob("relay_*") if path.is_dir()]
    need(launches and len(launches) == len(directories), "missing actual relay process launch evidence")
    receipt["closed_startup_identity"] = entry.actual_identity(entry.audit_rows(folder), edition)


def launch_qualification(folder, edition):
    folder.mkdir(parents=True, exist_ok=False)
    archived = folder / "RUNNER.py"
    archived.write_bytes(Path(__file__).read_bytes())
    relay_archived = folder / "RELAY.py"
    relay_archived.write_bytes(RELAY.read_bytes())
    aggregate = {"status": "fail", "science_invocations": 0, "blender_started": 0,
                 "source": pin(Path(__file__)), "relay_source": pin(RELAY), "cli": pin(r1.old_app.CLI),
                 "candidate": pin(entry.CANDIDATE), "sides": {},
                 "archived_sources": [pin(archived), pin(relay_archived)]}
    catalog = {}
    for arm in "AB":
        side = folder / arm
        work = side / "work"
        work.mkdir(parents=True)
        data = {"status": "fail", "arm": arm, "science_invocations": 0, "blender_started": 0}
        app = None
        try:
            link = make_link(side, arm, edition, ("127.0.0.1", 9))
            app = r1.App(side, work, link)
            catalog[arm] = app_session(app, side, work, link, data, edition)
            data["status"] = "pass"
        except Exception:
            data["setup_error"] = traceback.format_exc()
        finally:
            if app is not None:
                try:
                    finish_app(side, app, edition, data)
                except Exception:
                    data["status"] = "fail"
                    data["closure_error"] = traceback.format_exc()
            save(side / "RESULT.json", data)
            aggregate["sides"][arm] = pin(side / "RESULT.json")
    try:
        need(all(read(check(path))["status"] == "pass" for path in aggregate["sides"].values()),
             "actual app qualification failed")
        reference = read(DIRECT_002)
        need(reference["status"] == "pass" and check(reference["installed"]) == entry.CANDIDATE.resolve(),
             "wrong accepted direct catalog reference")
        base = read(check(reference["catalog"]))
        expected = {**base, OBSERVE: {**base[OBSERVE], "description": HINT + " " + base[OBSERVE]["description"]}}
        need(catalog["A"] == base and catalog["B"] == expected,
             "actual model-visible catalog has changed fields outside one approved prefix")
        save(folder / "CATALOGS.json", catalog)
        aggregate.update(status="pass", catalogs=pin(folder / "CATALOGS.json"), direct_catalog=reference["catalog"])
    except Exception:
        aggregate["failure"] = traceback.format_exc()
    save(folder / "RESULT.json", aggregate)
    print(folder / "RESULT.json", aggregate["status"], flush=True)
    return aggregate["status"] == "pass"




def wire_packets(directory, rows, direction):
    payload = (directory / (direction.upper() + ".bin")).read_bytes()
    for row in rows:
        if row["direction"] != direction:
            continue
        offset = row["offset"]
        yield row, json.loads(payload[offset:offset + row["nbytes"]])


def read_relay(folder, window):
    """Join byte offsets with real app-compatible QPC timestamps, without rewriting any reply."""
    calls = []
    for directory in sorted((folder / "relay").glob("relay_*")):
        rows = [json.loads(line) for line in (directory / "CLOCKS.jsonl").read_bytes().splitlines()]
        sent = {row["id"]: (row, body) for row, body in wire_packets(directory, rows, "client_tx")
                if body.get("method") == "tools/call"}
        returns = {row["id"]: (row, body) for row, body in wire_packets(directory, rows, "client_rx")
                   if "result" in body or "error" in body}
        for request_id, (received, request) in sent.items():
            if not window[0] <= received["at_ns"] <= window[1]:
                continue
            reply, response = returns.get(request_id, (None, None))
            calls.append({"relay": directory.name, "request": request, "response": response,
                          "request_id": request_id, "begin_ns": received["at_ns"],
                          "closed_ns": reply["at_ns"] if reply else None, "request_bytes": received,
                          "response_bytes": reply})
    return sorted(calls, key=lambda item: item["begin_ns"])


def tool_elapsed(calls, until):
    intervals = sorted((call["begin_ns"], min(until, call["closed_ns"]))
                       for call in calls if call["closed_ns"] is not None and call["begin_ns"] <= until)
    total = 0
    end = 0
    for begin, finish in intervals:
        total += max(0, finish - max(begin, end))
        end = max(end, finish)
    return total


def archive_turn(folder, receipt, edition):
    turn, = receipt["turns"]
    actual = entry.correlate_turn(turn, entry.audit_rows(folder), edition)
    need(not actual["write_events"], "write in actual production audit")
    posted = turn["posted_ns"]
    limit = turn.get("turn_terminal_ns") or turn["controller_end_ns"]
    calls = read_relay(folder, (posted, limit)) if posted is not None else []
    actual.update(operational_relay_calls=calls, submitted_ns=posted, terminal_ns=limit)
    actual["production_reply_wait_by_terminal_union_ns"] = tool_elapsed(calls, limit)
    if turn["final_ns"] is not None:
        actual["production_reply_wait_by_final_union_ns"] = tool_elapsed(calls, turn["final_ns"])
    evidence = folder / "turn_1/CALL_EVIDENCE.json"
    save(evidence, actual)
    receipt["call_evidence"] = pin(evidence)
    if turn["turn_id"] and turn["final"]:
        stream = entry.prior_consumer.archive_stream(folder, turn)
        stream_path = folder / "turn_1/STREAM_BINDING.json"
        save(stream_path, stream)
        receipt["stream_binding"] = pin(stream_path)


def verify_trial():
    plan = read(TRIAL)
    need((plan["model"], plan["effort"], plan["session_seconds"], plan["tool_limit"]) == (MODEL, EFFORT, SECONDS, CAP),
         "frozen trial model settings differ")
    cases = {case["case_id"]: case for case in plan["cases"]}
    need(len(plan["cases"]) == len(cases) and set(cases) == set(CASE_ORDER), "wrong trial question IDs")
    expected = [(f"s{offset:02}", case, arm)
                for offset, (case, arm) in enumerate(
                    ((case, arm) for case, arms in zip(CASE_ORDER, ARM_ORDER) for arm in arms), 1)]
    need([(slot["slot"], slot["case_id"], slot["arm"]) for slot in plan["slots"]] == expected,
         "frozen AB/BA slot sequence differs")
    for case in cases.values():
        check(case["asset"])
        entry.prior_consumer.fixture_spec(case)
        need(isinstance(case["prompt"], str) and case["prompt"].strip(), "missing natural question")
    return plan, cases


def authorize(qualification):
    grant = read(GATE)
    need(grant["status"] == "pass" and check(grant["trial"]) == TRIAL.resolve()
         and check(grant["qualification"]) == qualification.resolve(), "formal gate is unbound")
    relay_gate = check(grant["relay_check"])
    need(relay_gate.is_relative_to(ROOT.resolve()) and read(relay_gate)["status"] == "pass",
         "independent actual Blender/protocol qualification absent")
    qualified = read(qualification)
    need(qualified["status"] == "pass" and qualified["science_invocations"] == 0
         and qualified["blender_started"] == 0 and check(qualified["source"]) == Path(__file__).resolve()
         and check(qualified["relay_source"]) == RELAY.resolve()
         and check(qualified["candidate"]) == entry.CANDIDATE.resolve()
         and check(qualified["cli"]) == r1.old_app.CLI.resolve(), "qualified executable or source differs")
    return read(check(qualified["catalogs"]))


def actual_slot(slot, case, stage, edition, expected, gui_api):
    folder = stage / slot["slot"]
    work = folder / "work"
    work.mkdir(parents=True, exist_ok=False)
    arm = slot["arm"]
    result = {"status": "fail", "slot": slot["slot"], "arm": arm, "case_id": slot["case_id"],
              "kind": case.get("kind"), "turns": [], "science_invocations": 0, "began_ns": NOW(),
              "failures": [], "native_read_tools_registered": False}
    prior, gui, support = gui_api
    owner = app = before = None
    try:
        access = {"cycle_id": CYCLE, "status": "available", "token": secrets.token_hex(16)}
        asset = pin(check(case["asset"]))
        result["asset"] = asset
        owner = gui.Owned(folder / "native", asset, support, access)
        result["GUI_ready_ns"] = NOW()
        before = prior.loadsnap(owner, "BEFORE", folder)
        entry.prior_consumer.fixture_bound(case, before)
        link = make_link(folder, arm, edition, (owner.host, owner.port))
        app = r1.App(folder, work, link)
        catalog = app_session(app, folder, work, link, result, edition)
        need(catalog == expected[arm], "actual live catalog differs from approved A/B description")
        result["ready_ns"] = NOW()
        # A persisted submission boundary makes any consumed or ambiguous slot unrecoverable by retry.
        save(folder / "SUBMISSION_BOUNDARY.json", {"slot": slot["slot"], "thread_id": result["thread_id"],
                                                    "at_ns": NOW(), "attempt_cap": 1})
        result["science_invocations"] = 1
        turn = entry.take_turn(app, result["thread_id"], case["prompt"], folder)
        result["turns"].append(turn)
        result["status"] = turn["status"]
    except Exception:
        result["failures"].append({"stage": "setup_or_turn", "failure": traceback.format_exc()})
    finally:
        if app is not None:
            try:
                finish_app(folder, app, edition, result)
            except Exception:
                result["failures"].append({"stage": "app_closure", "failure": traceback.format_exc()})
            if result["turns"]:
                try:
                    archive_turn(folder, result, edition)
                except Exception:
                    result["failures"].append({"stage": "wire_archive", "failure": traceback.format_exc()})
        if owner is not None:
            try:
                after = prior.loadsnap(owner, "AFTER", folder)
                result["geometry_unchanged"] = before is not None and prior.geokey(before) == prior.geokey(after)
                need(result["geometry_unchanged"], "private scene changed")
            except Exception:
                result["failures"].append({"stage": "native_closure", "failure": traceback.format_exc()})
            finally:
                try:
                    result["GUI_closed"] = owner.close()
                    close = result["GUI_closed"]
                    need(close["status"] == "pass" and close["forced"] is None, "owned Blender cleanup failed")
                except Exception:
                    result["failures"].append({"stage": "GUI_closure", "failure": traceback.format_exc()})
        if result["failures"]:
            result["status"] = "fail"
        result["ended_ns"] = NOW()
        save(folder / "RESULT.json", result)
    print(slot["slot"], result["status"], result["science_invocations"], flush=True)
    return pin(folder / "RESULT.json")


def formal(stage, qualification, edition):
    approved_catalogs = authorize(qualification)
    plan, cases = verify_trial()
    stage.mkdir(exist_ok=False)
    readback, gui, service, _, support = previous.geometry_settings()
    gui.PRIVATE = RAW
    gui.CYCLE = service.CYCLE = CYCLE
    gui.ASSET_SHAS = {case["asset"]["sha256"]: "guidance" for case in cases.values()}
    save(stage / "OPEN.json", {"source": pin(Path(__file__)), "trial": pin(TRIAL), "gate": pin(GATE),
                                "qualification": pin(qualification), "at_ns": NOW(),
                                "slot_order": [row["slot"] for row in plan["slots"]]})
    results = []
    for slot in plan["slots"]:
        evidence = actual_slot(slot, cases[slot["case_id"]], stage, edition, approved_catalogs,
                               (readback, gui, support))
        results.append(evidence)
    counts = [read(check(evidence))["science_invocations"] for evidence in results]
    seal = stage / "SEALED_ANSWERS.json"
    save(seal, {"status": "complete", "planned_slots": len(plan["slots"]), "science_invocations": sum(counts),
                "slots": results, "open": pin(stage / "OPEN.json"), "sealed_ns": NOW()})
    print(seal, flush=True)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("qualify", "formal"))
    parser.add_argument("--qualification-dir", choices=("qualification_001", "qualification_002"),
                        default="qualification_001")
    args = parser.parse_args()
    edition = previous.installed(entry.CANDIDATE)
    need(edition["version"] == "9.7.2+k049ne002"
         and edition["source_sha256"] == "656130e8a19803ca6b56f376bd45e3a19f90cc3381929e277653a8be948424f8",
         "wrong installed 002 private edition")
    qualification = RAW / args.qualification_dir
    if args.phase == "qualify":
        return launch_qualification(qualification, edition)
    return formal(RAW / "formal_001", qualification / "RESULT.json", edition)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)

