"""034 strong native comparator: one evaluated mesh set, simultaneous masks.

The exact shortcut is deliberately restricted to a proved closed unit Cube,
an interior selected region with a unique highest vertex, and a strictly
closer +Z face. There is no sequential acquisition or approximate fallback.
Importing this module does not access Blender; only run(request) does.
"""
from fractions import Fraction as Q
import hashlib
from itertools import product
import json
import math
import time

import numpy as np

SCHEMA="m6-034-native-vectorized-c-v1"

class Unavailable(ValueError):pass

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()

def make_request(frozen,deadline_ns):
    """Whitelist input selectors and source bindings; never pass archived truth."""
    labels=list(frozen["labels"])
    return dict(target=frozen["target"],reference=frozen["reference"],labels=labels,
        boxes=[frozen["regions"][label]["box_m"]for label in labels],
        objects={name:{key:value for key,value in frozen["objects"][name].items()if key in
            ("vertex_count","triangle_count","matrix_world","visible_get","evaluated_world_f64_le_sha256","native_faces_i32_le_sha256")}
            for name in (frozen["target"],frozen["reference"])},frame=frozen["frame"],subframe=frozen["subframe"],
        scale_length=frozen["scale_length"],threshold_m=frozen["threshold_m"],deadline_ns=deadline_ns,
        max_response_bytes=8*1024*1024,limits=dict(max_source_vertices=500000,max_source_triangles=1000000,max_region_triangles=4096,max_reference_triangles=4096,
            max_measurement_faces=4096,max_triangle_pairs=16384))

def check_deadline(job):
    if type(job.get("deadline_ns"))is not int or time.perf_counter_ns()>=job["deadline_ns"]:
        raise Unavailable("original_absolute_deadline_exceeded")

def array_identity(world,faces):
    return dict(vertex_count=len(world),triangle_count=len(faces),
        evaluated_world_f64_le_sha256=hashlib.sha256(np.ascontiguousarray(world,dtype="<f8").tobytes()).hexdigest(),
        native_faces_i32_le_sha256=hashlib.sha256(np.ascontiguousarray(faces,dtype="<i4").tobytes()).hexdigest())

def world_coordinates(local,matrix,scale=1.):
    # Match the original host's sum order explicitly; do not use matmul/FMA.
    m=np.asarray(matrix,dtype=np.float64);v=np.asarray(local,dtype=np.float64)
    return (((v[:,0,None]*m[None,:3,0]+v[:,1,None]*m[None,:3,1])+v[:,2,None]*m[None,:3,2])+m[None,:3,3])*scale

def cube_proof(vertices,faces):
    points=[tuple(Q(float(x))for x in p)for p in vertices]
    if len(points)!=8 or set(points)!=set(product((Q(-1),Q(1)),repeat=3))or len(faces)!=12:
        raise Unavailable("reference_not_the_proved_unit_Cube")
    sides={}
    for index,raw in enumerate(faces):
        tri=[points[int(i)]for i in raw]
        if len(set(tri))!=3:raise Unavailable("degenerate_Cube_face")
        planes=[(axis,sign)for axis in range(3)for sign in (Q(-1),Q(1))if all(p[axis]==sign for p in tri)]
        if len(planes)!=1:raise Unavailable("Cube_triangle_not_on_unique_face")
        axis,sign=planes[0];axes=[a for a in range(3)if a!=axis]
        area=(tri[1][axes[0]]-tri[0][axes[0]])*(tri[2][axes[1]]-tri[0][axes[1]])-(tri[1][axes[1]]-tri[0][axes[1]])*(tri[2][axes[0]]-tri[0][axes[0]])
        if abs(area)!=4:raise Unavailable("Cube_face_triangle_area_not_half_square")
        sides.setdefault((axis,int(sign)),[]).append((index,set(tri)))
    if len(sides)!=6:raise Unavailable("Cube_missing_side")
    proof=[]
    for (axis,sign),triangles in sorted(sides.items()):
        if len(triangles)!=2:raise Unavailable("Cube_side_multiplicity")
        a,b=triangles;shared=a[1]&b[1];union=a[1]|b[1]
        if len(shared)!=2 or len(union)!=4:raise Unavailable("Cube_side_coverage")
        p,q=tuple(shared);axes=[k for k in range(3)if k!=axis]
        if not all(p[k]!=q[k]for k in axes):raise Unavailable("Cube_shared_edge_not_square_diagonal")
        proof.append(dict(axis=axis,coordinate=sign,native_triangle_rows=[a[0],b[0]],square_fully_covered=True))
    return dict(status="proved",unit_axis_aligned_closed_surface=True,sides=proof,
        geometry_sha256=hashlib.sha256(canonical(dict(vertices=[[str(x)for x in p]for p in points],faces=np.asarray(faces).tolist()))).hexdigest())

