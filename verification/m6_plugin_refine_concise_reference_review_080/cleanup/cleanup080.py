"""Reclaim verified 080 scratch only, then cold-open the retained artifacts."""
from argparse import ArgumentParser
from datetime import datetime, timezone
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("cleanup079_basis",HERE.parents[1]/"m6_plugin_regional_reference_check_079/cleanup/cleanup079.py")
previous = module_from_spec(spec)
spec.loader.exec_module(previous)
base = previous.base
ROOT = base.RUNS/"M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080"
REPORT = "cleanup_080_receipts"
base.ROOT,base.REPORT = ROOT,REPORT


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("operation",choices=("plan","apply","verify"))
    cli.add_argument("--deliveries", type=Path)
    args = cli.parse_args()
    root = base.real(ROOT)
    report = root/REPORT
    if args.operation == "plan":
        if args.deliveries is None:
            cli.error("A fixed delivery index is required before planning deletion")
        delivery = base.real(args.deliveries.absolute())
        plan = previous.prepare(root,delivery)
        report.mkdir()
        base.save(report/"PLAN.json",{"delivery": {"path":str(delivery),**base.record(delivery)},**plan})
        eligible = plan["cleanup"]["actions"]
        print({"eligible_files":len(eligible),"logical_bytes":sum(row["file"]["bytes"] for row in eligible),
               "owned_slots":len(plan["cleanup"]["resource_release"]["slots"])})
        return
    plan_file = base.path_inside(report/"PLAN.json",root)
    plan = base.read(plan_file)
    base.need(base.pin_is(base.real(Path(plan["delivery"]["path"])),plan["delivery"]),"Delivery index changed")
    if args.operation == "apply":
        tally = base.unlink_plan(root,plan["cleanup"],report/"ACTUAL_DELETIONS.jsonl")
        base.save(report/"COUNTS.json",{"plan":base.issued(plan_file,root),**tally})
    else:
        tally = base.read(base.path_inside(report/"COUNTS.json",root))
    base.need(not (report/"CLEANUP_RESULT.json").exists(),"Cleanup already verified")
    attempt = report/("reopen_"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    attempt.mkdir()
    reopened = base.reopens(root,plan["cleanup"],attempt)
    earlier_originals = previous.previous.external_reopen(root,plan["shared_read_only_links"])
    closure = previous.previous.probe(root,plan["cleanup"]["resource_release"])
    base.save(report/"CLEANUP_RESULT.json",{"reopened":reopened,"reopened_shared_read_only_links":earlier_originals,
              "final_process_check":closure,"counts":tally,"scope":"080 only, logical bytes excluding cleanup receipts"})
    print({"removed_files":tally["removed_files"],"removed_bytes":tally["removed_bytes"],
           "reopened":len(reopened),"reopened_shared_originals":len(earlier_originals)})


if __name__ == "__main__":
    main()
