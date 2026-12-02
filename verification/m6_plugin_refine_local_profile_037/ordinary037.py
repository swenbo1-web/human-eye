"""Qualify the optional profile in the ordinary product on live and archived sources."""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import traceback

import run037 as run

ROOT=run.ROOT
old,live=run.old,run.live
need,read,pin,put,checked=run.need,run.read,run.pin,run.put,run.checked
CAPTURES=ROOT/"independent_capture_001"
FROZEN=ROOT/"independent_freeze_001/CANDIDATE_INPUTS.json"


def local_copy(source, destination):
    with Path(source).open("rb") as inp, destination.open("xb") as out:
        shutil.copyfileobj(inp,out)
    result=pin(destination)
    need(result["sha256"]==pin(source)["sha256"],"Owned profile sidecar changed")
    return result


def archive_inputs(family):
    fixed=read(FROZEN)["cases"][family]
    current="subtle" if family=="wind" else "trial"
    intake=run.read(run.WIND) if family=="wind" else old.previous.row("face")
    row={"asset":fixed["stages"][current]["blend"],"before":fixed["stages"]["before"]["blend"],
         "registration":intake["registration"],"visual":intake.get("regional_visual",intake["visual"]),
         "session":run.SESSION,"id":family+"-saved-037"}
    return row,current


def append_setting(leaf, config, pair=None):
    settings=read(config)
    fields={}
    if pair is not None:
        evidence=leaf/"profile_endpoints"
        evidence.mkdir()
        for name,input_dir in zip(("before","current"),pair,strict=True):
            receipt=local_copy(input_dir/"NATIVE.json",evidence/(name+".json"))
            data=local_copy(input_dir/"NATIVE.npz",evidence/(name+".npz"))
            fields[name]={"receipt_path":receipt["path"],"receipt_sha256":receipt["sha256"],
                          "array_path":data["path"],"array_sha256":data["sha256"]}
    settings["local_refine"]["local_profile"]=fields
    new=leaf/"LIVE_PROFILE_037.json"
    put(new,settings)
    return new


def media(leaf):
    return {str(path.relative_to(leaf)):pin(path) for path in sorted((leaf/"delivery").rglob("*"))
            if path.is_file() and path.suffix.lower() in {".blend",".png"}}


def live_flow(client,leaf,owner,reg,opt_in):
    name=reg["object_name"]
    native=old.BASE.probe(owner,leaf,"ACTUAL_SOURCE",name)
    current=old.BASE.observe(client,reg)
    bound=live.ok(old.ask(client,leaf,"BOUND","bind",**{
       **old.BASE.scope_request(current,reg),"goal":"lift_dent"}),"bound")
    preview=live.ok(old.ask(client,leaf,"ACTUAL_LIGHT_PREVIEW","preview",scope_ref=bound["scope_ref"],
                 edit="lift_dent",direction="surface_outward",strength="light"),"previewed")
    args={"preview_ref":preview["preview_ref"]}
    media_before=media(leaf)
    trial=old.BASE.probe(owner,leaf,"ACTUAL_TRIAL",name)
    need(trial!=native,"Actual ordinary draft did not move")
    normal=live.ok(old.ask(client,leaf,"ORDINARY_REVIEW","review",**args),"reviewed")
    profiled=repeated=None
    if opt_in:
        profiled=live.ok(old.ask(client,leaf,"OPT_IN_REVIEW","review",profile_detail="summary",**args),"reviewed")
        repeated=live.ok(old.ask(client,leaf,"REPEATED_OPT_IN_REVIEW","review",profile_detail="summary",**args),"reviewed")
    else:
        live.ok(old.ask(client,leaf,"MATCHED_READ","review",**args),"reviewed")
        live.ok(old.ask(client,leaf,"MATCHED_REPEAT","review",**args),"reviewed")
    media_after=media(leaf)
    put(leaf/"MEASURE_MEDIA_AUDIT.json",{"before":media_before,"after":media_after,
                                     "inherited_from_existing_preview":True})
    need(media_before==media_after,"Read-only profiling emitted new media")
    no_target=live.ok(old.ask(client,leaf,"NO_HEALTHY_MEASUREMENT","measure",
                 **args,scope_ref=bound["scope_ref"]),"target_depth_unknown")
    need(no_target["target_depth_mm"] is None,"Optional shape comparison invented healthy depth")
    need(old.BASE.probe(owner,leaf,"TRIAL_AFTER_READ",name)==trial,"Readonly comparison changed coordinates")
    reverted=live.ok(old.ask(client,leaf,"REVERT_REAL_TRIAL","revert",**args),"reverted")
    if opt_in:
        expired=old.ask(client,leaf,"STALE_PROFILE_REVIEW","review",profile_detail="summary",**args)
        need(expired[1]["isError"],"Expired preview emitted a profile")
    need(old.BASE.probe(owner,leaf,"SOURCE_AFTER_REVERT",name)==native,"Revert changed the source state")
    return {"status":"checked","trial":preview,"ordinary_review":normal,"profiled":profiled,
            "repeated":repeated,"reverted":reverted,"original_absolute_depth":no_target}


