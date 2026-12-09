"""Audit and reclaim 097-owned duplicate material after all actual resources close."""
from argparse import ArgumentParser, Namespace
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
VERIFY = HERE.parents[1]
prior_desc = spec_from_file_location("cleanup096", VERIFY / "m6_plugin_pose_local_garment_repair_096/fixture/cleanup096.py")
prior = module_from_spec(prior_desc)
prior_desc.loader.exec_module(prior)
base = prior.base
ROOT = base.RUNS / "M6-PLUGIN-GARMENT-REPAIR-FIXED-CLOTH-097"
REPORT = "cleanup_097_receipts"
base.ROOT, base.REPORT = ROOT, REPORT
base.REFERENCE_ROOTS = (base.RUNS / "M6-PLUGIN-POSED-GARMENT-CONTACT-095",
                        base.RUNS / "M6-PLUGIN-POSE-LOCAL-GARMENT-REPAIR-096")

previous_candidates = prior.original_candidates


def candidates(root, files, closure, sources, builds, protected):
    reduced = previous_candidates(root, files, closure, sources, builds, protected)
    group = root / "fixture/profile_context_001"
    summary = group / "INDEPENDENT_ONLY.json"
    proof = base.read(summary)
    for fixture in proof["replays"].values():
        path = base.path_inside(Path(fixture["independent_program_created_file"]["path"]), root)
        result = base.path_inside(Path(fixture["cold"]["path"]), root)
        base.need(path.parent == group and path.suffix == ".blend" and path not in protected and
                  base.pin_is(path, fixture["independent_program_created_file"]) and
                  base.pin_is(result, fixture["cold"]) and base.pin_is(path, base.read(result)["ordinary_save"]),
                  "Only independently generated repeatable comparison copies may be removed")
        recipe = HERE / "replay_profiles097.py"
        reduced.append((path, "independent_comparison_replay_reconstructible",
                       {"comparison": base.issued(summary, root), "per_pose_result": base.issued(result, root),
                        "reproducer": {"path": str(recipe), **base.record(recipe)}}))
    return reduced


base.candidate_files = candidates


def exact_pair(root, relative_a, relative_b):
    paths = [base.path_inside(root / key, root) for key in (relative_a, relative_b)]
    a, b = [base.issued(path, root) for path in paths]
    assert a["sha256"] == b["sha256"] and a["bytes"] == b["bytes"]
    return {"initial": a, "actual_final": b}


def audit(root):
    pair_cases = [
        ("a_same_source_001/midpose", "NATIVE_TRIAL_BEFORE.json", "NATIVE_TRIAL_REFUSED.json"),
        ("b_anchor_001/anchor_bend", "NATIVE_BEFORE.json", "NATIVE_AFTER_REFUSAL.json"),
        ("b_physical_001/midpose", "NATIVE_BEFORE.json", "NATIVE_AFTER_REVERT.json"),
        ("near_replay_001/near", "NATIVE_BEFORE.json", "NATIVE_AFTER.json"),
        ("near_replay_001/reverse_near", "NATIVE_BEFORE.json", "NATIVE_AFTER.json"),
    ]
    facts = [exact_pair(root, f"engineering/{label}/{initial}", f"engineering/{label}/{end}")
             for label, initial, end in pair_cases]
    cold = root / "fixture/oracle_b_physical_003/COLD_READBACK.json"
    native = base.read(cold)
    wire = Path(native["ordinary_live_wire"]["path"])
    assert base.pin_is(wire, native["ordinary_live_wire"])
    counterexample = [row for row in native["source_frame_receipts"]
                      if "changed_clear_or_protected_pose" in row["violations"]]
    assert len(counterexample) == 2 and native["status"] == "engineering_gate_failed"
    trial_copy = base.path_inside(Path(native["ordinary_save"]["path"]), root)
    assert base.pin_is(trial_copy, native["ordinary_save"])
    return {"ordinary_restore_pairs": facts, "ordinary_user_save_or_model": False,
            "private_engineering_failed_counterexample": base.issued(trial_copy, root),
            "independent_gate_receipt": base.issued(cold, root),
            "counterexample_rows": counterexample}


