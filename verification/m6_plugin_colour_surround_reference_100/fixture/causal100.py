"""Independently reopen all registered causal control assets before B."""
from pathlib import Path
import json
import os
import sys
import time

import bpy
from mathutils import Matrix, Vector
import numpy as np

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_selected_colour_footprint_099"/"fixture"))
from optics099 import geometry_asset_summary,base_colour_link,read_rgb,pin,save
from cold094 import scene_arrays


def camera_state(scene,spec):
    view={}
    for role,meta in spec["views"].items():
        camera=scene.objects[role]
        assert np.array_equal(np.array(camera.matrix_world),meta["world_camera"])
        assert camera.data.type=="ORTHO" and camera.data.ortho_scale==meta["scale"]
        view[role]={"source_camera_matrix":list(map(list,camera.matrix_world)),"lens_scale":camera.data.ortho_scale}
    return view


def front_hits(scene,spec):
    outcome={}
    for role,box in spec["coarse_boxes"].items():
        j=spec["views"][role]
        frame=j["full_resolution"][0]
        matrix=Matrix(j["world_camera"])
        scl=j["scale"]
        mid=np.array([(box[key[0]]+box[key[1]])*.5 for key in (("x1","x2"),("y1","y2"))])
        origin=matrix @ Vector(((mid[0]/frame-.5)*scl,(.5-mid[1]/frame)*scl,0))
        d=matrix.to_3x3()@Vector((0,0,-1))
        hit, point, _, i,obj,_ = scene.ray_cast(bpy.context.evaluated_depsgraph_get(),origin,d,distance=1.)
        outcome[role]={"photo_probe_xy":mid.tolist(),"first_visible_object":obj.original.name if hit else None,
                       "first_material_index":obj.data.polygons[i].material_index if hit and i>=0 else None,
                       "native_world_point":list(point) if hit else None}
    return outcome


def on_file(case):
    src=Path(case["blend"]["path"])
    assert pin(src)==case["blend"]
    bpy.ops.wm.open_mainfile(filepath=str(src),load_ui=False)
    scene=bpy.context.scene
    actor=scene.objects[case["object_name"]]
    original=scene_arrays(actor)
    native=Path(case["native"]["path"])
    assert pin(native)==case["native"]
    with np.load(native,allow_pickle=False) as expected:
        assert all(np.array_equal(v,expected[k]) for k,v in original.items())
    geometry, keys, other = geometry_asset_summary(actor)
    colour=base_colour_link(actor.data.materials[case["material_slot"]]).image
    loaded=read_rgb(colour)
    assert [scene.frame_current,scene.frame_subframe]==case["frame"]
    assert scene.unit_settings.scale_length==case["units_m"]
    receipt={"native_live_mesh_shapes_and_lights_matched":True,
            "source":case["blend"],"original_cameras":camera_state(scene,case),
            "actual_frame":case["frame"],"has_existing_shape_keys":bool(keys),
            "separate_material_users":other,"coarse_current_image_first_hit":front_hits(scene,case)}
    return original, loaded, receipt


def prove(public,out):
    start=time.perf_counter()
    cases=json.loads(public.read_bytes())["cases"]
    base, raw, stock=on_file(cases["healthy"])
    result={}
    for label in ("healthy","light","normals","geometry","foreground","wrong_layer","shared"):
        fix=cases[label]
        surfaces,atlas,native=on_file(fix)
        assert np.array_equal(base["world"],surfaces["world"])
        mm=np.linalg.norm(base["points"]-surfaces["points"],axis=1)*1000.
        a,b=(item.astype(np.float64) for item in (base["normals"],surfaces["normals"]))
        mask=np.any(a!=b,axis=1)
        norms=[q[mask]/np.linalg.norm(q[mask],axis=1)[:,None] for q in (a,b)]
        dot=(norms[0]*norms[1]).sum(axis=1)
        angle=np.degrees(np.arccos(np.clip(dot,-1,1)))
        changed=int(np.count_nonzero(np.any(raw!=atlas,axis=2)))
        geometry=bool(np.any(mm))
        lit=not np.array_equal(base["lighting"],surfaces["lighting"])
        face_assignment=not np.array_equal(base["materials"],surfaces["materials"])
        if label=="healthy":
            assert not (geometry or changed or lit or np.any(mask) or face_assignment)
        elif label=="light":
            assert lit and not (geometry or changed or np.any(mask) or face_assignment)
        elif label=="normals":
            assert np.any(mask) and not (geometry or changed or lit or face_assignment)
        elif label=="geometry":
            assert geometry and not (changed or lit or face_assignment)
        elif label=="wrong_layer":
            assert face_assignment
        elif label=="foreground":
            assert "Foreground card" in native["separate_material_users"]
        elif label=="shared":
            assert "Independent UV user" in native["separate_material_users"]
        assert np.array_equal(base["uv"],surfaces["uv"]) and np.array_equal(base["faces"],surfaces["faces"])
        result[label]={"identity":native,"changed_atlas_pixels":changed,"geometric_vertices_changed":int(np.count_nonzero(mm)),
                       "absolute_max_displacement_mm":float(np.max(mm,initial=0)),"corner_normals_changed":int(mask.sum()),
                       "absolute_max_normal_change_deg":float(np.max(angle,initial=0)),
                       "lighting_input_changes":lit,"native_slot_assignments_changed":face_assignment}
    save(out,{"original_healthy_identity":stock,"actual_reopened_causal_controls":result,"source_context":pin(public),
              "pid":os.getpid(),"wall_s":time.perf_counter()-start})


if __name__=="__main__":
    prove(*[Path(arg).resolve() for arg in sys.argv[sys.argv.index("--")+1:]])
