"""Reclaim reproducible 079 scratch and cold-open the retained user evidence."""
from argparse import ArgumentParser, Namespace
from datetime import datetime, timezone
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


HERE = Path(__file__).resolve().parent
VERIFY = HERE.parents[1]
spec = spec_from_file_location("cleanup078_basis", VERIFY / "m6_plugin_bound_reference_to_preview_078/cleanup/cleanup078.py")
previous = module_from_spec(spec)
spec.loader.exec_module(previous)
base = previous.base

ROOT = base.RUNS / "M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079"
REPORT = "cleanup_079_receipts"
GALLERY = previous.GALLERY
SOURCES = (
    base.RUNS / "M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/artec_input/CURRENT.blend",
    base.RUNS / "M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/artec_input/HISTORY_WORLD.npz",
    base.RUNS / "M6-PLUGIN-DENT-REPAIR-022/fixture_wind/before.blend",
    GALLERY,
)
base.ROOT, base.REPORT = ROOT, REPORT
base.REFERENCE_ROOTS = (*previous.REFERENCE_ROOTS, previous.ROOT)
original_candidates = base.candidate_files


def ownership(results, gui_exit, root, files):
    closure = previous.ownership(results, gui_exit, root, files)
    groups = closure["closed_process_generations"]
    direct = []
    for slot in closure["slots"]:
        completion = base.path_inside(Path(slot["result"]["relative"]), root)
        directory = completion.parent / "service_wire"
        if not directory.is_dir():
            continue
        base.need(slot["app_close"] and slot["app_close"]["pids"] == [] and slot["app_close"]["readers_joined"],
                  f"The owned App job did not finish: {completion}")
        seen_at = completion.stat().st_mtime_ns // 100 + previous.UNIX_FILETIME_EPOCH
        for spawn in sorted(directory.glob("*/SPAWN.json")):
            receipt = base.path_inside(spawn, root)
            payload = base.read(receipt)
            pids = [payload[part] for part in ("wrapper","downstream")]
            base.need(all(type(pid) is int and pid > 0 for pid in pids) and str(pids[0]) == receipt.parent.name,
                      f"Unbound owned relay identity: {receipt}")
            for pid in pids:
                if seen_at > groups.get(str(pid), {}).get("closure_written_filetime", 0):
                    groups[str(pid)] = {"receipt": slot["result"]["relative"],
                                        "closure_written_filetime": seen_at, "process_creation_filetime": None}
            direct.append({"launch": base.issued(receipt, root), "origin": slot["result"], "pids_for_census": pids,
                           "app_forced_close": slot["app_close"]["forced"]})
    return {**closure, "pids": sorted(map(int,groups)), "direct_relay_census_candidates": direct}


def candidate_files(root, files, closure, sources, builds, protected_paths):
    actions = original_candidates(root, files, closure, sources, builds, protected_paths)
    staged = root / "fixture/GALLERY.json"
    if staged in files and staged not in protected_paths:
        original = base.check_ref(GALLERY, root)
        evidence = {"path": str(original), **base.record(original)}
        base.need(evidence["sha256"] == previous.GALLERY_SHA, "Frozen earlier gallery manifest changed")
        base.need(base.pin_is(base.path_inside(staged, root), evidence), "Staged gallery differs from its source")
        actions.append((staged, "byte_identical_to_retained_source", evidence))
    return actions


base.candidate_files = candidate_files
base.ownership = ownership


def prepare(root, delivery):
    _, files = base.inventory(root)
    results, extras = previous.collect_slots(root, files)
    base.need(results or extras, "No actual owned terminal receipts were found")
    inside, outside = previous.retained(root, files, delivery)
    inside.update(path for path in files if path.suffix.lower() == ".blend" and path.parent.name == "delivery")
    builds = [path for path in files if path.name == "PRODUCT.json" and path.parent.parent == root]
    inputs = Namespace(result=results, gui_exit=extras, build=builds,
                       copy_of=[*SOURCES, *(Path(item["path"]) for item in outside)], keep=sorted(inside))
    return {"cleanup": base.make_plan(root, inputs), "shared_read_only_links": outside}


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("operation", choices=("plan", "apply", "verify"))
    cli.add_argument("--deliveries", type=Path)
    args = cli.parse_args()
    root = base.real(ROOT)
    report = root / REPORT
    if args.operation == "plan":
        if args.deliveries is None:
            cli.error("A fixed delivery index is required before cleanup planning")
        delivery = base.real(args.deliveries.absolute())
        plan = prepare(root, delivery)
        report.mkdir()
        base.save(report / "PLAN.json", {"delivery": {"path": str(delivery), **base.record(delivery)}, **plan})
        actions = plan["cleanup"]["actions"]
        print({"actions": len(actions), "bytes": sum(row["file"]["bytes"] for row in actions),
               "leased_slots": len(plan["cleanup"]["resource_release"]["slots"])})
        return
    plan_file = base.path_inside(report / "PLAN.json", root)
    plan = base.read(plan_file)
    base.need(base.pin_is(base.real(Path(plan["delivery"]["path"])), plan["delivery"]), "Delivery index changed")
    if args.operation == "apply":
        deletion = base.unlink_plan(root, plan["cleanup"], report / "ACTUAL_DELETIONS.jsonl")
        base.save(report / "COUNTS.json", {"plan": base.issued(plan_file, root), **deletion})
    else:
        deletion = base.read(base.path_inside(report / "COUNTS.json", root))
    base.need(not (report / "CLEANUP_RESULT.json").exists(), "Cleanup already verified")
    attempt = report / ("reopen_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    attempt.mkdir()
    opened = base.reopens(root, plan["cleanup"], attempt)
    external = previous.external_reopen(root, plan["shared_read_only_links"])
    closure = previous.probe(root, plan["cleanup"]["resource_release"])
    base.save(report / "CLEANUP_RESULT.json", {"reopened": opened, "reopened_shared_read_only_links": external,
              "final_process_check": closure, "counts": deletion,
              "scope": "079 only; receipt writes excluded from logical-file and byte totals"})
    print({"removed_files": deletion["removed_files"], "removed_bytes": deletion["removed_bytes"],
           "reopened": len(opened), "shared_read_only_links": len(external)})


if __name__ == "__main__":
    main()
