"""034 C independent native-source, selection and exhaustive Fraction QA.

prepare() runs offline against the fixed archived input only. verify() checks
an actual native C receipt against that sealed independent reference. Neither
function starts Blender or a production worker.
"""
import argparse
from fractions import Fraction as Q
import hashlib
import importlib.util
from itertools import product
import json
from pathlib import Path
import struct
import sys
import time
import traceback
from types import SimpleNamespace

HERE=Path(__file__).resolve().parent
FROZEN=HERE/"private/inputs/FROZEN.json"
OUT=HERE/"private/c_qa"

def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m

def artifact(path):
    p=Path(path).resolve(strict=True);b=p.read_bytes();return dict(path=str(p),bytes=len(b),sha256=hashlib.sha256(b).hexdigest())

def checked(ref):
    actual=artifact(ref["path"]);assert all(actual[k]==ref[k]for k in ("bytes","sha256"));return Path(ref["path"])

def save(path,value):
    with Path(path).open("x",encoding="utf8",newline="\n")as f:json.dump(value,f,ensure_ascii=False,allow_nan=False,indent=2);f.write("\n")
    return artifact(path)

def binary(x):
    if type(x)is float:return x.hex()
    if isinstance(x,list):return[binary(v)for v in x]
    if isinstance(x,dict):return{k:binary(v)for k,v in x.items()}
    return x

def independent_cube_coverage(vertices,faces):
    points=[tuple(Q(x)for x in p)for p in vertices]
    assert set(points)==set(product((Q(-1),Q(1)),repeat=3))and len(points)==8 and len(faces)==12
    grouped={}
    for face in faces:
        triangle=[points[i]for i in face];assert len(set(triangle))==3
        planes=[(axis,value)for axis in range(3)for value in(-1,1)if all(p[axis]==value for p in triangle)]
        assert len(planes)==1;axis,value=planes[0];other=[i for i in range(3)if i!=axis]
        grouped.setdefault((axis,value),[]).append(frozenset((p[other[0]],p[other[1]])for p in triangle))
    corners=list(product((Q(-1),Q(1)),repeat=2))
    covers=[]
    for diagonal,remaining in(((0,3),(1,2)),((1,2),(0,3))):
        covers.append(frozenset(frozenset((corners[diagonal[0]],corners[diagonal[1]],corners[k]))for k in remaining))
    assert len(grouped)==6
    for triangles in grouped.values():assert len(triangles)==2 and frozenset(triangles)in covers
    return dict(status="pass",method="each of six exact square faces equals one of its two complete corner-diagonal triangulations",
        full_closed_unit_Cube_surface_proved=True,faces=6,native_triangles=12)

