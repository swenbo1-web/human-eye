"""Reclaim checked 081 scratch and independently reopen fixed delivery paths."""
from argparse import ArgumentParser
from datetime import datetime,timezone
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path


HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("cleanup080_basis",HERE.parents[1]/"m6_plugin_refine_concise_reference_review_080/cleanup/cleanup080.py")
prior = module_from_spec(spec)
spec.loader.exec_module(prior)
base = prior.base
ROOT = base.RUNS/"M6-PLUGIN-REFINE-PREPARE-SELECTED-REFERENCE-081"
REPORT = "cleanup_081_receipts"
base.ROOT,base.REPORT = ROOT,REPORT
base.REFERENCE_ROOTS = (*base.REFERENCE_ROOTS,prior.ROOT)


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("operation",choices=("plan","apply","verify"))
    cli.add_argument("--deliveries",type=Path)
    args = cli.parse_args()
    root = base.real(ROOT)
    report = root/REPORT
    if args.operation == "plan":
        if args.deliveries is None:
            cli.error("A fixed delivery index is required before planning cleanup")
        delivery = base.real(args.deliveries.absolute())
        plan = prior.previous.prepare(root,delivery)
        report.mkdir()
        base.save(report/"PLAN.json",{"delivery":{"path":str(delivery),**base.record(delivery)},**plan})
        actions = plan["cleanup"]["actions"]
        print({"files":len(actions),"logical_bytes":sum(row["file"]["bytes"] for row in actions),
               "owned_slots":len(plan["cleanup"]["resource_release"]["slots"])})
        return
    plan_path = base.path_inside(report/"PLAN.json",root)
    plan = base.read(plan_path)
    base.need(base.pin_is(base.real(Path(plan["delivery"]["path"])),plan["delivery"]),"The fixed delivery index changed")
    if args.operation == "apply":
        amounts = base.unlink_plan(root,plan["cleanup"],report/"ACTUAL_DELETIONS.jsonl")
        base.save(report/"COUNTS.json",{"plan":base.issued(plan_path,root),**amounts})
    else:
        amounts = base.read(base.path_inside(report/"COUNTS.json",root))
    base.need(not (report/"CLEANUP_RESULT.json").exists(),"A final cleanup receipt already exists")
    reopened = report/("reopen_"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    reopened.mkdir()
    users = base.reopens(root,plan["cleanup"],reopened)
    links = prior.previous.previous.external_reopen(root,plan["shared_read_only_links"])
    owners = prior.previous.previous.probe(root,plan["cleanup"]["resource_release"])
    base.save(report/"CLEANUP_RESULT.json",{"reopened":users,"reopened_shared_read_only_links":links,"final_process_check":owners,
              "counts":amounts,"scope":"081 owned scratch only; receipt files excluded from layout counts"})
    print({"removed_files":amounts["removed_files"],"removed_bytes":amounts["removed_bytes"],
           "reopened":len(users),"prior_originals":len(links)})


if __name__ == "__main__":
    main()
