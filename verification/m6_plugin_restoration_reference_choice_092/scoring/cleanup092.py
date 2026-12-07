"""Remove only the reviewed 092 scratch and re-open the retained deliverables."""
from argparse import ArgumentParser
from datetime import datetime, timezone
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


VERIFY = Path(__file__).resolve().parents[2]
descriptor = spec_from_file_location("cleanup091_basis", VERIFY / "m6_plugin_continuous_stroke_midpoint_091/scoring/cleanup091.py")
old = module_from_spec(descriptor)
descriptor.loader.exec_module(old)
base, native = old.base, old.native
earlier = old.ROOT
old.ROOT = earlier.with_name("M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092")
old.REPORT = "cleanup_092_receipts"
base.ROOT, base.REPORT = old.ROOT, old.REPORT
base.REFERENCE_ROOTS = (*base.REFERENCE_ROOTS, earlier,
                        earlier.with_name("M6-PLUGIN-HELD-OUT-SKIN-TARGET-075"),
                        earlier.with_name("M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076"))
previous_ownership = base.ownership


def collect_slots(root, files):
    results, extras, covered = [], [], set()
    for path in files:
        if path.name != "RESULT.json":
            continue
        row = base.read(path)
        terminal = path.with_name("OWNER_EXIT.json")
        if isinstance(row.get("owner_exit"), dict) and "path" in row["owner_exit"]:
            base.need(base.pin_is(terminal, row["owner_exit"]), "Linked actual owner termination bytes changed")
            extras.append(terminal)
            covered.add(path.parent)
            continue
        if row.get("closed") or row.get("owner_exit") or path.with_name("OWNER_EXIT.json").is_file():
            results.append(path)
            covered.add(path.parent)
    for path in files:
        if path.name == "OWNER_EXIT.json" and path.parent not in covered:
            extras.append(path)
            covered.add(path.parent)
    origins = [p for p in files if p.name in {"SPAWN.json", "READY.json"} and p.parent.name == "native"]
    base.need(all(p.parent.parent in covered for p in origins), "An isolated 092 GUI has no actual terminal receipt")
    return results, extras


native.collect_slots = collect_slots


def ownership(results, extras, root, files):
    summary = previous_ownership(results, extras, root, files)
    known = summary["closed_process_generations"]
    for p in files:
        rel = p.relative_to(root)
        fixture = rel.as_posix() == "fixture/PROCESS.json"
        production = rel.parts[0] == "ordinary" and p.name == "CLOSED.json" and p.parent.name == "production"
        if not (fixture or production):
            continue
        body = base.read(p)
        base.need(body.get("owned_handle_waited") is True if fixture else body.get("reader_closed") is True,
                  "Supplemental isolated process lacks its actual wait/reader proof")
        pid, seal = old.cleanup.completion_group(body, p, root)
        if seal["closure_written_filetime"] >= known.get(str(pid), {}).get("closure_written_filetime", 0):
            known[str(pid)] = seal
        summary["companion_owners"].append({"kind": "source_factory" if fixture else "production_stdio",
                                             "closed": base.issued(p, root), "result": body})
    return {**summary, "pids": sorted(map(int, known))}


base.ownership = ownership


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("operation", choices=("plan", "apply", "verify"))
    cli.add_argument("--deliveries", type=Path)
    cli.add_argument("--approved-plan-sha256")
    args = cli.parse_args()
    root = base.real(old.ROOT)
    report = root / old.REPORT
    path = report / "PLAN.json"
    if args.operation == "plan":
        if args.deliveries is None:
            cli.error("Use the retained 092 media index")
        manifest = base.real(args.deliveries.absolute())
        base.need(manifest == root / "scoring/RETAINED_SOURCES.json", "Wrong retained scope")
        plan = old.study.prepare(root, manifest)
        base.need(not any((report / leaf).exists() for leaf in ("PLAN.json", "ACTUAL_DELETIONS.jsonl", "COUNTS.json")),
                  "Earlier active plan or deletion receipt already exists")
        report.mkdir(exist_ok=True)
        base.save(path, {"delivery": {"path": str(manifest), **base.record(manifest)}, **plan})
        planned = plan["cleanup"]
        print({"plan": base.record(path), "files": len(planned["actions"]),
               "logical_bytes": sum(a["file"]["bytes"] for a in planned["actions"]),
               "keep": len(planned["keep_and_reopen"]), "older": len(plan["shared_read_only_links"])})
        return
    path = base.path_inside(path, root)
    plan = base.read(path)
    base.need(base.pin_is(Path(plan["delivery"]["path"]), plan["delivery"]), "Retained media index changed")
    counts_file = report / "COUNTS.json"
    if args.operation == "apply":
        base.need(base.record(path)["sha256"] == args.approved_plan_sha256, "Exact 092 cleanup plan must match")
        counts = base.unlink_plan(root, plan["cleanup"], report / "ACTUAL_DELETIONS.jsonl")
        counts = {"plan": base.issued(path, root), **counts}
        base.save(counts_file, counts)
    else:
        counts = base.read(base.path_inside(counts_file, root))
        base.need(base.pin_is(path, counts["plan"]), "Receipt is from another plan")
    out = report / "CLEANUP_RESULT.json"
    base.need(not out.exists(), "This isolated scope has already been verified")
    attempt = report / ("reopen_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    attempt.mkdir()
    kept = base.reopens(root, plan["cleanup"], attempt)
    shared = native.external_reopen(root, plan["shared_read_only_links"])
    prior = [old.external_cold_blend(root, value, attempt, i) for i, value in enumerate(plan["shared_read_only_links"])
             if Path(value["path"]).suffix.lower() == ".blend"]
    owner = plan["cleanup"]["resource_release"]
    generations = dict(owner["closed_process_generations"])
    opened = [(row["new_pid"], row["log"]) for row in kept if row["kind"] == "cold_blender_reopen"]
    for pid, record in [*opened, *[(row["pid"], row["log"]) for row in prior]]:
        log = base.path_inside(Path(record["relative"]), root)
        generations[str(pid)] = {"receipt": record["relative"], "process_creation_filetime": None,
                                 "closure_written_filetime": log.stat().st_mtime_ns // 100 + native.UNIX_FILETIME_EPOCH}
    base.need(all(base.pin_is(Path(row["path"]), row["receipt"]) for row in kept), "Retained bytes changed after reopen")
    final = native.probe(root, {**owner, "closed_process_generations": generations})
    base.save(out, {"counts": counts, "reopened": kept, "reopened_shared_read_only_links": shared,
                   "actual_previous_historical_cold_open": prior, "final_process_check": final,
                   "scope": "Isolated 092 scratch; closure proof and issued artifacts kept"})
    print({"removed_files": counts["removed_files"], "removed_bytes": counts["removed_bytes"],
           "reopened": len(kept), "earlier": len(shared), "earlier_cold_blends": len(prior)})


if __name__ == "__main__":
    main()
