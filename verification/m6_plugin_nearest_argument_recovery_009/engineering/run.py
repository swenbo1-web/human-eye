"""Qualify the unchanged and hinted nearest-query errors against ordinary live 006 stdio."""
from __future__ import annotations

import argparse
from copy import deepcopy
from decimal import Decimal
import importlib.util
import json
from pathlib import Path
import secrets
from time import perf_counter_ns
import traceback


HERE = Path(__file__).resolve().parent
VERIFY = HERE.parents[1]
HELPER = VERIFY / "m6_plugin_redundant_target_004/runtime/run.py"
spec = importlib.util.spec_from_file_location("nearest_argument_009_prior", HELPER)
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
eng = prior.e

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-NEAREST-ARGUMENT-RECOVERY-009")
RAW = ROOT / "engineering"
PREVIOUS = ROOT.parent / "M6-PLUGIN-FIRST-CALL-MODELS-008"
DESKTOP = ROOT.parent / "M6-PLUGIN-006-DESKTOP-ACTIVATION/consumer"
FREEZE = RAW / "FREEZE.json"
GATE = RAW / "RUN_GATE.json"
SOURCE = "3227b50f63de0af593184e9426b4afb437b879a13379e27e1e0168caac62ec8d"
MODE = "surface_nearest"
ERROR = "surface_nearest query accepts only mode and optionally one object selector"
check, read, pin, need, save = eng.check, eng.read, eng.pin, eng.need, eng.save
eng.RAW, eng.CYCLE = ROOT, ROOT.name


def nested(focal, **kwargs):
    return {"query": {"mode": MODE, "focal_id": focal}, "include_image": False, **kwargs}


def direct_request(tool, arguments):
    return {"name": tool, "arguments": arguments}


def by_name(args):
    focal = args["query"]["focal_id"]
    if "session_id" not in args:
        return direct_request(eng.NEAREST, {"target": {"name": focal}})
    return direct_request(eng.OBSERVE, {
        **args, "query": {"mode": MODE, "objects": [{"name": focal}]},
    })


def freeze():
    previous_plan = PREVIOUS / "inputs/PLAN.json"
    oracle_file = PREVIOUS / "inputs/private_score/TRUTH.json"
    raw_formal = PREVIOUS / "runtime/formal_001/RESULT.json"
    previous = read(previous_plan)
    case = previous["cases"]["B02"]
    truth = read(oracle_file)["cases"]["B02"]
    catalog = check(previous["catalog"])
    print(f"Using the unchanged B02 fixture and original production catalog ({len(read(catalog))} tools)")
    need(pin(previous_plan)["sha256"] == "d57fdbf8a993e6a03f157d4799171edd1da6ef0fa4f8c6bb27d80fb6478feb16"
         and pin(oracle_file)["sha256"] == "03ceaedf68e50b678c46d710bdfb3712f6303ee4489f7646d2b9a1298d48acdd"
         and pin(raw_formal)["sha256"] == "fe2eaa3909a32436c23fc11be55a9a0d1ba0b3cebebfb3aae004b61a309ed05b",
         "wrong prior frozen source")
    need(truth["focal"] == case["focal"] == "Obj_024" and truth["nearest_all"] == ["Obj_001"]
         and truth["coverage_total"] == 23 and truth["display_mm"] == "3.000", "wrong independent B02 truth")
    for key in ("asset", "native"):
        check(case[key])
    check(case["provenance"])

    results = {row["slot"]: row for row in read(raw_formal)["slots"]}
    rows = {}
    for slot, name in (("s01", "explicit"), ("s13", "implicit")):
        row = results[slot]
        need(row["case_id"] == "B02" and row["science_invocations"] == 1, "wrong archived experiment slot")
        receipt = check(row["receipt"])
        prior_calls = check(read(receipt)["call_evidence"])
        document = read(prior_calls)
        first = document["calls"][0]
        archived_args = first["arguments"]
        original = nested(case["focal"], response_detail="full")
        if name == "explicit":
            original["session_id"] = "obj024-nearest-20261129"
        need(archived_args == original and first["tool"] == eng.OBSERVE
             and first["status"] == "failed" and not document["write_events"], "wrong archived failed call")
        pair, = first["body_trace_pairs"]
        exact_result = json.loads(first["result"]["content"][0]["text"])
        need(exact_result == pair["body"] and exact_result["error"] == ERROR
             and exact_result["automatic_retry"] is False and exact_result["execution_status"] == "not_executed",
             "archived refusal changed")
        raw_rx = receipt.parent / "app_protocol/RX.jsonl"
        completed = []
        for line in raw_rx.read_bytes().splitlines():
            wire = json.loads(line)
            if wire.get("method") == "item/completed":
                item = wire["params"]["item"]
                if item["id"] == first["item_id"]:
                    completed.append(item)
        frame, = completed
        need(frame["arguments"] == archived_args and frame["tool"] == first["tool"]
             and frame["result"] == first["result"] and frame["status"] == first["status"],
             "archive and raw app tool result do not match")
        raw_ledger = check(read(receipt)["production_audit"])
        relevant = [entry["trace"] for entry in eng.entries(raw_ledger) if entry.get("event") == "request_trace"
                    and entry["trace"].get("annotations", {}).get("mcp_request_id") is not None]
        initial_trace = relevant[0]
        need(initial_trace["annotations"]["delivery"] == "stdio_write_completed"
             and not any(span["name"] == "host.capture" for span in initial_trace["spans"]),
             "archived first refusal reached the host")
        rows[name] = {"request": direct_request(first["tool"], archived_args), "error_body": exact_result,
                      "receipt": pin(receipt), "call_evidence": pin(prior_calls), "raw_app_rx": pin(raw_rx),
                      "raw_host_audit": pin(raw_ledger),
                      "first_request_native_capture_count": 0, "archived_slot": slot}

    installation = DESKTOP / "OFFICIAL_INSTALL.json"
    installed = eng.install(installation)
    desktop = read(installation)
    check(desktop["desktop_config"])
    check(desktop["desktop_connector"])
    need(installed["source_sha256"] == previous["arm"]["source_sha256"] == SOURCE,
         "official 006 source mislabeled")
    need(rows["explicit"]["error_body"] == rows["implicit"]["error_body"], "old errors differ unexpectedly")
    return save(FREEZE, {"status": "pass", "case": case, "cases": rows, "truth": pin(oracle_file),
                         "plan_008": pin(previous_plan), "formal_008": pin(raw_formal),
                         "official": pin(installation), "catalog": pin(catalog),
                         "model_turns": 0})


