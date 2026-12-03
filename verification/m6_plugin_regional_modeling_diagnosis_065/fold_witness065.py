"""Independently check v7 original pose geometry and face rays after the frozen screen."""
import argparse
from collections import Counter, defaultdict
from hashlib import file_digest
from itertools import pairwise
import json
from math import acos, cos, degrees, log, radians, sin
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy
from mathutils import Vector
import numpy as np


def check(ok,message):
    if not ok:
        raise ValueError(message)


def pin(path):
    with path.open("rb") as stream:
        return {"path":str(path),"sha256":file_digest(stream,"sha256").hexdigest(),"bytes":path.stat().st_size}


def coords(mesh,matrix,scale):
    return np.asarray([list(matrix @ item.co) for item in mesh.vertices]) * scale


def world_eval(obj,triangles,scale):
    evaluated=obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh=evaluated.to_mesh()
    try:
        mesh.calc_loop_triangles()
        check([tuple(row.vertices) for row in mesh.loop_triangles]==triangles,"Source triangle mapping changed")
        return coords(mesh,evaluated.matrix_world,scale)
    finally:
        evaluated.to_mesh_clear()


def directions(scene):
    camera=scene.objects["PREVIEW_ONLY_front"]
    back=-np.array(camera.matrix_world.col[2][:3]); back[2]=0.; back/=np.linalg.norm(back)
    side=np.cross(back,[0.,0.,1.])
    angle=radians(35)
    return {"rear":back,"rear_oblique_positive":cos(angle)*back+sin(angle)*side,
            "rear_oblique_negative":cos(angle)*back-sin(angle)*side}


def edge_angle(arr,ids):
    norms=[]
    for row in ids:
        p,q,r=arr[list(row)]
        vector=np.cross(q-p,r-p)
        norms.append(vector/np.linalg.norm(vector))
    return degrees(acos(float(np.clip(norms[0]@norms[1],-1,1))))


def hit(scene,world,dirs,tri,poly,obj,scale):
    graph=bpy.context.evaluated_depsgraph_get()
    reports={}
    for name,back in dirs.items():
        center=world[list(tri)].mean(axis=0)
        origin=Vector((center+back*.75)/scale)
        yes, location, _, index, first, _=scene.ray_cast(graph,origin,Vector(-back),distance=.75005/scale)
        distance=float(np.linalg.norm(np.asarray(location)*scale-center)) if yes else None
        reports[name]={"object":first.name if yes else None,"native_polygon":int(index) if yes else None,
                       "point_error_mm":distance*1000 if yes else None,
                       "passes":bool(yes and first==obj and int(index)==poly and distance<.00005)}
    return reports


def weight_audit(obj,rig,edge,rest,world_by,frames,scale,vertices_by):
    left,right=edge
    rig_unworld=rig.matrix_world.inverted()
    transforms={}
    total={}
    names=sorted({item for v in edge for item in vertices_by[v]})
    raw=[sum(vertices_by[v].values()) for v in edge]
    scene=bpy.context.scene
    for frame in frames:
        scene.frame_set(frame)
        prediction=[np.zeros(3),np.zeros(3)]
        share=np.zeros(3)
        different=np.zeros(3)
        for name in names:
            bone=rig.pose.bones[name]
            mat=rig.matrix_world @ bone.matrix @ bone.bone.matrix_local.inverted() @ rig_unworld
            a,b=[np.asarray(mat@Vector(rest[v]/scale))*scale for v in edge]
            wl=vertices_by[left].get(name,0.)/raw[0]
            wr=vertices_by[right].get(name,0.)/raw[1]
            prediction[0]+=wl*a
            prediction[1]+=wr*b
            share+=(wr+wl)/2*(b-a)
            different+=(wr-wl)*(b+a)/2
        measured=world_by[frame][right]-world_by[frame][left]
        closure=float(np.linalg.norm(share+different-measured)*1000)
        total[frame]={"measured_edge_vector_mm":(1000*measured).tolist(),"average_weight_edge_vector_mm":(1000*share).tolist(),
                      "differential_weight_edge_vector_mm":(1000*different).tolist(),
                      "average_weight_edge_length_mm":float(np.linalg.norm(share)*1000),
                      "differential_weight_norm_mm":float(np.linalg.norm(different)*1000),
                      "weight_term_projected_on_common_transport_mm":float(different@share/np.linalg.norm(share)*1000),
                      "observed_closure_error_mm":closure,
                      "endpoint_prediction_max_mm":float(np.abs(np.asarray(prediction)-world_by[frame][edge]).max()*1000)}
        check(closure<=.01,"Independent original weighted decomposition inconsistent")
    return {"native_original_weights":[vertices_by[v] for v in edge],"actual_stages":total}


