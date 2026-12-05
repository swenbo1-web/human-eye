"""Run the original and repaired ordinary Blender production stdio paths."""
from argparse import ArgumentParser
from copy import deepcopy
from pathlib import Path
from shutil import copyfile
import json
import sys
from time import perf_counter_ns
import traceback


HERE = Path(__file__).resolve().parent
VERIFY = HERE.parents[1]
sys.path.insert(0,str(VERIFY/"m6_plugin_model_guided_reference_077"))
import preflight077 as prior


host, TOOL = prior.host, prior.TOOL
pin, put, read = prior.pin, prior.put, prior.read
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-BOUND-REFERENCE-TO-PREVIEW-078")
OLD_ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-MODEL-GUIDED-REFERENCE-077")
GALLERY_077 = OLD_ROOT/"gallery/GALLERY.json"
GALLERY = ROOT/"fixture/GALLERY.json"
REFERENCE = prior.PAST/"artec_input/HISTORY_WORLD.npz"
REPLAY_077 = OLD_ROOT/"consumer/app_formal_001/artec_B/service_wire/19548/IN.jsonl"
OLD_PRODUCT = "6d72a6fbdc46857e3552124027ffdffcee10ca50"


def ensure(okay, reason):
    if not okay:
        raise AssertionError(reason)


def stage(path, destination):
    source = pin(path)
    if not destination.exists():
        copyfile(path,destination)
    stored = pin(destination)
    ensure((stored["sha256"],stored["bytes"])==(source["sha256"],source["bytes"]),
           f"Private input {destination.name} differs from its source")
    return {"original":source,"local_copy":stored}


def prepare():
    (ROOT/"fixture").mkdir(parents=True,exist_ok=True)
    inputs = [stage(GALLERY_077,GALLERY),stage(REFERENCE,ROOT/"fixture/HISTORY_WORLD.npz")]
    if not (ROOT/"fixture/COPY_PROOF.json").exists():
        put(ROOT/"fixture/COPY_PROOF.json",{"byte_identical":inputs})
    product = ROOT/"product_077/PRODUCT.json"
    if not product.exists():
        sys.path.insert(0,str(VERIFY/"m6_plugin_eye_surface_reconstruction_066"))
        from run066 import export_product
        export_product(OLD_PRODUCT,product.parent)
    ensure(read(product)["product"]["commit"]==OLD_PRODUCT,"Wrong 077 comparison product")
    print(product,flush=True)
    return product


def original_requests(leaf):
    with REPLAY_077.open(encoding="utf8") as stream:
        raw = [line.rstrip("\n") for line in stream if '"op":"compare_reference"' in line]
    requests = [json.loads(line)["params"]["arguments"] for line in raw]
    ensure(len(requests)==2 and requests[0]["measurement_detail"]=="points"
           and requests[1]["protect"]==prior.PRESERVE,"Unexpected original comparison lines")
    put(leaf/"ACTUAL_077_ARGUMENTS.json",{"wire_source":pin(REPLAY_077),"wire_lines":raw,"arguments":requests})
    return requests


def invoke(rpc,leaf,tag,args,*,error=False,tool=TOOL):
    return prior.call(rpc,leaf,tag,tool,expect_error=error,**args)


def follow(rpc,leaf,tag,action,*,error=False):
    return invoke(rpc,leaf,tag,action["arguments"],error=error,tool=action["tool"])


def read_scope(rpc,leaf,prefix,located):
    region = follow(rpc,leaf,prefix+"_REGION",located["next_read"])
    return region["next_actions"]["bind_reconstruct_eye"]["arguments"]


def record_failure(value, marker):
    ensure(marker in str(value),value)
    ensure(not value.get("host_mutation_started",False),value)


