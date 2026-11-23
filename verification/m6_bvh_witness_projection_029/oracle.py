"""Independent Fraction closed-triangle oracle for 029, including degenerates.

The feature equations are the frozen independent 024 oracle's equations, copied
without its product loading or search code.  All ordered primitive pairs are
enumerated; only an independently computed exact integer AABB lower bound can
prove a pair cannot win.  No product predicate, tree, witness or bound seeds it.
"""
from __future__ import annotations

import argparse
from decimal import Decimal, localcontext
from fractions import Fraction as Q
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import struct
import sys
import time
import traceback

HERE = Path(__file__).resolve().parent
EQUATION_ORIGIN_SHA256 = "9db9f63a5c6509e40aa4e41ced03cb7d41b6ddc210842d101479440e659b6a12"


def add(a,b): return tuple(x+y for x,y in zip(a,b))
def sub(a,b): return tuple(x-y for x,y in zip(a,b))
def scale(a,t): return tuple(x*t for x in a)
def dot(a,b): return sum(x*y for x,y in zip(a,b))
def cross(a,b): return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
def squared(a,b): return dot(sub(a,b),sub(a,b))
def rational_point(p): return tuple(Q(x) for x in p)


def hull(points):
    points=tuple(dict.fromkeys(points))
    if len(points)==3 and any(cross(sub(points[1],points[0]),sub(points[2],points[0]))):
        return points
    return (min(points),max(points)) if min(points)!=max(points) else (min(points),)


def edges(points):
    return list(zip(points,points[1:]+points[:1])) if len(points)==3 else [points] if len(points)==2 else []


def point_segment(p,a,b):
    direction=sub(b,a);length=dot(direction,direction)
    t=max(Q(0),min(Q(1),dot(sub(p,a),direction)/length)) if length else Q(0)
    q=add(a,scale(direction,t))
    return squared(p,q),q


def inside_plane_triangle(p,tri):
    a,b,c=tri;u,v,w=sub(b,a),sub(c,a),sub(p,a)
    uu,uv,vv=dot(u,u),dot(u,v),dot(v,v);det=uu*vv-uv*uv
    s=(vv*dot(w,u)-uv*dot(w,v))/det;t=(uu*dot(w,v)-uv*dot(w,u))/det
    return s>=0 and t>=0 and s+t<=1


def point_hull(p,tri):
    candidates=[(squared(p,q),q) for q in tri]
    candidates += [point_segment(p,a,b) for a,b in edges(tri)]
    if len(tri)==3:
        normal=cross(sub(tri[1],tri[0]),sub(tri[2],tri[0]))
        q=sub(p,scale(normal,dot(sub(p,tri[0]),normal)/dot(normal,normal)))
        if inside_plane_triangle(q,tri):candidates.append((squared(p,q),q))
    return min(candidates)


def segment_segment(a,b,c,d):
    candidates=[]
    for p in (a,b):
        distance,q=point_segment(p,c,d);candidates.append((distance,p,q))
    for q in (c,d):
        distance,p=point_segment(q,a,b);candidates.append((distance,p,q))
    u,v,w=sub(b,a),sub(d,c),sub(a,c);uu,uv,vv=dot(u,u),dot(u,v),dot(v,v);det=uu*vv-uv*uv
    if det:
        s=(uv*dot(v,w)-vv*dot(u,w))/det;t=(uu*dot(v,w)-uv*dot(u,w))/det
        if 0<=s<=1 and 0<=t<=1:
            p,q=add(a,scale(u,s)),add(c,scale(v,t));candidates.append((squared(p,q),p,q))
    return min(candidates)


def segment_face_contact(a,b,tri):
    normal=cross(sub(tri[1],tri[0]),sub(tri[2],tri[0]))
    start,delta=dot(normal,sub(a,tri[0])),dot(normal,sub(b,a))
    if delta:
        t=-start/delta
        if 0<=t<=1:
            point=add(a,scale(sub(b,a),t))
            if inside_plane_triangle(point,tri):return point
    return None


