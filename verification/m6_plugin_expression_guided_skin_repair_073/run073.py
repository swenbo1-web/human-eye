"""Use the ordinary Blender write path for the frozen held-expression geometry case."""
from argparse import ArgumentParser
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns
import traceback


HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EXPRESSION-GUIDED-SKIN-REPAIR-073")
SESSION = "expression-repair-073"
FIXTURE = ROOT/"geometry"/"fixture_001"/"public"
sys.path.insert(0,str(HERE.parent/"m6_plugin_eye_surface_reconstruction_066"))
import run066 as inherited


need, put, pin, read = inherited.need,inherited.put,inherited.pin,inherited.read
CASES = {"smile":"CURRENT.json","healthy":"HEALTHY_CONTROL.json","light":"LIGHT_CONTROL.json"}


def qualified(config):
    return inherited.checked(config)


def visual_seed(public):
    frames = public["cameras"]
    def pose(data):
        rows = data["world_camera"]
        return {"position":[row[3] for row in rows[:3]],"up":[row[1] for row in rows[:3]],
                "back":[row[2] for row in rows[:3]],"target":[0.,0.,0.],"scale":data["scale"],"crop":None}
    front, angle = pose(frames["front"]),pose(frames["oblique"])
    return {"size":frames["front"]["full_resolution"][0],"coarse_current_scene":True,
            "views":{"portrait":front,"front":front,"target_angle":angle}}


def setup(leaf, owner, support, source, runtime, public, method, reference_control):
    permit = read(qualified(public["scope"]))
    donors = read(qualified(permit["references"]))["references"]
    references = {row["member"]:row["file"] for row in donors}
    if reference_control == "missing":
        references = {}
    if reference_control == "wrong_digest":
        name = next(iter(references))
        references[name] = {**references[name],"sha256":"0"*64}
    coarse = {k:public[k] for k in ("object_name","skin_material_slots","frame","units_m","eyes","cameras")}
    coarse.update(arm="rules",visible_seam=True)
    # The scorer's precise reference centre and the private damage array never
    # enter the ordinary service. The box and broad permit are public.
    expression = {"observation":coarse,"box":permit["coarse_bbox_px"],"side":"screen_left","method":method,
                  "direction":permit["authorization"]["direction_world"],"licensed":permit["editable"],
                  "support":permit["support"],"upper_lid_y":permit["hard_protection_rule"]["front_image_y_lt_px"],
                  "radius_mm":permit["ring_mm"][1],"aperture_mm":permit["aperture_mm"],"ring_mm":permit["ring_mm"],
                  "total_mm":permit["amount_mm"],"peak_mm":permit["peak_mm"],
                  "references":[{"name":name,**row} for name,row in references.items()]}
    output = leaf/"delivery"
    output.mkdir()
    native = pin(owner.workspace/"input.blend")
    active = {"workspace":str(ROOT),"session_id":SESSION,"input_blend":native["path"],"input_sha256":native["sha256"],
              "output_root":str(output),"registration":{},"visual":visual_seed(public),"expression_repair":expression,
              "trial_limits":{"strengths":["moderate"],"attempts":1},
              "reopen":{"blender_path":support["blender"]["path"],"blender_sha256":support["blender"]["sha256"]}}
    config = {"schema_version":"1.0","enabled":True,"observe_on_prompt":False,"project_root":str(source),
              "state_file":str(leaf/"STATE.json"),"audit_file":str(leaf/"AUDIT.jsonl"),"quad_size":128,"max_sessions":4,
              "request_budget_s":110.,"expected_identity":{"source_sha256":runtime["source_sha256"]},
              "blender":{"host":owner.host,"port":owner.port,"timeout_s":105.},"local_refine":active}
    path = leaf/"ARMED.json"
    put(path,config)
    return path


def actual_arrays(leaf,owner,subject):
    destination = leaf/"ACTUAL_NATIVE_PREVIEW.npz"
    inherited.base.gui_qa(owner,"READ_ACTUAL_PREVIEW",f"import bpy, numpy as np\n"
        f"obj=bpy.context.scene.objects[{subject!r}].evaluated_get(bpy.context.evaluated_depsgraph_get())\n"
        "mesh=obj.data; mesh.calc_loop_triangles()\n"
        "points=np.empty(len(mesh.vertices)*3,dtype=np.float32); mesh.vertices.foreach_get('co',points)\n"
        "faces=np.empty(len(mesh.loop_triangles)*3,dtype=np.int32); mesh.loop_triangles.foreach_get('vertices',faces)\n"
        "world=np.asarray(obj.matrix_world,dtype=np.float64)\n"
        "points=points.reshape(-1,3).astype(np.float64)@world[:3,:3].T+world[:3,3]\n"
        f"np.savez_compressed({str(destination)!r},world_mm=points*1000*bpy.context.scene.unit_settings.scale_length,faces=faces.reshape(-1,3))\n"
        "print(len(points))\n",leaf)
    return destination


