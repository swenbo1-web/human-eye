"""035 independently frozen same-asset +/-Y functional holdout.

Only fixed archived native arrays and the two contract-pinned producer files
are read. Exact scalar closed-box selection precedes full Fraction triangle
enumeration. There are no Blender, production, model, or timing experiments.
"""
from copy import deepcopy
from fractions import Fraction as Q
import hashlib
import importlib.util
import json
from pathlib import Path
import struct
import subprocess
import sys
import time
import traceback
from types import SimpleNamespace

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
OUT=HERE/"private/holdout"
MAIN=HERE.parent/"m6_same_frame_scoped_batch_034/private/inputs/FROZEN.json"
MAIN_SHA="e52c9d575bc06da45bfac7e5cef4098027159ca34ad5cb6d07e4858f8f617b23"
CONTRACT="fe9af462b93e0aeae741ae668b154f6ea426d8d9"
HISTORY="2b3c8c2811c018ab8eda5e7c21b2bc51a442fa10"
YB=Path("D:/he_m1_m2_source_region_scoped_measurement_001/slots/YB/mcp_io")
CASES=(
    ("negative_y","PRODUCER_RESULT_1.json","d12f8d08be78e3a2187ee3efb10063345fd486bb94f2781c4155ee7030508191"),
    ("positive_y","PRODUCER_RESULT_3.json","286071aca4cd0ce77a282050a756038b128fa1499985ab81d14e35e8bd84ba03"),
)

def artifact(path):
    p=Path(path).resolve(strict=True);b=p.read_bytes();return dict(path=str(p),bytes=len(b),sha256=hashlib.sha256(b).hexdigest())

def checked(ref):
    actual=artifact(ref["path"]);assert all(actual[k]==ref[k]for k in("bytes","sha256")),ref["path"]
    return Path(ref["path"])

def save(path,value=None,raw=None):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    if raw is None:raw=json.dumps(value,ensure_ascii=False,allow_nan=False,indent=2).encode()+b"\n"
    with path.open("xb")as f:f.write(raw)
    return artifact(path)

def load_module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m

def binary(value):
    if type(value)is float:return {"binary64":value.hex()}
    if isinstance(value,list):return[binary(v)for v in value]
    if isinstance(value,dict):return{k:binary(v)for k,v in value.items()}
    return value

