"""Run normal production stdio against each fixed private 017 garment scene."""
import argparse
import json
from pathlib import Path
import sys
from time import perf_counter_ns
import traceback

import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parents[1]/"m6_plugin_eye_surface_reconstruction_066"))
import run066 as previous
from fixture066 import need, pin, put, read

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-SURFACE-STROKE-074/garment").resolve()
PRODUCT = ROOT.parents[1]/"M6-PLUGIN-EXPRESSION-GUIDED-SKIN-REPAIR-073/candidate_003/PRODUCT.json"
SCENES = {"dent": "ud60bbde51fa4", "normal": "u3987cdfb6677", "foreground": "ubb065acd5295"}
BODY = "0135bbc4-c6c7-4003-a402-6f2e0283497d"
SESSION = "garment-observation-074"
STATIONS_MM = [-35, -30, -25, -20, -15, -10, -5, 0, 5, 10, 15, 20, 25, 30, 35]


def checked(record):
    path = Path(record["path"])
    need(pin(path) == record, "Original input changed")
    return path


def source_triangle(intake, hit):
    reading = intake["real_meshes"][hit["object"]]["reading"]
    with np.load(checked(reading), allow_pickle=False) as native:
        rows = np.flatnonzero(native["polygon"] == hit["polygon"])
        expected = np.asarray(hit["point_world_m"])
        candidates = []
        for row in rows:
            a, b, c = native["points"][native["triangles"][row]]
            edge = np.column_stack((b - a, c - a))
            coordinate = np.linalg.lstsq(edge, expected-a, rcond=None)[0]
            weights = np.array([1.-coordinate.sum(), *coordinate])
            error = np.linalg.norm(expected-a-edge@coordinate)
            if min(weights) >= -1e-5 and error <= 8e-6:
                candidates.append((int(row), [int(x) for x in native["triangles"][row]],
                                   weights.tolist(), float(error)))
        need(len(candidates) == 1, f"Point does not yield single native source triangle: {candidates}")
        return candidates[0]


