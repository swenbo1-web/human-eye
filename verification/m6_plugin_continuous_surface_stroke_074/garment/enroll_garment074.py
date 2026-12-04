"""Freeze the clothing layer from the published current scene and its coarse observation."""
from collections import defaultdict, deque
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy
from mathutils import Vector
import numpy as np

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE))
from native_garment_intake074 import hit_at,get_mesh,put,pin,read


DESIGN={"purpose":"017 garment study copy, authorized outward corrective trial in the proven clothing panel only",
        "material_identity":"The single scan material needs geometric first-layer and chart identity checks",
        "aperture_mm":45.,"ring_mm":[55.,90.],"peak_mm":5.,"total_mm":32.,"motion_precision_mm":.02,
        "score_precision_mm":.15,"hold_adjacent_fold_deg":25.,"working_view_scale_m":.240,
        "camera_pixels":1440,"two_view_distance_mm":.008,"minimum_facing":.25,
        "max_licensed_extent_mm":45.,"seed_rule":"re-resolve the center of the public coarse image window from current data"}


def ordered_components(faces, normals, polygon_loop_uv, loops, poly, authored, depth_check, distances):
    groups=defaultdict(list)
    for m, row in enumerate(faces):
        for side in range(3):
            a,b=int(row[side]),int(row[(side+1)%3])
            pair=tuple(sorted((a,b)))
            uv=(polygon_loop_uv[loops[m,side]],polygon_loop_uv[loops[m,(side+1)%3]]) if a<b else (
                 polygon_loop_uv[loops[m,(side+1)%3]],polygon_loop_uv[loops[m,side]])
            groups[pair].append((m,uv))
    nearby=np.flatnonzero(distances<=DESIGN["ring_mm"][1]+15.)
    near=set(nearby.tolist())
    boundary,seams,joined=set(),set(),defaultdict(list)
    for pair,neighbors in groups.items():
        if pair[0] not in near and pair[1] not in near:
            continue
        if len(neighbors)!=2:
            boundary.update(pair)
            continue
        (first,uv_first),(second,uv_second)=neighbors
        kink=(normals[first]@normals[second]<np.cos(np.radians(DESIGN["hold_adjacent_fold_deg"])))
        if pair in authored or (poly[first]!=poly[second] and (kink or np.max(np.abs(
                       np.asarray(uv_first)-np.asarray(uv_second)))>1e-5)):
            seams.update(pair)
            continue
        if depth_check[first] and depth_check[second]:
            joined[first].append(second)
            joined[second].append(first)
    return seams,boundary,joined


def verify_coverage(scene,graph,obj,triangle,polygon,directions,tolerance):
    for axis in directions:
        expected=hit_at(scene,graph,triangle,axis)
        if (expected is None or expected["object"]!=obj.name_full or expected["polygon"]!=polygon
                or expected["facing"]<DESIGN["minimum_facing"] or np.linalg.norm(np.asarray(expected["point_world_m"])-triangle)>tolerance):
            return False
    return True


def retarget(camera,point):
    original=np.array(camera["matrix_world"],dtype=float)
    original[:3,3]=point+original[:3,2]*.65
    return {"world_camera":original.tolist(),"scale":DESIGN["working_view_scale_m"],
            "full_resolution":[DESIGN["camera_pixels"]]*2}


