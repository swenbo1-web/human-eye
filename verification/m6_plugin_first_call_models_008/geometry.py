"""Zero-model X3 and B02 validation on independent copies through live ordinary stdio."""
from __future__ import annotations

import argparse
from pathlib import Path
import importlib.util
import secrets
from time import perf_counter_ns
import traceback


HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-FIRST-CALL-MODELS-008")
RUNTIME = HERE.parent / "m6_plugin_redundant_target_004/runtime/run.py"
CUSTODY = ROOT.parent / "M6-PLUGIN-006-DESKTOP-ACTIVATION/consumer/OFFICIAL_INSTALL.json"
PLAN = ROOT / "inputs/PLAN.json"
TRUTH = ROOT / "inputs/private_score/TRUTH.json"
spec = importlib.util.spec_from_file_location("first_call_008_native", RUNTIME)
native = importlib.util.module_from_spec(spec)
spec.loader.exec_module(native)
eng = native.e
check, read, pin, need, save = eng.check, eng.read, eng.pin, eng.need, eng.save
SOURCE = "3227b50f63de0af593184e9426b4afb437b879a13379e27e1e0168caac62ec8d"


def one_scene(folder, case, expected, edition, gui, support, catalog_expected):
    folder.mkdir()
    began = perf_counter_ns()
    owner = client = None
    outcome = {"case_id": folder.name, "status": "fail", "model_turns": 0, "errors": []}
    try:
        access = {"cycle_id": ROOT.name, "status": "available", "token": secrets.token_hex(16)}
        owner = gui.Owned(folder / "native", pin(check(case["asset"])), support, access)
        before = native.snapshot(owner, "BEFORE", folder, case)
        client = eng.Client(None, folder / "service", owner, edition, False)
        tools, info = client.open()
        catalog = {row["name"]: row for row in tools}
        need(catalog == catalog_expected and len(tools) == 6, "Ordinary six-tool catalog changed")
        outcome["catalog"] = save(folder / "CATALOG.json", catalog)
        outcome["identity"] = info
        arguments = {"target": {"name": case["focal"]}}
        row = client.tool("qualification_only", eng.NEAREST, arguments)
        outcome["call"] = row
        eng.ok(row)
        body = eng.body(row)
        traces, observed = client.traces()
        trace = traces[row["id"]]
        event = observed[trace["request_id"]]
        need(body["binding"]["runtime_source_sha256"] == SOURCE and body["trace_id"] == trace["trace_id"]
             == event["trace_id"] and body["binding"]["scene_revision"] == event["scene_revision"],
             "Evidence unbound from actual production, native capture or reply")
        need(body["result_kind"] == "surface_nearest" and body["status"] == "complete"
             and body["focal"]["name"] == case["focal"] and body["unit"] == "m"
             and body["distance_m"] == expected["distance_m"] and body["execution_authority"] is False
             and sorted(row["name"] for row in body["nearest_objects"]) == sorted(expected["nearest_all"]),
             "Independent oracle and fresh ordinary read differ")
        coverage = body["coverage"]
        need(coverage["targets_excluding_focal"] == coverage["distance_valid"] + coverage["strictly_excluded"]
             == expected["coverage_total"] and coverage["unresolved"] == 0,
             "Geometry or coverage was not complete")
        captures = [span for span in trace["spans"] if span["name"] == "host.capture"]
        need(len(captures) == 1 and captures[0]["outcome"] == "completed"
             and trace["annotations"]["delivery"] == "stdio_write_completed"
             and row["read_ns"] >= row["write_ns"], "No actual timed response or host capture")
        outcome.update(distance_m=body["distance_m"], coverage=coverage, nearest_all=expected["nearest_all"],
                       client_ns=row["read_ns"]-row["write_ns"], host_ns=captures[0]["duration_ns"],
                       trace_id=body["trace_id"], audit=pin(client.audit))
    except Exception:
        outcome["errors"].append({"stage": "ordinary_read", "err": traceback.format_exc()})
    finally:
        if client is not None:
            try:
                outcome["stdio_closed"] = client.close()
                closed = read(check(outcome["stdio_closed"]))
                need(closed["clean"] and not (client.folder / "STATE.json").exists(),
                     "Process cleanup or read-only scope failed")
            except Exception:
                outcome["errors"].append({"stage": "stdio_close", "err": traceback.format_exc()})
        if owner is not None:
            try:
                after = native.snapshot(owner, "AFTER", folder, case)
                need(eng.prior.geokey(before) == eng.prior.geokey(after), "Native scene moved")
            except Exception:
                outcome["errors"].append({"stage": "native_snapshot", "err": traceback.format_exc()})
            try:
                outcome["native_close"] = owner.close()
                close = outcome["native_close"]
                need(close["process_reaped"] and not close["forced"] and close["exit_code"] == 0
                     and not close["released_port"]["any_listener"] and close["owned_copy_unchanged"],
                     "Owned GUI/process, copy or private port cleanup failed")
                outcome["native_counts"] = native.native_request_totals(owner)
                need(outcome["native_counts"]["business_native_request_count"] == 1,
                     "Unexpected extra native business reads")
            except Exception:
                outcome["errors"].append({"stage": "native_close", "err": traceback.format_exc()})
    outcome["full_wall_ns"] = perf_counter_ns() - began
    outcome["status"] = "pass" if not outcome["errors"] else "fail"
    return save(folder / "RESULT.json", outcome)


def run(out):
    plan = read(PLAN)
    installed = eng.install(CUSTODY)
    fixed = read(CUSTODY)
    need(installed["source_sha256"] == SOURCE == plan["arm"]["source_sha256"]
         and check(fixed["desktop_config"]).exists() and check(fixed["desktop_connector"]).exists(),
         "Official 006 config or release drift")
    truth = read(TRUTH)
    cases = plan["cases"]
    need(set(cases) == set(truth["cases"]) == {"B02", "X3"}, "Frozen case labels disagree")
    catalog_expected = read(check(plan["catalog"]))
    out.mkdir(parents=True, exist_ok=False)
    native.RAW = eng.RAW = out
    native.CYCLE = eng.CYCLE = ROOT.name
    gui, support = native.awake_gui(cases)
    rows = {name: one_scene(out / name, case, truth["cases"][name], installed, gui, support, catalog_expected)
            for name, case in cases.items()}
    result = {"status": "pass" if all(read(check(ref))["status"] == "pass" for ref in rows.values()) else "fail",
              "model_turns": 0, "inputs": pin(PLAN), "truth": pin(TRUTH), "official": pin(CUSTODY),
              "checker": pin(Path(__file__)), "cases": rows}
    print(save(out / "RESULT.json", result))
    return result["status"] == "pass"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--attempt", default="preflight_001")
    args = parser.parse_args()
    raise SystemExit(not run(ROOT / "geometry" / args.attempt))
