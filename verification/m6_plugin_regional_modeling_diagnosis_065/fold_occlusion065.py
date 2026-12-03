"""Hold one real v7 knee witness behind a known foreign first surface in memory."""
from hashlib import file_digest
from importlib.util import module_from_spec, spec_from_file_location
import json
from math import cos, radians, sin
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy
from mathutils import Vector
import numpy as np


def digest(path):
    with path.open("rb") as source:
        return file_digest(source,"sha256").hexdigest()


def main(frozen,previous,filename,output):
    case=json.loads(frozen.read_bytes())
    measured=json.loads(previous.read_bytes())["native"]
    mod=spec_from_file_location("regional_fold065",filename)
    candidate=module_from_spec(mod)
    mod.loader.exec_module(candidate)
    check={"case":case["ordinary_case"],"deadline_ns":perf_counter_ns()+80_000_000_000}
    source=Path(bpy.data.filepath)
    original=digest(source)
    assert original==case["source"]["sha256"]
    scene=bpy.context.scene
    before_frame=(scene.frame_current,scene.frame_subframe)
    old_left=measured["both_knees"]["left"]
    sample=old_left["candidates"][0]
    focus=np.asarray(sample["rest_ready_flex_centers_world_m"][2])
    front=scene.objects[case["ordinary_case"]["settings"]["front_camera"]]
    rear=-np.asarray(front.matrix_world)[:3,2]
    rear[2]=0.; rear/=np.linalg.norm(rear)
    vertical=np.array([0.,0.,1.])
    horizontal=np.cross(rear,vertical)
    compass={"rear":rear,"rear_oblique_positive":cos(radians(35))*rear+sin(radians(35))*horizontal,
             "rear_oblique_negative":cos(radians(35))*rear-sin(radians(35))*horizontal}
    direction=compass[sample["flex_first_hit_views"][0]]
    horizontal=np.cross(direction,vertical)
    center=focus+direction*.055
    scale=scene.unit_settings.scale_length
    points=[(center+horizontal*sx*.083+vertical*sy*.041)/scale for sx,sy in ((-1,-1),(1,-1),(1,1),(-1,1))]
    disk=bpy.data.meshes.new("ISO_FOLD_FOREGROUND_065_TEST_MESH")
    disk.from_pydata(points,[],[(0,1,2,3)])
    blocker=bpy.data.objects.new("ISO_FOLD_FOREGROUND_065_TEST",disk)
    scene.collection.objects.link(blocker)
    try:
        scene.frame_set(old_left["flex_frame"])
        result=[]
        host=bpy.context.evaluated_depsgraph_get()
        obj=scene.objects[case["ordinary_case"]["object_name"]]
        evaluated=obj.evaluated_get(host)
        mesh=evaluated.to_mesh()
        try:
            mesh.calc_loop_triangles()
            for row in sample["native_triangle_rows"]:
                xyz=np.mean([list(evaluated.matrix_world @ mesh.vertices[v].co) for v in mesh.loop_triangles[row].vertices],axis=0)
                origin=Vector(xyz+direction/scale)
                hit=scene.ray_cast(host,origin,Vector(-direction),distance=1.00005/scale)
                assert hit[0] and hit[4]==blocker
                result.append({"after_known_foreground_first_object":hit[4].name,"hidden_candidate_native_polygon":int(mesh.loop_triangles[row].polygon_index),
                               "native_gap_mm":float(np.linalg.norm(np.asarray(hit[1])-xyz)*scale*1000)})
        finally:
            evaluated.to_mesh_clear()
        scene.frame_set(before_frame[0],subframe=before_frame[1])
        occupied=candidate.diagnose(check)
        assert all(item["source_edge"]!=sample["source_edge"] for item in occupied["both_knees"]["left"]["candidates"])
        assert (occupied["both_knees"]["left"]["coverage"]["flagged"]==old_left["coverage"]["flagged"]
                and occupied["both_knees"]["left"]["coverage"]["same_face_visibility_unknown"]>old_left["coverage"]["same_face_visibility_unknown"])
    finally:
        bpy.data.objects.remove(blocker,do_unlink=True)
        bpy.data.meshes.remove(disk)
        scene.frame_set(before_frame[0],subframe=before_frame[1])
    assert digest(source)==original and (scene.frame_current,scene.frame_subframe)==before_frame
    data={"status":"verified_same_geometry_but_no_longer_provably_visible","source_sha256":original,"prior_screen_sha256":digest(previous),
          "left_preexisting_source_witness":sample["source_edge"],"physical_real_front_hit":result,"new_visible_coverage":occupied["both_knees"]["left"]["coverage"],
          "old_visible_coverage":old_left["coverage"],"original_file_and_frame_retained":True,"candidate_engine_unchanged":True}
    with output.open("x",encoding="utf8") as stream:
        json.dump(data,stream,indent=2,ensure_ascii=False,allow_nan=False)


if __name__=="__main__":
    main(*(Path(item) for item in sys.argv[sys.argv.index("--")+1:]))
