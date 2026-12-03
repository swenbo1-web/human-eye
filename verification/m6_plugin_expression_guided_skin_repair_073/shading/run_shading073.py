"""Run coarse-to-corner triage and one explicit ordinary local shading selection."""
from argparse import ArgumentParser
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EXPRESSION-GUIDED-SKIN-REPAIR-073/shading")
SESSION = "automatic-shading-073"
PARITY_ONLY = False
sys.path[:0] = [str(HERE.parents[1]/"m6_plugin_eye_local_shading_repair_069"),
                str(HERE.parents[1]/"m6_plugin_visible_seam_reference_072"/"independent")]
import run069 as production
from trial import score_pictures


old,need,pin,put,read = production.old,production.need,production.pin,production.put,production.read


def configure(leaf,owner,support,source,identity,lane):
    config = read(old.configure(leaf,owner,support,source,identity,lane["registration"],lane["visual"],{},False))
    edit = config["local_refine"]
    del edit["eye_surface"],edit["trial_limits"]
    edit["eye_shading"] = lane["automatic"]
    config_file = leaf/"ARMED.json"
    put(config_file,config)
    return config_file


def _local_read(leaf,slot,client,action):
    native = client.call(action["tool"],action["arguments"])
    put(leaf/"BOUND_NATIVE_SOURCE.json",native)
    reference = native["region_ref"]
    need(reference["source_triangle_indices"] == action["arguments"]["query"]["region"]["source_triangle_indices"],
         "A current scope referred to different native geometry")
    invalid = {**reference,"region_id":"source-region:" + "0"*64}
    bad,wire = slot.ask("REJECT_WRONG_REGION_ID","assess_shading",region_ref=invalid)
    need(wire["isError"],"Wrong identity unexpectedly authorized shading")
    return slot.ask("ASSESS_NATIVE_CANDIDATE","assess_shading",region_ref=reference)


def _external_change(leaf,owner,slot, args):
    old.base.gui_qa(owner,"CHANGED_PRIVATE_LIGHT_073","import bpy\n"
        "_l=next(o for o in bpy.context.scene.objects if o.type=='LIGHT')\n"
        "_l['_shade073_energy']=_l.data.energy\n_l.data.energy *= 1.1\nprint(_l.name)\n",leaf)
    try:
        value,response = slot.ask("REJECT_PREVIEW_AFTER_LIGHT_CHANGE","preview_shading",**args,amount="full")
        need(response["isError"],"Observed old shading assessment authorized action after scene changed")
    finally:
        old.base.gui_qa(owner,"RESTORED_PRIVATE_LIGHT_073","import bpy\n"
            "_l=next(o for o in bpy.context.scene.objects if o.type=='LIGHT')\n"
            "_l.data.energy=_l['_shade073_energy']\ndel _l['_shade073_energy']\nprint(_l.name)\n",leaf)