def input_data():
    gate = read(GATE)
    need(gate["status"] == "pass" and check(gate["runner"]) == Path(__file__).resolve()
         and check(gate["fixture"]) == FREEZE.resolve(), "engineering gate does not bind runner and fixture")
    candidate = check(gate["candidate"])
    need(candidate.is_relative_to(ROOT.resolve()), "incorrect candidate record")
    plan = read(FREEZE)
    stock = check(plan["official"])
    models = {"A": eng.install(stock), "B": eng.install(candidate)}
    a, b = models.values()
    need(a["version"] == "9.7.2+k049ne002mm006" and a["source_sha256"] == SOURCE
         and b["version"] == "9.7.2+k049ne002mm006arg009" and b["source_sha256"] != SOURCE
         and a["source_file_count"] == b["source_file_count"] == 145,
         "wrong stock/candidate editions")
    for key in ("truth", "plan_008", "formal_008", "catalog"):
        check(plan[key])
    for case in plan["cases"].values():
        for key in ("receipt", "call_evidence", "raw_app_rx", "raw_host_audit"):
            check(case[key])
    return plan, models


def business(client, arm, plan, calls, expected, corrections):
    focal = plan["case"]["focal"]
    explicit = plan["cases"]["explicit"]["request"]["arguments"]
    absent = plan["cases"]["implicit"]["request"]["arguments"]
    quoted = '引号 "Obj_024" \\\\ 备注'

    def take(label, req, *, host=0, solve=0, expect_error=None, session=None):
        rec = client.tool(label, req["name"], deepcopy(req["arguments"]))
        calls[label] = rec
        expected[label] = {"host": host, "solve": solve, "error": expect_error, "session": session}
        return rec

    def recovery(label, args, *, invalid_next=False):
        bad = take(label + "_error", direct_request(eng.OBSERVE, args), expect_error=ERROR)
        eng.reject(bad, ERROR)
        body = eng.body(bad)
        hint = body.pop("correction", None)
        need(body == plan["cases"]["explicit"]["error_body"], "old error or status was changed")
        baseline = by_name(args)
        if arm == "B":
            need(isinstance(hint, dict) and set(hint) == {"message", "by_name"}
                 and isinstance(hint["message"], str) and bool(hint["message"].strip())
                 and hint["by_name"] == baseline, "candidate did not return valid name parameters")
            explanation = hint["message"].lower()
            need("id" in explanation and ("session" in explanation or "会话" in explanation),
                 "guidance omitted the ID or session distinction")
            corrections[label] = hint
            next_call = hint["by_name"]
        else:
            need(hint is None, "stock unexpectedly returned correction")
            next_call = baseline
        followup = take(label + "_by_name", next_call, host=1, solve=int(not invalid_next),
                        expect_error="acquisition_selector_not_found" if invalid_next else None,
                        session=args.get("session_id", "default"))
        need(int(bad["id"]) + 1 == int(followup["id"]), "one or more calls intervene before correction")
        if invalid_next:
            return None
        eng.ok(followup)
        return eng.body(followup)

    named = recovery("historical_explicit", explicit)
    recovery("historical_implicit", absent)
    identity = named["focal"]["id"]
    need(named["focal"]["name"] == focal and identity.startswith("blender:") and identity != focal,
         "valid ID control was not obtained from the real live answer")
    legal_id = {**explicit, "query": {"mode": MODE}, "focal_id": identity}
    take("legal_top_level_id", direct_request(eng.OBSERVE, legal_id), host=1, solve=1,
         session=explicit["session_id"])
    take("legal_short_id", direct_request(eng.NEAREST, {"target": {"id": identity}}),
         host=1, solve=1, session="default")

    # An absent quoted label intentionally does not exist in the frozen model.
    # Send the emitted JSON and require a normal native name lookup and refusal.
    recovery("quoted_non_ascii", nested(quoted, session_id=explicit["session_id"]), invalid_next=True)
    context = {"task_id": "m6-009-qa", "task_run_id": "m6-009-qa-original-run"}
    recovery("explicit_context", {**explicit, "task_context": context,
                                  "task_instruction": "Select the nearest surface.", "response_detail": "brief"})

    controls = {
        "empty": nested("", session_id=explicit["session_id"]),
        "whitespace": nested("  ", session_id=explicit["session_id"]),
        "null": nested(None, session_id=explicit["session_id"]),
        "bad_type": nested(24, session_id=explicit["session_id"]),
        "too_long_utf8": nested("轴" * 86, session_id=explicit["session_id"]),
        "inner_both_selectors": {**explicit, "query": {**explicit["query"], "objects": [{"name": focal}]}},
        "outer_inner_conflict": {**explicit, "focal_id": identity},
        "unsupported_query_key": {**explicit, "query": {**explicit["query"], "extra": True}},
        "unsupported_tool_key": {**explicit, "extra": True},
        "wrong_image_mode": {**explicit, "include_image": True},
        "wrong_detail": {**explicit, "response_detail": "large"},
        "empty_session": {**explicit, "session_id": ""},
        "implicit_task_context": {**absent, "task_context": context},
        "implicit_task_instruction": {**absent, "task_instruction": "Retain this instruction."},
        "invalid_context": {**explicit, "task_context": {"task_id": "missing-run-id"}},
        "scan_error": {**explicit, "query": {"mode": "surface_scan", "threshold_m": False}},
        "other_nearest_error": {**absent, "query": {"mode": MODE, "objects": [{"name": focal}]}},
        "nearest_top_level_context_conflict": {**explicit, "reference_id": identity},
    }
    for label, args in controls.items():
        take(label, direct_request(eng.OBSERVE, args), expect_error=True)
    take("write_tool_error", direct_request("human_eye_transform", explicit), expect_error=True)


