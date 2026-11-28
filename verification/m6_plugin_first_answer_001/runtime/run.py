"""Owned Pro sessions for the plugin first-answer study."""
from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import secrets
import traceback
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
VERIFY = HERE.parents[1]
R2_PATH = VERIFY / "m6_r3_nearest_answer_002_r2/runtime/run.py"
spec = importlib.util.spec_from_file_location("first_answer_previous_r2", R2_PATH)
r2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r2)
r1, previous = r2.r1, r2.previous
check, pin, need, read, save = r1.check, r1.pin, r1.need, r1.read, r1.save
NOW = r1.NOW
MODEL, EFFORT, CAP, SECONDS = r1.MODEL, r1.EFFORT, r1.TOOL_CAP, r1.TURN_SECONDS
CYCLE = "M6-PLUGIN-FIRST-ANSWER-001"
ROOT = Path("D:/HumanEye/runs") / CYCLE
RAW = ROOT / "runtime"
TRIAL = ROOT / "TRIAL_PLAN_002.json"
RELAY = HERE.parent / "relay/relay.py"
QUAL = RAW / "qualification_003/RESULT.json"
OBSERVE = "human_eye_scene_observe"
SHORT = "human_eye_surface_nearest"
COMMON = frozenset(r1.TOOLS)
TOOLSETS = {"A": COMMON, "B": COMMON | {SHORT}}
EXPECTED_049 = "7075c79b8aff6821e3cb37882b7123be2728cbf38972f34b93e05ef8afa8e50c"
EXPECTED_WHEEL = "308dd624cb4916b28bbe2decae87ac0a80d05dfad793da5afecebc65ac698964"
CASE_ORDER = ["X1", "Y1", "X2", "Y2", "X3", "Y3", "X4", "Y4"]
ARM_ORDER = ["AB", "BA", "BA", "AB", "BA", "AB", "AB", "BA"]
active_variant = None


def official_arm():
    arm = previous.installed(previous.A)
    bundle = read(previous.A)
    need(arm["source_sha256"] == EXPECTED_049 and arm["version"] == "9.7.2+k049final",
         "both arms require the same frozen 049 installation")
    if "wheel" in bundle:
        wheel = bundle["wheel"]
        if isinstance(wheel, dict):
            check(wheel)
            need(wheel["sha256"] == EXPECTED_WHEEL, "wrong source wheel")
    return arm


def make_link(folder, host, arm, variant):
    record = previous.service_link(folder, host, arm)
    config = read(record)
    # Old trusted relay config structure plus the exact visible variant.
    configured = folder / "study_scene_link.json"
    save(configured, {**config, "variant": variant})
    return configured


def allowed(variant):
    return sorted(TOOLSETS[variant])


def child_settings(work, relay):
    settings = r1.child_settings(work, relay)
    if relay is not None:
        variant = read(relay)["variant"]
        names = allowed(variant)
        old = settings["mcp_servers.current_scene"]
        settings["mcp_servers.current_scene"] = {
            **old, "args": [*old["args"][:-2], str(RELAY), str(relay)], "enabled_tools": names,
            "tools": {name: {"approval_mode": "approve"} for name in names},
        }
    return settings


r1.old_app.frozen_settings = child_settings


def effective_config(app, workspace, variant):
    raw = app.request("config/read", {"cwd": str(workspace), "includeLayers": False})["config"]
    locks = {key: key == "code_mode_host" for key in r1.old_app.DENY_FEATURES}
    need(all(raw["features"].get(k) is v for k, v in locks.items()), "frozen R2 capability flags differ")
    need(raw.get("approval_policy") == "never" and raw.get("sandbox_mode") == "read-only"
         and raw.get("notify") == [] and raw.get("web_search") == "disabled"
         and raw.get("project_doc_max_bytes") == 0 and raw["model"] == MODEL
         and raw["model_reasoning_effort"] == EFFORT, "frozen R2 authority or model differs")
    servers = raw["mcp_servers"]
    server = servers["current_scene"]
    names = set(allowed(variant))
    need(all(name == "current_scene" or not row.get("enabled", True) for name, row in servers.items()),
         "an unrelated MCP server is enabled")
    tool_policy = {name: tool.get("approval_mode") for name, tool in server["tools"].items()}
    need((set(server["enabled_tools"]) == names and tool_policy == {name: "approve" for name in names}
          and server.get("default_tools_approval_mode") in (None, "auto")
          and server.get("disabled_tools") in (None, [])), "effective approval or exact allowlist differs")
    need(Path(server["args"][-2]).resolve() == RELAY.resolve(), "wrong experiment relay")
    managed = app.request("configRequirements/read", {})
    policy = (managed.get("requirements") or {}).get("allowedApprovalPolicies")
    need(policy is None or "never" in policy, "managed approval blocks this frozen experiment")
    save(app.folder / "MANAGED_REQUIREMENTS.json", managed)
    return {"approval_policy": raw["approval_policy"], "sandbox_mode": raw["sandbox_mode"],
            "model": MODEL, "effort": EFFORT, "features": locks, "tools": tool_policy,
            "managed": pin(app.folder / "MANAGED_REQUIREMENTS.json")}


