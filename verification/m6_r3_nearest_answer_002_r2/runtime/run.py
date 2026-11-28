"""Run the R2 child-only tool approval experiment using the frozen R1 host."""
from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import traceback
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
R1_ENTRY = HERE.parents[1] / "m6_r3_nearest_answer_002_r1/runtime/run.py"
spec = importlib.util.spec_from_file_location("r1_runtime_for_r2", R1_ENTRY)
r1 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r1)

App, previous = r1.App, r1.previous
check, pin, need, read, save = r1.check, r1.pin, r1.need, r1.read, r1.save
CYCLE = "M6-R3-NEAREST-ANSWER-002-R2"
ROOT = Path("D:/HumanEye/runs") / CYCLE
RAW = ROOT / "runtime"
QUALIFICATION = RAW / "qualification_001/RESULT.json"
PROMPT = ROOT / "PREFLIGHT_PROMPT.json"
SCOPE = ROOT / "SCOPE.json"
R1_QUALIFICATION = r1.PRECHECK
R1_SCOPE = r1.SCOPE
R1_FIXTURE = r1.FIXTURE
TOOLS = sorted(r1.TOOLS)
APPROVALS = {name: {"approval_mode": "approve"} for name in TOOLS}
original_valid_frozen = r1.validate_frozen
original_app_config = r1.validate_app_config
original_turn = r1.turn
original_fixture_input = r1.fixture_input


def child_settings(work, relay):
    config = r1.child_settings(work, relay)
    if relay is not None:
        server = config["mcp_servers.current_scene"]
        need("tools" not in server and set(server["enabled_tools"]) == r1.TOOLS,
             "original server scope differs")
        config["mcp_servers.current_scene"] = {**server, "tools": APPROVALS}
    return config


r1.old_app.frozen_settings = child_settings


def validate_app_config(app, work):
    effective = original_app_config(app, work)
    config = app.request("config/read", {"cwd": str(work), "includeLayers": False})["config"]
    server = config["mcp_servers"]["current_scene"]
    approval = {name: item.get("approval_mode") for name, item in server.get("tools", {}).items()}
    need(approval == {name: "approve" for name in TOOLS}, "effective per-tool approvals differ")
    need(set(server["enabled_tools"]) == set(approval), "approval keys differ from existing allowed tools")
    need(server.get("default_tools_approval_mode") in (None, "auto"),
         "unexpected server-wide approval behavior")
    need(server.get("disabled_tools") in (None, []), "unexpected tool limits")
    managed = app.request("configRequirements/read", {})
    policies = (managed.get("requirements") or {}).get("allowedApprovalPolicies")
    need(policies is None or "never" in policies, "managed approval policy excludes the frozen setting")
    save(app.folder / "MANAGED_REQUIREMENTS.json", managed)
    return {**effective, "exact_approved_tools": approval, "managed_requirements": pin(app.folder / "MANAGED_REQUIREMENTS.json")}


def check_scope():
    scope = read(SCOPE)
    approved = scope["unchanged_scope"]
    need(scope["cycle_id"] == CYCLE and scope["model"] == r1.MODEL and scope["effort"] == r1.EFFORT
         and scope["session_seconds"] == r1.TURN_SECONDS and scope["tool_limit"] == r1.TOOL_CAP
         and scope["model_session_caps"] == {"preflight": 2, "formal": 8}
         and scope["formal_order"] == ["AB", "BA", "BA", "AB"]
         and set(scope["authorized_current_scene_tools"]) == r1.TOOLS
         and scope["per_tool_config"] == {name: "approve" for name in TOOLS}
         and approved == {"approval_policy": "never", "sandbox_mode": "read-only",
                          "code_mode_host": True, "code_mode": False, "shell_tool": False, "hooks": False},
         "R2 scope differs from frozen tool policy or study")
    need(check(scope["preflight_prompt"]) == PROMPT.resolve()
         and check(scope["original_question_plan"]) == previous.STUDY.resolve()
         and pin(r1.CLI)["sha256"] == pin(check(scope["codex_executable"]))["sha256"],
         "R2 frozen prompt/CLI differs")
    check(scope["r1_fixture"])
    return scope


def validate_frozen():
    # Preserve all prior SHA checks under their old immutable paths.
    need(r1.SCOPE == R1_SCOPE and r1.PRECHECK == R1_QUALIFICATION, "R1 validation context changed")
    return original_valid_frozen()