def prepare():
    began,cpu=time.perf_counter(),time.process_time();frozen=json.loads(FROZEN.read_bytes())
    checked(frozen["terminal"]);checked(frozen["asset"])
    raw=json.loads(Path(frozen["terminal"]["path"]).read_bytes());objects={o["name"]:o for o in raw["objects"]}
    OUT.mkdir(parents=True,exist_ok=False)
    c=module("_034_native_c_pure",HERE/"native_c.py")
    oracle=module("_034_independent_fraction029",HERE.parent/"m6_bvh_witness_projection_029/oracle.py")
    plan=save(OUT/"PLAN.json",dict(kind="independent_archived_closed_selection_and_full_Fraction_C_QA_not_Blender",
        source=artifact(__file__),candidate_source=artifact(c.__file__),input_manifest=artifact(FROZEN),
        native_source=frozen["terminal"],oracle_source=artifact(oracle.__file__),
        candidate_kernel_calls=0,Blender=0,expected_full_feature_pairs=5232,
        no_product_or_shape_shortcut_seeded_into_independent_oracle=True))
    arrays={};selected={};results=[];report=dict(status="fail",plan=plan,regions=results,Blender=0)
    try:
        for name in(frozen["target"],frozen["reference"]):
            o=objects[name];e=o["evaluated"];v=e["vertices"];matrix=o["matrix_world"];world=e["vertices_world_m"];faces=e["triangles"]
            projected=[[sum(matrix[r][k]*p[k]for k in range(3))+matrix[r][3]for r in range(3)]for p in v]
            assert binary(projected)==binary(world)
            expected=frozen["objects"][name]
            assert hashlib.sha256(b"".join(struct.pack("<3d",*p)for p in world)).hexdigest()==expected["evaluated_world_f64_le_sha256"]
            assert hashlib.sha256(b"".join(struct.pack("<3i",*p)for p in faces)).hexdigest()==expected["native_faces_i32_le_sha256"]
            arrays[name]=dict(vertices_world=world,triangles=faces)
        target=arrays[frozen["target"]];reference=arrays[frozen["reference"]]
        cube=independent_cube_coverage(reference["vertices_world"],reference["triangles"])
        exact_vertices=[tuple(Q(x)for x in p)for p in target["vertices_world"]]
        for label in frozen["labels"]:
            box=frozen["regions"][label]["box_m"];lower,upper=[tuple(Q(x)for x in box[k])for k in("min","max")]
            within=[all(lo<=x<=hi for lo,x,hi in zip(lower,p,upper))for p in exact_vertices]
            rows=[i for i,face in enumerate(target["triangles"])if all(within[v]for v in face)]
            assert rows==frozen["regions"][label]["triangle_ids"]
            selected[label]=rows
        selection_ref=save(OUT/"SELECTION_FREEZE.json",dict(input_manifest=artifact(FROZEN),regions=selected,
            selection_rule="independent exact Fraction scalar closed inequalities on each of three original native vertices",
            before_exhaustive_or_candidate_pure_evaluation=True,Cube_independent_shape_proof=cube))
        for label in frozen["labels"]:
            rows=selected[label]
            left=SimpleNamespace(vertices=target["vertices_world"],faces=[target["triangles"][i]for i in rows])
            right=SimpleNamespace(vertices=reference["vertices_world"],faces=reference["triangles"])
            truth=oracle.exhaustive(left,right,use_bounds=False)
            assert truth["exact_feature_pairs"]==truth["full_pair_count"]==len(rows)*12 and truth["independent_AABB_proved_pairs"]==0
            native_pair=[rows[truth["input_pair"][0]],truth["input_pair"][1]]
            truth["canonical_native_triangle_rows"]=native_pair
            truth["correctly_rounded_distance_m"]=oracle.nearest_float_sqrt(truth["distance_squared"])
            truth["selected_source_triangle_ids"]=rows
            truth["native_minimizing_pairs"]=[[rows[i],j]for i,j in truth["minimizing_input_pairs"]]
            oracle.validate_exact_witness(truth,truth["input_pair"],truth["one_independent_witness"],left,right)
            historical=frozen["regions"][label]
            assert truth["distance_squared"]==Q(historical["distance_exact_m"])**2
            assert truth["correctly_rounded_distance_m"].hex()==historical["distance_m"].hex()
            assert native_pair==[min(historical["source_witness_triangle_ids"]),min(historical["cube_witness_triangle_ids"])]
            ref=save(OUT/(label+".json"),dict(status="pass",label=label,oracle=oracle.json_exact(truth)))
            results.append(ref);print(label,"independent full Fraction",len(rows)*12,"native",native_pair,flush=True)
        # This pure-array candidate call is not a native performance result.
        job=c.make_request(frozen,time.perf_counter_ns()+30_000_000_000)
        prediction=c.solve_arrays(target,reference,job)
        prediction["kind"]="offline_pure_array_C_check_not_actual_Blender_or_timing"
        prediction_ref=save(OUT/"OFFLINE_C_PREDICTION.json",prediction)
        report.update(status="pass",input_manifest=artifact(FROZEN),selection_freeze=selection_ref,independent_Cube_shape=cube,
            pure_candidate_prediction=prediction_ref,full_independent_feature_pairs=sum(len(v)*12 for v in selected.values()),
            oracle_source=artifact(oracle.__file__),candidate_source=artifact(c.__file__),
            historical_true_geometry_unchanged=True)
        save(OUT/"REFERENCE.json",report)
        check=verify(prediction,OUT/"REFERENCE.json",require_native=False)
        report["pure_candidate_QA"]=check
    except Exception:report["status"]="fail";report["traceback"]=traceback.format_exc()
    report.update(wall_s=time.perf_counter()-began,CPU_s=time.process_time()-cpu)
    ref=save(OUT/"RESULTS.json",report);print(json.dumps(dict(status=report["status"],receipt=ref)))
    return report

