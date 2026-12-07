"""Plan and verify cleanup only inside the isolated 088 batch."""
from argparse import ArgumentParser
from datetime import datetime, timezone
from importlib.util import module_from_spec, spec_from_file_location
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns

import numpy as np


VERIFY = Path(__file__).resolve().parents[2]
spec = spec_from_file_location("cleanup087_basis", VERIFY / "m6_plugin_refine_decision_argument_recovery_087/cleanup/cleanup087.py")
prior = module_from_spec(spec)
spec.loader.exec_module(prior)
base = prior.base
ROOT = base.RUNS / "M6-PLUGIN-REFINE-REFERENCE-SHAPE-INTENT-088"
REPORT = "cleanup_088_receipts"
base.REFERENCE_ROOTS = (*base.REFERENCE_ROOTS, prior.ROOT)
base.ROOT, base.REPORT = ROOT, REPORT
OLD_ARTEC = prior.ROOT / "consumer/formal_001/artec_full_B"
OLD_BLENDER = OLD_ARTEC / "delivery/lift-decision-432bb1f2e4d179b914478bbfb16080f8.blend"
OLD_SHA = "444af385acf3ad2af1629da018a3580aaec6da9f2cb2516648c11d1e6c7fca64"
SNAPSHOT = VERIFY / "m6_plugin_model_guided_reference_077/consumer/snapshot077.py"


def previous_reference_pin(rows):
    expected = OLD_BLENDER.resolve(strict=True)
    original, = [row for row in rows if Path(row["path"]).resolve()==expected]
    base.need(original["sha256"]==OLD_SHA and base.pin_is(expected,original), "Prior comparison is not the authorized original")
    return expected,original


def reopen_reference(root, rows, report):
    expected,original = previous_reference_pin(rows)
    geometry = OLD_ARTEC / "independent_082_native/NATIVE.npz"
    pinned = base.read(OLD_ARTEC / "independent_082_native/SCORE.json")["full_score"]["input_npz"]
    base.need(base.pin_is(geometry,pinned), "Prior independently verified comparison coordinates changed")
    saved = report/"ARTEC_COMPARISON_087"
    saved.mkdir(exist_ok=False)
    job = saved/"JOB.json"
    base.save(job,{"source":original,"object":"Registered surface","layer":"Human Eye · Local Lift"})
    command = [str(base.BLENDER),"--factory-startup","--background","--disable-autoexec",str(expected),
               "--python-exit-code","7","--python",str(SNAPSHOT),"--",str(job)]
    started = perf_counter_ns()
    with TemporaryDirectory(prefix="private_environment_",dir=saved) as temporary:
        temp = base.path_inside(Path(temporary),saved)
        env = {**os.environ,**{key:str(temp) for key in ("BLENDER_USER_CONFIG","BLENDER_USER_SCRIPTS","BLENDER_USER_DATAFILES","TEMP","TMP")}}
        with (saved/"BLENDER.log").open("xb") as log:
            child = subprocess.Popen(command,stdout=log,stderr=subprocess.STDOUT,env=env,cwd=temp,creationflags=subprocess.CREATE_NO_WINDOW)
            try:
                child.wait(timeout=45)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=5)
            finally:
                base.save(saved/"PROCESS.json",{"pid":child.pid,"exit_code":child.returncode,"wall_ns":perf_counter_ns()-started,
                            "owned_handle_waited":child.returncode is not None,"command":command})
    base.need(child.returncode==0, "Independent Blender could not open the historical reference")
    recorded = base.read(saved/"REOPENED.json")
    current = saved/"NATIVE.npz"
    with np.load(geometry,allow_pickle=False) as past,np.load(current,allow_pickle=False) as now:
        states = {name:bool(np.array_equal(past[name],now[name])) for name in ("world_mm","zero_mm","faces")}
    base.need(all(states.values()) and recorded["pid"]==child.pid and recorded["restored_equal"] and
              base.record(current)["sha256"]==recorded["native_sha256"] and base.pin_is(expected,original),
              "Post-clean actual original changed or reopened with a different editable layer")
    return {"kind":"cold_read_only_previous_comparison","previous_artifact":original,
            "prior_native_arrays":pinned,"native_active_zero_topology_exact":states,"new_pid":child.pid,
            "closed_process":base.issued(saved/"PROCESS.json",root),"native_readback":base.issued(saved/"REOPENED.json",root),
            "new_native_arrays":base.issued(current,root),"owned_log":base.issued(saved/"BLENDER.log",root)}


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("operation", choices=("plan", "apply", "verify"))
    cli.add_argument("--deliveries", type=Path)
    cli.add_argument("--approved-plan-sha256")
    args = cli.parse_args()
    root = base.real(ROOT)
    report = root / REPORT
    plan_path = report / "PLAN.json"
    if args.operation == "plan":
        if args.deliveries is None:
            cli.error("Supply the frozen delivery index")
        delivery = base.real(args.deliveries.absolute())
        plan = prior.previous_study.prepare(root, delivery)
        previous_reference_pin(plan["shared_read_only_links"])
        report.mkdir()
        base.save(plan_path, {"delivery": {"path": str(delivery), **base.record(delivery)}, **plan})
        actions = plan["cleanup"]["actions"]
        owners = plan["cleanup"]["resource_release"]
        print({"plan": base.record(plan_path), "files": len(actions), "logical_bytes": sum(row["file"]["bytes"] for row in actions),
               "owners": len(owners["slots"]), "companions": len(owners["companion_owners"]), "ports": len(owners["ports"])})
        return
    plan_path = base.path_inside(plan_path, root)
    plan = base.read(plan_path)
    approved_delivery = base.real(Path(plan["delivery"]["path"]))
    base.need(base.pin_is(approved_delivery, plan["delivery"]), "Frozen deliveries changed")
    counts_file = report / "COUNTS.json"
    if args.operation == "apply":
        base.need(base.record(plan_path)["sha256"] == args.approved_plan_sha256, "The exact dry plan requires approval")
        counts = base.unlink_plan(root, plan["cleanup"], report / "ACTUAL_DELETIONS.jsonl")
        counts = {"plan": base.issued(plan_path, root), **counts}
        base.save(counts_file, counts)
    else:
        counts = base.read(base.path_inside(counts_file, root))
        base.need(base.pin_is(plan_path, counts["plan"]), "The deletion receipt belongs to a different plan")
    result = report / "CLEANUP_RESULT.json"
    base.need(not result.exists(), "A verified cleanup receipt is already present")
    attempt = report / ("reopen_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    attempt.mkdir()
    reopened = base.reopens(root, plan["cleanup"], attempt)
    shared = prior.previous_native.external_reopen(root, plan["shared_read_only_links"])

    # One linked prior editable file also needs a real independent cold read, without rewriting it.
    older_cold = reopen_reference(root,plan["shared_read_only_links"],attempt)
    ownership = plan["cleanup"]["resource_release"]
    final_ownership = {**ownership,"pids": sorted({*ownership["pids"],older_cold["new_pid"]})}
    ending = prior.previous_native.probe(root, final_ownership)
    base.save(result, {"counts": counts, "reopened": reopened, "reopened_shared_read_only_links": shared,
                       "read_only_prior_editable_actual_cold":older_cold,"final_process_check": ending,
                       "scope": "088 owned scratch; receipt files excluded from layout counts"})
    print({"removed_files": counts["removed_files"], "removed_bytes": counts["removed_bytes"],
           "reopened": len(reopened), "earlier_originals": len(shared)})


if __name__ == "__main__":
    main()
