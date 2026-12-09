"""Reconcile the actual ordinary receipts and reclaim only owned reproducible 096 scratch."""
from argparse import ArgumentParser, Namespace
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import os
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
VERIFY = HERE.parents[1]
spec = spec_from_file_location("cleanup077", VERIFY / "m6_plugin_model_guided_reference_077/cleanup/cleanup077.py")
base = module_from_spec(spec)
spec.loader.exec_module(base)
ROOT = base.RUNS / "M6-PLUGIN-POSE-LOCAL-GARMENT-REPAIR-096"
REPORT = "cleanup_096_receipts"
base.ROOT, base.REPORT = ROOT, REPORT
base.REFERENCE_ROOTS = (base.RUNS / "M6-PLUGIN-POSED-GARMENT-CONTACT-095",)


def wire_value(path):
    return base.read(path)["value"]


def actual_audit(root):
    checks = []
    pairs = [
        ("engineering/a_stock_002/midpose", "NATIVE_BEFORE.json", "NATIVE_AFTER.json"),
        ("engineering/b_trial_001/midpose", "NATIVE_TRIAL_BEFORE.json", "NATIVE_TRIAL_REFUSED.json"),
        ("engineering/b_near_001/near", "NATIVE_BEFORE.json", "NATIVE_AFTER.json"),
        ("engineering/b_near_001/reverse_near", "NATIVE_BEFORE.json", "NATIVE_AFTER.json"),
        ("consumer/app_near_002/near", "NATIVE_BEFORE_APP_FINGERPRINT.json", "NATIVE_AFTER_APP_FINGERPRINT.json"),
        ("consumer/natural_near_001/near", "NATIVE_BEFORE_APP_FINGERPRINT.json", "NATIVE_AFTER_APP_FINGERPRINT.json"),
    ]
    for folder, initial, finish in pairs:
        a, b = root / folder / initial, root / folder / finish
        base.need(base.record(a) == base.record(b), f"Native state differs: {folder}")
        checks.append({"before": base.issued(a, root), "after": base.issued(b, root),
                       "comparison": "full native evidence bytes identical"})
    controls = root / "engineering/b_guards_001/midpose"
    for initial, finish in (
        ("EDIT_GUARD_INITIAL.json", "EDIT_GUARD_FINAL.json"),
        ("EDIT_GUARD_NEAR_BEFORE.json", "EDIT_GUARD_NEAR_AFTER.json"),
    ):
        a, b = controls / initial, controls / finish
        x, y = base.read(a), base.read(b)
        transient = {"elapsed_ns", "rx", "tx"}
        base.need({k: x[k] for k in x.keys() - transient} ==
                  {k: y[k] for k in y.keys() - transient},
                  f"Protected native result differences: {a}")
        base.need(base.record(Path(x["rx"]["path"])) == base.record(Path(y["rx"]["path"])),
                  "The actual native response bytes differ")
        checks.append({"before": base.issued(a, root), "after": base.issued(b, root),
                       "comparison": "actual TCP response bytes and all non-recording fields identical"})
    trial = root / "engineering/b_trial_001/midpose"
    attempt = wire_value(trial / "TRIAL_PREVIEW.json")
    evidence = base.read(trial / "RESULT.json")
    base.need(attempt["stopped_phase"] == "fit_native_displacement"
              and attempt["layer_created_temporarily"] is False and attempt["saved"] is False
              and attempt["exact_restoration_verified"] is True and evidence["restored"] is True,
              "Unexpected actual positive write/acceptance status")
    near = wire_value(controls / "EDIT_GUARD_PREPARE_NEAR.json")
    base.need(near["status"] == "unchanged" and near["writes"] == 0, "Near control attempted an edit")
    audit = {
        "native_before_after": checks,
        "positive": {"wire": base.issued(trial / "TRIAL_PREVIEW.json", root),
                     **{k: attempt[k] for k in ("status", "reason", "stopped_phase",
                                                "layer_created_temporarily", "saved", "exact_restoration_verified")}},
        "near_edit_control": {"wire": base.issued(controls / "EDIT_GUARD_PREPARE_NEAR.json", root),
                              "status": near["status"], "writes": 0},
        "actual_eligible_retained_trial_files": [],
    }
    return audit