def verify(receipt,reference=None,*,require_native=True):
    result=json.loads(Path(receipt).read_bytes())if isinstance(receipt,(str,Path))else receipt
    doc=json.loads(Path(reference or OUT/"RESULTS.json").read_bytes());assert doc["status"]=="pass"
    checked(doc["input_manifest"]);frozen=json.loads(Path(doc["input_manifest"]["path"]).read_bytes())
    assert result["status"]=="complete"and result["nearer"]==frozen["nearer"]
    if require_native:
        assert result["schema"]=="m6-034-native-vectorized-c-v1"
        bind=result["binding"];assert(bind["frame"],bind["subframe"],bind["scale_length"])==(frozen["frame"],frozen["subframe"],frozen["scale_length"])
        assert bind["both_regions_same_acquisition"]and bind["shared_reference_reads"]==1 and bind["source_read_only"]
        for actual in bind["objects"]:
            expected=frozen["objects"][actual["name"]]
            for key in("evaluated_world_f64_le_sha256","native_faces_i32_le_sha256","vertex_count","triangle_count","matrix_world","visible_get"):
                assert binary(actual[key])==binary(expected[key]),(actual["name"],key)
        w=result["work"]
        assert w["native_business_calls"]==w["evaluated_mesh_sets_read"]==w["vectorized_two_region_mask_calls"]==w["source_verification_cycles"]==1
        assert w["to_mesh_calls"]==w["vertex_foreach_reads"]==w["triangle_foreach_reads"]==2
    checks=[]
    assert [r["label"]for r in result["regions"]]==frozen["labels"]
    for row,ref in zip(result["regions"],doc["regions"]):
        checked(ref);truth=json.loads(Path(ref["path"]).read_bytes())["oracle"];label=row["label"]
        assert row["status"]=="measured"
        assert row["selection"]["source_triangle_ids"]==truth["selected_source_triangle_ids"]
        fact=row["fact"];assert fact["canonical_native_triangle_rows"]==truth["canonical_native_triangle_rows"]
        assert Q(fact["exact_squared_distance_m2"])==Q(truth["distance_squared"])
        assert fact["distance_m"].hex()==truth["correctly_rounded_distance_m"].hex()
        exact_points=truth["one_independent_witness"]
        assert [list(map(Q,fact["source_point_exact_m"])),list(map(Q,fact["reference_point_exact_m"]))]==[list(map(Q,p))for p in exact_points]
        assert binary(fact["source_point_world_m"])==binary([float(Q(x))for x in exact_points[0]])
        assert binary(fact["reference_point_world_m"])==binary([float(Q(x))for x in exact_points[1]])
        assert fact["direction_world"]==[0.,0.,1.]
        assert fact["threshold_met"]is(Q(fact["distance_exact_m"])>=Q(frozen["threshold_m"]))
        assert sorted({p[0]for p in truth["native_minimizing_pairs"]})==fact["source_witness_triangle_ids"]
        assert sorted({p[1]for p in truth["native_minimizing_pairs"]})==fact["reference_witness_triangle_ids"]
        checks.append(dict(label=label,source_triangles=row["selection"]["triangle_count"],canonical_native_rows=fact["canonical_native_triangle_rows"],
            exact_squared=fact["exact_squared_distance_m2"],distance_m=fact["distance_m"],all_exact_and_float_witness_checks=True))
    return dict(status="pass",actual_native_receipt=require_native,checks=checks,reference=artifact(reference or OUT/"RESULTS.json"))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--verify",type=Path);p.add_argument("--output",type=Path);a=p.parse_args()
    if a.verify:
        answer=verify(a.verify)
        if a.output:print(json.dumps(save(a.output,answer)))
        else:print(json.dumps(answer))
    else:raise SystemExit(prepare()["status"]!="pass")