def old(rpc,leaf,session,case,sources,summary):
    del case,sources
    view_refs=prior.gallery(rpc,leaf,session)
    raw = original_requests(leaf)
    for argument in raw:
        ensure(argument["session_id"]==session and argument["target"]["image_ref"]==view_refs["current","front"]
               and argument["reference"]["image_ref"]==view_refs["historical","front"],"Original arguments do not bind this gallery")
    fixed = [deepcopy(args) for args in raw]
    del fixed[0]["measurement_detail"]
    fixed[1]["preserve"] = fixed[1].pop("protect")
    located = invoke(rpc,leaf,"OBSERVATION_REGISTERS",{"op":"diagnose_coarse_eye","session_id":session})
    ensure(located["status"]=="source_identified",located)
    freeze = [invoke(rpc,leaf,"OLD_CORRECTED_AFTER_OBSERVATION_"+str(i),arg,error=True) for i,arg in enumerate(fixed)]
    for blocked in freeze:
        record_failure(blocked,"guided_reference_choose_before_binding_or_reopening_existing_scope")
    bind = read_scope(rpc,leaf,"OLD_CURRENT",located)
    bound = invoke(rpc,leaf,"OLD_ACTUAL_BIND",bind)
    for i,arg in enumerate(raw):
        blocked=invoke(rpc,leaf,"OLD_LITERAL_BOUND_"+str(i),arg,error=True)
        record_failure(blocked,"guided_reference_comparison_arguments_invalid")
    for i,arg in enumerate(fixed):
        blocked=invoke(rpc,leaf,"OLD_CORRECTED_BOUND_"+str(i),arg,error=True)
        record_failure(blocked,"guided_reference_choose_before_binding_or_reopening_existing_scope")
    assess = invoke(rpc,leaf,"OLD_ASSESS_AFTER_BIND",{"op":"assess_eye_damage","session_id":session,
        "scope_ref":bound["scope_ref"],"strength":"moderate"})
    ensure(assess["status"]=="assessed","Original nonmutating assessment did not return")
    ensure(assess["surface_estimate"]["same_side_history"]["status"]=="proposed",assess)
    summary.update({"literal_invalid":2,"corrected_blocked_after_observation":2,
                    "corrected_blocked_after_bind":2,"old_bound":bound,
                    "assessment":assess})


def cycle(generation,product_path,mode,case):
    begin = perf_counter_ns()
    packet = read(product_path)
    runtime, source = packet["product"]["identity"],Path(packet["path"])
    prior.ROOT,prior.GALLERY = ROOT,GALLERY
    host.ROOT = prior.prior.retained.ROOT = ROOT
    host.set_source(source)
    ensure(host.older.verify_product(packet["product"]["commit"])==packet["product"],
           "Product does not match the fixed Git tree")
    case_data = read(GALLERY)["cases"][case]["sources"]
    original = case_data["current"]["source"]
    leaf = ROOT/"engineering"/generation/(mode+"_"+case)
    leaf.mkdir(parents=True,exist_ok=False)
    result = {"status":"started","mode":mode,"case":case,"product":pin(product_path),"current":original}
    owner = None
    try:
        launcher = host.base.load_owner()
        launcher.ASSET_SHAS = {original["sha256"]:"bound-reference-"+case}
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
        config, session = prior.settings(leaf,runtime,owner,case,"B",source)
        before = host.base.probe(owner,leaf,"SOURCE_BEFORE",subject)
        with host.r1.client(leaf/"stdio",config,runtime) as rpc:
            listing=rpc.rpc("tools/list",{})["tools"]
            put(leaf/"TOOLS.json",listing)
            tool=next(row for row in listing if row["name"]==TOOL)
            ensure(len(listing)==7 and "compare_reference" in tool["inputSchema"]["properties"]["op"]["enum"],
                   "The authentic tool catalogue must expose the selection to both products")
            if mode=="old":
                old(rpc,leaf,session,case,case_data,result)
            else:
                from candidate078 import candidate
                candidate(rpc,leaf,session,case,case_data,result,owner,subject,before)
            after=host.base.probe(owner,leaf,"SOURCE_AFTER",subject)
            ensure(before==after,"The current geometry or draft metadata changed unexpectedly")
        result["status"]="passed"
    except Exception:
        result.update(status="failed",error=traceback.format_exc())
    finally:
        if owner is not None:
            result["closed"]=host.r1.closed_owner(owner)
        result["source_unchanged"]=pin(original["path"])==original
        result["wall_ns"]=perf_counter_ns()-begin
        put(leaf/"RESULT.json",result)
    print(mode,case,result["status"],result["wall_ns"]/1e9,flush=True)
    return result["status"]=="passed"


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("generation",nargs="?",default="p01")
    parser.add_argument("--product",type=Path)
    parser.add_argument("--mode",choices=("prepare","old","candidate"),default="old")
    parser.add_argument("--case",choices=("artec","wind"),default="artec")
    args = parser.parse_args()
    if args.mode=="prepare":
        prepare()
    else:
        destination = args.product or prepare()
        raise SystemExit(0 if cycle(args.generation,destination,args.mode,args.case) else 1)
