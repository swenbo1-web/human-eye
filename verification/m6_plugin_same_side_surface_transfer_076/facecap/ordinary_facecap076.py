"""Verify same-side history and its unknown result on the normal private stdio server."""
from argparse import ArgumentParser
from base64 import b64decode
from pathlib import Path
from shutil import copyfile
import sys
from time import perf_counter_ns
import traceback

from driver_facecap076 import HERE,ROOT,need,pin,put,read
from score_facecap076 import AFFECTED,CONTROLS,DATASET,check

sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_eye_surface_reconstruction_066"))
import run066 as old

OP="measure_same_side_surface"
SESSION="same-side-facecap-076"


def case_packet(case):
    generation=DATASET if case in AFFECTED else "controls_001"
    return ROOT/"public"/generation/case/"PACKET.json"


def configure(leaf,owner,source,identity,registered,history):
    recipe=read(registered)["same_side_review"]
    previous=check(recipe["history"])
    copyfile(previous,history)
    fresh=pin(history)
    need(fresh["sha256"]==recipe["history"]["sha256"],"Owned history copy changed")
    recipe.update(history=fresh,mode="same_topology")
    sensor=pin(owner.workspace/"input.blend")
    out=leaf/"delivery"
    out.mkdir()
    local={"workspace":str(leaf),"session_id":SESSION,"input_blend":sensor["path"],
           "input_sha256":sensor["sha256"],"output_root":str(out),"registration":{},"same_side_review":recipe}
    path=leaf/"ARMED.json"
    put(path,{"schema_version":"1.0","enabled":True,"observe_on_prompt":False,"project_root":str(source),
            "state_file":str(leaf/"STATE.json"),"audit_file":str(leaf/"AUDIT.jsonl"),"quad_size":128,"max_sessions":4,
            "request_budget_s":75.,"expected_identity":{"source_sha256":identity["source_sha256"]},
            "blender":{"host":owner.host,"port":owner.port,"timeout_s":70.},"local_refine":local})
    return path


def recover_pngs(report,response,leaf):
    blocks=[b for b in response["content"] if b["type"]=="image"]
    disk={item["role"]:item for item in report["originals_delivery"]["files"]}
    files=[]
    for meta,image in zip(report["images"],blocks,strict=True):
        declared=disk[meta["role"]]
        native=Path(declared["path"])
        need(native.is_file(),"Product original does not resolve")
        bits=b64decode(image["data"],validate=True)
        need(bits==native.read_bytes() and image["mimeType"]=="image/png"
             and pin(native)["sha256"]==meta["sha256"]==declared["sha256"],
             "Ordinary attached image differs from opened original")
        file=leaf/(declared["role"]+".png")
        with file.open("xb") as handle:
            handle.write(bits)
        files.append({"role":declared["role"],"published":pin(native),"original":pin(file),
                      "dimensions":old.r1.read_dimensions(bits)})
    need(len(files)==2,"Registered overview must have full and second view images.")
    return files


def run(leaf,case,product_ident,source,identity):
    packet_path=case_packet(case)
    initial=read(packet_path)
    source_pin=initial["copy"]
    source_path=check(source_pin)
    leaf.mkdir(exist_ok=False,parents=True)
    result={"status":"incomplete","case":case,"product":product_ident,"baseline":pin(packet_path)}
    began=perf_counter_ns()
    owner=None
    try:
        launcher=old.base.load_owner()
        launcher.ASSET_SHAS={source_pin["sha256"]:"facecap-"+case}
        support=launcher.prepare()
        owner=launcher.Owned(leaf/"native",source_pin,support,
                             {"cycle_id":launcher.CYCLE,"status":"available","token":leaf.parent.name})
        old.base.gui_qa(owner,"NO_AUTOSAVE","import bpy\nbpy.context.preferences.filepaths.use_auto_save_temporary_files=False\nprint(bpy.context.scene.frame_current)\n",leaf)
        settings=configure(leaf,owner,source,identity,check(initial["registration"]),leaf/"OWNED_NEUTRAL.npz")
        name=initial["observation"]["object_name"]
        saved_before=old.base.probe(owner,leaf,"BEFORE",name)
        with old.r1.client(leaf/"production",settings,identity) as client:
            catalogue=client.rpc("tools/list",{})["tools"]
            put(leaf/"TOOLS.json",catalogue)
            edit=[x for x in catalogue if x["name"]==old.older.TOOL]
            need(len(catalogue)==7 and len(edit)==1 and OP in str(edit[0]["inputSchema"]["properties"]["op"]),
                 "Expected same-side ordinary tool schema unavailable")
            result["tools"]=len(catalogue)
            slot=old.Slot(leaf,client)
            report,response=slot.ask("ASSESS",OP,pictures="none",detail="summary")
            need(not response["isError"] and report["status"]=="assessed" and report["writes"]==0,
                 "Ordinary evaluation did not return a current read-only native assessment")
            result["summary"]=report
            need(report["measurements"]["reason"]=="same_side_insufficient_visible_boundary"
                 and not report["target_depth_supported"] and not report["execution_authority"],"Sparse support was not handled")
            reference=report["assessment_ref"]
            replay, replay_envelope=slot.ask("ASSESS_EXACT_REF",OP,assessment_ref=reference,
                                            pictures="none",detail="vertical")
            need(not replay_envelope["isError"] and replay["assessment_ref"]==reference
                 and replay["measurements"]==report["measurements"],"Repeat changed same-state evidence")
            stale, error=slot.ask("STALE_REF",OP,assessment_ref=reference.split(":",1)[0]+":"+"0"*64,
                                  pictures="none",detail="summary")
            need(error["isError"] and not stale.get("allow_action"),"Stale point failed to stop")
            if case=="damaged":
                photos,pack=slot.ask("ACTUAL_OVERVIEW",OP,assessment_ref=reference,
                                     pictures="overview",detail="summary")
                need(not pack["isError"] and photos["assessment_ref"]==reference,"Image unbound")
                result["pictures"]=recover_pngs(photos,pack,leaf)
        after=old.base.probe(owner,leaf,"AFTER",name)
        need(after==saved_before and not list((leaf/"delivery").glob("*.blend")),
             "Same-side query changed the untouched posed scene")
        result.update(status="ordinary_read_only_unknown_verified",native_preserved=True)
    except Exception:
        result["exception"]=traceback.format_exc()
    finally:
        if owner is not None:
            try:
                result["closed"]=old.r1.closed_owner(owner)
            except Exception:
                result.update(status="incomplete",cleanup_error=traceback.format_exc())
        result["source_unchanged"]=pin(source_path)==source_pin
        result["wall_ns"]=perf_counter_ns()-began
        put(leaf/"RESULT.json",result)
    return result["status"]


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("generation")
    parser.add_argument("product",type=Path)
    parser.add_argument("cases",nargs="+",choices=AFFECTED+CONTROLS)
    arguments=parser.parse_args()
    manifest=read(arguments.product)
    old.ROOT,old.SESSION=ROOT,SESSION
    checkout=Path(manifest["path"])
    old.set_source(checkout)
    identity=manifest["product"]["identity"]
    need(old.older.verify_product(manifest["product"]["commit"])==manifest["product"],"Product checkout drifted")
    target=ROOT/"ordinary"/arguments.generation
    target.mkdir(exist_ok=False,parents=True)
    product=pin(arguments.product)
    out={name:run(target/name,name,product,checkout,identity) for name in arguments.cases}
    put(target/"RESULT.json",out)
    print(out)