def catalog(app, thread, variant):
    status = app.request("mcpServerStatus/list", {"threadId": thread, "detail": "toolsAndAuthOnly"}, timeout_s=90)
    need(status["nextCursor"] is None, "incomplete app-server catalog")
    row, = [item for item in status["data"] if item["name"] == "current_scene"]
    need(set(row["tools"]) == TOOLSETS[variant], "model-visible app tools differ")
    need(all(not item["resources"] and not item["resourceTemplates"] and
             (item["name"] == "current_scene" or not item["tools"]) for item in status["data"]),
         "foreign tool or resources present")
    return {name: {key: entry[key] for key in ("name", "description", "inputSchema")}
            for name, entry in sorted(row["tools"].items())}


def qualify(arm):
    """Actual app-server connections and 049 source identities without GUI or model turns."""
    stage = QUAL.parent
    stage.mkdir(exist_ok=False)
    expected = read(previous.CATALOG_SMOKE / "COMMON_CATALOG.json")
    observed = {}
    result = {"status": "fail", "model_turns": 0, "blender_started": 0, "variants": {},
              "scope": "actual catalog and 049 stdio identity; inert private loopback not queried"}
    for variant in "AB":
        folder = stage / ("p01" if variant == "A" else "p02")
        work = folder / "work"
        work.mkdir(parents=True)
        receipt = {"status": "fail"}
        app = None
        try:
            arm_link = make_link(folder, SimpleNamespace(host="127.0.0.1", port=9), arm, variant)
            app = r1.App(folder, work, arm_link)
            receipt["hello"] = app.launch()
            receipt["app_pid"] = app.process.pid
            receipt["effective"], receipt["account"] = effective_config(app, work, variant), r1.account(app)
            models = app.request("model/list", {"includeHidden": True, "limit": 100}, timeout_s=20)
            model, = [entry for entry in models["data"] if entry["id"] == MODEL or entry["model"] == MODEL]
            need(any(item["reasoningEffort"] == EFFORT for item in model["supportedReasoningEfforts"]),
                 "frozen model effort unavailable")
            opened = r1.open_cell(app, work)
            save(folder / "THREAD_START.json", opened)
            tools = catalog(app, opened["thread"]["id"], variant)
            need({key: tools[key] for key in COMMON} == expected, "common 002 tool descriptor changed")
            if variant == "B":
                short = tools[SHORT]
                need(set(short["inputSchema"]["properties"]) == {"target"} and short["inputSchema"]["required"] == ["target"],
                     "short tool no longer has the native simple target signature")
            save(folder / "VISIBLE_CATALOG.json", tools)
            receipt["catalog"] = pin(folder / "VISIBLE_CATALOG.json")
            receipt["identity"] = r1.runtime_receipts(folder, arm)
            need(bool(receipt["identity"]), "no actual initialized 049")
            receipt["status"] = "pass"
            observed[variant] = tools
        except Exception:
            receipt["failure"] = traceback.format_exc()
        finally:
            if app is not None:
                receipt["cleanup"] = app.close()
                if receipt["cleanup"]["forced"] or receipt["cleanup"]["pids"]:
                    receipt["status"] = "fail"
        save(folder / "RESULT.json", receipt)
        result["variants"][variant] = pin(folder / "RESULT.json")
        if receipt["status"] != "pass":
            break
    if set(observed) == {"A", "B"} and all(read(check(x))["status"] == "pass" for x in result["variants"].values()):
        save(stage / "CATALOGS.json", observed)
        result["status"] = "pass"
        result["catalogs"] = pin(stage / "CATALOGS.json")
    result.update({"source": pin(Path(__file__)), "relay": pin(RELAY), "cli": pin(r1.CLI), "installed": pin(previous.A)})
    save(QUAL, result)
    print(QUAL, result["status"], flush=True)
    return result["status"] == "pass"



