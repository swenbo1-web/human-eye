"""Validate 077 selections through the original Blender add-on and production stdio."""
from argparse import ArgumentParser
from pathlib import Path
import sys
from time import perf_counter_ns
import traceback


HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m6_plugin_same_side_surface_transfer_076"))
import run076 as prior
from positive076 import ROOT as PAST, pin, put, read


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-MODEL-GUIDED-REFERENCE-077")
GALLERY = ROOT/"gallery"/"GALLERY.json"
TOOL = "human_eye_local_refine"
host = prior.host
PRESERVE = ["lower_lid","contralateral_eye","other_skin"]


def settings(leaf, product, owner, case, lane, source):
    scenario = (PAST/"p/c02/continuous/ARMED.json" if case=="artec" else
                PAST/"consumer/wind/app_pre_001/ARMED.json")
    recipe = read(scenario)
    local = recipe["local_refine"]
    output = leaf/"delivery"
    output.mkdir()
    local.update(workspace=str(ROOT),input_blend=str(owner.workspace/"input.blend"),
                 output_root=str(output),registration={},
                 guided_reference={"manifest":pin(GALLERY),"case":case,"allow_selection":lane=="B"})
    if case=="artec":
        local["visual"]["neutral_studio"] = True
        copied = ROOT/"fixture"/"HISTORY_WORLD.npz"
        item = local["expression_repair"]["references"][0]
        assert {**pin(copied),"path":item["path"]}=={k:item[k] for k in ("path","sha256","bytes")}
        item["path"] = str(copied)
    config = {**recipe,"project_root":str(source),"state_file":str(leaf/"STATE.json"),
              "audit_file":str(leaf/"AUDIT.jsonl"),"blender":{**recipe["blender"],"host":owner.host,"port":owner.port},
              "expected_identity":{"source_sha256":product["source_sha256"]},"local_refine":local}
    put(leaf/"ARMED.json",config)
    return leaf/"ARMED.json",local["session_id"]


def call(rpc, leaf, label, tool=TOOL, *, expect_error=False, **args):
    start = perf_counter_ns()
    wire = rpc.rpc("tools/call",{"name":tool,"arguments":args})
    parts = wire["content"]
    value = wire.get("structuredContent") or __import__("json").loads(parts[0]["text"])
    images = [p for p in parts if p["type"]=="image"]
    put(leaf/(label+".json"),{"request":args,"tool":tool,"value":value,"image_count":len(images),
                             "is_error":wire.get("isError",False),"wall_ns":perf_counter_ns()-start})
    assert wire.get("isError",False)==expect_error,value
    return value


def gallery(rpc, leaf, session):
    value = call(rpc,leaf,"GALLERY",session_id=session,op="reference_gallery")
    assert value["status"]=="gallery_ready"
    views = {(row["source"],row["role"]):row["image_ref"] for row in value["images"]}
    keys = [views[src,"front"] for src in ("current","historical")]
    delivered = call(rpc,leaf,"GALLERY_ORIGINALS",session_id=session,op="reference_gallery",image_refs=keys)
    assert [row["image_ref"] for row in delivered["images"]]==keys
    assert delivered["image_bytes"] > 0
    return views


def geometry_trial(leaf, owner, rpc, session, found, inputs, stale_only):
    source_action = found["next_read"]
    value = call(rpc,leaf,"NORMAL_REGION",source_action["tool"],**source_action["arguments"])
    bind = value["next_actions"]["bind_reconstruct_eye"]["arguments"]
    bound = call(rpc,leaf,"ACTUAL_BIND",**bind)
    scope = bound["scope_ref"]
    assess = call(rpc,leaf,"ASSESS",session_id=session,op="assess_eye_damage",scope_ref=scope,strength="moderate")
    field = assess["surface_estimate"]["same_side_history"]
    assert field["status"]=="proposed",field
    draft = call(rpc,leaf,"PREVIEW",session_id=session,op="preview",scope_ref=scope,edit="reconstruct_eye",strength="moderate")
    assert draft["status"]=="previewed",draft
    preview = draft["preview_ref"]
    try:
        if stale_only:
            expired = call(rpc,leaf,"ACTUAL_PRIOR_IMAGE_EXPIRED",session_id=session,
                           op="reference_gallery",expect_error=True)
            assert "guided_reference_original_image_expired_after_geometry_change" in str(expired),expired
            return {"actual_original_ref_expired_after_live_preview":True}
        actual = prior.retained.actual_arrays(leaf,owner,inputs["object_name"])
        score = prior.score(leaf,inputs,actual,bound["source_vertices"])
        pictures = call(rpc,leaf,"NEUTRAL_REVIEW",session_id=session,op="view_preview",preview_ref=preview,view_set="decision")
        assert pictures["status"]=="preview_view" and len(pictures["images"]) >= 4
        assert pictures["originals_delivery"]
        report = call(rpc,leaf,"REVIEW",session_id=session,op="review",preview_ref=preview)
        assert report["checks"]["status"]=="pass"
    finally:
        reverted = call(rpc,leaf,"REVERT",session_id=session,op="revert",preview_ref=preview)
        assert reverted["base_evaluated_geometry_exact"]
    return {"reference_evidence":field,"score":score,"images":pictures["images"],
            "originals_delivery":pictures["originals_delivery"],"reverted":True}


