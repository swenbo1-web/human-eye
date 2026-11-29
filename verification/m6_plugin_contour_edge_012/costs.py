"""Reconcile fixed 012 engineering, scorer and zero-turn controller timing."""
from __future__ import annotations

import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_reference_contour_011"))
from run_engineering import checked, identity, read, save

RAW = Path("D:/HumanEye/runs/M6-PLUGIN-CONTOUR-EDGE-012")


def main():
    stage = RAW/"engineering/development/attempt_001"
    archive = read(stage/"RESULT.json")
    rows = []
    processes = []
    for ref in archive["slots"]:
        path = checked(ref)
        case = read(path)
        live = case["live"]
        capture = read(checked(live["analysis"]))
        row = {"case": case["case"], "status": case["status"], "case_receipt": ref,
               "wall_ns": case["complete_ns"], "candidate_ns": live["stage_ns"]["candidate_ns"],
               "candidate_parts_ns": capture["timings_ns"], "mesh_work": capture["metrics"],
               "writer": live["edit"], "readbacks": [], "qp": None}
        for which in ("before", "after"):
            step = case.get(which)
            if step:
                row["readbacks"].append({**step["stage_ns"], "png_bytes": step["front"]["bytes"],
                                        "native_archive_bytes": step["geometry"]["bytes"]})
        if "edge_evidence" in capture:
            folder = path.parent/"analyze"
            evidence = capture["edge_evidence"]
            row["qp"] = {"edge_assembly_ns": evidence["assembly_ns"], "worker": evidence["worker"],
                         "stdin_bytes": (folder/"QP_REQUEST.json").stat().st_size,
                         "stdout_bytes": (folder/"QP_STDOUT.bin").stat().st_size,
                         "constraints_bytes": live["constraints"]["bytes"]}
        rows.append(row)
        for log in sorted(path.parent.glob("*/PROCESS.json")):
            rec = read(log)
            if rec["exit_code"] != 0 or not rec["reaped"] or not rec["unchanged_input"]:
                raise ValueError("incomplete engineering process close")
            processes.append({"identity": identity(log), "pid": rec["pid"], "window_ns": rec["ended_ns"]-rec["started_ns"]})
    assert len(processes) == 13
    probes = []
    for folder in sorted((RAW/"runtime").glob("preflight_*")):
        origin = folder/"RESULT.json"
        receipt = read(origin)
        rows_by_arm = {}
        for arm, ref in receipt["arms"].items():
            value = read(checked(ref))
            exchange = value.get("live_read") or {}
            closed = value.get("gui_close") or {}
            rows_by_arm[arm] = {"status": value["status"], "armed_window_ns": value["ended_ns"]-value["began_ns"],
                "model_submissions": value["model_submissions"], "business_reads": int(bool(exchange.get("native"))),
                "gui_reaped": closed.get("process_reaped")}
        probes.append({"result": identity(origin), "status": receipt["status"], "wall_ns": receipt["ended_ns"]-receipt["began_ns"],
                       "model_submissions": receipt["model_submissions"], "arms": rows_by_arm})
    assert sum(p["model_submissions"] for p in probes) == 0
    score_path = RAW/"engineering/development/independent_score_001/RESULT.json"
    fixture_path = RAW/"fixtures/gen_001/private/QUALIFIED.json"
    result = {"status":"complete", "development": {"whole_wall_ns": archive["complete_ns"], "cases":rows,
                "processes": processes, "render_count":sum(len(r["readbacks"]) for r in rows),
                "independent_score_ns": read(score_path)["wall_ns"]},
              "fixture": {"elapsed_ns":read(fixture_path)["elapsed_ns"], "receipt":identity(fixture_path)},
              "ordinary_client_readiness": probes, "formal_model_submissions":0,
              "formal_model_usage": None, "new_paid_api_calls":0}
    print(save(RAW/"COST.json", result))


if __name__ == "__main__":
    main()
