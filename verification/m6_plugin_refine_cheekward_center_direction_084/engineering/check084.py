"""Exercise actual 084 ordered material/geometry evidence through production stdio and Blender."""
from argparse import ArgumentParser
import json
from pathlib import Path
from time import perf_counter_ns
import traceback

from prepare084 import GALLERY, ROOT, STOCK_PRODUCT, inherited, prepare
from check082 import load_originals

ensure, follow, host = inherited.ensure, inherited.follow, inherited.host
invoke, pin, prior, put, read = inherited.invoke, inherited.pin, inherited.prior, inherited.put, inherited.read
TOOL = inherited.TOOL
ABS_083 = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083/consumer/formal_001")


def pick(session, sources, current, historical, feature, *, detail="points"):
    return {"op": "compare_reference", "session_id":session, "feature":feature,
            "preserve":prior.PRESERVE,"measurement_detail":detail,
            "target":{"image_ref":sources["current"]["views"]["front"]["image_ref"],"pixel":current},
            "reference":{"image_ref":sources["historical"]["views"]["front"]["image_ref"],"pixel":historical}}


def real_083_points(leaf, session, sources):
    specification = read(ROOT / "engineering_inputs/PREFLIGHT.json")
    calibrated = {}
    for label, slot, wire_pid, block, field in (
        ("fixed_far", "artec_A", "32816", 10, "prior_A_cheekward"),
        ("horizontal", "artec_B", "7604", 13, "prior_B_horizontal"),
    ):
        path = ABS_083 / slot / "service_wire" / wire_pid / "IN.jsonl"
        with path.open(encoding="utf-8") as stream:
            frames = [json.loads(line) for line in stream]
        raw = frames[block]["params"]["arguments"]
        point = specification[field]
        ensure(raw["op"] == "compare_reference" and raw["session_id"] == session and
               raw["target"]["pixel"] == point["current_pixel"] and raw["reference"]["pixel"] == point["historical_pixel"], raw)
        calibrated[label] = raw
        put(leaf / (label.upper() + "_ORIGINAL_083_LOCKED_ARGUMENT.json"),
            {"wire":pin(path),"line_index_zero_based":block,"ordinary_arguments":raw})
    move = specification["moving_far_control"]
    calibrated["moving_far"] = pick(session,sources,move["current_pixel"],move["historical_pixel"],"cheekward_slope")
    return calibrated


def stock(rpc, leaf, session, sources, owner, subject, before):
    args = real_083_points(leaf, session, sources)
    first = invoke(rpc, leaf, "STOCK_COLD_HORIZONTAL_NOT_ISSUED", args["horizontal"], expect_error=True)
    ensure("guided_reference_read_exact_original_images_first" in str(first), first)
    literal = args["fixed_far"] | {"include_originals":True}
    invalid = invoke(rpc, leaf, "STOCK_ACTUAL_ORIGINALS_OPTION_REJECTION", literal, expect_error=True)
    ensure("guided_reference_include_originals_requires_box_comparison_and_boolean" in str(invalid), invalid)
    load_originals(rpc, leaf, session, sources, ("front",))
    results = {}
    for label, row in args.items():
        receipt = invoke(rpc, leaf, "STOCK_"+label.upper()+"_ORDINARY_COMPARE", row)
        expected = {"fixed_far":73260,"moving_far":73295,"horizontal":73263}[label]
        ensure(receipt["target"]["triangle"] == receipt["reference"]["triangle"] == expected and receipt["writes"] == 0, receipt)
        gap = receipt["proposed_outward_gap_mm"]
        ensure((gap < -.8 if label == "fixed_far" else gap > .04), receipt)
        results[label] = receipt
    put(leaf / "STOCK_CALIBRATION.json", {"actual_ordinary":results, "first_point_wrong_sign_mm":results["fixed_far"]["proposed_outward_gap_mm"],
        "scope":"existing product, no preview"})
    prepare_args = {k:v for k,v in args["fixed_far"].items() if k != "measurement_detail"}
    rejected = invoke(rpc, leaf, "STOCK_WRONG_SIGN_PREPARE_REFUSAL", {**prepare_args,"op":"prepare_reference_trial", "strength":"moderate"}, expect_error=None)
    ensure(rejected["status"] == "rejected" and "no_resolvable_outward_relation" in str(rejected), rejected)
    ensure(before == host.base.probe(owner,leaf,"STOCK_NO_CHANGE_AFTER_COMPARISON",subject), "Stock read changed native sculpture")
    return {"compares":results,"wrong_sign_preparation":rejected}


