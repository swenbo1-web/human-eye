"""Find the first live 074 source admission limit without asking for a draft."""
from argparse import ArgumentParser
from pathlib import Path
import sys
from time import perf_counter_ns
import traceback

from driver075 import HERE,ROOT,need,pin,put,read
from score075 import DATASET, checked

sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_eye_surface_reconstruction_066"))
import run066 as old

WORKSPACE=ROOT/"old_geometry_route"
SESSION="skin-source-capacity-075"
PRODUCT=ROOT.parents[1]/"M6-PLUGIN-CONTINUOUS-SURFACE-STROKE-074/product_geometry_005/PRODUCT.json"


def run(authority,generation):
    check=ROOT/"scored"/authority/"RESULTS.json"
    try:
        proof=pin(check)
    except FileNotFoundError:
        raise ValueError("Run the independent forecast scoring before the source-cap probe")
    product=read(PRODUCT)
    source=Path(product["path"])
    old.ROOT,old.SESSION=WORKSPACE,SESSION
    old.set_source(source)
    identity=product["product"]["identity"]
    need(old.older.verify_product(product["product"]["commit"])==product["product"],"Old 074 source changed")
    packet=read(ROOT/"runner_input"/DATASET/"artec/wide/PACKET.json")
    origins=read(checked(packet["registration"]))
    initial=packet["copy"]
    disk=checked(initial)
    leaf=WORKSPACE/generation
    leaf.mkdir(exist_ok=False,parents=True)
    result={"status":"incomplete","product":pin(PRODUCT),"source":initial,"score_finished_before_probe":proof}
    owner=None
    started=perf_counter_ns()
    try:
        launcher=old.base.load_owner()
        launcher.ASSET_SHAS={initial["sha256"]:"artec"}
        support=launcher.prepare()
        owner=launcher.Owned(leaf/"native",initial,support,{"cycle_id":launcher.CYCLE,"status":"available","token":generation})
        old.base.gui_qa(owner,"CONTROL","import bpy\nbpy.context.preferences.filepaths.use_auto_save_temporary_files=False\nprint(len(bpy.context.scene.objects))\n",leaf)
        live=pin(owner.workspace/"input.blend")
        output=leaf/"delivery"
        output.mkdir()
        local={"workspace":str(leaf),"session_id":SESSION,"input_blend":live["path"],"input_sha256":live["sha256"],
               "output_root":str(output),"registration":{},"coarse_eye":origins["observation"]}
        config={"schema_version":"1.0","enabled":True,"observe_on_prompt":False,"project_root":str(source),
                "state_file":str(leaf/"STATE.json"),"audit_file":str(leaf/"AUDIT.jsonl"),"quad_size":128,"max_sessions":4,
                "request_budget_s":75.,"expected_identity":{"source_sha256":identity["source_sha256"]},
                "blender":{"host":owner.host,"port":owner.port,"timeout_s":68.},"local_refine":local}
        args=leaf/"ARMED.json"
        put(args,config)
        before=old.base.probe(owner,leaf,"BEFORE",packet["subject"])
        record=old.base.gui_qa(owner,"SOURCE_LOOPS",f"import bpy\no=bpy.context.scene.objects[{packet['subject']!r}]\n"
                                "m=o.evaluated_get(bpy.context.evaluated_depsgraph_get()).data\nm.calc_loop_triangles()\n"
                                "print(len(m.vertices),len(m.loop_triangles),len(m.loops))\n",leaf)
        result["actual_native_loop_count"]=record.strip()
        with old.r1.client(leaf/"production",args,identity) as client:
            tools=client.rpc("tools/list",{})["tools"]
            put(leaf/"TOOLS.json",tools)
            need(len(tools)==7 and old.older.TOOL in (item["name"] for item in tools),"Ordinary tool visibility changed")
            slot=old.Slot(leaf,client)
            reason,envelope=slot.ask("OLD_SOURCE_READ","diagnose_coarse_eye",pictures="none")
            result["ordinary_read"]={"transported_reply":reason,"is_error":envelope["isError"],"writes":0}
            message=(leaf/"OLD_SOURCE_READ.json").read_text(encoding="utf8")
            result["specific_loop_guard_reported"]="coarse_eye_source_mesh_budget_exceeded" in message
        after=old.base.probe(owner,leaf,"AFTER",packet["subject"])
        result["all_coordinates_identical"]=before==after
        result["no_draft_file"]=not any(output.glob("*.blend"))
        need(result["all_coordinates_identical"] and result["no_draft_file"],"Read-only source gate preserved no state")
        if result["specific_loop_guard_reported"]:
            result["status"]="old_source_limit_confirmed"
        else:
            result["status"]="old_source_limit_not_returned_verbatim"
    except Exception:
        result["exception"]=traceback.format_exc()
    finally:
        if owner:
            try:
                result["closed"]=old.r1.closed_owner(owner)
            except Exception:
                result["cleanup_failure"]=traceback.format_exc()
        result["source_unchanged"]=pin(disk)==initial
        result["wall_ns"]=perf_counter_ns()-started
        put(leaf/"RESULT.json",result)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("scoring_generation")
    p.add_argument("generation")
    args=p.parse_args()
    run(args.scoring_generation,args.generation)