def inside_xy(point,triangle):
    def area(a,b,c):return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    sign=area(*triangle)
    return sign!=0 and all(sign*area(a,b,point)>=0 for a,b in zip(triangle,triangle[1:]+triangle[:1]))

def solve_arrays(target,reference,job,*,deadline=lambda:None):
    """Pure detached-array implementation; both masks are computed together."""
    work=dict(vectorized_two_region_mask_calls=1,selected_fact_solves=0);timings={}
    t=time.perf_counter_ns();world=np.asarray(target["vertices_world"],dtype=np.float64);faces=np.asarray(target["triangles"],dtype=np.int32)
    rv=np.asarray(reference["vertices_world"],dtype=np.float64);rf=np.asarray(reference["triangles"],dtype=np.int32)
    boxes=job["boxes"];labels=job["labels"]
    if len(boxes)!=2 or len(labels)!=2:raise Unavailable("fixed_two_region_count_required")
    lows=np.asarray([b["min"]for b in boxes],dtype=np.float64);highs=np.asarray([b["max"]for b in boxes],dtype=np.float64)
    if lows.shape!=(2,3)or highs.shape!=(2,3)or not np.all(np.isfinite(lows))or not np.all(np.isfinite(highs))or np.any(lows>highs):
        raise Unavailable("invalid_closed_box")
    within=np.all((world[:,None,:]>=lows[None,:,:])&(world[:,None,:]<=highs[None,:,:]),axis=2)
    masks=np.all(within[faces],axis=1)
    selections=[np.flatnonzero(masks[:,i])for i in range(2)]
    timings["two_region_mask_ns"]=time.perf_counter_ns()-t;deadline()
    t=time.perf_counter_ns();proof=cube_proof(rv,rf);timings["Cube_exact_shape_proof_ns"]=time.perf_counter_ns()-t
    regions=[]
    for label,box,rows in zip(labels,boxes,selections):
        deadline();t=time.perf_counter_ns()
        selection=dict(source_triangle_ids=rows.tolist(),triangle_count=len(rows),source_index_domain="zero_based_current_evaluated_triangle_rows")
        if len(rows)==0:
            regions.append(dict(label=label,status="empty",selection=selection));continue
        try:
            if len(rows)>job["limits"]["max_region_triangles"]:raise Unavailable("region_original_triangle_budget")
            if len(rows)+len(rf)>job["limits"]["max_measurement_faces"]or len(rows)*len(rf)>job["limits"]["max_triangle_pairs"]:
                raise Unavailable("region_original_measurement_budget")
            ids=np.unique(faces[rows]);selection["associated_vertex_count"]=len(ids)
            maxz=np.max(world[ids,2]);winners=ids[world[ids,2]==maxz]
            if len(winners)!=1:raise Unavailable("shortcut_requires_unique_highest_vertex")
            vertex=int(winners[0]);p=tuple(Q(float(x))for x in world[vertex]);q=p[:2]+(Q(1),);distance=1-p[2]
            if distance<=0:raise Unavailable("shortcut_requires_strict_interior_top_gap")
            lower,upper=[tuple(Q(float(x))for x in box[k])for k in ("min","max")]
            plane_bounds={}
            for axis in range(3):
                for sign in (-1,1):
                    bound=max(Q(0),lower[axis]-sign,sign-upper[axis])
                    if(axis,sign)==(2,1):bound=distance
                    elif bound<=distance:raise Unavailable("another_Cube_side_not_strictly_farther")
                    plane_bounds[f"{axis}:{sign}"]=str(bound)
            source_rows=[int(i)for i in rows if vertex in faces[i]]
            reference_rows=[]
            for i,face in enumerate(rf):
                tri=[tuple(Q(float(x))for x in rv[int(v)])for v in face]
                if all(v[2]==1 for v in tri)and inside_xy(q,tri):reference_rows.append(i)
            if not source_rows or not reference_rows:raise Unavailable("exact_native_witness_membership_unproved")
            a,b=min(source_rows),min(reference_rows)
            fact=dict(distance_m=float(distance),distance_exact_m=str(distance),exact_squared_distance_m2=str(distance*distance),
                source_point_world_m=[float(x)for x in p],reference_point_world_m=[float(x)for x in q],
                source_point_exact_m=[str(x)for x in p],reference_point_exact_m=[str(x)for x in q],direction_world=[0.,0.,1.],
                canonical_native_triangle_rows=[a,b],source_witness_triangle_ids=source_rows,reference_witness_triangle_ids=reference_rows,
                max_z_source_vertex=vertex,threshold_m=job["threshold_m"],threshold_met=distance>=Q(float(job["threshold_m"])),
                exact_global_surface_proof=dict(method="proved_Cube_six_faces_and_unique_highest_selected_vertex",plane_lower_bounds_m=plane_bounds))
            regions.append(dict(label=label,status="measured",selection=selection,fact=fact));work["selected_fact_solves"]+=1
        except Unavailable as error:regions.append(dict(label=label,status="unavailable",reason=str(error),selection=selection))
        timings[label+"_exact_fact_ns"]=time.perf_counter_ns()-t
    measured=[r for r in regions if r["status"]=="measured"]
    return dict(status="complete"if len(measured)==2 else"partial",regions=regions,Cube_shape_proof=proof,
        nearer=min(measured,key=lambda r:Q(r["fact"]["distance_exact_m"]))["label"]if len(measured)==2 else None,work=work,timings=timings,
        applicability="proved fixed unit Cube; closed-box subsets with unique highest vertex and strictly farther five other faces")

