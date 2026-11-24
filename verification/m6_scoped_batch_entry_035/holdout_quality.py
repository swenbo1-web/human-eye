"""Independent exact point memberships and complete holdout body validation.

This supplements the complete triangle-pair oracle with a separate per-point
closed-hull check of every selected source triangle and each Cube triangle.
It never runs Blender or production and never changes the frozen holdout.
"""
from fractions import Fraction as Q
import importlib.util
import json
from pathlib import Path
import sys
import time

HERE=Path(__file__).resolve().parent
OUT=HERE/"private/holdout"

def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m

holdout=module("_035_frozen_holdout",HERE/"holdout.py")

def derive():
    began,cpu=time.perf_counter(),time.process_time();frozen=holdout.load()
    raw=json.loads(Path(frozen["terminal"]["path"]).read_bytes());objects={o["name"]:o for o in raw["objects"]}
    oracle=module("_035_point_membership_fraction",HERE.parent/"m6_bvh_witness_projection_029/oracle.py")
    rows={}
    for label in frozen["labels"]:
        expected=frozen["regions"][label]
        proof=json.loads(holdout.checked(expected["independent_exact"]).read_bytes())["oracle"]
        points=[tuple(map(Q,p))for p in proof["one_independent_witness"]]
        membership={}
        for side,(name,point)in enumerate(zip((frozen["target"],frozen["reference"]),points)):
            source=objects[name]["evaluated"];vertices=source["vertices_world_m"];faces=source["triangles"]
            candidates=expected["triangle_ids"]if side==0 else list(range(len(faces)))
            associated=sorted({v for row in candidates for v in faces[row]})
            triangle_ids=[]
            for index in candidates:
                triangle=tuple(tuple(Q(x)for x in vertices[v])for v in faces[index])
                if oracle.point_hull(point,oracle.hull(triangle))[0]==0:triangle_ids.append(index)
            vertex_ids=[v for v in associated if tuple(Q(x)for x in vertices[v])==point]
            membership["a"if side==0 else"b"]=dict(source_triangle_indices=triangle_ids,source_vertex_indices=vertex_ids,
                exact_point=[str(x)for x in point],complete_candidate_triangle_count=len(candidates))
        assert membership["a"]["source_triangle_indices"]==expected["source_witness_triangle_ids"]
        assert membership["b"]["source_triangle_indices"]==expected["cube_witness_triangle_ids"]
        assert membership["a"]["source_vertex_indices"]==expected["source_witness_vertex_ids"]
        producer=json.loads(holdout.checked(expected["historical_producer"]["copy"]).read_bytes())
        for side in("a","b"):
            old=producer["source_mapping"]["nearest_witness"][side]
            assert membership[side]["source_triangle_indices"]==old["source_triangle_indices"]
            assert membership[side]["source_vertex_indices"]==old["source_vertex_indices"]
        rows[label]=dict(point_membership=membership,canonical_native_triangle_rows=expected["canonical_native_triangle_rows"],
            complete_selected_region_triangle_ids=expected["triangle_ids"],complete_selected_region_vertex_ids=expected["associated_source_vertex_ids"])
    return dict(status="pass",kind="independent_exact_point_membership_on_complete_selected_native_triangle_domains",
        source=holdout.artifact(__file__),holdout_source=holdout.artifact(holdout.__file__),frozen=holdout.artifact(OUT/"FROZEN.json"),
        terminal=frozen["terminal"],oracle_source=holdout.artifact(oracle.__file__),regions=rows,
        candidate_triangle_membership_tests=sum(v["point_membership"][s]["complete_candidate_triangle_count"]for v in rows.values()for s in("a","b")),
        Blender=0,production_runs=0,wall_s=time.perf_counter()-began,CPU_s=time.process_time()-cpu)

def verify_region(label,body,quality=None):
    result=holdout.verify_region(label,body)
    quality=json.loads((OUT/"MEMBERSHIPS.json").read_bytes())if quality is None else quality
    holdout.checked(quality["frozen"]);expected=quality["regions"][label]
    mapping=body["source_mapping"]["region"]
    assert mapping["submesh_to_source_triangle_indices"]==expected["complete_selected_region_triangle_ids"]
    assert mapping["submesh_to_source_vertex_indices"]==expected["complete_selected_region_vertex_ids"]
    frozen=holdout.load();source=json.loads(Path(frozen["terminal"]["path"]).read_bytes())
    faces=next(o for o in source["objects"]if o["name"]==frozen["target"])["evaluated"]["triangles"]
    selected=expected["complete_selected_region_triangle_ids"];vertex_ids=expected["complete_selected_region_vertex_ids"];index={v:i for i,v in enumerate(vertex_ids)}
    assert mapping["triangles_source_vertices"]==[faces[i]for i in selected]
    assert mapping["triangles_submesh_vertices"]==[[index[v]for v in faces[i]]for i in selected]
    for side in("a","b"):
        actual=body["source_mapping"]["nearest_witness"][side];wanted=expected["point_membership"][side]
        assert actual["source_triangle_indices"]==wanted["source_triangle_indices"]
        assert actual["source_vertex_indices"]==wanted["source_vertex_indices"]
    result.update(all_native_triangles_vertices_and_compact_maps_checked=True,independent_exact_membership=holdout.artifact(OUT/"MEMBERSHIPS.json"))
    return result

if __name__=="__main__":
    quality=derive()
    ref=holdout.save(OUT/"MEMBERSHIPS.json",quality)
    frozen=holdout.load();checks=[]
    for label in frozen["labels"]:
        body=json.loads(Path(frozen["regions"][label]["historical_producer"]["copy"]["path"]).read_bytes())
        checks.append(verify_region(label,body,quality))
    report=dict(status="pass",memberships=ref,historical_body_API_checks=checks,source=holdout.artifact(__file__),Blender=0,production_runs=0)
    print(json.dumps(holdout.save(OUT/"QUALITY_TOOL_CHECK.json",report)))
