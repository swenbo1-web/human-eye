"""Read-only ordinary bind and sparse-target qualification for the frozen public fixture."""
from __future__ import annotations

import argparse
from pathlib import Path
import re
from unittest.mock import patch

import source060 as src
from foreground060 import physical_script

old, ROOT = src.old, src.ROOT
need, read, put, pin, checked = src.need, src.read, src.put, src.pin, src.checked


def projected(manifest, *, diagnostic):
    public = read(manifest)
    row, guide = old.checked_public_package(manifest)
    area = ROOT/"annotation_001"
    need(manifest.resolve(strict=True).is_relative_to(area.resolve(strict=True))
         and all(checked(row[key]).is_relative_to(area.resolve(strict=True)) for key in ("registration","visual","sparse_targets"))
         and checked(public["transition_guide"]).is_relative_to(area.resolve(strict=True))
         and row["asset"] == src.headers()["current"], "Unapproved or non-public fixture input")
    config = read(checked(row["registration"]))
    targets = read(checked(row["sparse_targets"]))["guides"]
    legal_guide = (guide == {"vertices": [], "faces": []} if diagnostic else
                   len(guide["vertices"]) == len(guide["faces"])+1 and len(guide["faces"]) > 0)
    need(legal_guide and len(targets) == 1 and len(targets[0]["points"])==3
         and (config["units_m"],config["object_name"]) == (1.0,"Character"),
         "Frozen required three public markers and contiguous semantic line missing")
    return row, guide


def read_stage(rpc, leaf, owner, row, registration, before, before_probe, *, mode, audit, external_change=False):
    need(not external_change and mode=="read_only", "Read-only qualification cannot write")
    region = old.prior.OLD.service.BASE.observe(rpc,registration)
    request = {**old.prior.OLD.service.BASE.scope_request(region,registration),"goal":row["goal"]}
    bound,bind_wire=old.product_call(rpc,leaf,"ORDINARY_BIND","bind",**request)
    put(leaf/"SCOPE.json",{"region":region,"request":request,"bound":bound,"is_error":bind_wire["isError"]})
    body=None
    wire=None
    if not bind_wire["isError"] and bound.get("status")=="bound":
        body,wire=old.product_call(rpc,leaf,"MEASURE_BEFORE","measure_sparse",scope_ref=bound["scope_ref"],target_id=row["target_id"])
    audit.update(scope=bound,sparse_before=body)
    record=old.native.capture_native(owner,leaf,"after_measure",registration)
    want=old.digested_geometry(before)
    got=old.digested_geometry(record)
    need(old.equality(want,got) and old.BASE.probe(owner,leaf,"AFTER_MEASURE",registration["object_name"])==before_probe
         and not list((leaf/"delivery").glob("*.blend*")), "Qualifying ordinary bind/measure changed native state")
    qualified=bool(wire and not wire["isError"] and body["status"]=="measured"
               and body.get("target_evidence",{}).get("status")=="qualified"
               and len(body.get("marked_target_measurement",()))==3)
    state=("read_qualified" if qualified else "read_refused_unchanged" if body else "bind_refused_unchanged")
    audit.update(status=state, includes_three_direct_targets=qualified,
                 after=pin(record), native_state_unchanged=True)


def execute(generation,manifest,*,diagnostic,foreground):
    source=src.selected_source()
    row, guide=projected(manifest,diagnostic=diagnostic)
    need(not foreground or diagnostic,"The physical positive blocker is only a stopped diagnostic here")
    target=ROOT/"engineering"/generation
    target.mkdir(parents=True,exist_ok=False)
    put(target/"PLAN.json",{"input":pin(manifest),"git_source":source,"models":0,
                            "intent":"same current publicly authored guides; bind/measure only", "actual_write_allowed":False,
                            "diagnostic_only":diagnostic,"physical_foreground":foreground,
                            "observed_no_legal_guide":diagnostic})
    selected={}
    origin=old.scope_config
    def configure(leaf,owner,input_row,actual,support,arm,line):
        if foreground:
            native=leaf/"ACTUAL_FOREGROUND.json"
            reg=read(checked(input_row["registration"]))
            output=old.BASE.gui_qa(owner,"PUBLIC_FOREGROUND",physical_script(reg,native),leaf)
            need("060_FOREGROUND_FIRST_HIT_PROVEN" in output and read(native)["status"]=="pass",
                 "Physical isolated foreground witness did not bind the source")
        return origin(leaf,owner,input_row,actual,support,arm,line)
    for arm in (("A",) if diagnostic else ("A","B")):
        with (patch.object(old,"stage",read_stage),patch.object(old,"scope_config",configure)):
            proof=old.run_case(target/arm,row,arm=arm,source_dir=src.SOURCE,expected_commit=src.COMMIT,mode="read_only",guide=guide)
        selected[arm]={"status":proof["status"],"actual":pin(target/arm/"RESULT.json")}
        if proof.get("gui_close",{}).get("status")!="pass":
            break
    if diagnostic:
        actual=read(checked(selected["A"]["actual"]))
        results=read(checked(actual["stage"]))
        ok=(actual.get("gui_close",{}).get("status")=="pass"
            and results.get("native_state_unchanged") is True
            and (not foreground or actual["status"] in {"bind_refused_unchanged","read_refused_unchanged"}
                 and read(target/"A/ACTUAL_FOREGROUND.json")["status"]=="pass"))
        status="diagnostic_verified_no_preview" if ok else "diagnostic_ordinary_refusal_or_failure"
    else:
        ok=len(selected)==2 and all(row["status"]=="read_qualified" for row in selected.values())
        status="pass" if ok else "source_or_intent_unqualified"
    put(target/"RESULT.json",{"status":status, "cases":selected,"models":0,"preview_or_write_requests":0,
                              "actual_correction_or_save_authorized":False})
    return ok


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--public",type=Path,required=True)
    cli.add_argument("--generation",required=True)
    cli.add_argument("--diagnostic",action="store_true")
    cli.add_argument("--foreground",action="store_true")
    opts=cli.parse_args()
    need(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*",opts.generation),"Invalid private generation")
    raise SystemExit(0 if execute(opts.generation,opts.public,diagnostic=opts.diagnostic,foreground=opts.foreground) else 1)