def parse_body(packet):
    for item in packet.get("result", {}).get("content", []):
        if item.get("type") != "text":
            continue
        try:
            body = json.loads(item["text"])
        except (KeyError, ValueError):
            continue
        if isinstance(body, dict):
            return body
    return None


def linked_trace(path, request_id, raw, arm):
    audit = path / "AUDIT.jsonl"
    events = [json.loads(line) for line in audit.read_bytes().splitlines() if line] if audit.is_file() else []
    matching = [row for row in events if row.get("event") == "request_trace"
                and str(row["trace"]["annotations"].get("mcp_request_id")) == str(request_id)]
    if len(matching) != 1:
        return None
    source = matching[0]
    identity = source.get("identity_check", {})
    need(identity.get("compatible") is True and identity.get("actual", {}).get("source_sha256") == arm["source_sha256"],
         "ordinary request trace has unexpected installed source")
    trace = source["trace"]
    if raw and raw.get("trace_id"):
        need(trace["trace_id"] == raw["trace_id"], "ordinary reply trace identity mismatch")
    origin = [row for row in events if row.get("event") == "observe"
              and row.get("trace_id") == trace.get("trace_id")]
    return {"trace": trace, "observed": origin[0] if len(origin) == 1 else None,
            "pid": source["pid"], "audit_path": str(audit)}


def collect_calls(folder, start, stop, arm):
    records, faults = [], []
    for relay in sorted(folder.glob("scene_link_*")):
        for ref in sorted(relay.glob("rpc_*/TIMING.json")):
            info = read(ref)
            if info["method"] != "tools/call" or not start <= info["monotonic_received_ns"] <= stop:
                continue
            path = ref.parent
            request, reply = read(path / "RELAY_TX.bin"), read(path / "RELAY_RX.bin")
            name = request["params"]["name"]
            need(name in TOOLSETS[active_variant] and reply.get("id") == request["id"], "foreign relay tool or reply")
            args = request["params"].get("arguments", {})
            record = {"tool": name, "relay": relay.name, "arguments": args,
                      "at_ns": info["monotonic_received_ns"], "sent_ns": info["monotonic_sent_ns"],
                      "timing": pin(ref), "tx": pin(path / "RELAY_TX.bin"), "rx": pin(path / "RELAY_RX.bin"),
                      "failed": info["failed"], "ordinary": info["ordinary"]}
            if info["failed"]:
                reason = info.get("private_error", "")
                category = r2.error_class(reason)
                if category == "tool_transport" or not any(marker in reason.lower() for marker in (
                        "native read rejected", "invalid parameter", "invalid args", "invalid argument")):
                    faults.append({"location": pin(ref), "diagnostic": reason or "relay failed"})
            forward, incoming = path / "ORDINARY_TX.bin", path / "ORDINARY_RX.bin"
            if forward.is_file() and incoming.is_file() and incoming.stat().st_size:
                transmitted, raw = read(forward), read(incoming)
                forward_args = transmitted["params"].get("arguments", {})
                need(transmitted["id"] == raw.get("id") == request["id"], "ordinary request/reply id mismatch")
                need(transmitted["params"]["name"] == OBSERVE, "unexpected ordinary service method")
                if name == OBSERVE and isinstance(args, dict) and isinstance(forward_args, dict):
                    need({k: v for k, v in args.items() if k != "session_id"}
                         == {k: v for k, v in forward_args.items() if k != "session_id"}, "common query changed in forwarding")
                if name == SHORT:
                    need(forward_args.get("include_image") is False
                         and (forward_args.get("query") or {}).get("mode") == "surface_nearest",
                         "short tool used a different ordinary query")
                origin = linked_trace(relay, request["id"], parse_body(raw), arm)
                record.update(ordinary_tx=pin(forward), ordinary_rx=pin(incoming), trace_bound=origin is not None,
                              trace=origin["trace"] if origin else None,
                              service_application_pid=origin["pid"] if origin else None,
                              task_work=(origin["observed"] or {}).get("task_work") if origin else None)
                expected_public = r1.tool_result(raw.get("result", {"isError": True}))
                need(reply.get("result") == expected_public, "ordinary output changed at relay")
                body = parse_body(reply)
                if body and body.get("result_kind") == "surface_nearest":
                    original = parse_body(raw)
                    need(origin is not None and original.get("binding", {}).get("runtime_source_sha256") == arm["source_sha256"],
                         "nearest result has no confirmed installed source")
                    record["nearest"], record["bound_scene"] = body, original["binding"]
            for file, key in (("BLENDER_RX.bin", "native_rx"), ("ALIAS_VALIDATION.json", "alias_validation"),
                              ("SESSION_BINDING.json", "session_binding")):
                item = path / file
                if item.is_file():
                    record[key] = pin(item)
            records.append(record)
    return sorted(records, key=lambda call: call["at_ns"]), faults


