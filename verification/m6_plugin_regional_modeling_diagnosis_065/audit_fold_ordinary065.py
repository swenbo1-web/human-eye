"""Reconcile the ordinary v7 fold replies with the sealed source and native oracle."""
import argparse
from hashlib import file_digest,sha256
import json
from pathlib import Path

import numpy as np


ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065")


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    with path.open("rb") as stream:
        return {"path":str(path),"bytes":path.stat().st_size,"sha256":file_digest(stream,"sha256").hexdigest()}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def raw(path):
    start=0
    for line in path.read_bytes().splitlines(keepends=True):
        yield {"path":str(path),"offset":start,"bytes":len(line),"sha256":sha256(line).hexdigest()},json.loads(line)
        start+=len(line)


def tape(leaf, tag):
    typed = read(leaf/(tag+".json"))
    ordinary=leaf/"ordinary"
    (tx,request),=[(stamp,row) for stamp,row in raw(ordinary/"TX.jsonl") if row.get("method")=="tools/call"
                   and row["params"]["name"]==typed["name"] and row["params"]["arguments"]==typed["arguments"]]
    (rx,response),=[(stamp,row["result"]) for stamp,row in raw(ordinary/"RX.jsonl") if row.get("id")==request["id"]]
    texts=[item["text"] for item in response["content"] if item["type"]=="text"]
    clock=read(ordinary/f'{request["id"]:03}_CLOCK.json')
    require(len(texts)==1 and typed["body"]==json.loads(texts[0]) and response["isError"]==typed["is_error"]
            and len(response["content"])==typed["image_parts"]+1 and clock["tx_bytes"] in {tx["bytes"],tx["bytes"]-1}
            and clock["rx_bytes"] in {rx["bytes"],rx["bytes"]-1},"Typed ordinary reply differs from actual producer bytes/cost")
    return typed,{"tx":tx,"rx":rx,"ordinary_clock":clock}


def common(leaf, arm, source, *, expected_status="closed_business"):
    run=read(leaf/"RESULT.json")
    plan=read(leaf/"PLAN.json")
    identity=read(leaf/"INITIALIZE.json")["_meta"]["human_eye"]
    declared=plan["source"]["product"]["identity"]["source_sha256"]
    assets=plan["asset"]
    require(run["arm"]==arm and run["status"]==expected_status and run["blender_exit"]["status"]=="pass"
            and run["blender_exit"]["owned_copy_unchanged"] and run["blender_exit"]["source_unchanged"]
            and run["stdio_exit"]["exit_code"]==0 and run["stdio_exit"]["reader_closed"] and plan["case"]==source["ordinary_case"]
            and assets["sha256"]==source["source"]["sha256"] and pin(Path(assets["path"]))["sha256"]==assets["sha256"]
            and identity["source_sha256"]==declared and plan["model_sessions"]==0,
            "Wrong private production source, Blender state or cleanup")
    actual,packet=tape(leaf,"COARSE_REGION")
    require(actual["body"]["status"]=="complete" and actual["body"]["region"]["object_name"]==source["ordinary_case"]["object_name"]
            and actual["body"]["region"]["source_triangle_count"]==len(actual["body"]["region_ref"]["source_triangle_indices"])
            and not actual["is_error"] and actual["image_parts"]==0 and actual["body"]["read_only"],
            "True ordinary coarse source-region entry failed or reported a different identity")
    catalog={tool["name"] for tool in read(leaf/"TOOLS.json")["tools"]}
    require(("human_eye_regional_modeling" in catalog)==(arm=="B"),"Normal tools/list did not expose expected production shape")
    return {"real_result":pin(leaf/"RESULT.json"),"asset":assets,"product":identity,"catalog":pin(leaf/"TOOLS.json"),
            "coarse_call":packet,"coarse_actual_triangle_count":actual["body"]["region"]["source_triangle_count"],
            "coarse_actual_source_vertex_count":actual["body"]["region"]["source_vertex_count"],"calibration":"frozen coarse anatomy, no local source IDs input",
            "wall_ns":run["wall_ns"]}