def validate_lane(client, calls, expected, truth, edition):
    traces, all_observed = client.traces()
    rows = {}
    sessions = set()
    need(len(traces) == len(calls), "missing or surplus actual service traces")
    need(len(all_observed) == sum(row["solve"] for row in expected.values()), "wrong observation count")
    for label, rec in calls.items():
        trace = traces[rec["id"]]
        body = eng.body(rec)
        disposition = expected[label]
        reject = disposition["error"]
        spans = trace["spans"]
        host = [span for span in spans if span["name"] == "host.capture"]
        solve = [span for span in spans if span["name"] == "observation.surface_nearest"]
        need(len(host) == disposition["host"] and len(solve) == disposition["solve"]
             and trace["annotations"]["delivery"] == "stdio_write_completed",
             f"unplanned host or solver work in {label}")
        event = all_observed.get(trace["request_id"])
        expected_session = disposition["session"]
        if reject:
            eng.reject(rec, reject if isinstance(reject, str) else None)
            need(event is None and body["automatic_retry"] is False and body["retry_authorized"] is False
                 and body["connector_state_write_attempted"] is False and body["execution_status"] == "not_executed",
                 f"error changed write/retry state: {label}")
            if not label.endswith("_error") or label == "write_tool_error" or label in {
                    "scan_error", "other_nearest_error"}:
                need("correction" not in body, f"unexpected hint: {label}")
        else:
            eng.ok(rec)
            coverage = body["coverage"]
            need(body["result_kind"] == MODE and body["status"] == "complete" and body["unit"] == "m"
                 and body["execution_authority"] is False and body["focal"]["name"] == truth["focal"]
                 and [obj["name"] for obj in body["nearest_objects"]] == truth["nearest_all"]
                 and body["distance_m"] == body["best_known_distance_m"] == truth["distance_m"]
                 and str((Decimal(str(body["distance_m"])) * 1000).quantize(Decimal("0.001"))) == truth["display_mm"]
                 and coverage["targets_excluding_focal"] == coverage["distance_valid"] + coverage["strictly_excluded"]
                 == truth["coverage_total"] and coverage["unresolved"] == 0 and not body["unresolved"]
                 and "correction" not in body, f"incorrect independent B02 geometry: {label}")
            need(body["binding"]["runtime_source_sha256"] == edition["source_sha256"]
                 and event is not None and body["trace_id"] == trace["trace_id"] == event["trace_id"]
                 and body["binding"]["scene_revision"] == event["scene_revision"],
                 f"invalid provenance: {label}")
            actual_session = event["session_id"]
            need(actual_session == trace["correlation"]["session_id"], "observation session differs from trace")
            if expected_session == "default":
                need(actual_session.startswith("mcp-"), "short tool did not use the service default session")
                sessions.add(actual_session)
            else:
                need(actual_session == expected_session, "ordinary query did not preserve the original session")
            if label == "explicit_context_by_name":
                for key, value in {"task_id": "m6-009-qa", "task_run_id": "m6-009-qa-original-run"}.items():
                    need(trace["annotations"].get(key, trace["correlation"].get(key)) == value,
                         f"context {key} did not reach actual trace")
        rows[label] = {"trace": trace, "observation": event, "body": body, "host_capture_count": len(host),
                       "solver_stage_count": len(solve), "client_ns": rec["read_ns"] - rec["write_ns"],
                       "request_bytes": rec["tx"]["bytes"], "response_bytes": rec["rx"]["bytes"]}
    need(len(sessions) == 1, "default session did not persist through one production service")
    mandate = ("historical_explicit_by_name", "historical_implicit_by_name", "legal_top_level_id", "legal_short_id")
    reference = prior.semantic(calls[mandate[0]])
    need(all(prior.semantic(calls[key]) == reference for key in mandate[1:]),
         "valid names and real IDs did not return equivalent 006 facts")
    return rows


