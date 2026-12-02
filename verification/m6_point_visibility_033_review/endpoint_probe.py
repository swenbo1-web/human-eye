"""Read both saved key states under a single stationary foreground in a private Blender."""
import json
from hashlib import sha256
from pathlib import Path
import sys
from time import perf_counter_ns
from types import ModuleType

import bpy
from mathutils import Vector
import numpy as np


def read(path):
    return json.loads(Path(path).read_bytes())


def unit(a):
    return a / np.linalg.norm(a)


def state(first, second):
    parent.value, last.value = first, second
    bpy.context.view_layer.update()
    return native.mesh_read(obj)


def native_first(point):
    hit, loc, _, polygon, owner, _ = bpy.context.scene.ray_cast(
        bpy.context.evaluated_depsgraph_get(), Vector(point - ray * reach), Vector(ray),
        distance=reach + .00001 / metres)
    return {"owner": owner.original.name if hit else None, "polygon": polygon if hit else None,
            "gap_mm": float(np.linalg.norm(point - np.asarray(loc)) * metres * 1000) if hit else None}


def check_endpoint(mesh):
    sight = native.TransitionPointVisibility(spec, scope, obj, mesh, native.capture_contact())
    _, witnesses = sight.points([vertex])
    return {"native_ray": native_first(mesh.world[vertex]), "target": witnesses[vertex]["reason"],
            "registered_center": sight.center()["reason"]}


def probe(label, screen_offset):
    data = None
    if screen_offset is not None:
        # The panel and observer are both fixed throughout this run. The shift
        # between rays is supplied by the measured skin deformation itself.
        mid = panel_center + screen_offset * gap * u
        corners = [mid + radius*(a*u+b*v) for a, b in ((-1,-1),(-1,1),(1,1),(1,-1))]
        data = bpy.data.meshes.new("stationary visibility control")
        data.from_pydata([p.tolist() for p in corners], [], [(0, 1, 2, 3)])
        data.update()
        screen = bpy.data.objects.new("independent foreground", data)
        bpy.context.scene.collection.objects.link(screen)
    try:
        source = state(0, 0)
        native.registered_surface(source, obj, reg)
        medium = state(1, 0)
        before = check_endpoint(medium)
        sight = native.TransitionPointVisibility(spec, scope, obj, medium, native.capture_contact())
        d, detail = solver.extend_transition(
            cfg["measurement"], reg, source, medium, obj.name, obj.data.name, keys, medium.geometry(),
            weights, edges, lengths, permission=permit, completion="center_and_transition", target_fraction=.5,
            visible=lambda ids: sight.points(ids)[0])
        trial = state(1, 1)
        after = check_endpoint(trial)
        return dict(case=label, source_registration=True, before=before, after=after,
                    forecast_status=detail["status"],
                    forecast_target_mm=float(np.linalg.norm(d[vertex])*1000*metres) if d is not None else None,
                    forecast_max_vs_saved_mm=float(np.linalg.norm((trial.world-medium.world)-d,axis=1).max()*1000*metres)
                    if d is not None else None)
    finally:
        if data is not None:
            bpy.data.objects.remove(screen, do_unlink=True)
            bpy.data.meshes.remove(data)
            bpy.context.view_layer.update()


family = sys.argv[sys.argv.index("--")+1]
root = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-POINT-VISIBILITY-033")
package = ModuleType("planning_033")
package.__path__ = [str(root/"candidate_final/src/human_eye_plugin")]
sys.modules[package.__name__] = package
from planning_033 import local_refine_center as solver, local_refine_native as native

cfg = read(root/"engineering/candidate_verified"/(family+"_open")/"LIVE_CENTER_TRANSITION_032.json")["local_refine"]
request = read(root/"scoring/cold_final_001"/family/"REQUEST.json")
assert Path(bpy.data.filepath).resolve() == Path(request["delivery"]["path"]).resolve()
reg, permit = cfg["registration"], cfg["center_permission"]
obj = bpy.data.objects[reg["object_name"]]
parent, last = (obj.data.shape_keys.key_blocks[request[k]] for k in ("accepted_layer", "last_stroke_layer"))
assert last.relative_key == parent and obj.data.shape_keys.reference_key == parent.relative_key
vertex = {"face":7310, "richie":19021}[family]
metres = reg["units_m"]
direction = unit(np.array(reg["view_direction_outward"]))
ray = unit(-direction + np.array([.5, 0., 0.]))
reach = reg["visibility_ray"]["max_distance_world"]
# Register the ray at the actual source point, retaining native triangle,
# barycentric location, movement direction, brush, pose, and limits.
reg["visibility_ray"]["origin_world"] = (np.array(reg["point_world"]) - .8*reach*ray).tolist()
reg["visibility_ray"]["direction_world"] = ray.tolist()
spec = {"registration":reg, "deadline_ns":perf_counter_ns()+120_000_000_000}
scope = {"metres":metres}
snapshots = {}
for name, values in (("0/0",(0,0)), ("1/0",(1,0)), ("1/1",(1,1))):
    mesh = state(*values)
    pin = request["whole_native_arrays_from_032"][name]
    with np.load(pin["path"], allow_pickle=False) as expected:
        for a, b in ((mesh.world,"world"),(mesh.points,"local"),(mesh.faces,"triangles"),
                     (mesh.loops,"loops"),(mesh.polygons,"polygons"),(mesh.matrix,"matrix")):
            assert a.tobytes() == expected[b].tobytes()
    snapshots[name] = mesh
original, medium, trial = snapshots.values()
keys = native.key_state(obj, skip=(parent.name,last.name))
eligible = np.isin(np.arange(len(original.world)), reg["transition_vertices"])
weights, edges, lengths = native.brush(original, np.asarray(reg["barycentric"]) @ original.world[reg["source_vertices"]],
                                       eligible, reg["source_vertices"], reg["max_radius_m"], metres)
offset = trial.world[vertex] - medium.world[vertex]
lateral = offset - (offset @ ray)*ray
gap, u = np.linalg.norm(lateral), unit(lateral)
v = unit(np.cross(ray,u))
radius = gap/4
panel_center = trial.world[vertex] - (.004/metres)*ray
cases = [probe("open",None),probe("fixed_on_trial_ray",0),probe("fixed_beyond_both_rays",2)]
assert all(c["source_registration"] for c in cases)
stable = state(1,1)
assert stable.geometry() == trial.geometry()
record = dict(family=family, vertex=vertex, actual_file_sha256=sha256(Path(bpy.data.filepath).read_bytes()).hexdigest(),
              blender=bpy.app.version_string, source_checked_states=3, ray=reg["visibility_ray"], outward=direction.tolist(),
              trial_to_medium_transverse_mm=float(gap*1000*metres), panel_half_width_mm=float(radius*1000*metres),
              panel_center=panel_center.tolist(), panel_u=u.tolist(), panel_v=v.tolist(), cases=cases,
              stock_observation="private saved endpoints; no ordinary trial write or commit")
print("PLANNER_033="+json.dumps(record, separators=(",",":")))
