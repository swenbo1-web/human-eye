"""Clean exact 083 scratch only after all primary, observer and nested owners close."""
from argparse import ArgumentParser
from datetime import datetime,timezone
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path


CYCLE="M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083"
REPORT="cleanup_083_receipts"
VERIFY=Path(__file__).resolve().parents[2]
spec=spec_from_file_location("cleanup082_basis",VERIFY / "m6_plugin_m4_guided_refine_082/cleanup/cleanup082.py")
prior=module_from_spec(spec)
spec.loader.exec_module(prior)
base,study,native=prior.base,prior.study,prior.native
ROOT=base.RUNS / CYCLE
base.ROOT,base.REPORT=ROOT,REPORT
base.REFERENCE_ROOTS=(*base.REFERENCE_ROOTS,prior.ROOT)
previous_ownership=base.ownership


def ownership(results,extras,root,files):
    closure=previous_ownership(results,extras,root,files)
    groups=closure["closed_process_generations"]
    cases={(root / row["result"]["relative"]).parent:row for row in closure["slots"]}
    extra=[]
    for start in sorted(path for path in files if path.name=="SPAWN.json" and path.parent.parent.name=="inside_m4"):
        base.path_inside(start,root)
        opened=base.read(start)
        pids=[opened.get("wrapper_pid"),opened.get("stock_pid")]
        base.need(all(type(pid) is int and pid > 0 for pid in pids) and str(pids[0])==start.parent.name,
                  f"Nested M4 PIDs do not match their captured ownership: {start}")
        close=start.with_name("CLOSE.json")
        if close in files:
            closed=base.read(base.path_inside(close,root))
            base.need(type(closed.get("stock_exit")) is int and type(closed.get("closed_ns")) is int,
                      f"Nested stock process has no verified closure: {close}")
        else:
            primary=cases.get(start.parents[2],{})
            job=primary.get("app_close") or {}
            base.need(job.get("pids")==[] and job.get("readers_joined") is True,
                      f"Neither nested close nor final enclosing App job closure exists: {start}")
            close=base.path_inside(root / primary["result"]["relative"],root)
            closed={"app_job":job,"nested_own_close_receipt_present":False}
        observed=close.stat().st_mtime_ns//100 + native.UNIX_FILETIME_EPOCH
        for pid in pids:
            group=groups.get(str(pid),{})
            if observed>=group.get("closure_written_filetime",0):
                groups[str(pid)]={"receipt":close.relative_to(root).as_posix(),"closure_written_filetime":observed,
                                  "process_creation_filetime":None}
        extra.append({"kind":"nested_m4_stdio","opened":base.issued(start,root),"closed":base.issued(close,root),"result":closed,
                      "scope":start.parent.relative_to(root).as_posix()})
    return {**closure,"pids":sorted(map(int,groups)),"companion_owners":[*closure["companion_owners"],*extra],
            "nested_m4_owner_count":len(extra)}


base.ownership=ownership


def main():
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("operation",choices=("plan","apply","verify"))
    cli.add_argument("--deliveries",type=Path)
    args=cli.parse_args()
    root=base.real(ROOT)
    report=root / REPORT
    if args.operation=="plan":
        if args.deliveries is None:
            cli.error("A fixed delivery index is required")
        delivery=base.real(args.deliveries.absolute())
        plan=study.prepare(root,delivery)
        report.mkdir()
        base.save(report/"PLAN.json",{"delivery":{"path":str(delivery),**base.record(delivery)},**plan})
        actions=plan["cleanup"]["actions"]
        owners=plan["cleanup"]["resource_release"]
        print({"files":len(actions),"logical_bytes":sum(item["file"]["bytes"] for item in actions),
              "primary_slots":len(owners["slots"]),"companions":len(owners["companion_owners"]),"nested":owners["nested_m4_owner_count"],
              "private_ports":len(owners["ports"])})
        return
    plan_path=base.path_inside(report/"PLAN.json",root)
    plan=base.read(plan_path)
    base.need(base.pin_is(base.real(Path(plan["delivery"]["path"])),plan["delivery"]),"The fixed delivery index changed")
    if args.operation=="apply":
        counts=base.unlink_plan(root,plan["cleanup"],report/"ACTUAL_DELETIONS.jsonl")
        base.save(report/"COUNTS.json",{"plan":base.issued(plan_path,root),**counts})
    else:
        counts=base.read(base.path_inside(report/"COUNTS.json",root))
    base.need(not (report/"CLEANUP_RESULT.json").exists(),"Cleanup already verified")
    attempt=report/("reopen_"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    attempt.mkdir()
    opened=base.reopens(root,plan["cleanup"],attempt)
    outside=native.external_reopen(root,plan["shared_read_only_links"])
    ending=native.probe(root,plan["cleanup"]["resource_release"])
    base.save(report/"CLEANUP_RESULT.json",{"counts":counts,"reopened":opened,"reopened_shared_read_only_links":outside,
             "final_process_check":ending,"scope":"083 scratch only; receipt writes excluded from layout counts"})
    print({"removed_files":counts["removed_files"],"removed_bytes":counts["removed_bytes"],"reopened":len(opened),"prior_originals":len(outside)})


if __name__=="__main__":
    main()