def cycle(generation, product_path, case, arm, controls_only=False, stale_only=False):
    start = perf_counter_ns()
    packet = read(product_path)
    runtime, source = packet["product"]["identity"],Path(packet["path"])
    host.ROOT = prior.retained.ROOT = ROOT
    host.set_source(source)
    assert host.older.verify_product(packet["product"]["commit"])==packet["product"]
    case_data = read(GALLERY)["cases"][case]["sources"]
    original = case_data["current"]["source"]
    owner = None
    leaf = ROOT/"preflight"/generation/(case+"_"+arm)
    leaf.mkdir(parents=True,exist_ok=False)
    result = {"status":"started","case":case,"arm":arm,"product":pin(product_path),"current":original}
    try:
        launcher = host.base.load_owner()
        launcher.ASSET_SHAS = {original["sha256"]:"guided-reference-"+case}
        support = launcher.prepare()
        owner = launcher.Owned(leaf/"native",original,support,
                               {"cycle_id":ROOT.name,"status":"available","token":generation})
        subject = case_data["current"]["object_name"]
        host.base.gui_qa(owner,"SCENE_ADMISSION",f"""import bpy
bpy.context.preferences.filepaths.use_auto_save_temporary_files=False
obj=bpy.context.scene.objects[{subject!r}]
if obj.mode == 'SCULPT' and bpy.context.view_layer.objects.active == obj:
    bpy.ops.object.mode_set(mode='OBJECT')
bpy.context.view_layer.update()
print(obj.mode)
""",leaf)
        config, session = settings(leaf,runtime,owner,case,arm,source)
        before = host.base.probe(owner,leaf,"SOURCE_BEFORE",subject)
        with host.r1.client(leaf/"stdio",config,runtime) as rpc:
            listing=rpc.rpc("tools/list",{})["tools"]
            put(leaf/"TOOLS.json",listing)
            schema=next(row for row in listing if row["name"]==TOOL)["inputSchema"]["properties"]["op"]["enum"]
            assert len(listing)==7 and "reference_gallery" in schema and ("compare_reference" in schema)==(arm=="B")
            views = gallery(rpc,leaf,session)
            if case=="artec":
                pixel = [996,571]
            else:
                pixel = [917,839]
            if arm=="A":
                if case=="artec" and not controls_only:
                    found = call(rpc,leaf,"LEGACY_LOCATE",session_id=session,op="diagnose_coarse_eye")
                    result["trial"] = geometry_trial(leaf,owner,rpc,session,found,read(PAST/"artec_input/INPUT.json"),stale_only)
                elif case=="wind":
                    value = call(rpc,leaf,"LEGACY_REVIEW",session_id=session,op="measure_same_side_surface")
                    assert value["transfer_status"]=="unknown"
            else:
                def selection(label, donor, *, target=None, feature="horizontal_relief", expect_error=False):
                    t = {"image_ref":views["current","front"],"pixel":pixel if target is None else target}
                    ref = {"image_ref":views[donor[0],"front"],"pixel":donor[1]}
                    return call(rpc,leaf,label,session_id=session,op="compare_reference",target=t,
                                reference=ref,feature=feature,preserve=PRESERVE,expect_error=expect_error)
                valid = selection("SAME_POSE_HISTORICAL" if case=="artec" else "ARCHIVED_TOPOLOGY",("historical",pixel))
                result["selection"] = valid
                if case=="artec":
                    assert valid["transfer"]=="supported",valid
                    same = selection("SAME_POINT_CURRENT",("current",pixel))
                    assert same["transfer"]=="unchanged",same
                    other = selection("OPPOSITE_WITHOUT_PROOF",("current",[1440-pixel[0],pixel[1]]))
                    assert other["transfer"]=="unknown",other
                    failed = call(rpc,leaf,"EXPIRED_REF",session_id=session,op="compare_reference",
                                  target={"image_ref":views["current","front"],"pixel":pixel},
                                  reference={"image_ref":"reference-image:"+"0"*64,"pixel":pixel},
                                  feature="horizontal_relief",preserve=PRESERVE,expect_error=True)
                    assert "read_exact_original_images_first" in str(failed)
                    protected = selection("TARGET_ON_PROTECTED",("historical",pixel),target=[420,470])
                    assert protected["transfer"]=="unknown"
                    xyz = valid["target"]["world"]
                    host.base.gui_qa(owner,"REAL_FRONT_OCCLUDER",f"""import bpy
loc={xyz!r}
bpy.ops.mesh.primitive_cube_add(size=.002,location=(loc[0],loc[1],loc[2]+.008))
bpy.context.object.name = 'Private sparse foreground control'
print(bpy.context.object.name)
""",leaf)
                    try:
                        seen = selection("OCCLUDED_SELECTED_TARGET",("historical",pixel))
                        assert seen["target"]["reason"]=="other_object_is_first_in_view" and seen["transfer"]=="unknown",seen
                    finally:
                        host.base.gui_qa(owner,"REMOVE_CONTROL_FOREGROUND","""import bpy
o=bpy.data.objects['Private sparse foreground control']
bpy.data.objects.remove(o,do_unlink=True)
print('removed owned control')
""",leaf)
                    valid = selection("HISTORICAL_RESELECTED",("historical",pixel))
                    assert valid["transfer"]=="supported"
                    if not controls_only:
                        found = call(rpc,leaf,"SELECTED_LOCATE",**valid["next_actions"]["locate"]["arguments"])
                        assert found["guided_reference_relation_ref"]==valid["relation_ref"]
                        assert found["source_triangle"]==valid["target"]["triangle"]
                        result["trial"] = geometry_trial(leaf,owner,rpc,session,found,read(PAST/"artec_input/INPUT.json"),False)
                        assert result["trial"]["reference_evidence"]["guided_reference_relation_ref"]==valid["relation_ref"]
                else:
                    assert valid["transfer"]=="unknown" and not valid["geometry_edit_authorized"],valid
                    result["vertical"] = selection("CHEEKWARD_HISTORY_UNKNOWN",("historical",pixel),feature="cheekward_slope")
                    assert result["vertical"]["transfer"]=="unknown"
                    wrong = selection("ACTUAL_WRONG_MATERIAL",("historical",pixel),target=[917,818])
                    result["wrong_material"] = wrong
                    assert wrong["target"]["reason"]=="first_hit_not_registered_skin",wrong
            after = host.base.probe(owner,leaf,"SOURCE_AFTER",subject)
            assert before==after
            if stale_only:
                restored = call(rpc,leaf,"ACTUAL_ORIGINAL_GALLERY_RESTORED",session_id=session,op="reference_gallery")
                assert restored["status"]=="gallery_ready"
        result["status"] = "passed"
    except Exception:
        result.update(status="failed",error=traceback.format_exc())
    finally:
        if owner is not None:
            result["closed"]=host.r1.closed_owner(owner)
        result["source_unchanged"]=pin(original["path"])==original
        result["wall_ns"]=perf_counter_ns()-start
        put(leaf/"RESULT.json",result)
    print(case,arm,result["status"],result["wall_ns"]/1e9,flush=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("product",type=Path)
    cli.add_argument("case",choices=("artec","wind"))
    cli.add_argument("arm",choices=("A","B"))
    cli.add_argument("--controls-only",action="store_true")
    cli.add_argument("--stale-only",action="store_true")
    args = cli.parse_args()
    if args.stale_only and (args.case,args.arm,args.controls_only)!=("artec","A",False):
        cli.error("A live stale-image control uses Artec A with its normal brush.")
    cycle(args.generation,args.product,args.case,args.arm,args.controls_only,args.stale_only)