def application_boundary(turn, call):
    """Link a client completion event when it uniquely encloses this actual relay call."""
    result = []
    for entry in turn["tools"]:
        item, begin, closed = entry["item"], entry["begin_ns"], entry["closed_ns"]
        if (item["type"] == "mcpToolCall" and item.get("status") == "completed" and item["tool"] == call["tool"]
                and item.get("arguments") == call["arguments"]
                and begin is not None and begin <= call["at_ns"] <= call["sent_ns"] <= closed):
            result.append({"item_id": item["id"], "started_ns": begin, "completed_ns": closed,
                           "result": item.get("result")})
    return result[0] if len(result) == 1 else None


def analyze_transport(turn):
    denied, attempts, blockers = [], [], []
    for entry in turn["tools"]:
        item = entry["item"]
        if item["type"] != "mcpToolCall":
            continue
        category = r2.error_class(item.get("error"))
        row = {"tool": item.get("tool"), "item_id": item["id"], "application_status": item.get("status"),
               "application_error": item.get("error"), "failure_category": category,
               "started_ns": entry["begin_ns"], "completed_ns": entry["closed_ns"]}
        attempts.append(row)
        if category == "approval_denied":
            denied.append(row)
        if category in ("approval_denied", "provider_auth", "provider_quota", "tool_transport"):
            blockers.append(row)
    for record in turn.get("relay_calls_this_turn", []):
        record["application_completion"] = application_boundary(turn, record)
    for finding in (turn.get("infrastructure_error"), *turn.get("app_errors", [])):
        if r2.error_class(finding) in ("approval_denied", "provider_auth", "provider_quota", "tool_transport"):
            blockers.append({"diagnostic": finding})
    if turn.get("model_change"):
        blockers.append({"model_reroute": turn["model_change"]})
    return {"application_attempts": attempts, "actual_requests_in_relay_order": turn.get("relay_calls_this_turn", []),
            "confirmed_blockers": blockers, "approval_denials": len(denied)}


def take_turn(app, thread, prompt, folder, arm, variant):
    global active_variant
    active_variant = variant
    r1.TOOLS = TOOLSETS[variant]
    r1.collect_calls = collect_calls
    deadline = NOW() + SECONDS * 1_000_000_000
    turn = r1.turn(app, thread, prompt, folder, 1, deadline, arm)
    transport = analyze_transport(turn)
    save(folder / "turn_1/CALL_EVIDENCE.json", transport)
    turn["call_evidence"] = pin(folder / "turn_1/CALL_EVIDENCE.json")
    if transport["confirmed_blockers"]:
        turn["status"] = "fail"
        turn["infrastructure_error"] = {"call_evidence": turn["call_evidence"],
                                        "blockers": transport["confirmed_blockers"]}
    else:
        # A model abstention or invalid task payload stays in the original denominator.
        turn.pop("infrastructure_error", None)
    return turn


