"""Enforce owner release and exact reviewed cleanup on the isolated 089 scope."""
from argparse import ArgumentParser
from datetime import datetime,timezone
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path


VERIFY=Path(__file__).resolve().parents[2]
spec=spec_from_file_location("cleanup088_basis",VERIFY/"m6_plugin_refine_reference_shape_intent_088/cleanup/cleanup088.py")
prior=module_from_spec(spec)
spec.loader.exec_module(prior)
base=prior.base
study=prior.prior.previous_study
native=prior.prior.previous_native
ROOT=base.RUNS/"M6-PLUGIN-LOCAL-SURFACE-CORRESPONDENCE-089"
REPORT="cleanup_089_receipts"
base.REFERENCE_ROOTS=(*base.REFERENCE_ROOTS,prior.ROOT)
base.ROOT,base.REPORT=ROOT,REPORT
previous_owners=base.ownership
dual_host=prior.prior.prior.prior.previous.prior.prior
previous_app_owners=dual_host.prior_ownership
EARLY_APP_FAILURE="consumer/app_a_001/same_index/RESULT.json"
EARLY_APP_SHA="a0099ba6ea944863947bca7e13912ad6f00f6f759dcf9c72b1fc7d229680131f"


def recognize_unlaunched_app(results,extras,root,files):
    """Bind both true Blender exits when the App failed before starting its relays."""
    failure=root/EARLY_APP_FAILURE
    base.need(failure in results and base.record(failure)["sha256"]==EARLY_APP_SHA,
              "The original pre-App failure receipt is required")
    recorded=base.read(failure)
    relay=failure.parent/"service_wire"
    base.need(recorded["status"]=="failed" and recorded["calls"]==[] and recorded["count_actual_turns"]==0 and
              "opened" not in recorded and "app_close" not in recorded and relay.is_dir() and not any(relay.iterdir()) and
              not (failure.parent/"app_protocol").exists(),"Original failure can no longer be proved pre-App")
    active=previous_app_owners([path for path in results if path!=failure],extras,root,files)
    startup=native.ownership([failure],[],root,[])
    return {**active,"slots":[*active["slots"],*startup["slots"]],
            "ports":sorted(set(active["ports"]+startup["ports"])),
            "closed_process_generations":{**active["closed_process_generations"],**startup["closed_process_generations"]},
            "pre_app_directory_only_failure":base.issued(failure,root)}


dual_host.prior_ownership=recognize_unlaunched_app


def owned_background(results,extras,root,files):
    closure=previous_owners(results,extras,root,files)
    generations=closure["closed_process_generations"]
    closed=[]
    for path in files:
        relative=path.relative_to(root)
        if (path.name in {"extract_PROCESS.json","serialize_PROCESS.json"} and
                relative.parts[:2]==("scoring","holdout_private")):
            receipt=base.read(path)
            base.need(receipt["owned_handle_waited"] is True and type(receipt["returncode"]) is int,
                      f"Independent holdout process still lacks actual exit: {path}")
            kind="private_holdout_build_blender"
        elif (path.name=="CLOSED.json" and relative.parts[0] in {"gallery","holdout_public"} and
              path.with_name("COMMAND.json").is_file()):
            receipt=base.read(path)
            base.need(type(receipt["exit_code"]) is int, f"Actual gallery worker has no final exit code: {path}")
            kind="previous_gallery_render_or_build_blender"
        else:
            continue
        pid=receipt["pid"]
        base.need(type(pid) is int and pid>0,f"Invalid native holdout process identity: {path}")
        when=path.stat().st_mtime_ns//100+native.UNIX_FILETIME_EPOCH
        if when>=generations.get(str(pid),{}).get("closure_written_filetime",0):
            generations[str(pid)]={"receipt":relative.as_posix(),"closure_written_filetime":when,"process_creation_filetime":None}
        closed.append({"kind":kind,"scope":relative.parent.as_posix(),"closed":base.issued(path,root),"result":receipt})
    return {**closure,"pids":sorted(map(int,generations)),"companion_owners":[*closure["companion_owners"],*closed]}


base.ownership=owned_background


def main():
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("operation",choices=("plan","apply","verify"))
    cli.add_argument("--deliveries",type=Path)
    cli.add_argument("--approved-plan-sha256")
    args=cli.parse_args()
    root=base.real(ROOT)
    report=root/REPORT
    plan_path=report/"PLAN.json"
    if args.operation=="plan":
        if args.deliveries is None:
            cli.error("Use the exact frozen delivery evidence index")
        delivery=base.real(args.deliveries.absolute())
        plan=study.prepare(root,delivery)
        report.mkdir()
        base.save(plan_path,{"delivery":{"path":str(delivery),**base.record(delivery)},**plan})
        rows=plan["cleanup"]["actions"]
        owners=plan["cleanup"]["resource_release"]
        print({"plan":base.record(plan_path),"files":len(rows),"logical_bytes":sum(r["file"]["bytes"] for r in rows),
               "owned_primary":len(owners["slots"]),"owned_companion":len(owners["companion_owners"]),"ports":len(owners["ports"])})
        return
    plan_path=base.path_inside(plan_path,root)
    plan=base.read(plan_path)
    base.need(base.pin_is(base.real(Path(plan["delivery"]["path"])),plan["delivery"]),"Reviewed media and source index changed")
    if args.operation=="apply":
        base.need(base.record(plan_path)["sha256"]==args.approved_plan_sha256,"This exact cleanup plan requires approval")
        counts=base.unlink_plan(root,plan["cleanup"],report/"ACTUAL_DELETIONS.jsonl")
        counts={"plan":base.issued(plan_path,root),**counts}
        base.save(report/"COUNTS.json",counts)
    else:
        counts=base.read(base.path_inside(report/"COUNTS.json",root))
        base.need(base.pin_is(plan_path,counts["plan"]),"Closeout references a different cleanup plan")
    answer=report/"CLEANUP_RESULT.json"
    base.need(not answer.exists(),"A verified scoped cleanup is already present")
    reopen=report/("reopen_"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    reopen.mkdir()
    kept=base.reopens(root,plan["cleanup"],reopen)
    prior_links=native.external_reopen(root,plan["shared_read_only_links"])
    owners=plan["cleanup"]["resource_release"]
    generations=dict(owners["closed_process_generations"])
    for artifact in kept:
        if artifact["kind"]=="cold_blender_reopen":
            log=base.path_inside(Path(artifact["log"]["relative"]),root)
            generations[str(artifact["new_pid"])]={"receipt":artifact["log"]["relative"],
                "closure_written_filetime":log.stat().st_mtime_ns//100+native.UNIX_FILETIME_EPOCH,
                "process_creation_filetime":None}
        base.need(base.pin_is(Path(artifact["path"]),artifact["receipt"]),
                  f"Reopen changed original bytes: {artifact['path']}")
    ending=native.probe(root,{**owners,"closed_process_generations":generations})
    base.save(answer,{"counts":counts,"reopened":kept,"reopened_shared_read_only_links":prior_links,"final_process_check":ending,
                     "scope":"089 isolated data; cleanup receipts omitted from layout counts"})
    print({"removed_files":counts["removed_files"],"removed_bytes":counts["removed_bytes"],"reopened":len(kept),"earlier":len(prior_links)})


if __name__=="__main__":
    main()
