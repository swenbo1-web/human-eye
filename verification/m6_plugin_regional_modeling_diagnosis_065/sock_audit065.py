"""Run the public v7 sock-boundary method on independently reopened native arrays."""

import argparse
from hashlib import sha256
import json
from math import isclose
from pathlib import Path
import sys
from time import perf_counter_ns

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
from human_eye_plugin.regional_sock065 import analyze
from sock_freeze065 import ROOT, pin


def digest(*arrays):
    state=sha256()
    for array in arrays:
        state.update(repr((array.dtype.str,array.shape)).encode("ascii"))
        state.update(array.tobytes())
    return state.hexdigest()


def matches(left,right):
    if isinstance(left,dict):
        return left.keys()==right.keys() and all(matches(v,right[key]) for key,v in left.items())
    if isinstance(left,list):
        return len(left)==len(right) and all(matches(a,b) for a,b in zip(left,right,strict=True))
    if isinstance(left,float):
        return isclose(left,right,rel_tol=1e-12,abs_tol=1e-10)
    return left==right


def ordinary(leaf,output,verified_native,plan):
    started=perf_counter_ns()
    baseline=ROOT.parent/"ordinary/baseline_001/richie_sock/A"
    a=json.loads((baseline/"COARSE_REGION.json").read_bytes())
    directory=json.loads((baseline/"ORDINARY_DIRECTORY.json").read_bytes())
    b=json.loads((leaf/"ACTUAL_DIAGNOSIS.json").read_bytes())
    result=json.loads((leaf/"RESULT.json").read_bytes())
    settings=json.loads(plan.read_bytes())
    body=b["body"]
    binding=body["native_binding"]
    if (result["status"]!="closed_business" or b["is_error"] or not a["is_error"]
            or a["body"]["error"]!="source_region_world_box_triangle_limit" or directory["body"]["status"]!="complete"
            or not body["read_only"] or body["writes"]!=0 or body["repair_ready"]
            or body["object"]!=settings["object_name"] or binding["input_sha256"]!=settings["source_sha256"]
            or body["actual_frame"]!=settings["pose_frames"][0] or not result["blender_exit"]["source_unchanged"]
            or not result["blender_exit"]["owned_copy_unchanged"] or result["stdio_exit"]["exit_code"]!=0):
        raise ValueError("Actual production A/B disposition or isolated source custody differs")
    with np.load(verified_native,allow_pickle=False) as raw:
        expected=analyze(raw["local"],raw["posed_world"],raw["triangles"],raw["triangle_materials"],settings,
                         deadline_ns=started+30_000_000_000)
        original=digest(raw["local"],raw["loop_vertices"],raw["polygon_material"])
        matrix=raw["evaluated_matrix"]
        posed_local=((raw["posed_world"]-matrix[:3,3])@np.linalg.inv(matrix[:3,:3]).T).astype(np.float32)
        posed=digest(posed_local,matrix)
    if original!=binding["base_geometry_sha256"] or not all(matches(expected[key],body[key]) for key in expected):
        raise ValueError("Ordinary physical result did not match independent native frame-1 replay")
    initial_refusal=ROOT.parent/"ordinary/diagnosis_001/richie_sock/B/ACTUAL_DIAGNOSIS.json"
    with output.open("x",encoding="utf8") as out:
        json.dump({"status":"verified_actual_ordinary_frame_1_topology","actual_baseline_region_refusal":pin(baseline/"COARSE_REGION.json"),
                   "actual_baseline_directory":pin(baseline/"ORDINARY_DIRECTORY.json"),"actual_candidate_reply":pin(leaf/"ACTUAL_DIAGNOSIS.json"),
                   "actual_candidate_final":pin(leaf/"RESULT.json"),"original_wrapper_refusal":pin(initial_refusal),
                   "independent_native_arrays":pin(verified_native),"independent_base_digest":original,
                   "same_pose_digest_after_reversing_world_transform":posed==binding["evaluated_geometry_sha256"],
                   "all_returned_counts_ranking_edge_rows_match":True,"offline_float_comparison_absolute":1e-10,
                   "actual_online_native_wall_ns":body["native_wall_ns"],
                   "actual_online_business_full_wall_ns":result["wall_ns"],"offline_verification_ns":perf_counter_ns()-started,
                   "same_source_both_pose_seam_results":pin(ROOT/"DIAGNOSIS_NATIVE_001.json")},out,indent=2,allow_nan=False)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture",type=Path,default=ROOT/"native_002")
    parser.add_argument("--output",type=Path)
    parser.add_argument("--ordinary",type=Path)
    opts=parser.parse_args()
    start=perf_counter_ns()
    plan=ROOT/"FROZEN_PUBLIC_001.json"
    settings=json.loads(plan.read_bytes())
    source_file=opts.capture/"NATIVE.json"
    source=json.loads(source_file.read_bytes())
    arrays=opts.capture/"NATIVE.npz"
    if (source["source_sha256"]!=settings["source_sha256"] or source["object"]!=settings["object_name"]
            or source["pose_frames"]!=settings["pose_frames"] or pin(arrays)["sha256"]!=source["native_arrays_sha256"]):
        raise ValueError("No same source, object, native arrays and pair of actual pose receipts")
    if opts.ordinary:
        ordinary(opts.ordinary,opts.output or ROOT/"ACTUAL_ORDINARY_001.json",arrays,plan)
        sys.exit(0)
    with np.load(arrays,allow_pickle=False) as raw:
        result=analyze(raw["local"],raw["posed_world"],raw["triangles"],raw["triangle_materials"],settings,
                       deadline_ns=start+30_000_000_000,alternate=raw["flex_posed_world"])
    with (opts.output or ROOT/"DIAGNOSIS_NATIVE_001.json").open("x",encoding="utf8") as out:
        json.dump({"frozen_public_scope":pin(plan),"source":pin(source_file),"native_arrays":pin(arrays),
                   "diagnosis":result,"secondary_actual_pose":settings["pose_frames"][1],
                   "no_private_later_state":True,"wall_ns":perf_counter_ns()-start},out,indent=2,allow_nan=False)