def lane(folder, arm, plan, truth, edition, gui, support):
    folder.mkdir()
    began = perf_counter_ns()
    case = plan["case"]
    owner = client = before = None
    errors, calls, expected, corrections = [], {}, {}, {}
    receipt = {"status": "fail", "arm": arm, "errors": errors, "calls": calls, "expected": expected,
               "corrections": corrections, "install": edition["pin"], "model_turns": 0}
    try:
        access = {"cycle_id": ROOT.name, "status": "available", "token": secrets.token_hex(16)}
        owner = gui.Owned(folder / "native", pin(check(case["asset"])), support, access)
        before = prior.snapshot(owner, "BEFORE", folder, case)
        client = eng.Client(None, folder / "service", owner, edition, False)
        tools, receipt["identity"] = client.open()
        need({tool["name"]: tool for tool in tools} == read(check(plan["catalog"])) and len(tools) == 6,
             "ordinary tool definitions or count changed")
        receipt["catalog"] = save(folder / "CATALOG.json", {tool["name"]: tool for tool in tools})
        receipt["ready_ns"] = perf_counter_ns()
        business(client, arm, plan, calls, expected, corrections)
        receipt["per_request"] = validate_lane(client, calls, expected, truth, edition)
        receipt["audit"] = pin(client.audit)
    except Exception:
        errors.append({"stage": "ordinary_read", "traceback": traceback.format_exc()})
    finally:
        if client is not None:
            try:
                receipt["stdio_close"] = client.close()
                need(read(check(receipt["stdio_close"]))["clean"] and not (client.folder / "STATE.json").exists(),
                     "stdio close or read-only state failed")
            except Exception:
                errors.append({"stage": "stdio_close", "traceback": traceback.format_exc()})
        if owner is not None:
            try:
                after = prior.snapshot(owner, "AFTER", folder, case)
                receipt["native_geometry_unchanged"] = bool(before and eng.prior.geokey(before) == eng.prior.geokey(after))
                need(receipt["native_geometry_unchanged"], "owned scene changed")
            except Exception:
                errors.append({"stage": "native_readback", "traceback": traceback.format_exc()})
            try:
                receipt["native_close"] = owner.close()
                close = receipt["native_close"]
                need(close["process_reaped"] and close["forced"] is None and close["exit_code"] == 0
                     and not close["released_port"]["any_listener"] and close["source_unchanged"]
                     and close["owned_copy_unchanged"] and close["original_addon_unchanged"],
                     "native ownership or shutdown failed")
                receipt["native_counts"] = prior.native_request_totals(owner)
                need(receipt["native_counts"]["business_native_request_count"] ==
                     sum(row["host"] for row in expected.values()), "total native traffic differs from planned reads")
            except Exception:
                errors.append({"stage": "native_close", "traceback": traceback.format_exc()})
    receipt["full_wall_ns"] = perf_counter_ns() - began
    receipt["status"] = "fail" if errors else "pass"
    print(arm, receipt["status"], flush=True)
    return save(folder / "RESULT.json", receipt)