def archive_stream(folder, turn):
    """Preserve exact host bytes plus line/clock bindings for independent answer matching."""
    app = folder / "app_protocol"
    raw, clocks = app / "RX.jsonl", app / "RX_TIMES.jsonl"
    clock_rows = [json.loads(line) for line in clocks.read_bytes().splitlines()]
    data = raw.read_bytes()
    offsets = [clock_rows[index].get("offset") for index in range(len(clock_rows))]
    messages = []
    for i, item in enumerate(clock_rows):
        begin = offsets[i]
        end = begin + item["bytes"]
        packet = json.loads(data[begin:end])
        params = packet.get("params") or {}
        method = packet.get("method")
        if params.get("turnId") != turn["turn_id"]:
            continue
        if method == "item/agentMessage/delta":
            messages.append({"event": method, "item_id": params.get("itemId"), "at_ns": item["at_ns"],
                             "byte_offset": begin, "bytes": item["bytes"], "delta": params.get("delta")})
        elif method == "item/completed" and (params.get("item") or {}).get("type") == "agentMessage":
            messages.append({"event": method, "item_id": params["item"]["id"], "at_ns": item["at_ns"],
                             "byte_offset": begin, "bytes": item["bytes"], "text": params["item"].get("text"),
                             "phase": params["item"].get("phase")})
    final_id = (turn.get("final") or {}).get("item_id")
    parts = [item["delta"] for item in messages if item["event"] == "item/agentMessage/delta"
             and item["item_id"] == final_id]
    final = next((row.get("text") for row in messages if row["event"] == "item/completed"
                  and row["item_id"] == final_id), None)
    return {"app_rx": pin(raw), "app_clock": pin(clocks), "ordered_message_events": messages, "final_item": final_id,
            "final_text_reconstructs_from_deltas": bool(parts) and final == "".join(x for x in parts if isinstance(x, str))}



def fixture_spec(case):
    if "native" in case:
        data = read(check(case["native"]))
        return data.get("geometry", data.get("native_geometry")), data
    return case["native_geometry"], case


def fixture_bound(case, snapshot):
    expected, spec = fixture_spec(case)
    geom = {key: row for key, row in snapshot["geometry"].items() if row["type"] == "MESH"}
    need(isinstance(expected, dict), "frozen native geometry has no named object map")
    expected = {key: row for key, row in expected.items() if row.get("type", "MESH") == "MESH"}
    need(set(geom) == set(expected), "native object set differs")
    fields = {"local_sha256", "world_sha256", "triangles_sha256", "matrix", "visible", "vertices", "triangles"}
    for name, row in expected.items():
        available = fields & row.keys()
        need({"local_sha256", "triangles_sha256", "matrix"}.issubset(available), "native fixture lacks required digests")
        need(all(geom[name].get(field) == row[field] for field in available), "native fixture digest differs for " + name)
    for key in ("frame", "subframe", "scale"):
        if key in spec:
            need(snapshot.get(key) == spec[key], "native frame or unit changed")


def validate_trial(plan, formal):
    need(plan["model"] == MODEL and plan["effort"] == EFFORT and plan["session_seconds"] == SECONDS
         and plan["tool_limit"] == CAP, "frozen model/limits changed")
    cases = {case["case_id"]: case for case in plan["cases"]}
    slots = plan["slots"]
    for case in cases.values():
        check(case["asset"])
        fixture_spec(case)
        need(isinstance(case["prompt"], str) and case["prompt"].strip(), "empty prompt")
    expected_n = 20 if formal else 2
    prefix = "s" if formal else "p"
    neutral = [f"{prefix}{number:02}" for number in range(1, expected_n + 1)]
    need([row["slot"] for row in slots] == neutral
         and all(row["case_id"] in cases and row["arm"] in {"A", "B"} for row in slots),
         "incorrect neutral slot sequence or binding")
    for index in range(0, expected_n, 2):
        left, right = slots[index:index + 2]
        need(left["case_id"] == right["case_id"] and {left["arm"], right["arm"]} == {"A", "B"},
             "one shared initial state and two arms required per pair")
    if formal:
        caseids = [row["case_id"] for row in slots[::2]]
        need(caseids[:8] == CASE_ORDER and len(set(caseids)) == 10, "formal family schedule differs")
        order = ["".join(x["arm"] for x in slots[i:i + 2]) for i in range(0, 20, 2)]
        need(order == [*ARM_ORDER, "AB", "BA"], "formal arm order differs")
    return cases, slots