original_ownership = base.ownership


def ownership(results, negatives, root, files):
    # Keep the normal 077 App/GUI proof path. Normalize only the engineering result key name.
    real_read = base.read

    def normalize_result(path):
        row = real_read(path)
        return {**row, "closed": row["owned_close"]} if "owned_close" in row else row

    base.read = normalize_result
    try:
        closed = original_ownership(results, negatives, root, files)
    finally:
        base.read = real_read
    extra = {}
    for path in files:
        if path.parent.name != "production" or path.name != "CLOSED.json":
            continue
        row = base.read(path)
        closure_ok = (row["exit_code"] == 0 or (row["exit_code"] == 2 and
            base.read(path.parent.parent / "RESULT.json").get("status") == "driver_failure"))
        base.need(row["reader_closed"] and not row["forced"] and closure_ok and isinstance(row["pid"], int),
                  f"Producer process or its reader lacks ordinary closure: {path}")
        extra[str(row["pid"])] = base.issued(path, root)
    return {**closed, "production_stdio": extra,
            "pids": sorted(set(closed["pids"]) | set(map(int, extra)))}


base.ownership = ownership
original_candidates = base.candidate_files


def candidates(root, files, closure, sources, builds, protected_paths):
    output = original_candidates(root, files, closure, sources, builds, protected_paths)
    zero = root / "fixture/ORACLE_ZERO_CONTROL.blend"
    script = HERE / "zero_control096.py"
    if zero in files:
        readback = root / "fixture/oracle_zero_001/READBACK.json"
        proof = base.read(readback)
        base.need(proof["status"] == "tested_sample_guard_fail" and
                  not proof["actual_nonzero_key_deltas"] and base.pin_is(zero, proof["ordinary_writer_file"]),
                  "The synthetic closed scorer-control scratch has an unexpected identity")
        output.append((zero, "regenerable_zero_motion_oracle_control_only",
                       {"script": {"path": str(script), **base.record(script)},
                        "receipt": base.issued(readback, root)}))
    return output


base.candidate_files = candidates


def make_plan(root):
    _, files = base.inventory(root)
    hosts = sorted({p.parent for p in files if p.name == "SPAWN.json" and p.parent.name == "native"})
    slots = [p.parent / "RESULT.json" for p in hosts]
    base.need(bool(hosts) and all(path in files for path in slots), "Missing final ordinary receipt")
    configs = [base.read(h / "CONFIG.json") for h in hosts]
    sources = sorted({base.check_ref(Path(config["asset"]), root) for config in configs})
    kept = sorted(path for path in files if path.suffix.lower() in {".png", ".blend"} and (
        path.is_relative_to(root / "fixture/release_001") or
        ("delivery" in path.relative_to(root).parts and "temp" not in path.relative_to(root).parts)))
    if any(x.suffix.lower() == ".blend" and "delivery" in x.relative_to(root).parts for x in kept):
        raise ValueError("An actual user trial save exists and needs independent scoring before cleanup")
    builds = [p for p in files if p.name == "PRODUCT.json" and p.parent.parent == root]
    return base.make_plan(root, Namespace(result=slots, gui_exit=[], build=builds, copy_of=sources, keep=kept))


