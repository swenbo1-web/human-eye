"""Real owned Blender and ordinary seven-tool stdio for the rough-eye reader."""
from argparse import ArgumentParser
from base64 import b64decode
from pathlib import Path
import sys
from time import perf_counter_ns
import traceback


HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071")
SESSION = "coarse-eye-071"
CONTRACT = "5e85315f0fc2e8dd3e106b892c6e843cd355f9c8:docs/M6_PLUGIN_COARSE_EYE_CAUSE_071_TASK.md"
sys.path.insert(0, str(HERE.parent / "m6_plugin_eye_surface_reconstruction_066"))
import run066 as old
from fixture066 import need, pin, put, read


def configure(leaf, owner, support, source, identity, lane):
    old.ROOT,old.SESSION = ROOT,SESSION
    subject = pin(owner.workspace/"input.blend")
    output = leaf/"delivery"
    output.mkdir()
    active = {"workspace":str(leaf),"session_id":SESSION,"input_blend":subject["path"],"input_sha256":subject["sha256"],
              "output_root":str(output),"registration":{},"coarse_eye":lane["registration"]}
    config = {"schema_version":"1.0","enabled":True,"observe_on_prompt":False,"project_root":str(source),
              "state_file":str(leaf/"STATE.json"),"audit_file":str(leaf/"AUDIT.jsonl"),"quad_size":128,"max_sessions":4,
              "request_budget_s":75.,"expected_identity":{"source_sha256":identity["source_sha256"]},
              "blender":{"host":owner.host,"port":owner.port,"timeout_s":68.},"local_refine":active}
    path=leaf/"ARMED.json"
    put(path,config)
    return path


def _frames(leaf, label, packet, envelope, resolution):
    original = {row["role"]:row for row in packet["originals_delivery"]["files"]}
    records = {}
    PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
    for frame, block in zip(packet["images"],envelope["content"][1:],strict=True):
        role = frame["role"]
        raw = b64decode(block["data"],validate=True)
        need(block["type"]=="image" and block["mimeType"]=="image/png" and raw.startswith(PNG_SIGNATURE),
             "ordinary client got something other than an original PNG")
        path = leaf/(label+"_"+role+".png")
        with path.open("xb") as stream:
            stream.write(raw)
        proof = pin(path)
        need(proof["sha256"]==frame["sha256"]==pin(Path(original[role]["path"]))["sha256"]
             and old.r1.read_dimensions(raw)==[frame["width"],frame["height"]]==resolution,
             "actual PNG, displayed scene or on-disk original changed")
        records[role] = {"ordinary_receipt": frame,"source_link":original[role],"saved_receipt_bytes":proof}
    need(set(records)=={"portrait","target_angle"},"missing requested full-face or oblique PNG")
    return records


def ask(slot, label, **arguments):
    body, envelope = slot.ask(label,"diagnose_coarse_eye",**arguments)
    need(not envelope["isError"] and body["status"]=="examined" and body["writes"]==0,
         "ordinary read-only response could not be used")
    need(len(body["candidates"])<=3,"ordinary read returned more than three candidate places")
    return body,envelope


def drive(lane, leaf, owner, client, result, *, media=True, check_appearance=False):
    body = client.rpc("tools/list",{})["tools"]
    tool, = [tool for tool in body if tool["name"]==old.older.TOOL]
    need(len(body)==7 and tool["inputSchema"]["properties"]["op"]=={"const":"diagnose_coarse_eye"},
         "ordinary read-only seven-tool schema unverified")
    put(leaf/"TOOLS.json",body)
    subject = lane["registration"]["object_name"]
    resolution = lane["registration"]["cameras"]["front"]["full_resolution"]
    before = old.base.probe(owner,leaf,"SUBJECT_BEFORE",subject)
    slot = old.Slot(leaf,client)
    packet,_ = ask(slot,"DIAGNOSE")
    result["diagnosis"] = packet
    if check_appearance:
        need(packet["candidates"], "Material-generation control requires a candidate")
        slot_index = packet["candidates"][0]["material_slot"]
        prefix = f"import bpy\n_mat=bpy.context.scene.objects[{subject!r}].material_slots[{slot_index}].material\n"
        old.base.gui_qa(owner,"EDIT_PRIVATE_MATERIAL",prefix+
            "_mat['_qa_original_diffuse'] = list(_mat.diffuse_color)\n"
            "_mat.diffuse_color = (0.19, 0.31, 0.57, 1.0)\nprint(list(_mat.diffuse_color))\n",leaf)
        try:
            body, error = slot.ask("STALE_MATERIAL_REFERENCE","diagnose_coarse_eye",pictures="detail",
                                   observation_ref=packet["observation_ref"],candidate_index=1)
            result["material_reference_expired"] = bool(error["isError"])
        finally:
            old.base.gui_qa(owner,"RESTORE_PRIVATE_MATERIAL",prefix+
                "_mat.diffuse_color = list(_mat['_qa_original_diffuse'])\ndel _mat['_qa_original_diffuse']\n"
                "print(list(_mat.diffuse_color))\n",leaf)
        need(result["material_reference_expired"],"Ordinary detail accepted an expired appearance")
        restored,_ = ask(slot,"RESTORED_MATERIAL_REFERENCE")
        need(restored["observation_ref"]==packet["observation_ref"],"Original material generation did not return")
    if media:
        wide,envelope = ask(slot,"ORIGINAL_OVERVIEW",pictures="overview")
        need(packet["observation_ref"]==wide["observation_ref"],"overview does not belong to this native diagnosis")
        result["originals"] = _frames(leaf,"overview",wide,envelope,resolution)
    if packet["candidates"]:
        candidate=packet["candidates"][0]
        hint=candidate["next_read"]
        detail=client.call(hint["tool"],hint["arguments"])
        put(leaf/"FIRST_NATIVE_FACE.json",detail)
        need(detail["region_ref"]["source_triangle_indices"]==[candidate["source_triangle"]],
             "offered detailed read does not return the same current native triangle")
        result["native_followup"] = {"skin_triangle":candidate["source_triangle"],"region_id":detail["region_ref"]["region_id"]}
        if media:
            close,envelope = ask(slot,"ORIGINAL_CLOSE",pictures="detail",observation_ref=packet["observation_ref"],candidate_index=1)
            need(packet["observation_ref"]==close["observation_ref"],"close view belongs to another diagnosis")
            result["closeup"] = _frames(leaf,"close",close,envelope,resolution)
            _, expired = slot.ask("REJECT_EXPIRED_CLOSE","diagnose_coarse_eye",pictures="detail",
                                  observation_ref="coarse-eye:"+"0"*64,candidate_index=1)
            need(expired["isError"],"a stale diagnosis could publish photos")
    _, noedit = slot.ask("REJECT_SHADING_COMMIT","commit",preview_ref="coarse-no-write",review_ref="coarse-no-write",
                        delivery="save_copy_and_reopen",operation_id="coarse-no-write")
    need(noedit["isError"],"read-only session gained edit authority")
    after=old.base.probe(owner,leaf,"SUBJECT_AFTER",subject)
    need(before==after,"read-only investigation changed the actual source")
    result.update(status="ordinary_verified",no_scene_write=True)