def archive_flow(client,leaf,owner,reg):
    name=reg["object_name"]
    before=old.BASE.probe(owner,leaf,"SAVED_INPUT_NATIVE",name)
    args={"preview_ref":"current"}
    media_before=media(leaf)
    ordinary=live.ok(old.ask(client,leaf,"ORDINARY_ARCHIVE_REVIEW","review",**args),"awaiting_view")
    profiled=live.ok(old.ask(client,leaf,"OPT_IN_REVIEW","review",profile_detail="summary",**args),"reviewed")
    repeated=live.ok(old.ask(client,leaf,"REPEATED_OPT_IN_REVIEW","review",profile_detail="summary",**args),"reviewed")
    media_after=media(leaf)
    put(leaf/"MEASURE_MEDIA_AUDIT.json",{"before":media_before,"after":media_after,
                                     "inherited_from_existing_preview":False})
    need(media_before==media_after,"Archive read emitted new media")
    refused=old.ask(client,leaf,"REJECT_READ_ONLY_COMMIT","commit", preview_ref="current",
                    review_ref="historical",operation_id="reject-profile-037",delivery="save_copy_and_reopen")
    need(refused[1]["isError"],"Archived readonly row accepted commit")
    need(old.BASE.probe(owner,leaf,"SAVED_NATIVE_AFTER",name)==before,"Archive profile changed live geometry")
    return {"status":"checked","archive_profile":profiled,"repeated":repeated,"ordinary_review":ordinary}


def execute_case(leaf,family,kind,source,profile,flavour):
    row,current=(archive_inputs(family) if kind=="archive" else ({
        k:read(run.WIND)[k] for k in ("asset","registration","visual")},None))
    row.update(session=run.SESSION,id=family+"-"+kind+"-037",goal="lift_dent")
    reg=read(checked(row["registration"]))
    owner=None
    report={"status":"failed","family":family,"kind":kind,"flavour":flavour,"profile_enabled":profile}
    began=old.now()
    try:
        gui=old.BASE.load_owner()
        gui.ASSET_SHAS={row["asset"]["sha256"]:family+"_"+kind+"_037"}
        support=gui.prepare()
        owner=old.STD.boot(leaf,row,source,support,gui)
        old.REPAIR.prepare_owner(owner,leaf,reg["object_name"])
        if flavour=="midgap":
            old.BASE.gui_qa(owner,"INSTALL_EXACT_MIDGAP",run.fixture_code(reg,
                  read(run.FREEZE)["physical_host_control"],leaf/"REAL_FIRST_HITS.json"),leaf)
        config=old.previous.OLD.config(leaf,owner,row,source,support)
        need(not read(config)["local_refine"].get("measurement"),"Healthy target leaked into comparison")
        if profile:
            comparison=(CAPTURES/family/"before",CAPTURES/family/current) if kind=="archive" else None
            config=append_setting(leaf,config,comparison)
        with old.REPAIR.r1.client(leaf/"ordinary",config,source["identity"]) as client:
            put(leaf/"TOOLS.json",client.rpc("tools/list",{}))
            if kind=="archive":
                stage=archive_flow(client,leaf,owner,reg)
            else:
                stage=live_flow(client,leaf,owner,reg,profile)
        need(not list((leaf/"delivery").glob("*.blend")),"Profile issued an actual saved delivery")
        put(leaf/"STAGE.json",stage)
        report.update(status="verified",stage=pin(leaf/"STAGE.json"))
    except Exception:
        report["error"]=traceback.format_exc()
        print(report["error"],flush=True)
    finally:
        if owner is not None:
            report["shutdown"]=old.REPAIR.r1.closed_owner(owner)
        report["wall_ns"]=old.now()-began
        leaf.mkdir(exist_ok=True,parents=True)
        put(leaf/"RESULT.json",report)
        print(leaf.name,report["status"],flush=True)
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arm",choices=("A","B"))
    parser.add_argument("--generation",required=True)
    parser.add_argument("--directory")
    options=parser.parse_args()
    source=run.select(options.directory or ("stock" if options.arm=="A" else "candidate")).product()
    out=ROOT/"ordinary_profile"/options.generation
    out.mkdir(exist_ok=False,parents=True)
    samples=([("wind","live","open")] if options.arm=="A" else [
            ("wind","live","open"),("wind","live","midgap"),("wind","archive","saved"),("face","archive","saved")])
    received={}
    for family,kind,flavour in samples:
        leaf=out/(family+"_"+kind+"_"+flavour)
        result=execute_case(leaf,family,kind,source,options.arm=="B",flavour)
        received[leaf.name]=pin(leaf/"RESULT.json")
        if result.get("shutdown",{}).get("status")!="pass":
            break
    put(out/"RESULT.json",{"ordinary":source,"cases":received,"models":0})


if __name__=="__main__":
    main()
