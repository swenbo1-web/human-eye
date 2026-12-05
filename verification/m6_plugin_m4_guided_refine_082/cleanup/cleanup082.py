"""Reclaim checked 082 scratch after both observation and editor hosts exit."""
from argparse import ArgumentParser
from datetime import datetime, timezone
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


CYCLE = "M6-PLUGIN-M4-GUIDED-REFINE-082"
REPORT = "cleanup_082_receipts"
VERIFY = Path(__file__).resolve().parents[2]
spec = spec_from_file_location("cleanup081_basis", VERIFY / "m6_plugin_refine_prepare_selected_reference_081/cleanup/cleanup081.py")
prior = module_from_spec(spec)
spec.loader.exec_module(prior)
study = prior.prior.previous
native = study.previous
base = prior.base
ROOT = base.RUNS / CYCLE
base.ROOT, base.REPORT = ROOT, REPORT
base.REFERENCE_ROOTS = (*base.REFERENCE_ROOTS, prior.ROOT)
prior_ownership = base.ownership
prior_candidates = base.candidate_files


def ownership(results, extras, root, files):
    closure = prior_ownership(results, extras, root, files)
    opening = {path.parent for path in files if path.name == "SPAWN.json" and path.parent.name in {"m4_native", "m4_stdio"}}
    companions = []
    ports = set(closure["ports"])
    for place in sorted(opening):
        prefix = place.name
        if prefix == "m4_native":
            end = base.path_inside(place / "TERMINAL_OWNERSHIP.json", root)
            start = base.path_inside(place / "OWNERSHIP.json", root)
            issued, opened = base.read(end), base.read(start)
            creation = opened["process"]["creation_filetime"]
            pid = issued.get("pid")
            port = issued["released_port"]
            base.need(issued.get("process_reaped") is True and type(issued.get("exit_code")) is int and
                      type(pid) is int and pid == opened["process"]["pid"] == port["expected_pid"] and
                      port["port"] == opened["port_ownership"]["port"] and type(creation) is int and
                      port.get("owned_listener") is False and port.get("any_listener") is False,
                      f"Second Blender process or bound port did not close: {place}")
            ports.add(port["port"])
        else:
            start = base.path_inside(place / "SPAWN.json", root)
            end = base.path_inside(place / "CLOSED.json", root)
            issued, opened = base.read(end), base.read(start)
            creation = None
            pid = issued.get("pid")
            base.need(issued.get("reader_closed") is True and type(issued.get("exit_code")) is int and
                      type(pid) is int and pid == opened["pid"],f"M4 stdio process did not close: {place}")
        files_at_close = end.stat().st_mtime_ns // 100 + native.UNIX_FILETIME_EPOCH
        previous = closure["closed_process_generations"].get(str(pid), {})
        if files_at_close >= previous.get("closure_written_filetime", 0):
            closure["closed_process_generations"][str(pid)] = {"receipt":end.relative_to(root).as_posix(),
                       "closure_written_filetime":files_at_close,"process_creation_filetime":creation}
        companions.append({"scope":place.relative_to(root).as_posix(),"kind":prefix,"opened":base.issued(start,root),
                           "closed":base.issued(end,root),"result":issued})
    result_by_dir = {(root / row["result"]["relative"]).parent:row for row in closure["slots"]}
    for start in sorted(path for path in files if path.name == "STOCK_SPAWN.json" and path.parent.parent.name == "stock_wire"):
        base.path_inside(start,root)
        opened = base.read(start)
        pids = [opened.get("wrapper"),opened.get("stock_pid")]
        base.need(all(type(pid) is int and pid > 0 for pid in pids) and str(pids[0]) == start.parent.name.rsplit("_",1)[-1],
                  f"Unbound stock child process: {start}")
        end = start.with_name("STOCK_CLOSE.json")
        if end in files:
            issued = base.read(base.path_inside(end,root))
            base.need(type(issued.get("stock_exit")) is int and issued.get("stderr_finished") is True,
                      f"Stock child exit or reader not recorded: {end}")
        else:
            slot = result_by_dir[start.parents[3]]
            app_exit = slot.get("app_close") or {}
            base.need(app_exit.get("pids") == [] and app_exit.get("readers_joined") is True,
                      f"Stock child's enclosing App job did not close: {start}")
            end = base.path_inside(root / slot["result"]["relative"],root)
            issued = {"app_job":app_exit,"stock_own_exit_receipt_present":False}
        files_at_close = end.stat().st_mtime_ns // 100 + native.UNIX_FILETIME_EPOCH
        for pid in pids:
            known = closure["closed_process_generations"].get(str(pid), {})
            if files_at_close >= known.get("closure_written_filetime", 0):
                closure["closed_process_generations"][str(pid)] = {"receipt":end.relative_to(root).as_posix(),
                         "closure_written_filetime":files_at_close,"process_creation_filetime":None}
        companions.append({"scope":start.parent.relative_to(root).as_posix(),"kind":"stock_stdio",
                           "opened":base.issued(start,root),"closed":base.issued(end,root),"result":issued})
    for end in sorted(path for path in files if path.name == "PROCESS.json" and path.parent.name == "independent_082_native"):
        base.path_inside(end,root)
        issued = base.read(end)
        pid = issued.get("pid")
        base.need(type(pid) is int and pid > 0 and type(issued.get("exit_code")) is int and issued.get("owned_handle_waited") is True,
                  f"Independent background Blender was not reaped: {end}")
        files_at_close = end.stat().st_mtime_ns // 100 + native.UNIX_FILETIME_EPOCH
        known = closure["closed_process_generations"].get(str(pid), {})
        if files_at_close >= known.get("closure_written_filetime", 0):
            closure["closed_process_generations"][str(pid)] = {"receipt":end.relative_to(root).as_posix(),
                         "closure_written_filetime":files_at_close,"process_creation_filetime":None}
        companions.append({"scope":end.parent.relative_to(root).as_posix(),"kind":"independent_cold_blender",
                           "closed":base.issued(end,root),"result":issued})
    return {**closure, "ports":sorted(ports), "pids":sorted(map(int, closure["closed_process_generations"])),
            "companion_owners":companions}


