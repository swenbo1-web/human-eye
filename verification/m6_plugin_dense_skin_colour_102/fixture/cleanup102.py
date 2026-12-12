"""Release traced scratch from cycle 102 only. An explicit approval of a pinned plan is mandatory."""
from argparse import ArgumentParser
from pathlib import Path
from time import perf_counter
import json
import re
import sys

sys.dont_write_bytecode=True
import oracle102
from oracle102 import ROOT, PREV, HERE, LEE, pin
# Reuse the previous closure and process census without importing the earlier session initializer.
sys.modules.setdefault("oracle101",oracle102)
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_colour_protection_choice_101/fixture"))
import cleanup101 as checked
base=checked.base
previous=checked.previous
base.REFERENCE_ROOTS=(LEE.parents[2],base.RUNS/"M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076",*base.REFERENCE_ROOTS)
base.REPORT="cleanup_102_receipts"
assert previous.ROOT==base.ROOT==checked.ROOT==ROOT==Path("D:/HumanEye/runs/M6-PLUGIN-DENSE-SKIN-COLOUR-102")


def collect(records,negatives,root,files):
    result=checked.collect(records,negatives,root,files)
    pids=set(result["pids"])
    source=[]
    stdio={}
    for record in result["slots"]:
        term=record.get("stdio_close")
        if term:
            stdio[str(term["result"]["pid"])]=term["receipt"]
    for path in sorted(files):
        if path.name!="EXIT.json" or not path.is_relative_to(root/"source"):
            continue
        process=base.read(path)
        assert process["exit"]==0
        pids.add(process["pid"])
        source.append({"pid":process["pid"],"original":base.issued(path,root),"source_worker":True})
    assert len(source)==4
    return {**result,"pids":sorted(pids),"production_stdio":stdio,
            "independent_cold_workers":[*result["independent_cold_workers"],*source]}


def assemble(root,files):
    args=checked.assemble(root,files)
    # Retain literals even when a model linked a renderer-internal duplicate.
    from urllib.parse import unquote
    keep=set(args.keep)
    portal=root/"intake/OPENABLE.json"
    if portal in files:
        gallery=base.read(portal)
        for item in [gallery["page"],*(pin for case in gallery["cases"] for pin in case["retained"])]:
            ref=base.path_inside(Path(item["path"]),root)
            assert base.pin_is(ref,item)
            keep.add(ref)
    for p in files:
        if p.name=="FINAL.txt":
            reply=unquote(p.read_text(encoding="utf-8")).replace("\\","/").casefold()
            for q in files:
                if q.suffix.lower() in (".blend",".png") and q.as_posix().casefold() in reply:
                    keep.add(q)
        if p.is_relative_to(root/"source"):
            keep.add(p)
    args.keep=sorted(keep)
    return args


base.ownership=collect
previous.source_inputs=assemble


def main():
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("mode",choices=("draft","plan","apply","verify"))
    cli.add_argument("--receipt",default="PLAN_001.json")
    cli.add_argument("--approved-plan-sha256")
    args=cli.parse_args()
    root=base.real(ROOT)
    assert root==ROOT
    report=root/base.REPORT
    report.mkdir(exist_ok=True)
    base.path_inside(report,root)
    path=report/args.receipt
    assert re.fullmatch(r"(?:PLAN|DRAFT)_\d+\.json",args.receipt) and path.parent==report
    if args.mode=="draft":
        assert args.receipt.startswith("DRAFT")
        return previous.draft(root,path)
    assert args.receipt.startswith("PLAN")
    if args.mode=="plan":
        plan=previous.checked_plan(root)
        assert all(Path(a["file"]["relative"]).parts[0] in ("engineering","consumer","product_A","product_B","gui_support")
                   for a in plan["actions"])
        assert not any(a["file"]["relative"].startswith(("fixture","source","intake")) for a in plan["actions"])
        base.save(path,plan)
        print(previous.report_summary(base.issued(path,root),plan),flush=True)
        return
    base.need(args.approved_plan_sha256==base.record(base.path_inside(path,root))["sha256"],
              "Requires approval of this exact 102 plan")
    plan=base.read(path)
    assert plan["root"]==str(root)
    previous.protect_reused_pids(root,plan)
    journal=report/"ACTUAL_DELETIONS.jsonl"
    totals=report/"COUNTS.json"
    if args.mode=="apply":
        base.save(totals,base.unlink_plan(root,plan,journal))
    changes=base.read(totals)
    assert [json.loads(line) for line in journal.read_bytes().splitlines()]==plan["actions"]
    assert base.inventory(root)[0]==changes["after"]
    print(changes,flush=True)
    reader=report/("cold_reopen" if args.mode=="apply" else "cold_reopen_recovery")
    reader.mkdir()
    verified=checked.verify(root,plan,reader)
    assert base.inventory(root)[0]==changes["after"]
    dest=report/"CLEANUP_RESULT.json"
    source=base.read(root/"source/capacity_001/FINAL.json")
    base.save(dest,{"approval":base.issued(path,root),"actual":changes,"post_cleanup_proof":verified,
                    "already_released_capacity_test_bytes_not_included":source["bytes_released"],
                    "notes":"102-only logical file bytes excluding cleanup receipts. No directory removal."})
    print(pin(dest),flush=True)


if __name__=="__main__":
    main()
