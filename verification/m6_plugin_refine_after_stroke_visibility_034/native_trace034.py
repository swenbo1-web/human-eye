"""Verification-only buffering of actual Blender mesh states during a public trial."""
from __future__ import annotations

from pathlib import Path


def code(fixture, leaf, action, tag=None):
    """Run in the owned GUI; the callback observes updates without editing objects."""
    common = Path(__file__).read_text(encoding="utf-8").split("# BEGIN_OWNED_BLENDER\n", 1)[1]
    return "fixture="+repr(fixture)+"\nleaf="+repr(str(leaf))+"\ntag="+repr(tag)+"\n"+common+f"\n{action}()\n"


# BEGIN_OWNED_BLENDER
import json
from pathlib import Path
from time import perf_counter_ns

STATE = "_m6_034_geometry_observer"
MEDIUM = "SELECTED_MEDIUM"
PANEL = "independent foreground"


def fields(rows, name, width, dtype):
    import numpy as np

    arr = np.empty((len(rows), width), dtype)
    rows.foreach_get(name, arr.ravel())
    return arr if width > 1 else arr[:, 0]


def snapshot(graph):
    import bpy
    import numpy as np

    obj = bpy.context.scene.objects[fixture["object"]]
    evaluated = obj.evaluated_get(graph)
    source, mesh = obj.data, evaluated.data
    mesh.calc_loop_triangles()
    source.calc_loop_triangles()
    blocks = source.shape_keys.key_blocks if source.shape_keys else ()
    meta = [{"name": k.name, "value": float(k.value), "mute": bool(k.mute),
             "slider_min": float(k.slider_min), "slider_max": float(k.slider_max),
             "relative": k.relative_key.name, "vertex_group": k.vertex_group} for k in blocks]
    keys = np.stack([fields(k.data, "co", 3, np.float32) for k in blocks]) if blocks else np.empty((0,len(source.vertices),3), np.float32)
    source_matrix, matrix = (np.asarray(o.matrix_world, dtype=np.float64) for o in (obj, evaluated))
    local = fields(mesh.vertices, "co", 3, np.float32)
    world = local.astype(np.float64) @ matrix[:3, :3].T + matrix[:3, 3]
    report = {"evaluated": local, "source": fields(source.vertices,"co",3,np.float32),
              "key": keys[next(i for i,x in enumerate(meta) if x["name"]=="Human Eye · Local Lift")] if any(
                  x["name"]=="Human Eye · Local Lift" for x in meta) else np.empty((0,3),np.float32),
              "key_coordinates": keys, "key_metadata": np.asarray(json.dumps(meta,ensure_ascii=False)),
              "shape_keys_relative": np.asarray(bool(source.shape_keys and source.shape_keys.use_relative)),
              "active_key_index": np.asarray(obj.active_shape_key_index),
              "object_frame": np.asarray([bpy.context.scene.frame_current,bpy.context.scene.frame_subframe]),
              "matrix": matrix, "source_matrix": source_matrix, "world": world}
    for name, data in (("", mesh), ("source_", source)):
        report[name+"triangles"] = fields(data.loop_triangles, "vertices", 3, np.int32)
        report[name+"loops"] = fields(data.loop_triangles, "loops", 3, np.int32)
        report[name+"polygons"] = fields(data.loop_triangles, "polygon_index", 1, np.int32)
    panel = bpy.context.scene.objects.get(fixture.get("foreground_name") or PANEL)
    if panel is None:
        panel_world, panel_matrix = np.empty((0,3),np.float64), np.empty((0,4),np.float64)
        panel_loops = np.empty((0,),np.int32)
        panel_name = ""
    else:
        pe = panel.evaluated_get(graph)
        panel_matrix = np.asarray(pe.matrix_world, dtype=np.float64)
        panel_world = fields(pe.data.vertices,"co",3,np.float32).astype(np.float64) @ panel_matrix[:3,:3].T + panel_matrix[:3,3]
        panel_loops = fields(pe.data.loops,"vertex_index",1,np.int32)
        panel_name = panel.name
    report.update(foreground_world=panel_world, foreground_matrix=panel_matrix,
                  foreground_loops=panel_loops, foreground_name=np.asarray(panel_name))
    return report


def first(scene, graph, point, incident_polygons):
    import numpy as np
    from mathutils import Vector

    ray = np.asarray(fixture["ray"]["direction_world"], dtype=np.float64)
    reach = fixture["ray"]["max_distance_world"]
    mm = fixture["units_m"]*1000
    hit, loc, _, face, owner, _ = scene.ray_cast(graph, Vector(point-reach*ray), Vector(ray), distance=reach+.002/mm)
    gap = (point-np.asarray(loc,dtype=np.float64))*mm if hit else None
    return {"point_world":point.tolist(), "owner":owner.original.name if hit else None,
            "polygon":int(face) if hit else None, "expected_native_polygons":incident_polygons,
            "front_gap_mm":float(gap@ray) if hit else None,
            "position_mismatch_mm":float(np.linalg.norm(gap)) if hit else None}