def run_native_rays(owner, leaf, coarse, directions):
    code = (
        "import bpy, json, numpy as np, sys\n"
        f"sys.path.insert(0,{str(HERE)!r})\n"
        "from native_garment_intake074 import angles_at,hit_at\n"
        "scene=bpy.context.scene; graph=bpy.context.evaluated_depsgraph_get()\n"
        f"directions={{key:np.array(value) for key,value in {directions!r}.items()}}\n"
        f"base=np.array({coarse!r})\n"
        f"stations={STATIONS_MM!r}\n"
        "front=directions['front']; rays={}\n"
        "for orientation,axis in (('h',np.array([0.,1.,0.])),('v',np.array([0.,0.,1.]))):\n"
        " rows=[]\n"
        " for station in stations:\n"
        "  first=hit_at(scene,graph,base+axis*station/(1000*scene.unit_settings.scale_length),front)\n"
        "  same=angles_at(scene,graph,np.array(first['point_world_m']),directions) if first else {}\n"
        "  rows.append({'station_mm':station,'front':first,'recheck':same})\n"
        " rays[orientation]=rows\n"
        "geometry=[(o.name_full,tuple(tuple(r) for r in o.matrix_world)) for o in scene.objects if o.type=='MESH']\n"
        "print('VIEWS074='+json.dumps({'rays':rays,'matrices':geometry,'scene':bpy.data.filepath,"
        "'pose':[scene.frame_current,scene.frame_subframe],'scale':scene.unit_settings.scale_length}))\n"
    )
    start = perf_counter_ns()
    answer = previous.base.gui_qa(owner, "INDEPENDENT_NATIVE_VIEW_READS", code, leaf)
    data = json.loads(next(line[9:] for line in answer.splitlines() if line.startswith("VIEWS074=")))
    data["wall_ns"] = perf_counter_ns()-start
    data["target_pair_tolerance_mm"] = .008
    for axis, rows in data["rays"].items():
        for sample in rows:
            front = sample["front"]
            back = sample["recheck"].get("oblique")
            sample["same_material_point"] = bool(
                front and back and front["object"] == back["object"] == BODY
                and front["polygon"] == back["polygon"] and front["slot"] == back["slot"]
                and min(front["facing"],back["facing"])>.25
                and np.linalg.norm(np.asarray(front["point_world_m"])-back["point_world_m"])*1000*data["scale"]<=.008)
        data.setdefault("chords", {})[axis] = {"measured_sample_count":sum(x["same_material_point"] for x in rows),
                                               "registered_count":len(rows),
                                               "continuous_dual_view_not_proven":True}
        if all(rows[i]["same_material_point"] for i in (0,len(rows)//2,-1)):
            end_a, mid, end_b = [rows[i]["front"]["point_world_m"][0]*data["scale"]*1000 for i in (0,len(rows)//2,-1)]
            data["chords"][axis]["three_sample_chord_depth_mm"] = (end_a+end_b)/2.-mid
            data["chords"][axis]["x_mm"] = [end_a,mid,end_b]
    put(leaf/"CHORD_SAMPLES.json",data)
    return data


def run(leaf, case, runtime, source):
    leaf.mkdir(exist_ok=False, parents=True)
    intake_path=ROOT/f"intake_{SCENES[case]}"/"RESULT.json"
    intake=read(intake_path)
    asset=checked(intake["source"])
    center_row=next(row for row in intake["reads"] if row["role"]=="rough_region_center")
    first=center_row["actual_rays"]["oblique"]
    expected=BODY if case != "foreground" else "Object 02"
    need(first["object"]==expected, "Expected first layer mismatch")
    triangle, corners, weight, triangle_error = source_triangle(intake,first)
    dent=read(ROOT/f"intake_{SCENES['dent']}"/"RESULT.json")
    dent_row=next(row for row in dent["reads"] if row["role"]=="rough_region_center")
    anchor=dent_row["actual_rays"]["oblique"]["point_world_m"]
    directions={name: intake["direction_view_basis"][name] for name in ("front","oblique")}
    result={"status":"incomplete","case":case,"source":intake["source"],"intake":pin(intake_path),
            "first_layer":{"object":expected,"polygon":first["polygon"],"triangle":triangle,
                           "corners":corners,"barycentric":weight,"native_triangle_distance_m":triangle_error},
            "trial_permitted":False}
    owner=None
    began=perf_counter_ns()
    try:
        launcher=previous.base.load_owner()
        launcher.ASSET_SHAS={intake["source"]["sha256"]:case}
        support=launcher.prepare()
        start=perf_counter_ns()
        owner=launcher.Owned(leaf/"native",intake["source"],support,
                              {"cycle_id":launcher.CYCLE,"status":"available","token":leaf.parent.name})
        result["blender_startup_ns"]=perf_counter_ns()-start
        previous.base.gui_qa(owner,"ADMISSION","import bpy\nbpy.context.preferences.filepaths.use_auto_save_temporary_files=False\nprint(bpy.context.scene.frame_current)\n",leaf)
        need(pin(owner.workspace/"input.blend")["sha256"]==intake["source"]["sha256"],"Private GUI copy differed")
        def probes(mark):
            snapshots={}
            for number, name in enumerate(sorted(intake["real_meshes"])):
                snapshots[name]=previous.base.probe(owner,leaf,f"{mark}_{number:02d}",name)
            return snapshots
        before=probes("NATIVE_BEFORE")
        result["before"]=before
        config=leaf/"READONLY.json"
        put(config,{"schema_version":"1.0","enabled":True,"observe_on_prompt":False,"project_root":str(source),
                    "state_file":str(leaf/"STATE.json"),"audit_file":str(leaf/"AUDIT.jsonl"),"quad_size":128,
                    "max_sessions":4,"request_budget_s":75.,"expected_identity":{"source_sha256":runtime["source_sha256"]},
                    "blender":{"host":owner.host,"port":owner.port,"timeout_s":70.}})
        start=perf_counter_ns()
        with previous.r1.client(leaf/"production",config,runtime) as rpc:
            tool=rpc.rpc("tools/list",{})["tools"]
            names=[row["name"] for row in tool]
            put(leaf/"TOOLS.json",tool)
            result["tools"]=names
            need("human_eye_scene_observe" in names and "human_eye_local_refine" not in names,
                 "Ordinary tools list fails read-only setup")
            body={"session_id":SESSION,"include_image":False,"response_detail":"full",
                  "query":{"mode":"source_region","region":{"object":{"name":expected},"source_triangle_indices":[triangle]},
                           "reference":{"name":expected},"requested_facts":["surface_proximity"]}}
            received=[]
            for index in range(2):
                reply=rpc.rpc("tools/call",{"name":"human_eye_scene_observe","arguments":body})
                value=json.loads(reply["content"][0]["text"])
                put(leaf/f"NATIVE_SOURCE_{index+1}.json",{"arguments":body,"business_reply":value,"is_error":reply["isError"]})
                need(not reply["isError"], "Ordinary source_region failed")
                region=value["region_ref"]
                need(region["source_triangle_indices"]==[triangle],"Ordinary native source changed")
                received.append({"ordinary_status":value["status"],"source_ref":region,
                                 "next_actions":list(value.get("next_actions",{})),
                                 "clock":read(rpc.folder/f"{rpc.sequence:03d}_CLOCK.json")})
            result["ordinary_reads"]=received
        result["stdio_pack_ns"]=perf_counter_ns()-start
        data=run_native_rays(owner,leaf,anchor,directions)
        result["native_views"]=pin(leaf/"CHORD_SAMPLES.json")
        result["chords"]=data["chords"]
        result["after"]=probes("NATIVE_AFTER")
        need(result["after"]==before, "No-write check failed")
        result["status"]="ordinary_lookup_no_write"
    except Exception:
        result.update(status="incomplete",error=traceback.format_exc())
    finally:
        if owner is not None:
            try:
                result["closed"]=previous.r1.closed_owner(owner)
            except Exception:
                result.update(status="incomplete",cleanup_error=traceback.format_exc())
        result["asset_unchanged"]=pin(asset)==intake["source"]
        result["wall_ns"]=perf_counter_ns()-began
        put(leaf/"RESULT.json",result)
    print(case,result["status"],result["wall_ns"]/1e9,flush=True)
    return result["status"]


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("generation")
    p.add_argument("case",nargs="*",choices=tuple(SCENES))
    p.add_argument("--product",type=Path,default=PRODUCT)
    args=p.parse_args()
    product=read(args.product)
    source=Path(product["path"])
    previous.ROOT,previous.SESSION=ROOT,SESSION
    previous.set_source(source)
    runtime=product["product"]["identity"]
    need(previous.older.verify_product(product["product"]["commit"])==product["product"],"Product differs")
    result_dir=ROOT/args.generation
    result_dir.mkdir(exist_ok=False)
    put(result_dir/"INPUTS.json",{"product":pin(args.product),"scenes":args.case,
                                "input_scope":pin(ROOT/"public_enrollment_001/RESULT.json"),
                                "profile_stations_mm":STATIONS_MM,"profile_mode":"only_first_layer_confirmed_samples"})
    statuses={case:run(result_dir/case,case,runtime,source) for case in args.case}
    put(result_dir/"RESULT.json",statuses)
