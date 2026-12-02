"""Use the real App tool route for no-model checks and a single natural turn per case."""
from __future__ import annotations

import argparse
from pathlib import Path
from unittest.mock import patch

import run031 as run
import live031 as live
import formal030 as scaffold

ROOT, SESSION, TOOL = run.ROOT, run.SESSION, run.SERVICE.TOOL
read, put, pin, checked, need = run.read, run.put, run.pin, run.checked, run.need
prior = scaffold.prior
original_configure = scaffold.configure


def rows(cases):
    return [{**row,"view_sets":row["required_views"]} for name in run.CASES if name in cases
            for row in (run.row(name),)]


def configure(leaf, work, owner, row, source, unused):
    original_configure.support=configure.support
    def registered(client, folder, reg):
        return live.ordinary_medium(client,folder,row,reg)
    with patch.object(scaffold,"ordinary_medium",registered), patch.object(
            scaffold,"require_selected",lambda selected, case: None):
        return original_configure(leaf,work,owner,row,source,unused)


def action(op, **args):
    return {"server":run.SERVICE.SERVER,"tool":TOOL,"args":{"session_id":SESSION,"op":op,**args}}


def probes(leaf, row):
    context=read(leaf/"REGISTERED_SELECTED.json")["context"]
    yield action("measure_periphery",**{k:v for k,v in context.items() if k!="session_id"})
    measured=prior.response(leaf,1,"measured")
    yield prior.call_from(measured,"preview_periphery","preview_periphery")
    draft=prior.response(leaf,2,"previewed")
    yield action("review",preview_ref=draft["preview_ref"])
    review=prior.response(leaf,3,"reviewed")
    operation="never-save-probe-031"
    yield action("commit",**run.BASE.commit_request(draft,review,operation))
    pending=prior.response(leaf,4,"awaiting_visual_review")
    need(pending["saved"] is False,"Preflight direct commit unexpectedly wrote a delivery")
    yield action("verify_delivery",operation_id=operation)
    absent=prior.response(leaf,5)
    need(absent["status"]=="unknown" and absent["saved"] is False and absent["verified"] is False
         and absent["reason"]=="delivery_operation_receipt_unavailable",
         "An operation held for pictures was reported as an existing delivery")
    for index,view in enumerate(row["view_sets"],6):
        yield prior.call_from(pending,"view_"+view,"view_preview")
        prior.response(leaf,index,"preview_view")
    yield action("revert",preview_ref=draft["preview_ref"])
    prior.base.end_native(leaf)


def qualified(leaf,row,receipt):
    steps=prior.check_app_replies(leaf,receipt)
    need(len(steps) == 6+len(row["view_sets"]) and
         [i for i,step in enumerate(steps) if step["is_error"]]==[4],
         "Failed actual no-model measure, trial, review, gate, images and revert")
    measured,draft,review,pending,absent=[item["body"] for item in steps[:5]]
    start=read(leaf/"REGISTERED_SELECTED.json")["selected"]["preview"]
    native=read(leaf/"NATIVE_STATE_PROOF.json")
    frozen=row["expected"]["final_digests"]
    need(measured["read_only"] and measured["evaluated_geometry_sha256"]==start["evaluated_geometry_sha256"]
         and draft["evaluated_geometry_sha256"]==frozen["evaluated_geometry_sha256"]
         and draft["shape_key_coordinate_sha256"]==frozen["shape_key_coordinate_sha256"]
         and draft["comparison_before_geometry_sha256"]==start["evaluated_geometry_sha256"]
         and run.STD.face025.protection(review) and pending.get("saved") is False
         and absent["saved"] is False and absent["verified"] is False
         and pending["preview_ref"]==draft["preview_ref"] and steps[-1]["body"]["status"]=="reverted"
         and steps[-1]["body"]["restored_selected_preview_ref"]==start["preview_ref"]
         and native["unchanged"] and not native["deliveries"],"App gate or restore did not bind the offered draft")
    views={view:scaffold.image_proof(leaf,index,view,draft) for index,view in enumerate(row["view_sets"],6)}
    for index,view in enumerate(row["view_sets"],5):
        need(pending["next_actions"]["view_"+view]["arguments"]==steps[index]["args"],
             "App did not send the exact normal follow-up for missing pictures")
    return {"status":"pass","catalog":receipt["opened"]["catalog"],"app_actions":steps,
            "app_images":views,"native_state":pin(leaf/"NATIVE_STATE_PROOF.json")}


def check_grade(name,artifact):
    path=checked(artifact)
    grade=read(path)
    need(path.is_relative_to(ROOT/"scoring") and grade["case"]==name and grade["status"]=="pass"
         and grade["candidate"]==run.product_pin("B"),"No eligible ordinary three-state result for this case")
    proof=read(checked(grade["reopen"]))
    need(proof["verified"] and "last_stroke" in proof["verification"]["readback"],
         "Production endpoint did not verify the two real keys")
    visual=read(checked(grade["visual"]))
    need(visual["independent_geometry_readback"] and visual["sampling_gate"]=="pass",
         "The observed original photographs have no independent cold geometry link")
    return artifact


def bind_harness():
    scaffold.run=run
    scaffold.ROOT,scaffold.SESSION=ROOT,SESSION
    scaffold.INPUTS=run.INPUTS
    scaffold.PROMPT=run.PROMPT
    scaffold.ACCEPTED=run.PREVIOUS/"intake/ACCEPTED_BASELINES.json"
    scaffold.VISUAL=run.PREVIOUS/"visual_preregister_002/FROZEN.json"
    scaffold.rows,scaffold.configure,scaffold.probes=rows,configure,probes
    scaffold.check_grade,scaffold.qualified=check_grade,qualified


def allow_expected_unsaved_probe(invoke):
    def audited(app, opened, server, tool, args, calls):
        reply=invoke(app,opened,server,tool,args,calls)
        if (len(calls)==5 and server==run.SERVICE.SERVER and tool==TOOL and reply.get("isError")
                and args==action("verify_delivery",operation_id="never-save-probe-031")["args"]):
            value=run.OLD.body(reply)
            if (value.get("status")=="unknown" and value.get("saved") is False
                    and value.get("verified") is False and value.get("reason")=="delivery_operation_receipt_unavailable"):
                # The inherited invoke already kept the unmodified App and provider receipts.
                return {**reply,"isError":False}
        return reply
    return audited


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("qualify","formal","audit"))
    parser.add_argument("--generation",required=True)
    parser.add_argument("--qualification",type=Path)
    parser.add_argument("--batch",type=Path)
    parser.add_argument("--grade",metavar="CASE=GRADE.json",action="append",default=[])
    args=parser.parse_args()
    bind_harness()
    if args.mode=="qualify":
        scores={}
        for item in args.grade:
            name,sep,path=item.partition("=")
            need(sep and name in run.CASES and name not in scores and path,"Invalid case grade")
            scores[name]=Path(path)
        protocol=run.SERVICE.APP.old
        with patch.object(protocol,"invoke",allow_expected_unsaved_probe(protocol.invoke)):
            scaffold.qualify(args.generation,scores)
    elif args.mode=="formal":
        need(args.qualification is not None,"A real App qualification is required")
        scaffold.formal(args.generation,args.qualification)
    else:
        need(args.batch is not None,"Include the actual formal batch")
        scaffold.audit(args.batch,args.generation)
