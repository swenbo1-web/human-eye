"""Run the frozen development suite and the independently qualified holdout."""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import sys
from time import perf_counter_ns
import traceback

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent / "m6_plugin_reference_contour_011"
sys.path.insert(0, str(PREVIOUS))
import run_engineering as prior

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-CONTOUR-EDGE-012")
identity, checked, read, save = prior.identity, prior.checked, prior.read, prior.save


def run_suite(phase, manifest, generation, gate):
    if phase == "holdout":
        if gate is None:
            raise ValueError("holdout_requires_independent_development_pass")
        observed = read(gate)
        if observed["status"] != "pass":
            raise ValueError("development_quality_gate_failed")
    stage = ROOT/"engineering"/phase/generation
    stage.mkdir(parents=True, exist_ok=False)
    spec = read(manifest)
    assert len(spec["slots"]) == 4 and len({r["id"] for r in spec["slots"] + [spec["visibility_case"]]}) == 5
    reference = checked(spec["reference"])
    started = perf_counter_ns()
    sources = [identity(HERE/name) for name in ("edge_job.py", "edge_geometry.py", "qp_worker.py", "edge_candidate.py",
                                              "run_qualification.py", "RULES.md")]
    sources.extend(identity(PREVIOUS/name) for name in ("contour_blender.py", "contour_math.py", "contour_optimized.py",
                                                        "blender_job.py", "fixture_native.py", "fixture_render.py", "run_engineering.py"))
    opening = save(stage/"OPEN.json", {"phase": phase, "manifest": identity(manifest), "sources": sources,
                                       "development_gate": identity(gate) if gate else None, "start_ns": started})
    prior.OPEN = HERE/"edge_job.py"
    slots = []
    for slot in [*spec["slots"], spec["visibility_case"]]:
        work = stage/slot["id"]
        work.mkdir(exist_ok=False)
        source = checked(slot["blend"])
        raw = work/"snapshot.blend"
        shutil.copyfile(source, raw)
        if identity(raw)["sha256"] != slot["blend"]["sha256"]:
            raise ValueError("copy_of_public_slot_does_not_match_source")
        begin = perf_counter_ns()
        case = {"case": slot["id"], "input": identity(raw), "status": "error"}
        try:
            live = prior.run_job(work/"analyze", raw, {"action": "analyze", "reference": str(reference),
                                 "reference_sha256": spec["reference"]["sha256"], "save_model": True})
            case.update(status=live["status"], live=live, analyze=identity(work/"analyze/NATIVE_RESULT.json"))
            if "saved" in live:
                analysis = read(checked(live["analysis"]))
                for label, path in (("current", raw), ("saved", checked(live["saved"]))):
                    leaf = work/(label+"_readback")
                    observed = prior.run_job(leaf, path, {"action": "reopen", "mesh": analysis["mesh"]})
                    if read(leaf/"PROCESS.json")["pid"] == read(work/"analyze/PROCESS.json")["pid"]:
                        raise ValueError("reopen_did_not_have_independent_process")
                    case["before" if label == "current" else "after"] = observed
        except Exception:
            case.update(status="error", controller_error=traceback.format_exc())
        case["complete_ns"] = perf_counter_ns() - begin
        slots.append(save(work/"CASE.json", case))
        print(case["case"], case["status"], case.get("controller_error", ""), flush=True)
    print(save(stage/"RESULT.json", {"status": "complete", "slots": slots, "opening": opening,
                                    "phase": phase, "complete_ns": perf_counter_ns()-started, "new_model_turns": 0}))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("development", "holdout"))
    p.add_argument("--generation", required=True)
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--development-score", type=Path)
    args = p.parse_args()
    run_suite(args.phase, args.manifest, args.generation, args.development_score)


if __name__ == "__main__":
    main()