def triangle_distance(first,second):
    a,b=hull(first),hull(second);result=[]
    for p in a:
        distance,q=point_hull(p,b);result.append((distance,p,q))
    for q in b:
        distance,p=point_hull(q,a);result.append((distance,p,q))
    for x,y in edges(a):
        if len(b)==3:
            p=segment_face_contact(x,y,b)
            if p is not None:result.append((Q(0),p,p))
        for z,w in edges(b):result.append(segment_segment(x,y,z,w))
    if len(a)==3:
        for x,y in edges(b):
            p=segment_face_contact(x,y,a)
            if p is not None:result.append((Q(0),p,p))
    return min(result)


def _boxes(vertices,faces,factor):
    integer=[tuple(int(x*factor) for x in p) for p in vertices]
    return [(tuple(min(integer[v][k] for v in face) for k in range(3)),
             tuple(max(integer[v][k] for v in face) for k in range(3))) for face in faces]


def exhaustive(left,right,*,use_bounds=True,checkpoint=None):
    started,cpu=time.perf_counter(),time.process_time()
    vertices=[[rational_point(p) for p in mesh.vertices] for mesh in (left,right)]
    faces=[list(mesh.faces) for mesh in (left,right)]
    if any(not f for f in faces):raise ValueError("nonempty_original_triangle_sets_required")
    first=[tuple(vertices[0][v] for v in face) for face in faces[0]]
    second=[tuple(vertices[1][v] for v in face) for face in faces[1]]
    factor=math.lcm(*(x.denominator for mesh in vertices for p in mesh for x in p))
    bounds=[_boxes(v,f,factor) for v,f in zip(vertices,faces)]
    factor_sq=factor*factor
    best=pair=witness=None;ties=[];solved=proved=visited=0
    for i,a in enumerate(first):
        alo,ahi=bounds[0][i]
        for j,b in enumerate(second):
            visited+=1
            if checkpoint is not None and visited%1024==0:checkpoint("independent_pair_enumeration")
            if use_bounds and best is not None:
                blo,bhi=bounds[1][j]
                lower=sum(max(alo[k]-bhi[k],blo[k]-ahi[k],0)**2 for k in range(3))
                if lower*best.denominator>best.numerator*factor_sq:
                    proved+=1;continue
            distance,p,q=triangle_distance(a,b);solved+=1
            if best is None or distance<best:
                best,pair,witness=distance,(i,j),(p,q);ties=[(i,j)]
            elif distance==best:
                ties.append((i,j))
    if solved+proved!=len(first)*len(second) or pair!=min(ties):raise AssertionError("independent_complete_pair_coverage_failed")
    return {"distance_squared":best,"input_pair":pair,"one_independent_witness":witness,
        "minimizing_input_pairs":ties,"full_pair_count":visited,"exact_feature_pairs":solved,
        "independent_AABB_proved_pairs":proved,"integer_frame_denominator":factor,
        "hulls":(first,second),"wall_s":time.perf_counter()-started,"CPU_s":time.process_time()-cpu,
        "proof":"every_original_ordered_triangle_pair_enumerated; only_exact_AABB_lower_strictly_above_an_independently_attained_upper_skipped"}


def nearest_float_sqrt(value):
    if value==0:return 0.0
    with localcontext() as context:
        context.prec=200;x=float((Decimal(value.numerator)/Decimal(value.denominator)).sqrt())
    for p in (x,math.nextafter(x,0.0),math.nextafter(x,math.inf)):
        lo=(Q(math.nextafter(p,0.0))+Q(p))/2;hi=(Q(p)+Q(math.nextafter(p,math.inf)))/2
        even=struct.unpack("<Q",struct.pack("<d",p))[0]%2==0
        if (value>lo*lo or even and value==lo*lo) and (value<hi*hi or even and value==hi*hi):return p
    raise AssertionError("independent_sqrt_rounding_cell_not_established")


def validate_exact_witness(reference,input_pair,points,left,right):
    pair=tuple(input_pair);points=tuple(rational_point(p) for p in points)
    if pair!=tuple(reference["input_pair"]):raise AssertionError("canonical_original_input_pair_changed")
    if squared(*points)!=reference["distance_squared"]:raise AssertionError("witness_squared_not_true_minimum")
    for side,(mesh,index) in enumerate(zip((left,right),pair)):
        tri=tuple(rational_point(mesh.vertices[v]) for v in mesh.faces[index])
        if point_hull(points[side],hull(tri))[0]!=0:raise AssertionError("exact_witness_not_on_its_original_triangle")
    return True