def qualify(arms):
    """Zero turns and zero GUI work here; standalone relay check owns live geometry."""
    stage = QUALIFICATION.parent
    stage.mkdir(exist_ok=False)
    original = read(previous.CATALOG_SMOKE / "COMMON_CATALOG.json")
    rows = {}
    result = dict(model_turns=0, blender_started=0, cells=rows, status="fail")
    for slot, name in zip(("p01", "p02"), "AB"):
        folder = stage / slot
        work = folder / "work"
        work.mkdir(parents=True)
        receipt = {"arm": name, "status": "fail"}
        app = None
        try:
            placeholder = SimpleNamespace(host="127.0.0.1", port=9)
            cfg = previous.service_link(folder, placeholder, arms[name])
            app = App(folder, work, cfg)
            receipt["hello"] = app.launch()
            receipt["app_pid"] = app.process.pid
            receipt["effective"] = validate_app_config(app, work)
            receipt["account"] = r1.account(app)
            models = app.request("model/list", {"includeHidden": True, "limit": 100}, timeout_s=20)
            model, = [item for item in models["data"] if item["id"] == r1.MODEL or item["model"] == r1.MODEL]
            need(any(row["reasoningEffort"] == r1.EFFORT for row in model["supportedReasoningEfforts"]),
                 "original model effort unavailable")
            opened = r1.open_cell(app, work)
            save(folder / "THREAD_START.json", opened)
            catalog = previous.public_catalog(app, opened["thread"]["id"])
            need(catalog == original, "recorded 002 catalog differs")
            save(folder / "VISIBLE_CATALOG.json", catalog)
            links = r1.runtime_receipts(folder, arms[name])
            need(bool(links), "no current installed scene service")
            # Qualify catalog/approval routing only; the inert port is never called.
            for link in links:
                server_cfg = read(check(link["spawn"]["config"]))
                need(server_cfg["blender"]["host"] == placeholder.host
                     and server_cfg["blender"]["port"] == placeholder.port
                     and server_cfg["observe_on_prompt"] is False
                     and server_cfg["expected_identity"]["source_sha256"] == arms[name]["source_sha256"],
                     "isolated relay binding drift")
            receipt["links"] = links
            receipt["status"] = "pass"
        except Exception:
            receipt["failure"] = traceback.format_exc()
        finally:
            if app is not None:
                receipt["cleanup"] = app.close()
                if receipt["cleanup"]["forced"] or receipt["cleanup"]["pids"]:
                    receipt["status"] = "fail"
        save(folder / "RESULT.json", receipt)
        rows[name] = pin(folder / "RESULT.json")
        if receipt["status"] != "pass":
            break
    if len(rows) == 2 and all(read(check(ref))["status"] == "pass" for ref in rows.values()):
        result["status"] = "pass"
        save(stage / "COMMON_CATALOG.json", original)
    result.update({"scope": pin(SCOPE), "cli": pin(r1.CLI), "source": pin(Path(__file__)),
                   "r1_entry": pin(R1_ENTRY), "connection_scope": "catalog only; inert local port"})
    save(QUALIFICATION, result)
    print(QUALIFICATION, result["status"], flush=True)
    return result["status"] == "pass"



def fixture_input():
    old = original_fixture_input()
    record = read(PROMPT)
    names = [{"name": old["target"]}]
    example = {"session_id": "anchor_probe", "include_image": False, "response_detail": "full",
               "query": {"mode": "surface_nearest", "objects": names}}
    need(record["example_arguments"] == example and record["focal"] == old["target"],
         "prepared nearest authorization example changed")
    need(check(record["asset"]) == check(old["asset"]), "fixture asset differs from R1")
    text = record["prompt"]
    need(old["nearest"] not in text and old["expected_distance_mm"] not in text, "hidden answer exposed")
    need(any(example == candidate for candidate in extract_examples(text)), "prompt omits the frozen query")
    return {**old, "prompt": text}


def extract_examples(text):
    decoder = json.JSONDecoder()
    for i, char in enumerate(text):
        if char == "{":
            try:
                value, _ = decoder.raw_decode(text, i)
            except ValueError:
                continue
            yield value


