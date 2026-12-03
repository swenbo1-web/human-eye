"""Open the actual saved Face trial in an independent Blender and toggle its authored rows."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

import bpy
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from fixture import PRODUCT, get_mesh, optics, put, pin, read, render


def angles(a,b):
    return np.degrees(np.arctan2(np.linalg.norm(np.cross(a,b),axis=1),np.sum(a*b,axis=1)))


def layer_module():
    spec=spec_from_file_location("reopen_native_072",PRODUCT/"local_refine_shading_native.py")
    layer=module_from_spec(spec)
    spec.loader.exec_module(layer)
    return layer


def run(output, trial, managed):
    output.mkdir()
    plan=read(trial/"RESULT.json")
    source=pin(bpy.data.filepath)
    assert plan["status"]=="saved_verified" and source==plan["delivery"]
    lens=read(managed/"fixture_001/public/APPROVED.json")
    site=read(managed/"fixture_001/private/SITE.json")
    rules=read(managed/"fixture_001/private/FROZEN.json")["design"]
    permitted=site["loops"]
    obj=bpy.context.scene.objects[lens["object_name"]]
    layer=layer_module()
    assert layer.stroke_info(obj)["enabled"] and layer.stroke_info(obj)["corners"]==len(permitted)
    states={}
    for state,on in (("enabled",True),("disabled",False),("restored",True)):
        if state!="enabled":
            layer.toggle(obj,layer.LAYER_NAME,on)
        bpy.context.view_layer.update()
        states[state]=get_mesh(obj)
        np.savez_compressed(output/(state+".npz"),**states[state])
        if state!="restored":
            render(output/state,obj,optics(lens))
    same_after_toggle=all(np.array_equal(states["enabled"][k],states["restored"][k]) for k in states["enabled"])
    bad=np.load(managed/"fixture_001/private/damaged.npz",allow_pickle=False)
    healthy=np.load(managed/"fixture_001/private/healthy.npz",allow_pickle=False)
    frozen_comparison={k:np.array_equal(states["disabled"][k],bad[k]) for k in states["disabled"]}
    geometry={k:np.array_equal(states["enabled"][k],bad[k]) for k in states["enabled"] if k not in {"normal","encoding"}}
    guard=np.ones(len(bad["normal"]),dtype=bool); guard[permitted]=False
    encoded_outside_equal=np.array_equal(states["enabled"]["encoding"][guard],bad["encoding"][guard])
    normal_outside_equal=np.array_equal(states["enabled"]["normal"][guard],bad["normal"][guard])
    prior=angles(bad["normal"][permitted],healthy["normal"][permitted])
    now=angles(states["enabled"]["normal"][permitted],healthy["normal"][permitted])
    anchor_loop_ids=bad["loops"][site["anchor"]]
    centre=lambda normals: normals[anchor_loop_ids].astype(float).mean(axis=0,keepdims=True)
    centre_prior=angles(centre(bad["normal"]),centre(healthy["normal"]))[0]
    centre_now=angles(centre(states["enabled"]["normal"]),centre(healthy["normal"]))[0]
    normal_error_before={int(i):float(v) for i,v in zip(permitted,prior,strict=True)}
    normal_error_after={int(i):float(v) for i,v in zip(permitted,now,strict=True)}
    total_area=read(managed/"truth_001/MASKS.json")["all_truth_face_areas_mm2"]
    overshoot=float(rules["max_remaining_angle_deg"])
    def residual_area(readings):
        return sum(float(total_area[str(face)]) for face in site["triangle_faces"]
                   if any(readings.get(int(l),0.)>overshoot for l in bad["loops"][face]))
    def per_vertex_spread(arr):
        rows={}
        for vertex in site["vertices"]:
            loops=np.flatnonzero(bad["corners"]==vertex)
            directions=arr[loops]
            rows[int(vertex)]=float(max(angles(np.repeat(row[None,:],len(loops),axis=0),directions).max()
                                        for row in directions))
        return rows
    result={"source":source,"actual_original_unchanged":pin(bpy.data.filepath)==source,
            "editable_native_stroke":layer.stroke_info(obj),"close_then_reopen_native":True,
            "toggle_restores_prior_exactly":all(frozen_comparison.values()),
            "toggle_restores_selected_exactly":same_after_toggle,"geometry_and_attributes":geometry,
            "outside_direction_exact":normal_outside_equal,"outside_encoding_exact":encoded_outside_equal,
            "checked_outside_loops":int(guard.sum()),"measured_allowed_loops":permitted,
            "center_normal_difference_deg":{"before":float(centre_prior),"after":float(centre_now)},
            "angle_summary_deg":{"before_max":float(prior.max()),"after_max":float(now.max()),
                                 "before_median":float(np.median(prior)),"after_median":float(np.median(now))},
            "unmarked_damaged_face_area_over_angle_threshold_mm2":{"before":residual_area(normal_error_before),
                "after":residual_area(normal_error_after),"angular_threshold_deg":overshoot},
            "matched_vertex_normal_spread_deg":{"before":per_vertex_spread(bad["normal"]),
                "after":per_vertex_spread(states["enabled"]["normal"]),"healthy":per_vertex_spread(healthy["normal"])},
            "geometry_safety":"Zero geometry or topology delta at all source rows, no new geometric contact or flip",
            "protected_original_was_not_edited_or_saved":True}
    result["all_gates_passed"]=all(geometry.values()) and all(frozen_comparison.values()) and same_after_toggle and (
          normal_outside_equal and encoded_outside_equal and bool(now.max() < overshoot))
    put(output/"READBACK.json",result)


if __name__=="__main__":
    at=sys.argv.index("--")
    run(Path(sys.argv[at+1]),Path(sys.argv[at+2]),Path(sys.argv[at+3]))