def drive(case,leaf,owner,client,lane,result):
    subject = lane["registration"]["object_name"]
    tools = client.rpc("tools/list",{})["tools"]
    shade, = [row for row in tools if row["name"]==old.older.TOOL]
    need(len(tools)==7 and {"diagnose_visible_seam","preview_shading","assess_shading"}
         <= set(shade["inputSchema"]["properties"]["op"]["enum"]),"Ordinary seven-tool catalogue missing local reads or trial")
    put(leaf/"TOOLS.json",tools)
    slot = old.Slot(leaf,client)
    original = old.base.probe(owner,leaf,"NATIVE_BEFORE",subject)
    seam,wire = slot.ask("ORDINARY_ROUGH_PICTURE","diagnose_visible_seam",pictures="overview")
    need(not wire["isError"] and seam["writes"]==0,"Ordinary optical route not delivered read-only")
    if case=="face":
        need(not seam["candidates"] and seam["native_corner_followup"],
             "An optical no-signal reply did not carry verified native source fallback")
    discovered,wire = slot.ask("ORDINARY_CURRENT_CORNER_SEARCH","assess_shading")
    need(not wire["isError"] and discovered["writes"]==0 and discovered["corner_evidence"]["write_permission"] is False,
         "Discovery alone gained authority or failed")
    result.update(optical=seam,discovery=discovered)
    if case != "face":
        need(not discovered["next_observations"],"Control generated a writable path")
        if case in {"healthy","light"}:
            need(all(not row["proposed_readonly_corners"] for row in discovered["corner_evidence"]["nominations"]),
                 "Healthy same skin or same-geometry lighting selected abnormal normal corners")
        elif discovered["corner_evidence"]["nominations"]:
            source = discovered["corner_evidence"]["nominations"][0]["native_source_read"]
            no_change,wire = _local_read(leaf,slot,client,source)
            need(not wire["isError"] and no_change["status"]=="kept" and "try_shading" not in no_change.get("next_requests",{}),
                 "Actual Wind native read generated an unauthorized preview")
            result["with_native_source_held"] = no_change
        need(old.base.probe(owner,leaf,"CONTROL_NATIVE_AFTER",subject)==original,"Control changed source")
        result["status"] = "verified_no_write"
        return

    one, = discovered["next_observations"]
    assessed,response = _local_read(leaf,slot,client,one)
    result["assessed"] = assessed
    need(not response["isError"] and assessed["status"] == "assessed" and assessed["safe_to_preview"],
         "Current independent native corner targets did not pass normal assessment")
    if PARITY_ONLY:
        need(old.base.probe(owner,leaf,"PARITY_NATIVE_AFTER",subject)==original,"Read-only replay changed source")
        result["status"] = "verified_read_only_parity"
        return
    params = {key:value for key,value in assessed["next_requests"]["try_shading"].items() if key not in {"op","session_id"}}
    _external_change(leaf,owner,slot,params)
    trial,wire = slot.ask("CHOSEN_NATIVE_PREVIEW","preview_shading",**params,amount="full")
    need(not wire["isError"] and trial["status"]=="previewed" and trial["checks"]["status"]=="pass",
         "Explicit chosen preview did not pass native protection")
    result["preview"] = trial
    ref = trial["preview_ref"]
    pictures = production.photographs(slot,"chosen",trial,assessed)
    result["pictures"] = pictures
    quality = score_pictures(pictures)
    result["independent_image_quality"] = quality
    if not all(row["pass"] for row in quality.values()):
        value,wire = slot.ask("FAILED_QUALITY_REVERT","revert",preview_ref=ref)
        need(not wire["isError"] and value["exact_baseline_restored"],"Failed quality did not roll back")
        result["status"] = "reverted_after_visual_gate"
        return
    _,wire = slot.ask("REJECT_WRONG_PREVIEW","review",preview_ref="shading-preview:off-contract")
    need(wire["isError"],"Wrong draft could be reviewed")
    reviewed,wire = slot.ask("REVIEW_EXACT_DRAFT","review",preview_ref=ref)
    need(not wire["isError"] and reviewed["checks"]==trial["checks"],"Reviewed current draft differed")
    save,wire = slot.ask("SAVE_EXACT_DRAFT","commit",preview_ref=ref,review_ref=reviewed["review_ref"],
                         operation_id="native-face-073-automatic-corners",delivery="save_copy_and_reopen")
    need(not wire["isError"] and save["status"]=="saved","Ordinary shading did not save selected draft")
    result.update(status="saved",save=save,delivery=pin(save["path"]))


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("candidate",type=Path)
    cli.add_argument("cases",nargs="+",choices=["face","healthy","light","wind"])
    cli.add_argument("--parity-only",action="store_true")
    args = cli.parse_args()
    PARITY_ONLY = args.parity_only
    production.ROOT,production.SESSION,production.drive,production.configure = ROOT,SESSION,drive,configure
    for case in args.cases:
        production.launch(args.generation,args.candidate,ROOT/"intake_001/INPUTS.json",case)
