"""Manifest-bound 013 development and unchanged holdout replay."""
from __future__ import annotations

import argparse
import shutil
from pathlib import Path
import sys
from time import perf_counter_ns
import traceback

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent/"m6_plugin_reference_contour_011"
EDGE = HERE.parent/"m6_plugin_contour_edge_012"
sys.path.insert(0,str(PRIOR))
from run_engineering import checked, identity, read, save, run_job
import run_engineering

RAW = Path("D:/HumanEye/runs/M6-PLUGIN-CONTOUR-EVIDENCE-013")
FROZEN = RAW/"freeze/PUBLIC.json"
DEV = RAW.parent/"M6-PLUGIN-CONTOUR-EDGE-012/engineering/development/PUBLIC.json"
HOLDOUT = RAW.parent/"M6-PLUGIN-CONTOUR-EDGE-012/fixtures/gen_001/publication_002/PUBLIC.json"
EXPECTED = {DEV:"503e531876257c10750d34fb2cb14f0c89aa0b46f7611ad45f98906106fa3316",
            HOLDOUT:"1152ea450f5e8a63b62c445116a21bab3e5da7d3f31a977b6e94a0609656dadb"}


def run(phase,generation,dev_score,only=None):
    old_score = read(dev_score) if dev_score else None
    if phase=="holdout" and old_score is None:
        raise ValueError("holdout_requires_closed_development_gate")
    editing = (old_score is None or old_score["status"]=="pass")
    manifest = DEV if phase=="development" else HOLDOUT
    if identity(manifest)["sha256"]!=EXPECTED[manifest]:
        raise ValueError("frozen_original_012_manifest_bytes_changed")
    spec = read(manifest)
    ref = checked(spec["reference"])
    root = RAW/"engineering"/phase/generation
    root.mkdir(parents=True,exist_ok=False)
    source_files = [identity(HERE/name) for name in ("contact013.py","contour013.py","engine_job.py","run_engineering_013.py","RULES.md")]
    source_files += [identity(EDGE/name) for name in ("edge_candidate.py","edge_geometry.py","qp_worker.py")]
    source_files += [identity(PRIOR/name) for name in ("contour_blender.py","contour_math.py","contour_optimized.py","fixture_native.py","run_engineering.py")]
    source_files += [identity(HERE.parent/"m6_refine_001/quality.py"),identity(HERE.parent/"m6_coupled_probe_001/evaluate.py")]
    started = perf_counter_ns()
    opening = save(root/"OPEN.json",{"phase":phase,"manifest":identity(manifest),"freeze":identity(FROZEN),
                "sources":source_files,"dev_gate":identity(dev_score) if dev_score else None,
                "write_at_start":editing,"started_ns":started,"selected_control":only,"new_model_turns":0})
    run_engineering.OPEN = HERE/"engine_job.py"
    stop = None
    slots = []
    for row in [*spec["slots"],spec["visibility_case"]]:
        if only is not None and row["id"]!=only:
            continue
        work = root/row["id"]
        work.mkdir(exist_ok=False)
        native_file = work/"snapshot.blend"
        shutil.copyfile(checked(row["blend"]),native_file)
        if identity(native_file)["sha256"]!=row["blend"]["sha256"]:
            raise ValueError("public_current_working_copy_drift")
        tick = perf_counter_ns()
        item = {"case":row["id"],"input":identity(native_file),"status":"error","write_attempt_allowed":editing}
        try:
            entry = run_job(work/"analyze",native_file,{"action":"analyze","reference":str(ref),
                      "reference_sha256":spec["reference"]["sha256"],"save_model":editing,
                      "contact_selection":editing})
            item.update(status=entry["status"],live=entry,analyze=identity(work/"analyze/NATIVE_RESULT.json"))
            result = read(checked(entry["analysis"]))
            if "mesh" in result and result["status"]!="unknown":
                item["before"] = run_job(work/"current_readback",native_file,{"action":"reopen","mesh":result["mesh"]})
            if "saved" in entry:
                item["after"] = run_job(work/"saved_readback",checked(entry["saved"]),{"action":"reopen","mesh":result["mesh"]})
                writer = read(work/"analyze/PROCESS.json")["pid"]
                reader = read(work/"saved_readback/PROCESS.json")["pid"]
                if writer==reader:
                    raise ValueError("013_reopen_not_independent")
                item["expected_preview"] = identity(work/"analyze"/("PREVIEW_SELECTED.npz"
                    if entry["contact_summary"]["decision"]=="scaled" else "PREVIEW_FULL.npz")) if entry["proposal"] else None
            if editing and entry["status"]=="local_deviation" and "saved" not in entry:
                stop = {"case":row["id"],"reason":entry["contact_summary"]["reason"]}
                editing = False
        except Exception:
            item.update(status="error",controller_error=traceback.format_exc())
        item["complete_ns"] = perf_counter_ns()-tick
        slots.append(save(work/"CASE.json",item))
        print(item["case"],item["status"],item.get("live",{}).get("contact_summary",{}).get("decision"),flush=True)
    print(save(root/"RESULT.json",{"phase":phase,"status":"complete","slots":slots,"opening":opening,
                   "early_write_stop":stop,"complete_ns":perf_counter_ns()-started,"model_turns":0}))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase",choices=("development","holdout"))
    p.add_argument("--generation",required=True)
    p.add_argument("--development-score",type=Path)
    p.add_argument("--control")
    a=p.parse_args()
    run(a.phase,a.generation,a.development_score,a.control)


if __name__=="__main__":
    main()