def prepare():
    started,cpu=time.perf_counter(),time.process_time();OUT.mkdir(parents=True,exist_ok=False)
    main_ref=artifact(MAIN);assert main_ref["sha256"]==MAIN_SHA
    main=json.loads(MAIN.read_bytes());checked(main["terminal"]);checked(main["asset"])
    raw=json.loads(Path(main["terminal"]["path"]).read_bytes());objects={o["name"]:o for o in raw["objects"]}
    assert set(objects)=={main["target"],main["reference"]}
    assert(raw["source"]["frame"],raw["source"]["subframe"],raw["source"]["scale_length"],raw["source"]["asset_sha256"])==(1,0.,1.,main["asset"]["sha256"])
    contract=save(OUT/"data/CONTRACT.md",raw=subprocess.check_output(["git","show",CONTRACT+":docs/M6_SCOPED_BATCH_ENTRY_035_TASK.md"],cwd=ROOT))
    oracle=load_module("_035_independent_Fraction029",HERE.parent/"m6_bvh_witness_projection_029/oracle.py")
    pins={};producers={};selections={};meshes={};regions={};receipts=[]
    plan=save(OUT/"PLAN.json",dict(schema="m6-035-holdout-independent-plan-v1",source=artifact(__file__),contract=contract,
        main034_input=main_ref,fixed_native_source=main["terminal"],fixed_asset=main["asset"],
        historical_producer_git=HISTORY,case_order=[row[0]for row in CASES],
        independent_oracle=artifact(oracle.__file__),all_triangle_feature_pairs_required=5244,
        bounds_pruning=False,solver_answer_seeded=False,Blender=0,production_runs=0,models=0))
    report=dict(status="fail",plan=plan,independent_regions=receipts,Blender=0,production_runs=0,models=0)
    try:
        for name,obj in objects.items():
            e=obj["evaluated"];v=e["vertices_world_m"];faces=e["triangles"];expected=main["objects"][name]
            projected=[[sum(obj["matrix_world"][r][k]*p[k]for k in range(3))+obj["matrix_world"][r][3]for r in range(3)]for p in e["vertices"]]
            assert binary(projected)==binary(v)
            assert hashlib.sha256(b"".join(struct.pack("<3d",*p)for p in v)).hexdigest()==expected["evaluated_world_f64_le_sha256"]
            assert hashlib.sha256(b"".join(struct.pack("<3i",*p)for p in faces)).hexdigest()==expected["native_faces_i32_le_sha256"]
            meshes[name]=dict(vertices=v,faces=faces,triangle_polygons=e["triangle_polygons"])
        target=meshes[main["target"]];reference=meshes[main["reference"]]
        exact_vertices=[tuple(Q(x)for x in p)for p in target["vertices"]]
        for label,filename,pin in CASES:
            historical=artifact(YB/filename);assert historical["sha256"]==pin
            copied=save(OUT/"data"/filename,raw=(YB/filename).read_bytes());pins[label]=dict(original=historical,copy=copied,git=HISTORY)
            producer=json.loads((YB/filename).read_bytes());producers[label]=producer
            assert producer["status"]=="complete"and producer["execution_authority"]is False and producer["read_only"]is True
            binding=producer["binding"];box=binding["world_box_m"]
            assert binding["target"]["name"]==main["target"]and binding["reference"]["name"]==main["reference"]
            assert binding["world_matrices"]["target"]==main["objects"][main["target"]]["matrix_world"]
            assert binding["world_matrices"]["reference"]==main["objects"][main["reference"]]["matrix_world"]
            assert(binding["source_frame"]["frame"],binding["source_frame"]["subframe"],binding["source_frame"]["scale_length"])==(1,0.,1.)
            lower,upper=[tuple(Q(x)for x in box[k])for k in("min","max")]
            inside=[all(lo<=x<=hi for lo,x,hi in zip(lower,p,upper))for p in exact_vertices]
            rows=[i for i,face in enumerate(target["faces"])if all(inside[v]for v in face)]
            vertex_ids=sorted({v for i in rows for v in target["faces"][i]})
            mapping=producer["source_mapping"]["region"]
            assert rows==mapping["submesh_to_source_triangle_indices"]
            assert vertex_ids==mapping["submesh_to_source_vertex_indices"]
            assert [target["faces"][i]for i in rows]==mapping["triangles_source_vertices"]
            vertex_map={v:i for i,v in enumerate(vertex_ids)}
            assert [[vertex_map[v]for v in target["faces"][i]]for i in rows]==mapping["triangles_submesh_vertices"]
            selections[label]=rows
            regions[label]=dict(box_m=box,triangle_count=len(rows),triangle_ids=rows,associated_vertex_count=len(vertex_ids),
                associated_source_vertex_ids=vertex_ids,selected_triangle_polygon_ids=[target["triangle_polygons"][i]for i in rows],
                historical_producer=pins[label],source_index_domain=mapping["index_domain"])
        assert not(set(selections["negative_y"])&set(selections["positive_y"]))
        assert [len(selections[row[0]])for row in CASES]==[301,136]
        selection_ref=save(OUT/"SELECTION_FREEZE.json",dict(status="pass",main034_input=main_ref,regions=regions,
            both_regions_same_fixed_native_source=True,exact_scalar_closed_box_rule=True,all_historical_compact_mappings_equal=True,
            frozen_before_any_independent_distance_or_live_request=True))
        for label,_,_ in CASES:
            rows=selections[label];producer=producers[label]
            left=SimpleNamespace(vertices=target["vertices"],faces=[target["faces"][i]for i in rows])
            right=SimpleNamespace(vertices=reference["vertices"],faces=reference["faces"])
            truth=oracle.exhaustive(left,right,use_bounds=False)
            assert truth["full_pair_count"]==truth["exact_feature_pairs"]==len(rows)*12 and truth["independent_AABB_proved_pairs"]==0
            native_pair=[rows[truth["input_pair"][0]],truth["input_pair"][1]]
            native_ties=[[rows[i],j]for i,j in truth["minimizing_input_pairs"]]
            oracle.validate_exact_witness(truth,truth["input_pair"],truth["one_independent_witness"],left,right)
            points=truth["one_independent_witness"];distance=oracle.nearest_float_sqrt(truth["distance_squared"])
            historical=producer["facts"]["surface_proximity"]["value"];historical_witness=historical["nearest_witness"]
            assert distance.hex()==historical["distance_m"].hex()
            assert binary([float(x)for x in points[0]])==binary(historical_witness["a"])
            assert binary([float(x)for x in points[1]])==binary(historical_witness["b"])
            direction=historical_witness["direction_a_to_b"]
            delta=[points[1][k]-points[0][k]for k in range(3)]
            exact_distance=next(abs(x)for x in delta if x)
            # The fixed two references have exact axial unit directions.
            assert [Q(x)*exact_distance for x in direction]==delta
            provenance=producer["witness_provenance"]
            historic_pair=[provenance["source_triangle_a"],provenance["source_triangle_b"]]
            assert historic_pair in native_ties
            membership=producer["source_mapping"]["nearest_witness"]
            assert sorted({p[0]for p in native_ties})==membership["a"]["source_triangle_indices"]
            assert sorted({p[1]for p in native_ties})==membership["b"]["source_triangle_indices"]
            assert exact_distance*exact_distance==truth["distance_squared"]
            truth["canonical_native_triangle_rows"]=native_pair;truth["native_minimizing_pairs"]=native_ties
            truth["historical_producer_pair"]=historic_pair;truth["historical_tie_rank_zero_based"]=native_ties.index(historic_pair)
            truth["historical_producer_is_canonical"]=historic_pair==native_pair
            independent=save(OUT/(label+"_EXACT.json"),dict(status="pass",label=label,oracle=oracle.json_exact(truth)))
            receipts.append(independent)
            regions[label].update(distance_m=distance,distance_exact_m=str(exact_distance),exact_squared_distance_m2=str(truth["distance_squared"]),
                direction_world=direction,source_point_world_m=[float(x)for x in points[0]],reference_point_world_m=[float(x)for x in points[1]],
                source_point_exact_m=[str(x)for x in points[0]],reference_point_exact_m=[str(x)for x in points[1]],
                canonical_native_triangle_rows=native_pair,source_witness_triangle_ids=membership["a"]["source_triangle_indices"],
                cube_witness_triangle_ids=membership["b"]["source_triangle_indices"],source_witness_vertex_ids=membership["a"]["source_vertex_indices"],
                threshold_met=exact_distance>=Q(main["threshold_m"]),independent_exact=independent,
                historical_tie_rank_zero_based=truth["historical_tie_rank_zero_based"],historical_producer_is_canonical=historic_pair==native_pair)
            print(label,"full Fraction",len(rows)*12,"canonical",native_pair,"historical rank",truth["historical_tie_rank_zero_based"],flush=True)
        labels=[row[0]for row in CASES];requests=[]
        for label in labels:
            requests.append(dict(name="human_eye_scene_observe",arguments=dict(include_image=False,query=dict(mode="source_region_measurement",
                reference=dict(name=main["reference"]),region=dict(object=dict(name=main["target"]),world_box_m=regions[label]["box_m"]),requested_facts=["surface_proximity"]))))
        batch=dict(name="human_eye_scene_observe",arguments=dict(include_image=False,query=dict(mode="source_region_measurement_batch",
            reference=dict(name=main["reference"]),region=dict(object=dict(name=main["target"]),world_boxes_m=[regions[x]["box_m"]for x in labels]),requested_facts=["surface_proximity"])))
        frozen=deepcopy(main)
        frozen["main034_prompt"]=frozen.pop("prompt")
        frozen["main034_high_low_truth_source"]=frozen.pop("historical_truth")
        frozen["main034_public_request_archive"]=frozen.pop("historical_public_requests")
        frozen.update(schema="m6-035-same-asset-functional-holdout-v1",cycle_id="M6-SCOPED-BATCH-ENTRY-035",functional_only=True,
            contract=dict(git=CONTRACT,source_path="docs/M6_SCOPED_BATCH_ENTRY_035_TASK.md",file=contract),main034_input=main_ref,
            holdout_source=artifact(__file__),labels=labels,regions=regions,requests_A=requests,request_B=batch,
            nearer=min(labels,key=lambda x:Q(regions[x]["distance_exact_m"])),selection_freeze=selection_ref,independent_exact=receipts,
            inherited_geometry_only="034 complete current frozen world vertices, ordered native triangles and matrices; historical producer source ids/mappings/points additionally checked",
            production_history="the two fixed pinned YB producer bodies; instance/generation tokens are historical and must be rebound by live caller",
            threshold_note="same034 .300m display predicate retained; public source_region tool query has no threshold argument",
            metric="functional transfer only; do not mix this holdout with the six main paired timing rounds",orders=["A","B"])
        for name in frozen["objects"]:frozen["objects"][name]["object_id"]=objects[name]["object_id"]
        frozen_ref=save(OUT/"FROZEN.json",frozen)
        for item in pins.values():checked(item["original"]);checked(item["copy"])
        checked(main_ref)
        report.update(status="pass",frozen=frozen_ref,source_rows=[len(selections[x])for x in labels],
            independent_feature_pair_count=sum(len(selections[x])*12 for x in labels),
            all_historical_producer_values_and_exact_native_memberships_equal=True,
            all_historical_pairs_independently_canonical=all(regions[x]["historical_producer_is_canonical"]for x in labels))
    except Exception:report["traceback"]=traceback.format_exc()
    report.update(wall_s=time.perf_counter()-started,CPU_s=time.process_time()-cpu)
    ref=save(OUT/"RESULTS.json",report);print(json.dumps(dict(status=report["status"],receipt=ref)))
    return report