def json_exact(value):
    if isinstance(value,Q):return str(value)
    if isinstance(value,dict):return {k:json_exact(v) for k,v in value.items() if k!="hulls"}
    if isinstance(value,(list,tuple)):return [json_exact(v) for v in value]
    return value


def run(archive_path=None,output=None):
    started,cpu=time.perf_counter(),time.process_time()
    spec=importlib.util.spec_from_file_location("_oracle029_inputs",HERE/"inputs.py");inputs=importlib.util.module_from_spec(spec);sys.modules[spec.name]=inputs;spec.loader.exec_module(inputs)
    manifest=inputs.load(archive_path)
    out=Path(output).resolve() if output else HERE/"private/oracle"
    if not out.is_relative_to((HERE/"private").resolve()):raise ValueError("oracle_output_must_stay_in_029_private")
    out.mkdir(parents=True,exist_ok=False)
    def write(name,value):
        path=out/name
        with path.open("x",encoding="utf8",newline="\n") as stream:json.dump(json_exact(value),stream,ensure_ascii=False,indent=2,allow_nan=False);stream.write("\n")
        return inputs.artifact(path)
    plan=write("PLAN.json",{"kind":"independent_archived_Fraction_oracle_not_Blender_or_MCP",
        "manifest":inputs.artifact(archive_path or inputs.DEFAULT),"oracle_source":inputs.artifact(__file__),
        "inputs_source":inputs.artifact(inputs.__file__),"frozen_equation_origin_SHA256":EQUATION_ORIGIN_SHA256,
        "case_order":manifest["case_order"],"bounds_rule":"independent_complete_pair_integer_AABB_strict_lower_proof; equality_never_skipped",
        "known_upper_or_product_answer_seeded":False})
    completed=[]
    try:
        for case in manifest["case_order"]:
            left,right,metadata=inputs.case_meshes(case,manifest)
            result=exhaustive(left,right)
            result["canonical_native_source_triangle_pair"]=[metadata["sources"][s]["native_source_triangle_rows"][index] for s,index in enumerate(result["input_pair"])]
            result["canonical_native_polygon_pair"]=[None if metadata["sources"][s]["native_polygon_ids"] is None else metadata["sources"][s]["native_polygon_ids"][index] for s,index in enumerate(result["input_pair"])]
            validate_exact_witness(result,result["input_pair"],result["one_independent_witness"],left,right)
            result["correctly_rounded_distance_m"]=nearest_float_sqrt(result["distance_squared"])
            if case=="m4_independent_heavy" and result["distance_squared"]!=inputs.M4_SQUARED:
                raise AssertionError("independent_heavy_exact_distance_disagrees_with_sealed_reference")
            ref=write(case+".json",{"status":"pass","case":case,"source":metadata,"oracle":result})
            completed.append(ref)
            print(json.dumps({"case":case,"status":"pass","full_pair_count":result["full_pair_count"],"exact_feature_pairs":result["exact_feature_pairs"],"canonical_native_pair":result["canonical_native_source_triangle_pair"],"distance_m":result["correctly_rounded_distance_m"],"wall_s":result["wall_s"]}),flush=True)
        result={"status":"pass","plan":plan,"cases":completed,"case_count":len(completed),
            "wall_s":time.perf_counter()-started,"CPU_s":time.process_time()-cpu,"Blender":0,"MCP_calls":0,
            "production_geometry_calls":0,"kind":"independent_archived_exact_oracle"}
        return write("RESULT.json",result)
    except Exception as error:
        write("FAILURE.json",{"status":"fail","plan":plan,"completed":completed,"error":repr(error),"traceback":traceback.format_exc(),"wall_s":time.perf_counter()-started,"CPU_s":time.process_time()-cpu,"Blender":0})
        raise


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--archive",type=Path);parser.add_argument("--output",type=Path);args=parser.parse_args();print(json.dumps(run(args.archive,args.output)))