def candidate_files(root, files, closure, sources, builds, protected):
    extra = [{"native":item["scope"]} for item in closure["companion_owners"] if item["kind"]=="m4_native"]
    return prior_candidates(root, files, {**closure, "slots":[*closure["slots"], *extra]}, sources, builds, protected)


base.ownership, base.candidate_files = ownership, candidate_files


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("operation", choices=("plan", "apply", "verify"))
    cli.add_argument("--deliveries", type=Path)
    args = cli.parse_args()
    root = base.real(ROOT)
    report = root / REPORT
    if args.operation == "plan":
        if args.deliveries is None:
            cli.error("A fixed delivery index is required before planning cleanup")
        delivery = base.real(args.deliveries.absolute())
        plan = study.prepare(root,delivery)
        report.mkdir()
        base.save(report / "PLAN.json", {"delivery":{"path":str(delivery),**base.record(delivery)},**plan})
        actions = plan["cleanup"]["actions"]
        owners = plan["cleanup"]["resource_release"]
        print({"files":len(actions),"logical_bytes":sum(row["file"]["bytes"] for row in actions),
               "owned_primary_slots":len(owners["slots"]),"owned_companions":len(owners["companion_owners"]),
               "owned_ports":len(owners["ports"])})
        return
    plan_path = base.path_inside(report / "PLAN.json",root)
    plan = base.read(plan_path)
    base.need(base.pin_is(base.real(Path(plan["delivery"]["path"])),plan["delivery"]),"The fixed delivery index changed")
    if args.operation == "apply":
        counts = base.unlink_plan(root,plan["cleanup"],report / "ACTUAL_DELETIONS.jsonl")
        base.save(report / "COUNTS.json", {"plan":base.issued(plan_path,root),**counts})
    else:
        counts = base.read(base.path_inside(report / "COUNTS.json",root))
    base.need(not (report / "CLEANUP_RESULT.json").exists(),"A final cleanup receipt already exists")
    reopened = report / ("reopen_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    reopened.mkdir()
    kept = base.reopens(root,plan["cleanup"],reopened)
    prior_originals = native.external_reopen(root,plan["shared_read_only_links"])
    owners = native.probe(root,plan["cleanup"]["resource_release"])
    base.save(report / "CLEANUP_RESULT.json", {"reopened":kept,"reopened_shared_read_only_links":prior_originals,
                "final_process_check":owners,"counts":counts,"scope":"082 owned scratch; receipt writes excluded from layout counts"})
    print({"removed_files":counts["removed_files"],"removed_bytes":counts["removed_bytes"],
           "reopened":len(kept),"prior_originals":len(prior_originals)})


if __name__ == "__main__":
    main()
