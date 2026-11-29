"""Reconcile all fixed formal slots with actual wire, launch, cleanup and usage receipts."""
from __future__ import annotations

import argparse
from collections import Counter
import importlib.util
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_counts

spec = importlib.util.spec_from_file_location("nearest_repeated_name_010_runtime", Path(__file__).with_name("run.py"))
run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run)

TOKEN_KEYS = ("totalTokens", "inputTokens", "cachedInputTokens", "cacheWriteInputTokens",
              "outputTokens", "reasoningOutputTokens")


def launch_key(folder, launcher):
    command = run.read(folder / "app_protocol/COMMAND.json")
    run.need(command[1:3] == ["--cd", str(folder / "work")]
             and command[-3:] == ["app-server", "--listen", "stdio://"]
             and all(arg == "-c" for arg in command[3:-3:2]), "Unexpected host launcher")
    flags = dict(arg.split("=", 1) for arg in command[4:-3:2])
    run.need(len(flags) == len(command[4:-3:2]), "Host override key duplicated")
    for value, replacement in ((folder / "work", "SLOT/work"), (folder / "LIVE_SERVICE.json", "SLOT/config"),
                               (launcher, "ISOLATED_RELEASE/target_runtime_entry.py")):
        escaped = str(value).replace("\\", "\\\\")
        servers = flags["mcp_servers.current_scene"]
        run.need(servers.count(escaped) == 1, "Unexpected active workspace or service target")
        flags["mcp_servers.current_scene"] = servers.replace(escaped, replacement)
    return command[0], flags


def span(start, end):
    return end - start if start is not None and end is not None else None


def row_scope(slot, spec, case, expected_launch, launcher, catalog):
    run.need(all(slot[key] == spec[key] for key in spec), "Formal slot drift")
    row = {**spec, "status": slot["status"], "receipt": slot["receipt"], "submissions": 0,
           "all_attempts_ns": 0, "attempts": [], "token_usage": None}
    for ref in slot["attempts"]:
        path = run.check(ref)
        doc = run.read(path)
        tx = run_counts.rows(path.parent / "app_protocol/TX.jsonl")
        calls = [frame["params"] for frame in tx if frame.get("method") == "turn/start"]
        run.need(len(calls) <= 1 and len(calls) == doc["science_invocations"], "Prompt frame count disagreement")
        row["submissions"] += len(calls)
        row["all_attempts_ns"] += doc["wall_ns"]
        row["attempts"].append({"receipt": ref, "status": doc["status"], "failures": doc["failures"],
                                "slot_consumed": doc["slot_consumed"]})
    run.need(row["submissions"] == slot.get("science_invocations", 0) <= 1, "Too many or unbound submissions")
    if not row["submissions"]:
        return row
    path = run.check(slot["receipt"])
    receipt = run.read(path)
    folder = path.parent
    request, = [frame["params"] for frame in run_counts.rows(folder / "app_protocol/TX.jsonl")
                if frame.get("method") == "turn/start"]
    run.need(request["input"] == [{"type": "text", "text": case["prompt"], "text_elements": []}]
             and request["model"] == receipt["thread_model"] == spec["model"]
             and request["effort"] == receipt["model_reasoning_effort"] == run.EFFORT
             and request["threadId"] == receipt["thread_id"], "Actual prompt or thread differs")
    run.need(launch_key(folder, launcher) == expected_launch and not list((folder / "work").iterdir())
             and run.read(run.check(receipt["catalog"])) == catalog, "Effective launcher or catalog drift")
    app = receipt.get("app_closed", {})
    gui = receipt.get("GUI_closed", {})
    native = run.read(run.check(slot["native_evidence"])) if slot.get("native_evidence") else {}
    if native:
        recomputed = run_counts.audit(folder, receipt, run.need, run.pin)
        run.need(recomputed == native, "Stored native and telemetry summary differs from raw wires")
    counters = native.get("native_totals") or {}
    traces = native.get("production_trace_rows", [])
    work = [trace["work"] for trace in traces if trace["work"] is not None]
    turn = next(iter(receipt["turns"]), {})
    usage = native.get("token_usage")
    if usage:
        run.need(usage["inputTokens"] + usage["outputTokens"] == usage["totalTokens"], "Unreconciled visible usage")
    return {
        **row, "thread_id": receipt["thread_id"], "token_usage": usage,
        "quota_percent_observations": native.get("quota_percent_observations"),
        "observed_model_route_events": native.get("observed_model_route_events"),
        "posted_ns": turn.get("posted_ns"), "turn_terminal_ns": turn.get("turn_terminal_ns"),
        "preprompt_ready_ns": span(receipt["began_ns"], receipt.get("ready_ns")),
        "native_start_ns": span(receipt["began_ns"], receipt.get("GUI_ready_ns")),
        "app_startup_and_catalog_ns": span(receipt.get("GUI_ready_ns"), receipt.get("ready_ns")),
        "model_visible_wall_ns": span(turn.get("posted_ns"), turn.get("turn_terminal_ns")),
        "terminal_to_full_cleanup_ns": span(turn.get("turn_terminal_ns"), receipt["ended_ns"]),
        "app_exit_ns": span(app.get("began_ns"), app.get("closed_ns")), "blender_exit_ns": gui.get("elapsed_ns"),
        "app_reaped_cleanly": app.get("exit_code") == 0 and not app.get("forced") and app.get("readers_joined")
                              and not app.get("pids"),
        "blender_reaped_cleanly": gui.get("exit_code") == 0 and gui.get("process_reaped")
                                  and not gui.get("released_port", {}).get("any_listener") and not gui.get("forced"),
        "geometry_unchanged": receipt.get("geometry_unchanged"),
        "scene_attempts": native.get("attempt_count"), "business_native_reads": counters.get("business_native_request_count"),
        "native_counts_agree_with_capture_spans": native.get("native_counts_agree_with_capture_spans"),
        "production_calls": len(traces) if native else None,
        "production_elapsed_ns": sum(trace["trace_duration_ns"] or 0 for trace in traces) if native else None,
        "production_response_bytes": native.get("production_response_bytes"),
        "client_raw_bytes": {key: value["bytes"] for key, value in native.get("client_raw_frames", {}).items()},
        "geometry_pair_calls_reported": sum(item["pair_calls"] or 0 for item in work) if native else None,
        "narrow_phase_pairs_recorded": sum(item["narrow_phase_pairs_recorded"] for item in work) if native else None,
        "narrow_phase_reports": sum(item["narrow_phase_reports"] for item in work) if native else None,
    }