def one(slot, case, arm, gui_api, trial_catalog, stage):
    variant = slot["arm"]
    prior, gui, _, support = gui_api
    folder = stage / slot["slot"]
    work = folder / "work"
    work.mkdir(parents=True)
    data = {"slot": slot["slot"], "family": case["family"], "case_id": slot["case_id"],
            "kind": case["kind"], "pair": slot.get("pair"), "turns": [], "science_invocations": 0,
            "status": "fail", "began_ns": NOW()}
    owner = app = native_before = thread = None
    try:
        access = {"cycle_id": CYCLE, "status": "available", "token": secrets.token_hex(16)}
        asset = pin(check(case["asset"]))
        data["asset_path_binding"] = {"declared": case["asset"], "canonical": asset}
        owner = gui.Owned(folder / "native", asset, support, access)
        data["GUI_ready_ns"] = NOW()
        native_before = prior.loadsnap(owner, "BEFORE", folder)
        fixture_bound(case, native_before)
        relay = make_link(folder, owner, arm, variant)
        app = r1.App(folder, work, relay)
        data["app_initialize"] = app.launch()
        data["app_pid"] = app.process.pid
        data["effective"], data["account"] = effective_config(app, work, variant), r1.account(app)
        opened = r1.open_cell(app, work)
        save(folder / "THREAD_START.json", opened)
        thread = opened["thread"]["id"]
        visible = catalog(app, thread, variant)
        need(visible == trial_catalog, "effective trial catalog differs from qualification")
        save(folder / "VISIBLE_CATALOG.json", visible)
        data["catalog"] = pin(folder / "VISIBLE_CATALOG.json")
        data["initial_installed_services"] = r1.runtime_receipts(folder, arm)
        need(bool(data["initial_installed_services"]), "no real initialized official 049")
        data["ready_ns"] = NOW()
        data["science_invocations"] = 1
        turn = take_turn(app, thread, case["prompt"], folder, arm, variant)
        data["turns"].append(turn)
        data["status"] = turn["status"]
        if turn.get("infrastructure_error"):
            data["infrastructure_error"] = turn["infrastructure_error"]
        if turn.get("final_ns") is not None:
            data["user_first_ns"] = data["full_original_ns"] = data["full_minus_driver_gap_ns"] = turn["wall_ns"]
            data["between_turn_driver_ns"] = []
    except Exception:
        data["status"] = "fail"
        data["infrastructure_error"] = {"setup_or_runner_failure": traceback.format_exc()}
    finally:
        if app is not None:
            try:
                data["app_closed"] = app.close()
                data["business_relay_links"] = previous.actual_relay(folder)
                links = data["business_relay_links"]
                data["same_service_across_all_tools"] = len(links) == 1 if links else None
                data["installed_services_after"] = r1.runtime_receipts(folder, arm)
                need(not data["app_closed"]["forced"] and not data["app_closed"]["pids"], "app process job remained live")
                if data["turns"]:
                    stream = archive_stream(folder, data["turns"][0])
                    save(folder / "turn_1/STREAM_BINDING.json", stream)
                    data["stream_binding"] = pin(folder / "turn_1/STREAM_BINDING.json")
            except Exception:
                data["status"] = "fail"
                data["infrastructure_error"] = {"closure": traceback.format_exc(), "prior": data.get("infrastructure_error")}
        if owner is not None:
            try:
                native_after = prior.loadsnap(owner, "AFTER", folder)
                data["geometry_unchanged"] = native_before is not None and prior.geokey(native_before) == prior.geokey(native_after)
                need(data["geometry_unchanged"], "isolated scene changed")
            except Exception:
                data["status"] = "fail"
                data["infrastructure_error"] = {"native_identity": traceback.format_exc(),
                                                "prior": data.get("infrastructure_error")}
            finally:
                try:
                    data["GUI_closed"] = owner.close()
                    close = data["GUI_closed"]
                    need(close["status"] == "pass" and close["forced"] is None, "owned GUI cleanup failed")
                except Exception:
                    data["status"] = "fail"
                    data["infrastructure_error"] = {"GUI_close": traceback.format_exc(),
                                                    "prior": data.get("infrastructure_error")}
        data.update(thread_id=thread, ended_ns=NOW())
        save(folder / "RESULT.json", data)
    return data


def verify_scope():
    scope = read(ROOT / "SCOPE.json")
    need(scope["cycle_id"] == CYCLE and scope["source_sha256_both_arms"] == EXPECTED_049
         and scope["wheel_sha256_both_arms"] == EXPECTED_WHEEL and scope["model"] == MODEL
         and scope["effort"] == EFFORT and scope["session_seconds"] == SECONDS
         and scope["tool_limit"] == CAP and scope["formal_slots_cap"] == 20
         and set(scope["tools_A"]) == COMMON and set(scope["tools_B"]) == TOOLSETS["B"]
         and check(scope["official_049"]) == previous.A.resolve()
         and check(scope["codex_executable"]) == r1.CLI.resolve(), "root scope differs")
    return scope