def score(leaf,generation,method,arrays):
    label = generation+"_"+method+"_actual"
    scorer = HERE/"fixture"/"score073.py"
    with (leaf/"INDEPENDENT_SCORE.log").open("xb") as runlog:
        subprocess.run([sys.executable,"-B",str(scorer),label,str(arrays),"--arrays"],
                       stdout=runlog,stderr=subprocess.STDOUT,check=True,timeout=60)
    result = ROOT/"geometry"/"scoring"/label/"SCORED.json"
    return read(result),pin(result)


def drive(leaf,rpc,owner,public,case,method,generation,result,reference_control,external_edit):
    slot = inherited.Slot(leaf,rpc)
    subject = public["object_name"]
    before = inherited.base.probe(owner,leaf,"NATIVE_BEFORE",subject)
    tools = rpc.rpc("tools/list",{})["tools"]
    tool, = [item for item in tools if item["name"]==inherited.older.TOOL]
    properties = tool["inputSchema"]["properties"]
    need(len(tools)==7 and {"diagnose_coarse_eye","diagnose_visible_seam","assess_eye_damage","preview"}
         <= set(properties["op"]["enum"]) and properties["strength"]["enum"]==["moderate"],
         "Actual ordinary geometry entry missing the trusted setup")
    put(leaf/"TOOLS.json",tools)
    resolved,envelope = slot.ask("DISCOVER_CURRENT","diagnose_coarse_eye",pictures="overview" if case=="smile" else "none")
    need(not envelope["isError"] and resolved["writes"]==0,"Ordinary localization failed")
    result["discovery"] = resolved
    if resolved["status"] != "source_identified":
        result["status"] = "kept_no_native_source"
        return
    request = resolved["next_read"]
    observed = rpc.call(request["tool"],request["arguments"])
    put(leaf/"REAL_NATIVE_SOURCE.json",observed)
    action = observed["next_actions"]["bind_reconstruct_eye"]
    need(observed["region_ref"]["source_triangle_indices"]==[resolved["source_triangle"]],"Bound region differs from local source")
    body = {k:v for k,v in action["arguments"].items() if k not in {"op","session_id"}}
    bound,reply = slot.ask("BIND","bind",**body)
    need(not reply["isError"] and bound["status"]=="bound","Ordinary reconstruct binding failed")
    result["bound"] = {k:bound[k] for k in ("scope_ref","source_triangle","source_vertices","strength_caps_mm")}
    scope = bound["scope_ref"]
    if external_edit:
        inherited.base.gui_qa(owner,"EXTERNAL_SUBJECT_EDIT",f"import bpy\no=bpy.context.scene.objects[{subject!r}]\n"
                              "o.data.vertices[0].co.z += 0.0001\no.data.update()\nbpy.context.view_layer.update()\nprint('external')\n",leaf)
    measured,reply = slot.ask("ASSESS_CURRENT","assess_eye_damage",scope_ref=scope,strength="moderate")
    result["assessed"] = measured
    if external_edit or reference_control=="wrong_digest":
        need(reply["isError"] and not list((leaf/"delivery").glob("*.blend")),"Changed native state or wrong donor accepted")
        result["status"] = "rejected_external_or_reference_change"
        return
    need(not reply["isError"] and measured["writes"]==0,"Ordinary local pre-stroke assessment failed")
    if case != "smile" and measured["draft_eligibility"]=="proposal_only":
        result.update(status="healthy_false_proposal_no_write",baseline_held=True)
        return
    preview,wire = slot.ask("ACTUAL_TRIAL","preview",scope_ref=scope,edit="reconstruct_eye",strength="moderate")
    result["preview"] = preview
    if wire["isError"] or preview.get("status") != "previewed":
        need(inherited.base.probe(owner,leaf,"RESTORED_AFTER_REFUSAL",subject)==before
             and not list((leaf/"delivery").glob("*.blend")),"Native refusal failed to preserve the original")
        result.update(status="held_native_refusal",baseline_held=True)
        return
    draft = preview["preview_ref"]
    checked = False
    try:
        actual = actual_arrays(leaf,owner,subject)
        observation = inherited.base.probe(owner,leaf,"NATIVE_COMPUTED_PREVIEW",subject)
        result["actual_native"] = pin(actual)
        analysis,result["independent_score"] = score(leaf,generation,method,actual)
        review, response = slot.ask("ACTUAL_REVIEW","review",preview_ref=draft)
        need(not response["isError"] and review["preview_ref"]==draft,"Ordinary review did not see exact trial")
        result["review"] = review
        if review["checks"]["status"]=="pass":
            result["pictures"] = slot.views(preview,"complete") | slot.views(preview,"closeup")
        if not analysis["geometry_score_can_keep"] or review["checks"]["status"]!="pass":
            result["status"] = "actual_trial_rejected"
            return
        frozen, response = slot.ask("REVIEW_AFTER_PICTURES","review",preview_ref=draft)
        need(not response["isError"] and frozen["checks"]["status"]=="pass","Reviewed pictures and candidate geometry differ")
        delivery, response = slot.ask("SAVE_SELECTED","commit",
            **inherited.base.commit_request(preview,frozen,"accepted-expression-073-"+method.replace("_","-")))
        need(not response["isError"] and delivery["status"]=="saved","Qualified ordinary draft was not saved")
        result.update(status="saved",save=delivery,delivery=pin(Path(delivery["path"])),
                      live_native=observation,baseline_native=before)
        checked = True
    finally:
        if not checked:
            restored,reply = slot.ask("RESTORE_ORIGINAL","revert",preview_ref=draft)
            need(not reply["isError"] and restored["base_evaluated_geometry_exact"]
                 and inherited.base.probe(owner,leaf,"NATIVE_RESTORED",subject)==before,
                 "Actual unqualified stroke was not exactly withdrawn")
            result.update(revert=restored,baseline_held=True)