def seam_evidence(obj,rig,triangle_array,rest,world_by,formation,body):
    edges=Counter()
    faces_by=defaultdict(list)
    for triangle in triangle_array:
        for endpoints in pairwise((*triangle,triangle[0])):
            edge=tuple(sorted(endpoints))
            edges[edge]+=1
            faces_by[edge].append(triangle)
    graph=defaultdict(list)
    position_key=lambda edge:tuple(sorted(tuple(rest[v]) for v in edge))
    for edge,n in edges.items():
        if n==1:
            graph[position_key(edge)].append(edge)
    cohorts={}
    for side,row in body["both_knees"].items():
        coverage=row["coverage"]
        origin=np.asarray(coverage["knee_rest_world_m"])
        radius=coverage["radius_m"]
        relative=rest-origin
        mask=(np.linalg.norm(relative,axis=1)<=radius)&(relative@formation>=0)
        opened=[edge for edge,n in edges.items() if n==1 and mask[list(edge)].all()]
        same_position=[edge for edge in opened if len(graph[position_key(edge)])>1]
        true_dup=[]
        split=[]
        for edge in same_position:
            end_order=sorted(edge,key=lambda v:tuple(rest[v]))
            peers=[]
            for mate in graph[position_key(edge)]:
                if mate==edge:
                    continue
                mate_order=sorted(mate,key=lambda v:tuple(rest[v]))
                gaps=[float(np.max(np.linalg.norm(points[end_order]-points[mate_order],axis=1))*1000)
                      for points in world_by.values()]
                peers.append({"native_mate":list(mate),"max_observed_gap_mm":max(gaps)})
            if any(mate["max_observed_gap_mm"]<=.05 for mate in peers):
                true_dup.append({"native_boundary":list(edge),"independently_paired":peers})
            else:
                split.append({"native_boundary":list(edge),"separated_in_pose":peers})
        ranked=[]
        ready=world_by[row["ready_frame"]]
        flex=world_by[row["flex_frame"]]
        for edge,count in edges.items():
            if count!=2 or not mask[list(edge)].all():
                continue
            f0,f1=faces_by[edge]
            original=np.linalg.norm(rest[edge[1]]-rest[edge[0]])*1000
            if original<.75:
                continue
            a=np.linalg.norm(ready[edge[1]]-ready[edge[0]])
            b=np.linalg.norm(flex[edge[1]]-flex[edge[0]])
            angle_rise=edge_angle(flex,[f0,f1])-edge_angle(ready,[f0,f1])
            score=max(abs(log(b/a))/log(1.35),angle_rise/25.)
            if score>=1:
                ranked.append({"source_edge":list(edge),"score":score,"source_triangles":[list(f0),list(f1)]})
        ranked.sort(key=lambda entry:(-entry["score"],entry["source_edge"]))
        check(len(ranked)==coverage["flagged"],"Whole native screening denominator differs")
        for witness in row["candidates"]:
            candidate=ranked[witness["rank_in_original_posterior_screen"]-1]
            check(candidate["source_edge"]==witness["source_edge"] and abs(candidate["score"]-witness["priority_score"])<.0001,
                  "Unsorted native winner does not match frozen physical ranking")
        cohorts[side]={"single_native_incidence":len(opened),"exact_duplicate_positions":len(same_position),
                       "coincident_partners_keep_closed_in_all_three_poses_at_.05_mm":len(true_dup),
                       "exact_position_pairs_that_part_in_actual_pose":len(split),"unmatched_needs_topology_interpretation":len(opened)-len(same_position),
                       "coincident_examples":true_dup[:4],"separated_examples":split[:4],"ranked_original_edges":ranked}
    return cohorts