def audit(old, new, out):
    source_path=ROOT/"fold/FROZEN_PUBLIC_001.json"
    native_path=ROOT/"fold/native_preflight_002/NATIVE.json"
    oracle_path=ROOT/"fold/independent_002/WITNESSES.json"
    source=read(source_path)
    pilot=read(native_path)["native"]
    oracle=read(oracle_path)
    agood=common(old,"A",source)
    bgood=common(new,"B",source)
    result,packet=tape(new,"ACTUAL_DIAGNOSIS")
    body=result["body"]
    binding=body["native_binding"]
    require(not result["is_error"] and not result["image_parts"] and body["read_only"] and body["writes"]==0
            and body["status"]==pilot["status"]=="sampled" and binding["input_sha256"]==source["source"]["sha256"]
            and binding["object"]==source["ordinary_case"]["object_name"] and binding["vertices"]==oracle["actual_same_pose_control"]["native_points"]
            and binding["frame"][1:3]==body["original_pose_returned"]==[1,0.0] and body["frames_mesh_evaluated"]==[1,50]
            and not list((new/"delivery").glob("*.blend*")),"Production B lost scope, restored state or analysis-only semantics")
    summary={}
    for side, native in body["both_knees"].items():
        a=pilot["both_knees"][side]
        independently=oracle["witnesses"][side]
        for name,n in native["coverage"].items():
            require(np.allclose(a["coverage"][name],n,rtol=0,atol=1e-9),"Full ordinary coverage differs from fixed isolated kernel")
        require(len(native["candidates"])==len(independently),"Ordinary ranked visible component denominator differs")
        summary[side]=[]
        for found,ref in zip(native["candidates"],independently,strict=True):
            require(found["source_edge"]==ref["edge"] and found["native_triangle_rows"]==ref["triangles"]
                    and found["rank_in_original_posterior_screen"]==ref["rank"]
                    and np.allclose(found["rest_ready_flex_lengths_mm"],ref["actual_lengths_mm"],rtol=0,atol=.001)
                    and np.allclose(found["rest_ready_flex_between_faces_deg"],ref["actual_angle_deg"],rtol=0,atol=.01)
                    and abs(found["weight_decomposition_at_flex"]["differential_weight_term_mm"]-ref["independent_weight_terms"]["actual_stages"]["50"]["differential_weight_norm_mm"])<.002,
                    "Normal product point/face, pose or exact weight-route data did not match fresh original")
            summary[side].append({"source_edge":ref["edge"],"rank":ref["rank"],"traced_native_faces":found["native_polygons"]})
    row={"status":"ordinary_B_v7_pose_and_weight_diagnosis_verified","old":agood,"candidate":bgood,"native_binding":binding,
         "actual_B_diagnosis":packet,"ranked_ordinary_native_witnesses":summary,"native_oracle":pin(oracle_path),"native_screen":pin(native_path),
         "physical_foreground_control":pin(ROOT/"fold/physical_occluder_002/OCCLUDER.json"),"model_rounds_in_this_audit":0,
         "saved_editable_delivery_intentionally_not_proposed":"Diagnosis-only, shape edits or replacement bone weights unsupported by current evidence."}
    with out.open("x",encoding="utf8") as stream:
        json.dump(row,stream,ensure_ascii=False,indent=2)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--old",type=Path,required=True)
    parser.add_argument("--new",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--initial-failure",action="store_true")
    options=parser.parse_args()
    if options.initial_failure:
        source=read(ROOT/"fold/FROZEN_PUBLIC_001.json")
        recorded,packet=tape(options.new,"ACTUAL_DIAGNOSIS")
        require(recorded["is_error"] and recorded["body"]["error"]=="_tool_result() missing 1 required keyword-only argument: 'is_error'",
                "Initial preserved call did not reach the observed ordinary reply-formatting error")
        info={"old_coarse_before_new":common(options.old,"A",source),
              "candidate_coarse_and_closure":common(options.new,"B",source,expected_status="diagnosis_refused"),
              "first_production_format_failure":recorded["body"],"initial_failed_stdio":packet}
        with options.out.open("x",encoding="utf8") as stream:
            json.dump(info,stream,ensure_ascii=False,indent=2)
    else:
        audit(options.old,options.new,options.out)