def load():
    doc=json.loads((OUT/"FROZEN.json").read_bytes())
    checked(doc["main034_input"]);checked(doc["terminal"]);checked(doc["asset"]);checked(doc["holdout_source"])
    for row in doc["regions"].values():
        checked(row["historical_producer"]["original"]);checked(row["historical_producer"]["copy"]);checked(row["independent_exact"])
    return doc

def verify_region(label,result):
    """Accept an ordinary actual selective-region producer body, without edits."""
    doc=load();expected=doc["regions"][label]
    assert result["status"]=="complete"and result["read_only"]and result["execution_authority"]is False
    binding=result["binding"]
    assert binding["world_box_m"]==expected["box_m"]and binding["unit"]=="m"and binding["coordinate_frame"]=="world"
    assert(binding["source_frame"]["frame"],binding["source_frame"]["subframe"],binding["source_frame"]["scale_length"])==(doc["frame"],doc["subframe"],doc["scale_length"])
    for role in("target","reference"):
        name=doc[role]
        assert binding[role]["name"]==name and binding[role]["object_id"]==doc["objects"][name]["object_id"]
        assert binary(binding["world_matrices"][role])==binary(doc["objects"][name]["matrix_world"])
    assert result["source_mapping"]["region"]["submesh_to_source_triangle_indices"]==expected["triangle_ids"]
    actual=result["facts"]["surface_proximity"]["value"];witness=actual["nearest_witness"]
    assert actual["distance_m"].hex()==expected["distance_m"].hex()
    for actual_key,expected_key in(("a","source_point_world_m"),("b","reference_point_world_m"),("direction_a_to_b","direction_world")):
        assert binary(witness[actual_key])==binary(expected[expected_key])
    canonical=result["witness_provenance"]
    assert [canonical["source_triangle_a"],canonical["source_triangle_b"]]==expected["canonical_native_triangle_rows"]
    memberships=result["source_mapping"]["nearest_witness"]
    for key,expected_key in(("a","source_witness_triangle_ids"),("b","cube_witness_triangle_ids")):
        assert memberships[key]["status"]=="measured"and memberships[key]["exact_membership"]
        assert memberships[key]["source_triangle_indices"]==expected[expected_key]
    return dict(status="pass",label=label,triangle_count=expected["triangle_count"],canonical_native_triangle_rows=expected["canonical_native_triangle_rows"],
        distance_m=expected["distance_m"],independent_exact=expected["independent_exact"])

if __name__=="__main__":raise SystemExit(prepare()["status"]!="pass")
