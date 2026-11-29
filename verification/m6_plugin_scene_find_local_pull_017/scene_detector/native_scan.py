"""Read actual Blender surface records for the 017 whole-object detector."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns, process_time_ns

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np

HERE = Path(__file__).resolve().parent
LEGACY = HERE.parents[1] / "m6_plugin_reference_contour_011"
sys.path[:0] = [str(HERE),str(LEGACY)]
from contour_blender import source_arrays
from geometry import MAX_DETAILS,PATCH_SEPARATION,scan,views

RESULT_DIR = Path("D:/HumanEye/runs/M6-PLUGIN-SCENE-FIND-LOCAL-PULL-017/scene")
MAX_VERTS = 150_000
MAX_FACES = 250_000
MAX_VISIBLE = 128
MIN_LOCAL_CURRENT_ROWS = 3
MAX_VERIFICATION_TRIALS = 48


def write(path, body):
    with path.open("x",encoding="utf8",newline="\n") as stream:
        json.dump(body,stream,ensure_ascii=False,allow_nan=False,separators=(",",":"))
        stream.write("\n")


def select_subject(visible,depsgraph):
    ranked=[]
    for object in visible:
        sample=object.evaluated_get(depsgraph)
        corners=np.array(sample.bound_box,dtype=np.float64)
        matrix=np.array(sample.matrix_world,dtype=np.float64)
        extent=np.ptp(corners @ matrix[:3,:3].T+matrix[:3,3],axis=0)
        if extent[2] > .20*max(extent[:2]) and extent[2]>0:
            ranked.append((float(extent[2]),object))
    ranked.sort(key=lambda item:(-item[0],item[1].name))
    if not ranked or len(ranked)>1 and ranked[1][0]>=.83*ranked[0][0]:
        return None
    return ranked[0][1]


def sample_surface(tree,view):
    depth=np.full((view.height,view.width),np.inf,np.float64)
    align=np.zeros(depth.shape,dtype=np.float32)
    front=np.zeros((view.height,view.width,3),dtype=np.float32)
    center=view.center
    back=view.back
    ray=Vector(-back)
    horizontal=(np.arange(view.width,dtype=np.float64)+.5-view.width/2)*view.step
    horizontal=horizontal[:,None]*view.right
    up=Vector((0.0,0.0,1.0))
    horizontal_vectors=[Vector(center+pos) for pos in horizontal]
    for row in range(view.height):
        z=(.5*view.height-row-.5)*view.step*up
        for col,start in enumerate(horizontal_vectors):
            location,normal,tri,distance=tree.ray_cast(start+z,ray)
            if tri is not None:
                depth[row,col]=distance
                align[row,col]=abs(float(normal.dot(ray)))
                front[row,col]=tuple(normal)
    return depth,align,front


def located(view,r,c,tree):
    origin,direction=view.ray(r,c)
    pos,_,tri,z=tree.ray_cast(Vector(origin),Vector(direction))
    return origin,direction,pos,tri,z


def witness(scene,depsgraph,obj,world,faces,polys,tree,view,row,col,accuracy):
    origin,direction,point,tri,distance=located(view,row,col,tree)
    if tri is None:
        return {"status":"missing_subject_surface"}
    outcome=scene.ray_cast(depsgraph,Vector(origin),Vector(direction))
    if not outcome[0]:
        return {"status":"same_surface_not_bound"}
    _,first,_,poly,owner,_=outcome
    if owner.original!=obj:
        return {"status":"blocked_by_other_scene_geometry","nearer_owner":owner.name,
                "distance_before_subject_world":float((point-first).length)}
    if int(polys[tri]) != poly or (point-first).length > accuracy:
        return {"status":"nearest_hit_not_bound_to_source_triangle"}
    coords=world[faces[tri]]
    pos=np.array(first,dtype=np.float64)
    a,b=coords[1:]-coords[:1]
    (wb,wc),*_ =np.linalg.lstsq(np.column_stack((a,b)),pos-coords[0],rcond=None)
    bary=[float(1-wb-wc),float(wb),float(wc)]
    if min(bary)<-0.001 or np.linalg.norm(np.array(bary)@coords-pos)>accuracy:
        return {"status":"triangle_reconstruction_ambiguous"}
    return {"status":"verified_visible_native_surface","yaw":view.yaw,"pixel_rc":[float(row),float(col)],
            "xyz_world":pos.tolist(),"triangle":int(tri),"polygon":int(poly),
            "vertices":faces[tri].tolist(),"barycentric":bary,"camera_ray_distance_world":float(distance)}


def broad_visibility(scene,depsgraph,obj,arrays,frames):
    facts={}
    for yaw,v in frames.items():
        rows,cols=np.nonzero(np.isfinite(arrays[yaw]))
        # Actual scene first-hit sample distributed across every fixed scan grid.
        sampled=set()
        blocked=[]
        other=set()
        known=0
        for r,c in zip(rows,cols,strict=True):
            group=(int(r)//16,int(c)//16)
            if group in sampled:
                continue
            sampled.add(group)
            origin,direction=v.ray(r,c)
            t=scene.ray_cast(depsgraph,Vector(origin),Vector(direction))
            if t[0] and t[4].original==obj:
                known+=1
            elif t[0]:
                other.add(t[4].name)
                blocked.append([int(r),int(c)])
        facts[str(yaw)]={"subject_raster_pixels":len(rows),"probed_source_cells":len(sampled),
                        "visible_cells":known,"blocked_cells":len(blocked),
                        "facing_blockers":sorted(other),"blocked_pixel_samples":blocked[:40]}
    return facts


def candidates_checked(candidates,scene,dg,obj,points,faces,polys,tree,frames,h,source,observation_id):
    used=[]
    conflicts=[]
    rays=0
    examined=0
    acc=max(h*2e-5,1e-7)
    # Avoid allowing one measurement type to occupy every detail slot.
    per_kind={"localized_outline_turn":0,"local_recess_of_visible_surface":0}
    for candidate in candidates:
        if len(used)>=MAX_DETAILS or examined>=MAX_VERIFICATION_TRIALS:
            break
        kind=candidate["kind"]
        if per_kind[kind]>=MAX_DETAILS//2:
            continue
        v=frames[candidate["yaw"]]
        _,_,p,tri,_=located(v,candidate["row"],candidate["column"],tree)
        if tri is None:
            continue
        center=np.asarray(p,dtype=np.float64)
        if any(np.linalg.norm(center-q)<PATCH_SEPARATION*h for q in (row[0] for row in used)):
            continue
        examined+=1
        checks=[witness(scene,dg,obj,points,faces,polys,tree,v,rr,cc,acc)
                for rr,cc in candidate["grid_samples"]]
        rays+=len(checks)
        positive=[x for x in checks if x["status"]=="verified_visible_native_surface"]
        blocked=sum(x["status"]=="blocked_by_other_scene_geometry" for x in checks)
        if len(positive)<MIN_LOCAL_CURRENT_ROWS or blocked>=len(positive):
            if blocked:
                conflicts.append({"yaw":v.yaw,"pixel_rc":[candidate["row"],candidate["column"]],
                     "kind":kind,"status":"unknown_due_to_obstruction","blocked_rays":blocked,
                     "provisional_support":len(positive)})
            continue
        anchor=positive[0]
        center=np.asarray(anchor["xyz_world"])
        cross=[]
        for yaw,current in frames.items():
            if yaw==v.yaw:
                continue
            row,col,_=current.project(center)
            if not (0<=row<current.height and 0<=col<current.width):
                continue
            probe=witness(scene,dg,obj,points,faces,polys,tree,current,float(row),float(col),acc)
            rays+=1
            if probe["status"]=="verified_visible_native_surface":
                if np.linalg.norm(np.asarray(probe["xyz_world"])-center) <= .012*h:
                    cross.append(probe)
            elif probe["status"]=="blocked_by_other_scene_geometry":
                cross.append({**probe,"yaw":yaw,"pixel_rc":[float(row),float(col)]})
        visible=[v2 for v2 in cross if v2["status"]=="verified_visible_native_surface"]
        extent=candidate["extent_px"]
        pad=7
        window=[max(0,extent[0]-pad),max(0,extent[1]-pad),
                min(v.width,extent[2]+pad),min(v.height,extent[3]+pad)]
        key=(source,observation_id,kind,v.yaw,*anchor["pixel_rc"],anchor["triangle"])
        handle="region-"+hashlib.sha256(json.dumps(key).encode()).hexdigest()[:18]
        evidence={**{k:value for k,value in candidate.items() if k!="grid_samples"},
                  "evidence_ref":handle,"crop_window_xyxy":window,
                  "representative_world":center.tolist(),
                  "position_height_fraction_from_bottom":float((center[2]-points[:,2].min())/h),
                  "status":"review_candidate_with_observed_geometry",
                  "interpretation":"A real local surface observation. Design intent and an actionable defect are not established.",
                  "checks":{"native_visible_samples":len(positive),"local_attempts":len(checks),
                            "blocked_local_samples":blocked,"visible_yaw_degrees":[v.yaw,*[row["yaw"] for row in visible]],
                            "partly_obstructed":bool(blocked or len(visible)!=len(cross))},
                  "witnesses":positive,"same_surface_other_views":cross}
        per_kind[kind]+=1
        used.append((center,evidence))
    return [row[1] for row in used],conflicts,{"candidate_visibility_rays":rays,"regions_examined":examined}


def crop_visibility(scene,dg,obj,details,depths,frames,accuracy):
    masks={}
    checked=0
    for detail in details:
        x0,y0,x1,y1=detail["crop_window_xyxy"]
        yaw=detail["yaw"]
        view=frames[yaw]
        depth=depths[yaw][y0:y1,x0:x1]
        mask=np.zeros(depth.shape,dtype=np.uint8)
        for row,col in zip(*np.nonzero(np.isfinite(depth)),strict=True):
            origin,direction=view.ray(y0+row,x0+col)
            hit=scene.ray_cast(dg,Vector(origin),Vector(direction))
            checked+=1
            # A different first owner, or a misaligned subject first hit, is unavailable.
            matched=hit[0] and hit[4].original==obj and abs((hit[1]-Vector(origin)).length-depth[row,col])<=accuracy
            mask[row,col]=1 if matched else 2
        masks[detail["evidence_ref"]]=mask
        detail["crop_screenspace_coverage"]={"known_subject_pixels":int(np.count_nonzero(mask==1)),
                                             "unavailable_subject_pixels":int(np.count_nonzero(mask==2))}
    return masks,checked


def run(path):
    started=perf_counter_ns()
    cpu=process_time_ns()
    p=Path(path).resolve(strict=True)
    root=RESULT_DIR.resolve(strict=True)
    if not p.is_relative_to(root):
        raise ValueError("scene_detector_output_not_owned")
    job=json.loads(p.read_bytes())
    if Path(bpy.data.filepath).resolve(strict=True)!=Path(job["owned_blend"]).resolve(strict=True):
        raise ValueError("wrong_owned_current_scene")
    if "owned_blender_pid" in job and os.getpid()!=job["owned_blender_pid"]:
        raise ValueError("wrong_owned_blender_process")
    dg=bpy.context.evaluated_depsgraph_get()
    scene=bpy.context.scene
    scopes=[o for o in bpy.context.view_layer.objects if o.type=="MESH" and o.visible_get() and not o.hide_render]
    if len(scopes)>MAX_VISIBLE:
        raise ValueError("current_scene_expansion_budget_exceeded")
    obj=select_subject(scopes,dg)
    if obj is None:
        write(p.parent/"NATIVE.json",{"status":"unknown","reason":"principal_whole_subject_ambiguous"})
        return
    local,world,faces,polys,matrix,source=source_arrays(obj,dg)
    if len(world)>MAX_VERTS or len(faces)>MAX_FACES:
        raise ValueError("primary_native_mesh_budget")
    h,cameras=views(world)
    start_tree=perf_counter_ns()
    tree=BVHTree.FromPolygons([Vector(x) for x in world],faces.tolist(),all_triangles=True)
    start_raster=perf_counter_ns()
    depths,align,normals={},{},{}
    for a,v in cameras.items():
        depths[a],align[a],normals[a]=sample_surface(tree,v)
    raster_time=perf_counter_ns()-start_raster
    mark=perf_counter_ns()
    candidates=scan(depths,align,cameras,h)
    theoretical_time=perf_counter_ns()-mark
    mark=perf_counter_ns()
    covered=broad_visibility(scene,dg,obj,depths,cameras)
    obs_id=hashlib.sha256(f"{os.getpid()}|{started}|{source}".encode()).hexdigest()
    details,unresolved,verified=candidates_checked(candidates,scene,dg,obj,world,faces,polys,tree,cameras,h,source,obs_id)
    scene_time=perf_counter_ns()-mark
    mark=perf_counter_ns()
    crops,crop_rays=crop_visibility(scene,dg,obj,details,depths,cameras,max(h*2e-5,1e-7))
    crop_visibility_time=perf_counter_ns()-mark
    save_start=perf_counter_ns()
    with (p.parent/"SURFACES.npz").open("xb") as stream:
        np.savez_compressed(stream,**{f"depth_{a}":depths[a] for a in cameras},
                            **{f"normal_{a}":normals[a] for a in cameras},
                            **{f"visibility_{ref}":mask for ref,mask in crops.items()})
    packet={"status":"observed_whole_subject","source_object":obj.name,"source_uid":str(obj.session_uid),
        "source_sha256":source,"observation_id":obs_id,"native_pid":os.getpid(),"whole_object_height_scene_units":h,
        "observed_scene_object_count":len(scene.objects),"visible_meshes_bound_sampled":len(scopes),
        "full_expanded_source_count":1,"source_vertices":len(world),"source_triangles":len(faces),
        "raw_candidate_regions":len(candidates),"registered_views":{str(k):v.public() for k,v in cameras.items()},
        "coverage":covered,"verified_candidates":details,"visibility_unknown_regions":unresolved,
        "scope":"All heights of the principal visible mesh, fixed orthographic yaw orbit. Visible samples only.",
        "reference_comparison_used":False,
        "artistic_defect_confirmed":False,
        "work":{"source_and_registration_ns":start_tree-started,"tree_build_ns":start_raster-start_tree,"sampling_ns":raster_time,
                "scoring_ns":theoretical_time,"scene_visibility_ns":scene_time,
                "crop_visibility_ns":crop_visibility_time,"crop_visibility_rays":crop_rays,
                "depth_artifact_ns":perf_counter_ns()-save_start,
                "subject_bvh_rays":sum(v.width*v.height for v in cameras.values()),
                "whole_scene_coarse_rays":sum(x["probed_source_cells"] for x in covered.values()),**verified},
        "blender_wall_ns":perf_counter_ns()-started,"blender_process_cpu_ns":process_time_ns()-cpu}
    write(p.parent/"NATIVE.json",packet)
    print("M6_017_SCENE="+json.dumps({"status":packet["status"],"regions":len(details),"native_pid":os.getpid()}),flush=True)


if "REQUEST" in globals():
    run(REQUEST)
elif __name__=="__main__":
    argv=sys.argv[sys.argv.index("--")+1:]
    run(argv[0])
