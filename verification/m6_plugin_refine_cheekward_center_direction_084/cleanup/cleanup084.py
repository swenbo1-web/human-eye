"""Reuse the signed cleanup mechanism with only the 084 owned directory in scope."""
from argparse import ArgumentParser
from datetime import datetime,timezone
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path


VERIFY=Path(__file__).resolve().parents[2]
spec=spec_from_file_location("cleanup083_basis",VERIFY/"m6_plugin_refine_selected_point_reinspection_083/cleanup/cleanup083.py")
prior=module_from_spec(spec)
spec.loader.exec_module(prior)
base=prior.base
ROOT=base.RUNS / "M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084"
REPORT="cleanup_084_receipts"
base.REFERENCE_ROOTS=(*base.REFERENCE_ROOTS,prior.ROOT)
prior.ROOT,prior.REPORT=ROOT,REPORT
base.ROOT,base.REPORT=ROOT,REPORT
earlier_ownership=base.ownership


def ownership(results,extras,root,files):
    checked=earlier_ownership(results,extras,root,files)
    generations=checked["closed_process_generations"]
    additions=[]
    for path in files:
        relative=path.relative_to(root)
        if path.name=="FIXTURE.json" and len(relative.parts)==3 and relative.parts[0]=="controlled":
            record=base.read(base.path_inside(path,root))
            authored=base.path_inside(Path(record["authored"]["path"]),root)
            base.need(base.pin_is(authored,record["authored"]),f"Changed actual Blender render receipt: {authored}")
            result=record["process"]
            pid=result.get("pid")
            base.need(type(pid) is int and pid > 0 and pid==base.read(authored)["pid"] and result["completed"] is True and
                      type(result["exit_code"]) is int and result["native_read"] is True,f"Controlled Blender ownership unproven: {path}")
            kind="controlled_source_blender"
        elif path.name=="PROCESS.json" and path.parent.name=="native_evaluation":
            result=base.read(base.path_inside(path,root))
            pid=result.get("child_pid")
            base.need(type(pid) is int and pid > 0 and type(result["exit_code"]) is int and result["profile_removed"] is True,
                      f"Independent Blender read did not close: {path}")
            kind="cold_validation_blender"
        elif relative.as_posix()=="closed_saved_review/CLOSED.json":
            result=base.read(base.path_inside(path,root))
            native=base.read(base.path_inside(path.with_name("NATIVE_CORNERS.json"),root))
            source=base.read(base.path_inside(path.with_name("JOB.json"),root))["source"]
            source_path=base.path_inside(Path(source["path"]),root)
            pid=result.get("pid")
            base.need(type(pid) is int and pid > 0 and pid==native["pid"] and base.pin_is(source_path,source) and
                      result["exit_code"]==0 and result["completed"] is True and result["source_unchanged"] is True and
                      result["native_read"] is True,f"Saved draft corner-read Blender ownership unproven: {path}")
            kind="cold_saved_corner_and_shape_key_blender"
        elif path.suffix==".json" and path.parent.name==".delivery_verification":
            verified=base.read(base.path_inside(path,root))["verification"]
            result=verified.get("process")
            if not isinstance(result,dict):
                continue
            pid=result.get("pid")
            base.need(type(pid) is int and pid > 0 and type(result["exit_code"]) is int and result["process_reaped"] is True and
                      result["private_profile_removed"] is True,f"Ordinary product cold Blender did not close: {path}")
            if verified["status"]=="verified":
                persisted=base.read(base.path_inside(Path(verified["readback_record"]),root))
                base.need(persisted==verified["readback"] and persisted["pid"]==pid,f"Detached delivery readback receipt mismatch: {path}")
            kind="product_delivery_reopen_blender"
        else:
            continue
        timestamp=path.stat().st_mtime_ns//100+prior.native.UNIX_FILETIME_EPOCH
        if timestamp>=generations.get(str(pid),{}).get("closure_written_filetime",0):
            generations[str(pid)]={"receipt":relative.as_posix(),"closure_written_filetime":timestamp,"process_creation_filetime":None}
        additions.append({"kind":kind,"scope":relative.parent.as_posix(),"closed":base.issued(path,root),"result":result})
    return {**checked,"pids":sorted(map(int,generations)),"companion_owners":[*checked["companion_owners"],*additions]}


base.ownership=ownership


def main():
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("operation",choices=("plan","apply","verify"))
    cli.add_argument("--deliveries",type=Path)
    cli.add_argument("--approved-plan-sha256")
    args=cli.parse_args()
    root=base.real(ROOT)
    report=root / REPORT
    if args.operation=="plan":
        if args.deliveries is None:
            cli.error("The fixed delivery index is required")
        delivery=base.real(args.deliveries.absolute())
        plan=prior.study.prepare(root,delivery)
        report.mkdir()
        plan_path=report / "PLAN.json"
        base.save(plan_path,{"delivery":{"path":str(delivery),**base.record(delivery)},**plan})
        actions=plan["cleanup"]["actions"]
        owners=plan["cleanup"]["resource_release"]
        print({"plan":base.record(plan_path),"files":len(actions),"logical_bytes":sum(row["file"]["bytes"] for row in actions),
               "owned_primary_slots":len(owners["slots"]),"owned_companions":len(owners["companion_owners"]),
               "owned_private_ports":len(owners["ports"])})
        return
    plan_path=base.path_inside(report / "PLAN.json",root)
    plan=base.read(plan_path)
    base.need(base.pin_is(base.real(Path(plan["delivery"]["path"])),plan["delivery"]),"The fixed delivery index changed")
    if args.operation=="apply":
        base.need(base.record(plan_path)["sha256"]==args.approved_plan_sha256,"This exact plan has not been confirmed")
        counts=base.unlink_plan(root,plan["cleanup"],report / "ACTUAL_DELETIONS.jsonl")
        base.save(report / "COUNTS.json",{"plan":base.issued(plan_path,root),**counts})
    else:
        counts=base.read(base.path_inside(report / "COUNTS.json",root))
        base.need(base.pin_is(plan_path,counts["plan"]),"The actual deletion receipt refers to another plan")
    base.need(not (report / "CLEANUP_RESULT.json").exists(),"A verified cleanup receipt is already present")
    attempt=report / ("reopen_"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    attempt.mkdir()
    opened=base.reopens(root,plan["cleanup"],attempt)
    linked=prior.native.external_reopen(root,plan["shared_read_only_links"])
    ending=prior.native.probe(root,plan["cleanup"]["resource_release"])
    base.save(report / "CLEANUP_RESULT.json",{"counts":counts,"reopened":opened,"reopened_shared_read_only_links":linked,
        "final_process_check":ending,"scope":"084 owned scratch; receipt writes excluded from layout counts"})
    print({"removed_files":counts["removed_files"],"removed_bytes":counts["removed_bytes"],"reopened":len(opened),"prior_originals":len(linked)})


if __name__=="__main__":
    main()