def inspect(job,folder):
    started=perf_counter_ns()
    intake=read(job["intake"]["path"])
    if intake["source"]!=job["source"] or pin(bpy.data.filepath)!=job["source"]:
        raise ValueError("Enrollment 017 identity mismatch")
    scene=bpy.context.scene; graph=bpy.context.evaluated_depsgraph_get()
    rough=next(row for row in intake["reads"] if row["role"]=="rough_region_center")["actual_rays"]["oblique"]
    anchor=np.array(rough["point_world_m"],dtype=float)
    obj=scene.objects.get(rough["object"])
    if obj is None or obj.type!="MESH" or obj.data.users!=1 or obj.mode!="OBJECT" or obj.modifiers:
        raise ValueError("Garment same writable native mesh unqualified")
    native=get_mesh(obj)
    faces=native["triangles"]; polygons=native["polygon"]
    p=native["points"]; direction=np.array(intake["direction_view_basis"]["front"])
    other=np.array(intake["direction_view_basis"]["oblique"])
    physical=1000.*scene.unit_settings.scale_length
    tolerance=DESIGN["two_view_distance_mm"]/physical
    if not verify_coverage(scene,graph,obj,anchor,rough["polygon"],(direction,other),tolerance):
        raise ValueError("Current rough centroid material point not first in both registered views")
    offsets=(p-anchor)*physical
    distance=np.linalg.norm(offsets,axis=1)
    normals=np.cross(p[faces[:,1]]-p[faces[:,0]],p[faces[:,2]]-p[faces[:,0]])
    normals/=np.maximum(1e-20,np.linalg.norm(normals,axis=1))[:,None]
    mid=p[faces].mean(axis=1)
    material=native["material"][polygons]
    light_candidates=((normals@direction)>DESIGN["minimum_facing"]) & ((normals@other)>DESIGN["minimum_facing"])
    light_candidates &= (material==rough["slot"]) & (distance[faces].min(axis=1)<DESIGN["ring_mm"][1]+12.)
    paired=np.zeros(len(faces),dtype=bool)
    for idx in np.flatnonzero(light_candidates):
        paired[idx]=verify_coverage(scene,graph,obj,mid[idx],int(polygons[idx]),(direction,other),tolerance)
    authored={tuple(sorted(edge.vertices[:])) for edge in obj.data.edges if edge.use_seam or edge.use_edge_sharp}
    seams,edge_hard,joined=ordered_components(faces,normals,native["uv_0"],native["loops"],polygons,authored,paired,distance)
    seeds=np.flatnonzero(paired & (polygons==rough["polygon"]))
    if not len(seeds):
        raise ValueError("No registered two-view cloth source polygon remains")
    used=set(); queue=deque(int(x) for x in seeds)
    while queue:
        current=queue.popleft()
        if current not in used:
            used.add(current); queue.extend(joined[current])
    patch=np.zeros(len(faces),dtype=bool); patch[list(used)]=True
    share=np.zeros(len(p),dtype=bool); share[faces[patch].ravel()]=True
    undefined=np.zeros(len(p),dtype=bool); undefined[faces[~patch].ravel()]=True
    edge_hard.update(np.flatnonzero(share&undefined).tolist())
    edge_hard-=seams
    guard=np.zeros(len(p),dtype=bool); guard[list(seams|edge_hard)]=True
    eligible=share & ~guard & (distance<DESIGN["max_licensed_extent_mm"])
    beyond=(distance>=DESIGN["ring_mm"][0])&(distance<=DESIGN["ring_mm"][1])
    ring=share&~guard&beyond
    license=np.flatnonzero(eligible).tolist()
    controls=np.flatnonzero(ring).tolist()
    nearby_edge=((distance[native["edges"]]<55.).all(axis=1))
    block=np.linalg.norm(p[native["edges"][:,1]]-p[native["edges"][:,0]],axis=1)*physical
    summary={"design":DESIGN,"source":job["source"],"coarse_public_source":intake["previous_observation"],
             "object_name":obj.name_full,"native_triangles":len(faces),"native_positions":len(p),"material_slot":rough["slot"],
             "seed_triangle_poly":rough["polygon"],"center_from_rough_region_ray_mm":(anchor*physical).tolist(),
             "initial_view_witnesses":[hit_at(scene,graph,anchor,i) for i in (direction,other)],
             "current_median_adjacent_edge_mm":float(np.median(block[nearby_edge])),
             "source_seam_attributes_in_whole_native_mesh":len(authored),"chain_paired_faces":len(used),
             "editable_points":len(license),"ring_readonly_points":len(controls),
             "garment_seam_points":len(seams),"garment_edge_or_inner_points":len(edge_hard),
             "subset_face_triangles":sorted(used),"wall_ns":perf_counter_ns()-started}
    if len(license)<8 or len(controls)<24 or not seams or not edge_hard:
        proof={"permission":"inspect_only","provisional_points":license,"readonly_ring_points":controls,
               "garment_seam_points":sorted(seams),"garment_edge_or_inner_points":sorted(edge_hard),
               "source":job["source"],"center_world_mm":(anchor*physical).tolist()}
        path=folder/"FROZEN_READ_ONLY_DOMAIN.json"
        put(path,proof)
        return {**summary,"status":"insufficient_connected_garment_permission_or_ring","read_only_domain":pin(path)}
    front=retarget(intake["views"]["View 01"],anchor)
    oblique=retarget(intake["views"]["View 03"],anchor)
    # The center of this explicit coarse box is reanalysed in each actual current scene.
    box_side=round(DESIGN["max_licensed_extent_mm"]/physical/DESIGN["working_view_scale_m"]*DESIGN["camera_pixels"])
    half=DESIGN["camera_pixels"]//2
    core={"observation":{"object_name":obj.name_full,"material_slots":[rough["slot"]],"frame":intake["frame"],
                         "units_m":scene.unit_settings.scale_length,"cameras":{"front":front,"oblique":oblique}},
          "box":[half-box_side,half-box_side,half+box_side+1,half+box_side+1],"direction":direction.tolist(),
          "surface_kind":"garment","method":"local_geometry","licensed":license,"support":controls,
          "hard_regions":{"garment_seam":sorted(seams),"garment_edge_or_inner":sorted(edge_hard)},
          "radius_mm":DESIGN["ring_mm"][1],"aperture_mm":DESIGN["aperture_mm"],"ring_mm":DESIGN["ring_mm"],
          "total_mm":DESIGN["total_mm"],"peak_mm":DESIGN["peak_mm"],"references":[]}
    return {**summary,"status":"registered_current_visible_garment","public_scope":put(folder/"GARMENT_SCOPE.json",core)}


if __name__=="__main__":
    path=Path(sys.argv[sys.argv.index("--")+1]); job=read(path)
    put(path.parent/"RESULT.json",inspect(job,path.parent))