def error_class(value):
    """Use known gateway/provider/transport diagnostics, not assistant claims."""
    text = json.dumps(value, ensure_ascii=False).lower()
    groups = {
        "approval_denied": ("mcp tool call requires approval", "approval policy is never",
                            "unexpected interactive server request"),
        "provider_quota": ("rate limit", "rate_limit", "usage limit", "quota", "too many requests"),
        "provider_auth": ("authentication failed", "unauthorized", "invalid api key", "401 unauthorized",
                          "sign in to continue", "account is not authenticated"),
        "tool_transport": ("code-mode host is disabled", "failed to initialize required mcp", "mcp client startup failed",
                           "required mcp server failed", "connection refused", "connection reset", "not connected",
                           "broken pipe", "ordinary stdio ended", "application closed protocol stdout",
                           "deterministic tool infrastructure failure", "unbound embedded tool",
                           "out-of-scope app event", "out-of-scope mcp", "foreign relay tool or reply",
                           "ordinary request/reply did not match relay", "public reply changed",
                           "nearest result has no confirmed installed source", "actual model changed"),
        "parameter_rejected": ("invalid params", "invalid arguments", "invalid parameter", "-32602",
                               "did not match a valid tool schema", "argument validation"),
    }
    for name, markers in groups.items():
        if any(marker in text for marker in markers):
            return name
    return None


def reply_body(packet):
    if not isinstance(packet, dict):
        return None
    for item in packet.get("content", []):
        if item.get("type") == "text":
            try:
                data = json.loads(item["text"])
            except (KeyError, ValueError):
                continue
            if isinstance(data, dict):
                return data
    return None


def classify(record, turn_file):
    failed_categories = {"approval_denied", "provider_quota", "provider_auth", "tool_transport"}
    model, relayed, blockers = [], [], []
    for entry in record["tools"]:
        item = entry["item"]
        if item["type"] != "mcpToolCall":
            continue
        stage = "accepted_gateway" if item.get("status") == "completed" else (
            error_class(item.get("error")) or "application_call_failed_unclassified")
        detail = {"tool": item.get("tool"), "id": item["id"], "status": stage,
                  "begin_ns": entry["begin_ns"], "closed_ns": entry["closed_ns"], "error": item.get("error")}
        model.append(detail)
        if stage in failed_categories:
            blockers.append(detail)
    for call in record.get("relay_calls_this_turn", []):
        wire = read(check(call["rx"]))
        payload = wire.get("result", {})
        timing = read(check(call["timing"]))
        primary = "reached_relay"
        observed = None
        # Ordinary error bodies retain the specific result even when the model-facing relay redacts it.
        if "ordinary_rx" in call:
            observed = read(check(call["ordinary_rx"]))
        else:
            ordinary_path = Path(call["rx"]["path"]).parent / "ORDINARY_RX.bin"
            if ordinary_path.is_file() and ordinary_path.stat().st_size:
                observed = read(ordinary_path)
        if timing["failed"]:
            primary = error_class(timing.get("private_error")) or "tool_transport"
        elif wire.get("error") or payload.get("isError"):
            error_evidence = {"relay": wire, "ordinary": observed}
            # A rejected query at the actual service is task-local unless the service explicitly signals transport.
            primary = error_class(error_evidence)
            if primary is None:
                reason = (wire.get("error") or {}).get("code")
                primary = "parameter_rejected" if reason == -32602 else "query_or_parameter_rejected"
        elif call["tool"] == r1.OBSERVE:
            result = reply_body(payload) or {}
            witnesses = result.get("best_known_evidence") or result.get("nearest_evidence")
            raw_available = call.get("trace_bound") is True
            if result.get("result_kind") == "surface_nearest" and result.get("status") == "complete":
                primary = "actual_surface_read" if raw_available and witnesses else "unverified_geometry_reply"
            elif result.get("facts", {}).get("surface_proximity", {}).get("status") == "measured":
                primary = "actual_surface_read" if raw_available else "unverified_geometry_reply"
            else:
                primary = "actual_ordinary_query" if raw_available else "unverified_geometry_reply"
        else:
            fixture_rx = Path(call["rx"]["path"]).parent / "BLENDER_RX.bin"
            if fixture_rx.is_file() and fixture_rx.stat().st_size and read(fixture_rx).get("status") == "success":
                primary = "actual_native_read"
        detail = {"tool": call["tool"], "status": primary, "relay": call["relay"],
                  "relay_request": call["tx"], "relay_reply": call["rx"],
                  "ordinary_reply": call.get("ordinary_rx"), "trace_bound": call.get("trace_bound"),
                  "installed_service_pid": call.get("service_application_pid")}
        relayed.append(detail)
        if primary in failed_categories:
            blockers.append(detail)
    for finding in (record.get("infrastructure_error"), *record.get("app_errors", [])):
        stage = error_class(finding)
        if stage in failed_categories:
            blockers.append({"status": stage, "evidence": finding})
    if record.get("model_change"):
        blockers.append({"status": "tool_transport", "model_reroute": record["model_change"]})
    return {"turn": pin(turn_file), "model_tool_events": model, "relay_events": relayed, "blockers": blockers,
            "model_tool_attempts": len(model) if model else len(relayed), "reached_actual_relay": len(relayed),
            "approval_denied": sum(r["status"] == "approval_denied" for r in model),
            "query_or_parameter_rejected": sum(r["status"] in ("parameter_rejected", "query_or_parameter_rejected")
                                                for r in relayed)
            + sum(r["status"] == "parameter_rejected" for r in model if not relayed),
            "actual_reads": sum(row["status"] in ("actual_surface_read", "actual_native_read") for row in relayed),
            "explicitly_stop": bool(blockers), "transport_turn_status": record["status"]}