def summary(rows):
    numerics = ("submissions", "all_attempts_ns", "preprompt_ready_ns", "model_visible_wall_ns",
                "terminal_to_full_cleanup_ns", "scene_attempts", "business_native_reads",
                "production_calls", "production_elapsed_ns", "production_response_bytes",
                "geometry_pair_calls_reported", "narrow_phase_pairs_recorded", "narrow_phase_reports")
    usage = [row["token_usage"] for row in rows if row["token_usage"] is not None]
    return {"slots": len(rows), "status": dict(Counter(row["status"] for row in rows)),
            "actual_reported_sum": {key: sum(row.get(key) or 0 for row in rows) for key in numerics},
            "rows_with_count": {key: sum(isinstance(row.get(key), int) for row in rows) for key in numerics},
            "app_reaped": sum(row.get("app_reaped_cleanly") or False for row in rows),
            "GUI_reaped": sum(row.get("blender_reaped_cleanly") or False for row in rows),
            "usage_receipts": len(usage), "visible_usage": {key: sum(row.get(key, 0) for row in usage)
                                                           for key in TOKEN_KEYS}}


def main(output):
    formal = run.read(run.FORMAL / "RESULT.json")
    plan = run.read_plan()
    arms = run.installations()
    launchers = {key: Path(arm["command_prefix"][-1]) for key, arm in arms.items()}
    reference = run.prior.REFERENCE
    historic_launcher = Path(run.entry.previous.installed(reference / "OFFICIAL_INSTALL.json")["command_prefix"][-1])
    expected = launch_key(reference / "live_001", historic_launcher)
    catalogs = {key: run.read(run.check(value)) for key, value in formal["catalogs"].items()}
    rows = [row_scope(slot, spec, plan["cases"][spec["case_id"]], expected, launchers[spec["arm"]],
                      catalogs[spec["arm"]]) for slot, spec in zip(formal["slots"], plan["slots"], strict=True)]
    threads = [row["thread_id"] for row in rows if "thread_id" in row]
    run.need(len(set(threads)) == len(threads) == formal["submitted"]
             and sum(row["submissions"] for row in rows) == formal["submitted"], "Submission or new-thread mismatch")
    report = {"status": "pass", "formal": run.pin(run.FORMAL / "RESULT.json"),
              "whole_formal_ns": span(formal["started_ns"], formal["ended_ns"]),
              "desktop_unchanged": formal["desktop_unchanged"],
              "rows": rows, "by_arm": {arm: summary([r for r in rows if r["arm"] == arm]) for arm in arms},
              "overall": summary(rows), "paid_api_calls": 0,
              "narrow_scope": "counts from uncached pair reports in product telemetry, which are not a substitute for counters that were not exposed",
              "provider_dollar_cost": None}
    print(run.save(output, report), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=run.ROOT / "OPERATIONS.json")
    main(parser.parse_args().out)