def authorized(phase, plan_path):
    gate = ROOT / ("PREFLIGHT_RUN_GATE_002.json" if phase == "preflight" else "FORMAL_RUN_GATE.json")
    data = read(gate)
    need(data["status"] == "pass" and data["phase"] == phase and check(data["trial"]) == plan_path.resolve()
         and check(data["qualification"]) == QUAL.resolve(), "approved execution gate differs")
    qualified = read(QUAL)
    need(qualified["status"] == "pass" and qualified["model_turns"] == 0
         and check(qualified["source"]) == Path(__file__).resolve()
         and check(qualified["relay"]) == RELAY.resolve(), "actual final-source non-model qualification absent")
    relay = check(data["relay_check"])
    need(relay.is_relative_to(ROOT.resolve()) and read(relay)["status"] == "pass",
         "real independent relay check absent")
    return pin(gate)


def live(phase, arm):
    plan_path = TRIAL if phase == "formal" else ROOT / "PREFLIGHT_PLAN.json"
    gate = authorized(phase, plan_path)
    cases, slots = validate_trial(read(plan_path), phase == "formal")
    prior, gui, service, _, support = previous.geometry_settings()
    gui.PRIVATE, gui.CYCLE, service.CYCLE = RAW, CYCLE, CYCLE
    gui.ASSET_SHAS = {case["asset"]["sha256"]: name for name, case in cases.items()}
    candidates = read(check(read(QUAL)["catalogs"]))
    stage = RAW / ("preflight_002" if phase == "preflight" else "formal_001")
    stage.mkdir(exist_ok=False)
    save(stage / "FREEZE.json", {"cycle_id": CYCLE, "phase": phase, "trial": pin(plan_path), "gate": gate,
         "qualification": pin(QUAL), "scope": pin(ROOT / "SCOPE.json"), "source": pin(Path(__file__)),
         "relay": pin(RELAY), "cli": pin(r1.CLI), "R2_driver": pin(R2_PATH), "R1_driver": pin(r2.R1_ENTRY),
         "installed": pin(previous.A), "slots": slots, "model": MODEL, "effort": EFFORT, "session_seconds": SECONDS,
         "tool_limit": CAP, "geometry_source": "same 049 installation and same frozen initial asset across pair"})
    done, blocker = [], None
    for ix, slot in enumerate(slots):
        row = one({**slot, "pair": ix // 2 + 1}, cases[slot["case_id"]], arm,
                  (prior, gui, service, support), candidates[slot["arm"]], stage)
        done.append({"slot": slot["slot"], "status": row["status"], "turn_requests": row["science_invocations"],
                     "result": pin(stage / slot["slot"] / "RESULT.json")})
        print(slot["slot"], row["status"], row["science_invocations"], flush=True)
        # Distribution failures do not authorize repeat, and model/task mistakes remain in the denominator.
        if row.get("infrastructure_error"):
            blocker = {"slot": row["slot"], "infrastructure_error": row["infrastructure_error"]}
            break
    remaining = [slot["slot"] for slot in slots[len(done):]]
    try:
        blind = r1.collect(stage, done, remaining)
    except Exception:
        blind = None
        save(stage / "BLIND_COLLECTION_FAILURE.json", {"failure": traceback.format_exc()})
    summary = {"blind_index": blind, "phase": phase, "slots": done, "unrun": remaining,
               "status": "all_slots_recorded" if not remaining else "partial_with_blocker",
               "stop_reason": blocker, "scores_accessed": False,
               "model_sessions_started": sum(row["turn_requests"] > 0 for row in done),
               "model_turn_requests": sum(row["turn_requests"] for row in done)}
    save(stage / "SEALED_ANSWERS.json", summary)
    print(pin(stage / "SEALED_ANSWERS.json"), flush=True)
    return blocker is None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("qualify", "preflight", "formal"))
    phase = parser.parse_args().stage
    RAW.mkdir(parents=True, exist_ok=True)
    verify_scope()
    arm = official_arm()
    return qualify(arm) if phase == "qualify" else live(phase, arm)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)