def observe_rays(scene, graph, state):
    import numpy as np

    vid = fixture["target_vertex"]
    proof = fixture["registered_center"]
    ids = proof["native_vertices"]
    tri = proof["triangle"]
    assert state["triangles"][tri].tolist()==ids and int(state["polygons"][tri])==proof["polygon"]
    return {"target":first(scene, graph, state["world"][vid], sorted(set(map(int,state["polygons"][
                np.any(state["triangles"]==vid,axis=1)])))),
            "center":first(scene,graph,np.asarray(proof["barycentric"]) @ state["world"][ids],[proof["polygon"]]),
            "target_vertex":vid}


def write_json(name, value):
    with (Path(leaf)/name).open("x", encoding="utf-8") as file:
        json.dump(value, file, ensure_ascii=False, indent=2, allow_nan=False)


def arrays(name, state):
    import numpy as np

    path = Path(leaf)/name
    with path.open("xb") as file:
        np.savez_compressed(file, **state)


def capture():
    import bpy

    graph = bpy.context.evaluated_depsgraph_get()
    data = snapshot(graph)
    arrays(tag+"_ARRAYS.npz", data)
    rays = observe_rays(bpy.context.scene,graph,data)
    ray_tag={"SELECTED_MEDIUM":"ACTUAL_SELECTED_MEDIUM", "RETURNED_NATIVE":"ACTUAL_RETURNED_MEDIUM"}.get(tag,tag)
    write_json(ray_tag+"_RAY_DECODED.json",rays)
    print("NATIVE_034="+json.dumps({"tag":tag,"rays":rays},ensure_ascii=False))


def install():
    import bpy

    scope = bpy.app.driver_namespace["_human_eye_local_refine_v1"]["scope"]
    assert STATE not in bpy.app.driver_namespace
    baseline = snapshot(bpy.context.evaluated_depsgraph_get())
    anchor = baseline["key"].tobytes(), baseline["evaluated"].tobytes()
    record = {"before_attempts":scope.get("bounded_trial_attempts",0), "armed_ns":perf_counter_ns(),
              "before_ref":scope["active"], "events": [], "states": {},
              "before_review":None if scope["review"] is None else list(scope["review"][:2]),
              "observing":False, "callback_wall_ns":0}
    def observed(scene, graph):
        if record["observing"] or len(record["states"]) >= 2:
            return
        begun = perf_counter_ns()
        record["observing"] = True
        try:
            if not scope["writing"]:
                return
            candidate = snapshot(graph)
            actual = candidate["key"].tobytes(), candidate["evaluated"].tobytes()
            if actual[0]!=anchor[0] and actual[1]!=anchor[1]:
                name = "TRANSIENT_TRIAL"
            elif actual==anchor and "TRANSIENT_TRIAL" in record["states"]:
                name = "CALLBACK_RESTORED"
            else:
                return
            if name in record["states"]:
                return
            rays = observe_rays(scene,graph,candidate)
            record["states"][name]=candidate
            record["events"].append({"tag":name,"at_ns":begun,"attempts":scope.get("bounded_trial_attempts",0),
                                     "in_product_write":scope["writing"],"rays":rays})
        except Exception as exc:
            record["events"].append({"observer_error":str(exc),"at_ns":begun})
        finally:
            record["observing"] = False
            record["callback_wall_ns"] += perf_counter_ns()-begun
    record["callback"]=observed
    bpy.app.driver_namespace[STATE]=record
    bpy.app.handlers.depsgraph_update_post.append(observed)
    print("MONITOR_ARMED")


def finish():
    import bpy

    record = bpy.app.driver_namespace.pop(STATE)
    bpy.app.handlers.depsgraph_update_post.remove(record.pop("callback"))
    scope = bpy.app.driver_namespace["_human_eye_local_refine_v1"]["scope"]
    states = record.pop("states")
    record.update(after_attempts=scope.get("bounded_trial_attempts",0), after_ref=scope["active"],
                  after_review=None if scope["review"] is None else list(scope["review"][:2]),
                  after_dirty=scope["dirty"], shut_ns=perf_counter_ns(), observer_removed=True)
    for name, data in states.items():
        arrays(name+"_ARRAYS.npz",data)
        rays = next(e["rays"] for e in record["events"] if e.get("tag")==name)
        write_json("ACTUAL_"+name+"_RAY_DECODED.json",rays)
    write_json("NATIVE_WRITE_MONITOR.json",record)
    print("MONITOR_034="+json.dumps(record,ensure_ascii=False))