def cycle(generation, product_path, arm, lane):
    started = perf_counter_ns()
    prepare()
    product = read(product_path)
    runtime, source = product["product"]["identity"], Path(product["path"])
    gallery = ROOT/"controlled"/lane/"GALLERY.json" if lane in {"normal","far_only","common","higher"} else GALLERY
    prior.ROOT, prior.GALLERY = ROOT,gallery
    host.ROOT = prior.prior.retained.ROOT = ROOT
    host.set_source(source)
    ensure(host.older.verify_product(product["product"]["commit"]) == product["product"],"Runtime pin changed")
    case = "wind" if lane == "wind" else "artec"
    sources = read(gallery)["cases"][case]["sources"]
    original = sources["current"]["source"]
    leaf = ROOT / "engineering" / generation / (arm + "_" + lane)
    leaf.mkdir(parents=True, exist_ok=False)
    result = {"status":"started","arm":arm,"lane":lane,"current":original,"product":pin(product_path)}
    owner = None
    try:
        launcher = host.base.load_owner()
        launcher.ASSET_SHAS = {original["sha256"]:"cheekward-center-"+case}
        owner = launcher.Owned(leaf/"native",original,launcher.prepare(),
                              {"cycle_id":ROOT.name,"status":"available","token":generation})
        subject = sources["current"]["object_name"]
        host.base.gui_qa(owner,"SCENE_ADMISSION",f"""import bpy
bpy.context.preferences.filepaths.use_auto_save_temporary_files=False
obj=bpy.context.scene.objects[{subject!r}]
if obj.mode=='SCULPT' and bpy.context.view_layer.objects.active==obj:
    bpy.ops.object.mode_set(mode='OBJECT')
bpy.context.view_layer.update()
print(obj.mode)
""",leaf)
        config,session = prior.settings(leaf,runtime,owner,case,"B",source)
        pinned = read(config)
        pinned["local_refine"]["input_sha256"] = original["sha256"]
        if arm == "B" and case == "artec":
            pinned["local_refine"]["guided_reference"]["continuation_actions"] = True
        config = leaf/"ARMED_EFFECTIVE.json"
        put(config,pinned)
        before = host.base.probe(owner,leaf,"SOURCE_BEFORE",subject)
        result["host_ready_ns"] = perf_counter_ns()-started
        with host.r1.client(leaf/"stdio",config,runtime) as rpc:
            listing = rpc.rpc("tools/list",{})["tools"]
            put(leaf/"TOOLS.json",listing)
            result["stdio_ready_ns"] = perf_counter_ns()-started
            ensure(len(listing)==7 and any(tool["name"]==TOOL for tool in listing),listing)
            if arm=="stock":
                result["engineering"] = stock(rpc,leaf,session,sources,owner,subject,before)
            else:
                from candidate084 import run
                result["engineering"] = run(rpc,leaf,session,sources,owner,subject,before,arm,lane)
            observed = host.base.probe(owner,leaf,"SOURCE_AFTER",subject)
            expected = result["engineering"].get("live_native",before)
            ensure(observed==expected,"Native state has changed unexpectedly")
        result["status"]="passed"
    except Exception:
        result.update(status="failed",error=traceback.format_exc())
    finally:
        if owner is not None:
            result["closed"]=host.r1.closed_owner(owner)
        result["source_unchanged"]=pin(original["path"])==original
        result["wall_ns"]=perf_counter_ns()-started
        put(leaf/"RESULT.json",result)
    print(leaf,result["status"],result["wall_ns"]/1e9,flush=True)
    return result["status"]=="passed"


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("generation")
    parser.add_argument("--product",type=Path,default=STOCK_PRODUCT)
    parser.add_argument("--arm",choices=("stock","A","B"),default="stock")
    parser.add_argument("--lane",choices=("main","save","wind","normal","far_only","common","higher","replay","external"),default="main")
    args=parser.parse_args()
    raise SystemExit(0 if cycle(args.generation,args.product,args.arm,args.lane) else 1)