def run(job):
    """One native business call; no bpy access occurs anywhere else in module."""
    import bpy
    began,cpu=time.perf_counter_ns(),time.process_time_ns();work=dict(native_business_calls=1,evaluated_mesh_sets_read=1,
        to_mesh_calls=0,calc_loop_triangles_calls=0,vertex_foreach_reads=0,triangle_foreach_reads=0,source_verification_cycles=1)
    result=dict(schema=SCHEMA,status="unknown",regions=[]);timings={}
    try:
        check_deadline(job)
        if set(job)-{"target","reference","labels","boxes","objects","frame","subframe","scale_length","threshold_m","deadline_ns","limits","max_response_bytes"}:
            raise Unavailable("unexpected_non_input_job_fields")
        scene=bpy.context.scene;graph=bpy.context.evaluated_depsgraph_get()
        context=(int(scene.frame_current),float(scene.frame_subframe),float(scene.unit_settings.scale_length))
        if context!=(job["frame"],job["subframe"],job["scale_length"]):raise Unavailable("fixed_frame_or_unit_binding_changed")
        arrays={};guards={};bindings=[];t=time.perf_counter_ns()
        for name in (job["target"],job["reference"]):
            check_deadline(job);obj=bpy.data.objects.get(name)
            if obj is None or obj.type!="MESH":raise Unavailable("named_source_unavailable")
            # Fixed static scope: hidden reference must be equivalently readable.
            if obj.parent is not None or len(obj.modifiers)or obj.animation_data is not None or obj.data.shape_keys is not None:
                raise Unavailable("source_outside_fixed_independent_static_scope")
            original_matrix=[[float(x)for x in row]for row in obj.matrix_world]
            guards[name]=(obj.as_pointer(),obj.data.as_pointer(),original_matrix)
            evaluated=obj.evaluated_get(graph);mesh=None
            try:
                mesh=evaluated.to_mesh();work["to_mesh_calls"]+=1
                if mesh is None:raise Unavailable("evaluated_mesh_unavailable")
                mesh.calc_loop_triangles();work["calc_loop_triangles_calls"]+=1
                nv,nf=len(mesh.vertices),len(mesh.loop_triangles)
                if nv>job["limits"]["max_source_vertices"]or nf>job["limits"]["max_source_triangles"]:raise Unavailable("source_original_limit")
                if name==job["reference"]and nf>job["limits"]["max_reference_triangles"]:raise Unavailable("reference_original_limit")
                local=np.empty(nv*3,dtype=np.float32);mesh.vertices.foreach_get("co",local);work["vertex_foreach_reads"]+=1
                faces=np.empty(nf*3,dtype=np.int32);mesh.loop_triangles.foreach_get("vertices",faces);work["triangle_foreach_reads"]+=1
                matrix=[[float(x)for x in row]for row in evaluated.matrix_world]
                world=world_coordinates(local.reshape((-1,3)),matrix,job["scale_length"])
                triangles=faces.reshape((-1,3));identity=array_identity(world,triangles);expected=job["objects"][name]
                if any(identity[k]!=expected[k]for k in identity)or matrix!=expected["matrix_world"]:raise Unavailable("actual_native_tensor_or_matrix_binding_changed")
                if bool(obj.visible_get())!=expected["visible_get"]:raise Unavailable("visibility_binding_changed")
                library=str(getattr(getattr(obj,"library",None),"filepath",""))
                oid="blender:"+hashlib.sha256(canonical([library,str(obj.name_full)])).hexdigest()
                bindings.append(dict(name=name,object_id=oid,actual_instance=str(obj.as_pointer()),matrix_world=matrix,
                    evaluated=bool(evaluated.is_evaluated),visible_get=bool(obj.visible_get()),**identity))
                arrays[name]=dict(vertices_world=world,triangles=triangles)
            finally:
                if mesh is not None:evaluated.to_mesh_clear()
        timings["one_mesh_set_capture_and_binding_ns"]=time.perf_counter_ns()-t;check_deadline(job)
        if sum(len(x["vertices_world"])for x in arrays.values())>job["limits"]["max_source_vertices"]or sum(len(x["triangles"])for x in arrays.values())>job["limits"]["max_source_triangles"]:
            raise Unavailable("combined_source_original_limit")
        result=solve_arrays(arrays[job["target"]],arrays[job["reference"]],job,deadline=lambda:check_deadline(job))
        t=time.perf_counter_ns()
        if(int(scene.frame_current),float(scene.frame_subframe),float(scene.unit_settings.scale_length))!=context:raise Unavailable("global_context_changed_during_read")
        for name,(pointer,data_pointer,matrix)in guards.items():
            obj=bpy.data.objects.get(name)
            if obj is None or(obj.as_pointer(),obj.data.as_pointer(),[[float(x)for x in row]for row in obj.matrix_world])!=(pointer,data_pointer,matrix):
                raise Unavailable("global_source_replaced_or_changed_during_read")
        timings["final_same_generation_guard_ns"]=time.perf_counter_ns()-t
        result.update(schema=SCHEMA,binding=dict(frame=context[0],subframe=context[1],scale_length=context[2],objects=bindings,
            both_regions_same_acquisition=True,shared_reference_reads=1,source_read_only=True))
        result["work"].update(work);result["timings"].update(timings);check_deadline(job)
        t=time.perf_counter_ns();encoded=canonical(result)
        if len(encoded)>job["max_response_bytes"]:raise Unavailable("original_response_byte_budget")
        result["timings"]["encoding_budget_check_ns"]=time.perf_counter_ns()-t;result["encoded_bytes_before_timing_tail"]=len(encoded)
        check_deadline(job)
    except Unavailable as error:
        result=dict(schema=SCHEMA,status="unknown",reason=str(error),regions=[dict(label=x,status="unavailable",reason=str(error))for x in job.get("labels",[])],work=work,timings=timings)
    result.setdefault("timings",{}).update(total_native_wall_ns=time.perf_counter_ns()-began,total_native_CPU_ns=time.process_time_ns()-cpu)
    return result