def gather(root):
    _, files = base.inventory(root)
    hosts = sorted({p.parent for p in files if p.name == "SPAWN.json" and p.parent.name == "native"})
    slots = [host.parent / "RESULT.json" for host in hosts]
    assert len(slots) == 9 and all(record in files for record in slots)
    sources = sorted({base.check_ref(Path(base.read(host / "CONFIG.json")["asset"]), root) for host in hosts})
    builds = sorted(f for f in files if f.name == "PRODUCT.json" and f.parent.parent == root)
    protected = sorted(path for path in files
                if path.suffix.lower() in {".png", ".blend"} and (
                   path.is_relative_to(root / "fixture/release_001") or
                   path.is_relative_to(root / "fixture/anchor_001") or
                   "delivery" in path.relative_to(root).parts or
                   "qa_cold_candidate" in path.relative_to(root).parts or
                   path.is_relative_to(root / "curve_004")))
    return base.make_plan(root, Namespace(result=slots, gui_exit=[], build=builds,
                                          copy_of=sources, keep=protected))


def validate_remaining(root, folder, plan):
    # Real 077 readers fully decode every approved PNG and open each live .blend
    # separately with a fresh profile. Recompute the four source witness receipts too.
    keep = base.reopens(root, plan, folder)
    src = root / "fixture"
    cold = folder / "COLD_SOURCE_WITNESSES.json"
    command = [str(base.BLENDER), "--background", "--factory-startup", "--disable-autoexec",
               "--threads", "2", "--python-exit-code", "3", "--python", str(HERE / "reopen097.py"),
               "--", str(src / "release_001/PUBLIC.json"), str(src / "anchor_001/PUBLIC.json"), str(cold)]
    log = folder / "COLD_SOURCE_WITNESSES.log"
    with tempfile.TemporaryDirectory(prefix="read_sources_", dir=folder) as profile:
        env = {**os.environ, "BLENDER_USER_CONFIG": profile, "BLENDER_USER_SCRIPTS": profile,
               "BLENDER_USER_DATAFILES": profile, "TEMP": profile, "TMP": profile}
        with log.open("xb") as output:
            subprocess.run(command, env=env, stdout=output, stderr=subprocess.STDOUT, timeout=45, check=True)
    r = base.read(cold)
    previous = base.read(src / "NATIVE_REOPEN_001.json")
    for field in ("first_near", "reverse_near", "center", "anchor_negative_center"):
        expected, observed = previous[field], r[field]
        assert expected["source"] == observed["source"] and expected["pose_sha256"] == observed["pose_sha256"]
        earlier, now = expected["observations"], observed["observations"]
        assert earlier["distance_mm"] == now["distance_mm"] and earlier["strict_crossings"] == now["strict_crossings"]
    pids = [item["new_pid"] for item in keep if item["kind"] == "cold_blender_reopen"]
    pids.append(r["native_process"]["pid"])
    owned = plan["resource_release"]
    process = base.probe(root, {**owned, "pids": sorted(set(pids) | set(owned["pids"]))})
    return {"actual_reopened": keep, "final_owned_process_census": process,
            "source_witnesses": base.issued(cold, root), "source_cold_log": base.issued(log, root)}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("plan", "apply"))
    parser.add_argument("--approved-plan-sha256")
    args = parser.parse_args()
    root = base.real(ROOT)
    folder = root / REPORT
    folder.mkdir(exist_ok=True)
    p = folder / "PLAN.json"
    if args.operation == "plan":
        independently = audit(root)
        plan = gather(root)
        base.save(folder / "ENGINEERING_AUDIT.json", independently)
        base.save(p, plan)
        print({"plan": base.issued(p, root), "before": plan["before"], "eligible": len(plan["actions"]),
               "eligible_bytes": sum(x["file"]["bytes"] for x in plan["actions"]),
               "kept_artifacts": len(plan["keep_and_reopen"])})
        return
    base.need(args.approved_plan_sha256 == base.record(p)["sha256"], "Unexpected approved cleanup file")
    plan = base.read(p)
    totals = base.unlink_plan(root, plan, folder / "DELETIONS.jsonl")
    base.save(folder / "COUNTS.json", totals)
    verified = validate_remaining(root, folder, plan)
    receipt = folder / "CLEANUP_RESULT.json"
    base.save(receipt, {"counts": totals, "retained": verified, "approved_plan": base.issued(p, root),
                        "native_actual_states": base.issued(folder / "ENGINEERING_AUDIT.json", root)})
    print(base.issued(receipt, root))


if __name__ == "__main__":
    main()