def classified_turn(app, thread, prompt, folder, number, deadline, arm):
    record = original_turn(app, thread, prompt, folder, number, deadline, arm)
    root = folder / f"turn_{number}"
    findings = classify(record, root / "TURN.json")
    save(root / "CALL_CLASSIFICATION.json", findings)
    record["classifications"] = pin(root / "CALL_CLASSIFICATION.json")
    # Separate host-confirmed blockers from natural model/task errors. Preserve original TURN bytes.
    if findings["explicitly_stop"]:
        record["infrastructure_error"] = {"classification": record["classifications"],
                                          "blockers": findings["blockers"]}
        record["status"] = "fail"
    else:
        record.pop("infrastructure_error", None)
    return record


def authorized(phase):
    name = "PRE_FLIGHT_RUN_GATE.json" if phase == "preflight" else "FORMAL_RUN_GATE.json"
    path = ROOT / name
    gate = read(path)
    need(gate["status"] == "pass" and gate["phase"] == phase, f"no approved {phase} gate")
    need(check(gate["qualification"]) == QUALIFICATION.resolve() and read(QUALIFICATION)["status"] == "pass",
         "gate does not bind actual R2 local qualification")
    relay = check(gate["relay_check"])
    need(relay.is_relative_to(ROOT.resolve()), "gate binds outside R2 relay evidence")
    if phase == "formal":
        sealed = RAW / "preflight_001/SEALED_ANSWERS.json"
        need(check(gate["preflight"]) == sealed.resolve() and read(sealed)["qualification_pass"] is True,
             "gate does not bind both actual R2 preflights")
    return path


def live(phase, plan, tasks, arms):
    gate = authorized(phase)
    fixture_input()
    # Keep the entire previous execution loop, clocks, raw transport layouts, and per-cell teardown.
    r1.CYCLE, r1.ROOT, r1.RAW, r1.SCOPE = CYCLE, ROOT, RAW, SCOPE
    r1.PRECHECK, r1.PREFLIGHT = QUALIFICATION, RAW / "preflight_001/SEALED_ANSWERS.json"
    r1.validate_app_config, r1.fixture_input, r1.turn = validate_app_config, fixture_input, classified_turn
    save(RAW / f"{phase.upper()}_DRIVER_FREEZE.json",
         {"gate": pin(gate), "source": pin(Path(__file__)), "prior_driver": pin(R1_ENTRY), "prompt": pin(PROMPT),
          "only_setting_delta_to_R1": APPROVALS})
    return r1.experiment(phase, plan, tasks, arms)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("qualify", "preflight", "formal"))
    stage = parser.parse_args().stage
    RAW.mkdir(parents=True, exist_ok=True)
    check_scope()
    plan, tasks, arms = validate_frozen()
    return qualify(arms) if stage == "qualify" else live(stage, plan, tasks, arms)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)