def verify_after(root, plan, folder):
    from PIL import Image

    photos = []
    for row in plan["keep_and_reopen"]:
        path = base.path_inside(Path(row["relative"]), root)
        base.need(base.pin_is(path, row), f"Reopened user file differs: {path}")
        if path.suffix.lower() == ".png":
            with Image.open(path) as actual:
                actual.load()
                photos.append({"file": row, "dimensions": list(actual.size), "mode": actual.mode})
    source = root / "fixture/release_001/PUBLIC.json"
    cold = folder / "NATIVE_REOPEN.json"
    command = [str(base.BLENDER), "--background", "--factory-startup", "--disable-autoexec",
               "--threads", "3", "--python-exit-code", "3", "--python", str(HERE / "reopen096.py"),
               "--", str(source), str(root), str(cold)]
    log = folder / "NATIVE_REOPEN.log"
    with tempfile.TemporaryDirectory(prefix="recheck_", dir=folder) as temp:
        env = {**os.environ, "BLENDER_USER_CONFIG": temp, "BLENDER_USER_SCRIPTS": temp,
               "BLENDER_USER_DATAFILES": temp, "TEMP": temp, "TMP": temp}
        with log.open("xb") as output:
            job = subprocess.run(command, stdout=output, stderr=subprocess.STDOUT, env=env, timeout=60, check=True)
    base.need(job.returncode == 0 and cold.is_file(), "Retained original cold Blender reopen failed")
    camera_sources = base.read(source)["cases"]["near"]["photos"]["49.34375"]
    delivery = root / "consumer/natural_near_001/near/delivery"
    user_files = [row for row in photos if (root / row["file"]["relative"]).is_relative_to(delivery)]
    base.need(len(user_files) == 2 and {row["file"]["sha256"] for row in user_files}
              == {row["sha256"] for row in camera_sources.values()},
              "Retained user links no longer match the independent original PNGs")
    owner = plan["resource_release"]
    native_pid = base.read(cold)["pid"]
    return {"images": photos, "user_images": user_files, "cold_source_and_exact_near": base.issued(cold, root),
            "cold_process_log": base.issued(log, root), "cold_process_exit": job.returncode,
            "final_resource_probe": base.probe(root, {**owner, "pids": sorted(set(owner["pids"]) | {native_pid})})}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("plan", "apply"))
    parser.add_argument("--approved-plan-sha256")
    args = parser.parse_args()
    root = base.real(ROOT)
    folder = root / REPORT
    folder.mkdir(exist_ok=True)
    receipt = folder / "PLAN.json"
    if args.action == "plan":
        checks = actual_audit(root)
        prepared = make_plan(root)
        base.save(folder / "INDEPENDENT_STATES.json", checks)
        base.save(receipt, prepared)
        print({"plan": base.issued(receipt, root), "before": prepared["before"],
               "eligible_files": len(prepared["actions"]),
               "eligible_bytes": sum(row["file"]["bytes"] for row in prepared["actions"]),
               "retained_artifacts": len(prepared["keep_and_reopen"])})
        return
    base.need(base.record(receipt)["sha256"] == args.approved_plan_sha256,
              "Cleanup requires the exact independently reviewed plan")
    prepared = base.read(receipt)
    # The final scoring side added these two specific retained receipts after planning.
    retained_late = [
        root / "consumer/APP_NEAR_001_PREOPEN_FAILURE.json",
        root / "consumer/natural_near_001/near/NEAR_STREAM_CLOCK_CLARIFICATION.json",
    ]
    files_now, _ = base.inventory(root)
    if files_now != prepared["before"]:
        appended = [base.issued(base.path_inside(path, root), root) for path in retained_late]
        prior = prepared["before"]
        base.need(files_now == {**prior, "files": prior["files"] + len(appended),
                               "bytes": prior["bytes"] + sum(row["bytes"] for row in appended)}
                  and all(path.stat().st_mtime_ns > receipt.stat().st_mtime_ns for path in retained_late),
                  "Unexpected new or changed files after the approved inventory")
        base.need(not {row["relative"] for row in appended} & {item["file"]["relative"] for item in prepared["actions"]},
                  "A new retained receipt overlaps the exact approved deletion list")
        base.save(folder / "APPENDED_RETAINED.json", {"prior": prior, "actual": files_now, "added": appended})
        prepared["before"] = files_now
    counts = base.unlink_plan(root, prepared, folder / "ACTUAL_DELETIONS.jsonl")
    base.save(folder / "COUNTS.json", counts)
    result = verify_after(root, prepared, folder)
    base.save(folder / "CLEANUP_RESULT.json",
              {"counts": counts, "retained": result, "plan": base.issued(receipt, root),
               "independent_states": base.issued(folder / "INDEPENDENT_STATES.json", root)})
    print({"result": base.issued(folder / "CLEANUP_RESULT.json", root), "files": counts["removed_files"],
           "bytes": counts["removed_bytes"], "user_images": len(result["user_images"])})


if __name__ == "__main__":
    main()