def lane(value, arm, weights=None):
    data = read(value)
    registration = {name:data[name] for name in ("object_name","skin_material_slots","frame","units_m","eyes","cameras")}
    registration["arm"] = arm
    if weights is not None:
        registration["weights"] = read(weights)
    return {"asset":data["asset"],"registration":registration,"public":pin(value)}


def launch(generation, case, runtime, public, arm, weights=None, *, media=True, check_appearance=False):
    start=perf_counter_ns()
    product=read(runtime)
    old.ROOT,old.SESSION = ROOT,SESSION
    source=Path(product["path"])
    old.set_source(source)
    need(old.older.verify_product(product["product"]["commit"])==product["product"],"fixed ordinary product changed")
    licensed=lane(public,arm,weights)
    asset=old.checked(licensed["asset"])
    leaf=ROOT/"ordinary"/generation/case
    leaf.mkdir(parents=True,exist_ok=False)
    owner=None
    result={"status":"started","case":case,"arm":arm,"approved":licensed["public"],"asset":pin(asset),"runtime":pin(runtime),
            "weights":pin(weights) if weights else None}
    try:
        gui=old.base.load_owner()
        gui.ASSET_SHAS={licensed["asset"]["sha256"]:case}
        support=gui.prepare()
        owner=gui.Owned(leaf/"native",licensed["asset"],support,{"cycle_id":ROOT.name,"status":"available",
                        "token":generation+"-"+case})
        subject=licensed["registration"]["object_name"]
        old.base.gui_qa(owner,"ADMISSION",f"import bpy\n_obj=bpy.context.scene.objects[{subject!r}]\n"
            "if _obj.mode != 'OBJECT':\n assert _obj == bpy.context.view_layer.objects.active\n bpy.ops.object.mode_set(mode='OBJECT')\n"
            "bpy.context.preferences.filepaths.use_auto_save_temporary_files=False\nprint(_obj.type)\n",leaf)
        conf=configure(leaf,owner,support,source,product["product"]["identity"],licensed)
        with old.r1.client(leaf/"production",conf,product["product"]["identity"]) as client:
            drive(licensed,leaf,owner,client,result,media=media,check_appearance=check_appearance)
    except Exception:
        result.update(status="driver_failure",exception=traceback.format_exc())
    finally:
        if owner is not None:
            result["native_shutdown"]=old.r1.closed_owner(owner)
        result["wall_ns"]=perf_counter_ns()-start
        result["original_asset_unchanged"]=pin(asset)==licensed["asset"]
        put(leaf/"RESULT.json",result)
    print(case,arm,result["status"],result["wall_ns"]/1e9,flush=True)
    return result


if __name__ == "__main__":
    cli=ArgumentParser(description=__doc__)
    parsers=cli.add_subparsers(dest="op",required=True)
    export=parsers.add_parser("export")
    export.add_argument("commit")
    export.add_argument("destination",type=Path)
    run=parsers.add_parser("run")
    run.add_argument("generation")
    run.add_argument("case")
    run.add_argument("runtime",type=Path)
    run.add_argument("public",type=Path)
    run.add_argument("--arm",choices=("rules","learned"),default="rules")
    run.add_argument("--weights",type=Path)
    run.add_argument("--no-media",action="store_true")
    run.add_argument("--check-appearance",action="store_true")
    args=cli.parse_args()
    if args.op=="export":
        print(old.export_product(args.commit,args.destination))
    else:
        launch(args.generation,args.case,args.runtime,args.public,args.arm,args.weights,
               media=not args.no_media,check_appearance=args.check_appearance)