def launch(generation,candidate,case,method,reference_control,external_edit):
    began = perf_counter_ns()
    inherited.ROOT,inherited.SESSION = ROOT,SESSION
    product = read(candidate)
    source, runtime = Path(product["path"]),product["product"]["identity"]
    inherited.set_source(source)
    need(inherited.older.verify_product(product["product"]["commit"])==product["product"],"The fixed product changed")
    public_path = FIXTURE/CASES[case]
    public = read(public_path)
    source_asset = qualified(public["asset"])
    leaf = ROOT/"ordinary_geometry"/generation/case/method
    leaf.mkdir(parents=True,exist_ok=False)
    result = {"status":"incomplete","case":case,"method":method,"reference_control":reference_control,
              "external_edit":external_edit,"candidate":pin(candidate),"approved":pin(public_path)}
    owner = config = None
    try:
        launcher = inherited.base.load_owner()
        launcher.ASSET_SHAS = {public["asset"]["sha256"]:case}
        host = launcher.prepare()
        owner = launcher.Owned(leaf/"native",public["asset"],host,{"cycle_id":ROOT.name,"status":"available","token":generation})
        inherited.base.gui_qa(owner,"ADMISSION","import bpy\nbpy.context.preferences.filepaths.use_auto_save_temporary_files=False\nprint(bpy.context.scene.frame_current)\n",leaf)
        config = setup(leaf,owner,host,source,runtime,public,method,reference_control)
        with inherited.r1.client(leaf/"production",config,runtime) as rpc:
            drive(leaf,rpc,owner,public,case,method,generation,result,reference_control,external_edit)
    except Exception:
        result.update(exception=traceback.format_exc(),status="driver_failure")
    finally:
        if owner is not None:
            result["closed"] = inherited.r1.closed_owner(owner)
        if result["status"] == "saved":
            try:
                result["reopened"] = inherited.reopened(leaf,config,runtime,public,result,owner)
                result["status"] = "saved_verified"
            except Exception:
                result.update(status="saved_unverified",reopen_error=traceback.format_exc())
        result["source_unchanged"] = pin(source_asset)==public["asset"]
        result["wall_ns"] = perf_counter_ns()-began
        put(leaf/"RESULT.json",result)
    print(method,case,result["status"],result["wall_ns"]/1e9,flush=True)
    return result


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("generation")
    parser.add_argument("candidate",type=Path)
    parser.add_argument("case",choices=tuple(CASES))
    parser.add_argument("method",choices=("local_geometry","expression_modes"))
    parser.add_argument("--reference-control",choices=("normal","missing","wrong_digest"),default="normal")
    parser.add_argument("--external-edit",action="store_true")
    args = parser.parse_args()
    result = launch(args.generation,args.candidate,args.case,args.method,args.reference_control,args.external_edit)
    raise SystemExit(int(result["status"]=="driver_failure"))
