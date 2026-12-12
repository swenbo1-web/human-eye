"""Release traced scratch from cycle 108 only. An explicit approval of a pinned plan is mandatory."""
from argparse import ArgumentParser
from pathlib import Path
from time import perf_counter
import json
import re
import sys

sys.dont_write_bytecode=True
import context108
from context108 import ROOT,LAST,PREV,HERE,BASE,PRIOR,pin
sys.path.insert(0, str(HERE.parents[1]/'m6_plugin_colour_surround_reference_100/fixture'))
# Reuse the previous closure and process census without importing the earlier session initializer.
sys.modules.setdefault("oracle101",context108)
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_colour_protection_choice_101/fixture"))
import cleanup101 as checked
base=checked.base
previous=checked.previous
base.REFERENCE_ROOTS=(PREV,BASE,PRIOR,LAST,PREV.with_name("M6-PLUGIN-COLOUR-FILE-DELIVERY-103"),*base.REFERENCE_ROOTS)
base.REPORT="cleanup_108_receipts"
assert previous.ROOT==base.ROOT==checked.ROOT==ROOT==Path("D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-DIRECTION-108")


def collect(records,negatives,root,files):
    # 096 assumed that all expected registration refusals were called driver failures.
    # Keep the unmodified status and attest each real exit=2 separately with its diagnostics.
    refused={}
    for p in files:
        if p.name=="CLOSED.json" and p.parent.name=="production" and base.read(p)["exit_code"]==2:
            slot=p.parent.parent
            assert base.read(slot/"RESULT.json")["status"]=="production_registration_refused"
            assert p.with_name("STDERR.txt").read_text().strip().endswith((
                "local_refine_colour_reference_registration_invalid","local_refine_colour_photo_registration_invalid"))
            refused[p]=base.issued(p.with_name("STDERR.txt"),root)
    result=checked.collect(records,negatives,root,[p for p in files if p not in refused])
    pids=set(result["pids"])
    source=[]
    stdio={}
    for record in result["slots"]:
        term=record.get("stdio_close")
        if term:
            stdio[str(term["result"]["pid"])]=term["receipt"]
    for path in sorted(files):
        if path.name=="CLOSED.json" and path.parent.name=="production":
            term=base.read(path)
            assert term["reader_closed"] and not term["forced"] and isinstance(term["exit_code"],int)
            spawn=base.read(path.with_name("SPAWN.json"))
            assert term["pid"]==spawn["pid"]
            pids.add(term["pid"])
            stdio[str(term["pid"])]=base.issued(path,root)
        if path.name!="EXIT.json" or path.relative_to(root).parts[0] not in ("source","vault"):
            continue
        process=base.read(path)
        assert isinstance(process["exit"],int)
        pids.add(process["pid"])
        source.append({"pid":process["pid"],"original":base.issued(path,root),"source_worker":True})
    # Some trials use only read-only input creation with no extra process.
    return {**result,"pids":sorted(pids),"production_stdio":stdio,
            "expected_registration_refusals":[dict(closed=base.issued(k,root),stderr=v) for k,v in refused.items()],
            "independent_cold_workers":[*result["independent_cold_workers"],*source]}


def assemble(root,files):
    args=checked.assemble(root,files)
    # Retain literals even when a model linked a renderer-internal duplicate.
    from urllib.parse import unquote
    keep=set(args.keep)
    portal=root/"intake/OPENABLE.json"
    if portal in files and "page" in base.read(portal) and "cases" in base.read(portal):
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
        parts=p.relative_to(root).parts
        if (parts[0] in ("history","intake","control","source","fixture","checks","studies","analysis","approvals","estimates","vault")
                or parts[:2]==("engineering","inputs")
                or p.parent==root
                or p.name.endswith('_full.png')
                or "registered" in parts[:-1]
                or any(piece.startswith("open_") for piece in parts[:-1])
                or p.name in ("user_moved.png","user_original_copy.png")
                or (p.suffix.lower()==".png" and (parts[0]=="consumer"
                    or any(name.startswith(("b_missing_","b_overwrite_","b_discard_")) for name in parts)))):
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
        assert all(Path(a["file"]["relative"]).parts[0] in ("engineering","consumer","product_A","product_B","product_B2","gui_support")
                   for a in plan["actions"])
        assert not any(a["file"]["relative"].startswith(("fixture","history","intake","source","vault","estimates")) for a in plan["actions"])
        assert all("open_local_refine_colour_images" not in a["file"]["relative"]
                   and not a["file"]["relative"].startswith("engineering/inputs/")
                   and not (a["file"]["relative"].startswith("consumer/") and a["file"]["relative"].endswith(".png"))
                   for a in plan["actions"])
        retained={root/p['relative']:p for p in plan['keep_and_reopen']}
        users={Path(q) for row in (root/'fixture').glob('*/LINKS.json')
               for q in base.read(row)['all_links'].values()}
        assert users<=set(retained)
        assert all(base.pin_is(p,retained[p]) for p in users)
        assert all(p in retained for p in root.rglob("render_snapshot.blend"))
        base.save(path,plan)
        print(previous.report_summary(base.issued(path,root),plan),flush=True)
        return
    base.need(args.approved_plan_sha256==base.record(base.path_inside(path,root))["sha256"],
              "Requires approval of this exact 108 plan")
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
    started=perf_counter()
    opened=base.reopens(root,plan,reader)
    extra={row["new_pid"] for row in opened if "new_pid" in row}
    closure=plan["resource_release"]
    recheck=base.probe(root,{**closure,"pids":sorted(extra|set(closure["pids"]))})
    verified=dict(reopened=opened,terminal_links=checked.links(root,opened),
                  final_process_port_probe=recheck,reopen_total_s=perf_counter()-started,registered_origins=[])
    for rel in ("engineering/full_reference/PUBLIC.json","source/PUBLIC_002.json","source/HOLDOUT.json","source/NEW.json","source/CONTROLS.json","source/CONTROL_EXTRA.json"):
        if not (root/rel).exists():
            continue
        manifest=base.read(root/rel)
        for branch in ("cases","lee"):
            for name,entry in manifest.get(branch,{}).items():
                retained=[]
                assets=[entry["blend"],entry["native"],*(v["file"] for v in entry["views"].values())]
                assets.extend(v["file"] for v in entry["colour_source"]["reference"].get("photos",{}).values())
                for item in assets:
                    source=base.check_ref(Path(item["path"]),root)
                    measured=pin(source)
                    assert measured["sha256"]==item["sha256"]
                    retained.append(measured)
                verified["registered_origins"].append(dict(registry=rel,branch=branch,
                    name=name,sampler=entry.get("texel_interpolation","Closest"),kept=retained))
    assert base.inventory(root)[0]==changes["after"]
    dest=report/"CLEANUP_RESULT.json"
    base.save(dest,{"approval":base.issued(path,root),"actual":changes,"post_cleanup_proof":verified,
                    "notes":"108-only logical file bytes excluding cleanup receipts. No directory removal."})
    print(pin(dest),flush=True)


if __name__=="__main__":
    main()
