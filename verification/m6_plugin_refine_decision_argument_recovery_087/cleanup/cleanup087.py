"""Reclaim only reviewed reproducible scratch inside the isolated 087 run."""
from argparse import ArgumentParser
from datetime import datetime,timezone
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path


VERIFY=Path(__file__).resolve().parents[2]
spec=spec_from_file_location("cleanup086_basis",VERIFY/"m6_plugin_refine_reviewed_draft_decision_086/cleanup/cleanup086.py")
prior=module_from_spec(spec)
spec.loader.exec_module(prior)
base=prior.base
ROOT=base.RUNS/"M6-PLUGIN-REFINE-DECISION-ARGUMENT-RECOVERY-087"
REPORT="cleanup_087_receipts"
base.REFERENCE_ROOTS=(*base.REFERENCE_ROOTS,prior.ROOT)
base.ROOT,base.REPORT=ROOT,REPORT
previous_native=prior.prior.previous.prior.native
previous_study=prior.prior.previous.prior.study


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
            cli.error("The fixed delivery index is required")
        delivery=base.real(args.deliveries.absolute())
        plan=previous_study.prepare(root,delivery)
        report.mkdir()
        base.save(plan_path,{"delivery":{"path":str(delivery),**base.record(delivery)},**plan})
        actions=plan["cleanup"]["actions"]
        owners=plan["cleanup"]["resource_release"]
        print({"plan":base.record(plan_path),"files":len(actions),"logical_bytes":sum(row["file"]["bytes"] for row in actions),
               "owned_primary_slots":len(owners["slots"]),"owned_companions":len(owners["companion_owners"]),"owned_private_ports":len(owners["ports"])})
        return
    plan_path=base.path_inside(plan_path,root)
    plan=base.read(plan_path)
    base.need(base.pin_is(base.real(Path(plan["delivery"]["path"])),plan["delivery"]),"The fixed delivery index changed")
    if args.operation=="apply":
        base.need(base.record(plan_path)["sha256"]==args.approved_plan_sha256,"This exact plan has not been approved")
        counts=base.unlink_plan(root,plan["cleanup"],report/"ACTUAL_DELETIONS.jsonl")
        base.save(report/"COUNTS.json",{"plan":base.issued(plan_path,root),**counts})
    else:
        counts=base.read(base.path_inside(report/"COUNTS.json",root))
        base.need(base.pin_is(plan_path,counts["plan"]),"The actual deletion receipt refers to another plan")
    base.need(not (report/"CLEANUP_RESULT.json").exists(),"A verified cleanup receipt is already present")
    attempt=report/("reopen_"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    attempt.mkdir()
    opened=base.reopens(root,plan["cleanup"],attempt)
    linked=previous_native.external_reopen(root,plan["shared_read_only_links"])
    ending=previous_native.probe(root,plan["cleanup"]["resource_release"])
    base.save(report/"CLEANUP_RESULT.json",{"counts":counts,"reopened":opened,"reopened_shared_read_only_links":linked,
              "final_process_check":ending,"scope":"087 owned scratch; receipt files excluded from layout counts"})
    print({"removed_files":counts["removed_files"],"removed_bytes":counts["removed_bytes"],"reopened":len(opened),"earlier_originals":len(linked)})


if __name__=="__main__":
    main()