def render(scene,result,views,dest):
    camera_data=bpy.data.cameras.new("ISO_065_FOLD_CAM")
    camera=bpy.data.objects.new("ISO_065_FOLD_CAM",camera_data)
    scene.collection.objects.link(camera)
    scene.camera=camera
    camera_data.type='ORTHO'
    camera_data.ortho_scale=.24
    scene.render.engine='BLENDER_WORKBENCH'
    scene.render.resolution_x=760
    scene.render.resolution_y=760
    scene.render.resolution_percentage=100
    scene.render.image_settings.file_format='PNG'
    scene.display.shading.light='STUDIO'
    scene.display.shading.show_shadows=False
    scene.display.shading.show_cavity=False
    scene.display.shading.color_type='MATERIAL'
    output=[]
    for side,summary in result["both_knees"].items():
        if not summary["candidates"]:
            continue
        a=summary["candidates"][0]
        common=set(a["ready_first_hit_views"]) & set(a["flex_first_hit_views"])
        which=next((name for name in views if name in common),"rear")
        direction=Vector(views[which])
        for label,frame,center in (("ready",summary["ready_frame"],a["rest_ready_flex_centers_world_m"][1]),
                                    ("flex",summary["flex_frame"],a["rest_ready_flex_centers_world_m"][2])):
            scene.frame_set(frame)
            focus=Vector(center)/scene.unit_settings.scale_length
            camera.location=focus+direction*1.1
            camera.rotation_euler=(-direction).to_track_quat('-Z','Y').to_euler()
            path=dest/f"{side.upper()}_{label.upper()}.png"
            scene.render.filepath=str(path)
            bpy.ops.render.render(write_still=True)
            output.append({"side":side,"frame":frame,"view":which,"focus_world_m":center,
                           "camera_right_up_back_world":[list(row) for row in camera.matrix_world.to_3x3()],
                           "orthographic_scale_m":camera_data.ortho_scale*scene.unit_settings.scale_length,
                           "rendered_png":pin(path),"notes":"Actual original v7 source scene, same enlargement and direction each side. Framing follows its native witness; neutral studio lighting without shadows/cavity."})
    return output


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frozen",type=Path)
    parser.add_argument("screen",type=Path)
    parser.add_argument("out",type=Path)
    parser.add_argument("--render",action="store_true")
    opts=parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    opened=perf_counter_ns()
    spec=json.loads(opts.frozen.read_bytes())
    result=json.loads(opts.screen.read_bytes())["native"]
    source=Path(bpy.data.filepath)
    before=pin(source)
    check(before["sha256"]==spec["source"]["sha256"],"Independent proof received wrong original")
    scene=bpy.context.scene
    state=(scene.frame_current,scene.frame_subframe)
    obj=scene.objects[spec["ordinary_case"]["object_name"]]
    rig=scene.objects[spec["ordinary_case"]["settings"]["rig_name"]]
    obj.data.calc_loop_triangles()
    tris=[tuple(row.vertices) for row in obj.data.loop_triangles]
    pg=[row.polygon_index for row in obj.data.loop_triangles]
    scale=scene.unit_settings.scale_length
    initial=coords(obj.data,obj.matrix_world,scale)
    views=directions(scene)
    world_by={}
    control=spec["ordinary_case"]["settings"]["declared_frames"][-1]
    frames=sorted(set(result["frames_mesh_evaluated"])|{control})
    for frame in frames:
        scene.frame_set(frame)
        world_by[frame]=world_eval(obj,tris,scale)
    repeat=result["both_knees"]["left"]["ready_frame"]
    scene.frame_set(repeat)
    repeat_once_more=world_eval(obj,tris,scale)
    check(np.array_equal(world_by[repeat],repeat_once_more),"Returning to the actual declared ready frame changed the native state")
    cross_frame_control=float(np.abs(world_by[repeat]-world_by[control]).max())
    compiled={}
    try:
        for side,summary in result["both_knees"].items():
            witnesses=[]
            for mark in summary["candidates"]:
                edge=mark["source_edge"]
                rows=mark["native_triangle_rows"]
                faces=[tris[row] for row in rows]
                expected_frames=[summary["ready_frame"],summary["flex_frame"]]
                lengths=[float(np.linalg.norm(state[edge[1]]-state[edge[0]])*1000)
                         for state in (initial,*(world_by[n] for n in expected_frames))]
                angles=[edge_angle(state,faces) for state in (initial,*(world_by[n] for n in expected_frames))]
                check(np.allclose(lengths,mark["rest_ready_flex_lengths_mm"],rtol=0,atol=.001)
                      and np.allclose(angles,mark["rest_ready_flex_between_faces_deg"],rtol=0,atol=.01),"Native geometric witness failed")
                eyes={}
                for frame in expected_frames:
                    scene.frame_set(frame)
                    pair=[hit(scene,world_by[frame],views,tri,pg[index],obj,scale) for tri,index in zip(faces,rows,strict=True)]
                    check(any(all(witness[view]["passes"] for witness in pair) for view in views),"Real first native layer still unverified")
                    eyes[frame]=pair
                allowed={group.index:group.name for group in obj.vertex_groups if rig.data.bones.get(group.name) and rig.data.bones[group.name].use_deform}
                influence={vertex:{allowed[group.group]:float(group.weight) for group in obj.data.vertices[vertex].groups
                                   if group.group in allowed and group.weight>0} for vertex in edge}
                weight=weight_audit(obj,rig,edge,initial,world_by,expected_frames,scale,influence)
                evidence=mark["weight_decomposition_at_flex"]
                check(abs(weight["actual_stages"][expected_frames[-1]]["differential_weight_norm_mm"]-evidence["differential_weight_term_mm"])<.002,
                      "Independent recovered weights fail mathematical cross-check")
                witnesses.append({"rank":mark["rank_in_original_posterior_screen"],"edge":edge,"triangles":rows,"actual_lengths_mm":lengths,
                                  "actual_angle_deg":angles,"first_surface_native":eyes,"independent_weight_terms":weight})
            compiled[side]=witnesses
        cohorts=seam_evidence(obj,rig,tris,initial,world_by,views["rear"],result)
        renderings=render(scene,result,views,opts.out) if opts.render else []
    finally:
        scene.frame_set(state[0],subframe=state[1])
    check(pin(source)==before and (scene.frame_current,scene.frame_subframe)==state,"Original fold file or frame mutated")
    result={"status":"independent_actual_original_v7_witnesses","original_source":before,"pilot_screen":pin(opts.screen),
            "transferred_original_pose_unchanged":list(state),"actual_same_pose_control":{"repeated_ready_frame":repeat,"native_points":len(initial),
                "repeated_ready_frame_bitwise":True,"also_checked_final_authored_frame":control,"final_vs_ready_max_component_difference_m":cross_frame_control},
            "witnesses":compiled,"native_exact_seam_and_ranks":cohorts,"renderings":renderings,"wall_ns":perf_counter_ns()-opened}
    with (opts.out/"WITNESSES.json").open("x",encoding="utf8") as stream:
        json.dump(result,stream,ensure_ascii=False,indent=2,allow_nan=False)


if __name__=="__main__":
    main()
