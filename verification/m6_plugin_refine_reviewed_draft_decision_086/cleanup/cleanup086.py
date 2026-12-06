"""Clean only the 086 private scratch proven reproducible by an approved plan."""
from argparse import ArgumentParser
from datetime import datetime,timezone
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path


VERIFY=Path(__file__).resolve().parents[2]
spec=spec_from_file_location("cleanup085_basis",VERIFY/"m6_plugin_refine_observation_to_trial_085/cleanup/cleanup085.py")
prior=module_from_spec(spec)
spec.loader.exec_module(prior)
base=prior.base
ROOT=base.RUNS/"M6-PLUGIN-REFINE-REVIEWED-DRAFT-DECISION-086"
REPORT="cleanup_086_receipts"
base.REFERENCE_ROOTS=(*base.REFERENCE_ROOTS,prior.ROOT)
base.ROOT,base.REPORT=ROOT,REPORT


def reopen_expected_artifacts(root,plan,attempt):
    valid=[]
    expected_failures=[]
    for row in plan["keep_and_reopen"]:
        relative=Path(row["relative"])
        if len(relative.parts)!=5 or relative.parts[0]!="engineering" or relative.parts[2]!="B_reopen_failed" or relative.parts[3]!="delivery" or relative.suffix!=".blend":
            valid.append(row)
            continue
        path=base.path_inside(relative,root)
        fault=base.path_inside(path.parents[1]/"ACTUAL_DISK_SUBSTITUTION_AFTER_OWNED_COMMIT.json",root)
        record=base.read(fault)
        overwritten=record["substituted_truncated_file"]
        original=record["quarantined_original"]
        intact=base.path_inside(Path(original["path"]),root)
        result=base.read(base.path_inside(path.parents[1]/"ACTUAL_FAILED_INDEPENDENT_REOPEN.json",root))["value"]
        base.need(base.pin_is(path,row) and base.pin_is(path,overwritten) and base.pin_is(intact,original) and overwritten["bytes"]==128 and
                  original["bytes"]>128 and result["status"]=="verification_failed" and result["verified"] is False and
                  result["save_receipt"]["saved_sha256"]==original["sha256"],"Expected deliberately damaged private control no longer matches the observed failure")
        expected_failures.append({"kind":"deliberately_damaged_negative_control_unchanged","path":str(path),"receipt":row,
                                  "original_quarantined_bytes":original,"actual_fault":base.issued(fault,root)})
    return [*base.reopens(root,{**plan,"keep_and_reopen":valid},attempt),*expected_failures]


def main():
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("operation",choices=("plan","apply","verify"))
    cli.add_argument("--deliveries",type=Path)
    cli.add_argument("--approved-plan-sha256")
    args=cli.parse_args()
    root=base.real(ROOT)
    report=root/REPORT
    plan_path=report/"PLAN.json"
    native=prior.previous.prior.native
    if args.operation=="plan":
        if args.deliveries is None:
            cli.error("The fixed delivery index is required")
        delivery=base.real(args.deliveries.absolute())
        plan=prior.previous.prior.study.prepare(root,delivery)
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
    opened=reopen_expected_artifacts(root,plan["cleanup"],attempt)
    linked=native.external_reopen(root,plan["shared_read_only_links"])
    ending=native.probe(root,plan["cleanup"]["resource_release"])
    base.save(report/"CLEANUP_RESULT.json",{"counts":counts,"reopened":opened,"reopened_shared_read_only_links":linked,
              "final_process_check":ending,"scope":"086 owned scratch; receipt files excluded from layout counts"})
    print({"removed_files":counts["removed_files"],"removed_bytes":counts["removed_bytes"],"reopened":len(opened),"earlier_originals":len(linked)})


if __name__=="__main__":
    main()