def formal(attempt):
    plan, installed = input_data()
    truth = read(check(plan["truth"]))["cases"]["B02"]
    stage = RAW / attempt
    stage.mkdir(parents=True, exist_ok=False)
    prior.RAW, prior.CYCLE = stage, ROOT.name
    gui, support = prior.awake_gui({"B02": plan["case"]})
    begin = perf_counter_ns()
    opened = save(stage / "OPEN.json", {"runner": pin(Path(__file__)), "support_helper": pin(HELPER),
                                       "gate": pin(GATE), "fixture": pin(FREEZE), "model_turns": 0})
    arms = {arm: lane(stage / arm, arm, plan, truth, edition, gui, support)
            for arm, edition in installed.items()}
    out = {"status": "fail", "arms": arms, "opening": opened, "model_turns": 0}
    try:
        a, b = (read(check(ref)) for ref in arms.values())
        need(a["status"] == b["status"] == "pass" and a["expected"] == b["expected"]
             and list(a["calls"]) == list(b["calls"]), "wrong denominator or lane failure")
        for key, original in a["calls"].items():
            modified = b["calls"][key]
            need(check(original["tx"]).read_bytes() == check(modified["tx"]).read_bytes(),
                 f"client sent different requests: {key}")
            normalized = prior.semantic(modified)
            normalized.get("content", [{}])[0].get("text", {}).pop("correction", None)
            need(prior.semantic(original) == normalized, f"old public fields differ: {key}")
        totals = {"calls_per_arm": len(a["calls"]),
                  "native_reads_per_arm": a["native_counts"]["business_native_request_count"],
                  "nearest_solver_stages_per_arm": sum(row["solver_stage_count"] for row in a["per_request"].values()),
                  "between_error_and_recovery_directory_reads": 0,
                  "historical_error_host_reads": 0, "historical_error_solve_stages": 0,
                  "bypasses_others": True, "time_ns": {arm: read(check(ref))["full_wall_ns"] for arm, ref in arms.items()}}
        out.update(status="pass", **totals)
    except Exception:
        out["comparison_failure"] = traceback.format_exc()
    out["wall_ns"] = perf_counter_ns() - begin
    print(save(stage / "RESULT.json", out))
    return out["status"] == "pass"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("freeze", "check-inputs", "formal"))
    parser.add_argument("--attempt", choices=("attempt_001", "attempt_002"), default="attempt_001")
    args = parser.parse_args()
    if args.phase == "freeze":
        print(freeze())
    elif args.phase == "check-inputs":
        _, arms = input_data()
        print([edition["source_sha256"] for edition in arms.values()])
    else:
        raise SystemExit(0 if formal(args.attempt) else 1)
