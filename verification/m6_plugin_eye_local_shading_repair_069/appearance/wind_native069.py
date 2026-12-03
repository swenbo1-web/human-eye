"""Measure an in-memory, protected-only normal factor and ordinary-camera photos."""

import importlib
import json
from pathlib import Path
import sys
from time import perf_counter_ns
import types

import bpy
from mathutils import Matrix, Vector
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_eye_reference_guided_transition_068" / "appearance"))
from native_appearance068 import (angle_errors, array, authored_identity, digest, load_np, pin, put, snapshot)


def codec(mesh):
    attr = mesh.attributes["custom_normal"]
    prop = next(key for key in ("vector", "value") if key in attr.data[0].bl_rna.properties)
    return prop, np.array([tuple(getattr(item, prop)) for item in attr.data], dtype=np.int16)


def field(mesh, prop, selected, encoded):
    attribute = mesh.attributes["custom_normal"]
    for row in selected:
        setattr(attribute.data[int(row)], prop, tuple(int(value) for value in encoded[row]))
    mesh.update()
    bpy.context.view_layer.update()


def identity(obj):
    base = obj.data
    return {"authored": authored_identity(obj),
            "active_key_values_and_coordinate_digests": [
                (key.name, key.value, digest(array(key.data, "co", 3, np.float32)))
                for key in base.shape_keys.key_blocks] if base.shape_keys else [],
            "hard_edges": digest(array(base.edges, "use_edge_sharp", 1, np.bool_)),
            "smooth_polygons": digest(array(base.polygons, "use_smooth", 1, np.bool_))}


def state(obj):
    return snapshot(obj, bpy.context.evaluated_depsgraph_get())


def registered(snapshot, anchors):
    out = {}
    for name, anchor in anchors.items():
        row = anchor["triangle"]
        point = np.array(anchor["barycentric"]) @ snapshot["coords"][snapshot["faces"][row]]
        center = snapshot["matrix"][:3, :3] @ point + snapshot["matrix"][:3, 3]
        polygon = int(snapshot["triangle_polygons"][row])
        out[name] = {"world": center.tolist(), "polygon": polygon, "triangle": row,
                     "slots": int(snapshot["slots"][polygon]), "vertices": snapshot["faces"][row].tolist()}
    return out


def selected_domains(native, spec):
    registered_spots = registered(native, spec["anchors"])
    corners = native["corners"]
    owners = np.repeat(np.arange(len(native["slots"])), native["total"])
    hard = np.asarray(spec["hard_lower_lid"])
    ids = np.asarray(spec["appearance_vertices"])
    b = registered_spots["protected"]
    a = registered_spots["permitted"]
    assert np.isin(a["vertices"], ids).all() and not np.isin(a["vertices"], hard).any()
    assert np.isin(b["vertices"], hard).all()
    pure = np.logical_and.reduceat(np.isin(corners, hard), native["start"])
    permitted = np.isin(corners, a["vertices"]) & (native["slots"][owners] == a["slots"])
    protected = np.isin(corners, b["vertices"]) & (native["slots"][owners] == b["slots"]) & pure[owners]
    assert permitted.any() and protected.any() and not (protected & permitted).any()
    return registered_spots, permitted, protected, pure


def camera_points(camera, anchors):
    matrix = Matrix(camera["world_camera"])
    img = camera["full_resolution"][0]
    inv = matrix.inverted()
    pixels = {}
    for name, anchor in anchors.items():
        v = inv @ Vector(anchor["world"])
        pixels[name] = [(v.x / camera["scale"] + .5) * img, (.5 - v.y / camera["scale"]) * img]
    return pixels


def collect_rays(visual, job, scene, obj, meshes, images, output, anchors):
    views = {}
    with visual._studio(job["optics"], scene, meshes) as (rig, camera):
        for name, frame in images.items():
            spec = frame["camera"]
            matrix = Matrix(spec["world_camera"])
            camera.matrix_world = matrix
            camera.data.ortho_scale = spec["scale"]
            pixels = camera_points(spec, anchors)
            scale, size = spec["scale"], spec["full_resolution"][0]
            radius = 4.2 * size / (scale * 1000)
            center = np.array(list(pixels.values()))
            min_xy = np.maximum(np.floor(center.min(axis=0) - radius).astype(int), 0)
            max_xy = np.minimum(np.ceil(center.max(axis=0) + radius).astype(int), size)
            x0, y0 = min_xy
            x1, y1 = max_xy
            rays = np.full((y1-y0, x1-x0), -1, dtype=np.int32)
            right, up, back = matrix.to_3x3().col[:]
            with bpy.context.temp_override(scene=rig, view_layer=rig.view_layers[0]):
                dg = bpy.context.evaluated_depsgraph_get()
                def trace(x,y):
                    origin = matrix.translation + right*((x/size-.5)*scale) + up*((.5-y/size)*scale)
                    hit, position, _, poly, owner, _ = rig.ray_cast(dg, origin, -back, distance=8.)
                    if not hit:
                        return -1, None
                    if owner.original != obj:
                        return -2, None
                    return int(poly), list(position)

                checks = {}
                for key, px in pixels.items():
                    first, location = trace(*px)
                    discrepancy = None if location is None else float(
                        np.linalg.norm(np.asarray(location)-anchors[key]["world"])*1000)
                    checks[key] = {"pixel": px, "first_polygon": first, "expected_polygon": anchors[key]["polygon"],
                                   "closure_mm": discrepancy,
                                   "first_layer_holds": first == anchors[key]["polygon"]
                                   and discrepancy is not None and discrepancy <= .012}
                for cy in range(y0,y1):
                    for cx in range(x0,x1):
                        rays[cy-y0,cx-x0] = trace(cx+.5,cy+.5)[0]
            target = output / (name + "_rays.npy")
            with target.open("xb") as raw:
                np.save(raw, rays, allow_pickle=False)
            views[name] = {"anchors": checks, "full_raster_box": [int(x0),int(y0),int(x1),int(y1)],
                           "native_first_polygons": pin(target)}
    return views


def diagnostic(obj, before, selected, historical, output):
    base = obj.data
    donor = base.copy()
    prop, previous = codec(base)
    try:
        wanted = array(base.corner_normals, "vector", 3, np.float32)
        wanted[selected] = historical["normal"][selected]
        donor.normals_split_custom_set(wanted.tolist())
        _, encoding = codec(donor)
        rows = np.flatnonzero(selected)
        field(base, prop, rows, encoding)
        after = state(obj)
        _, actual = codec(base)
        assert np.array_equal(actual[~selected],previous[~selected])
        changed = np.any(after["normal"]!=before["normal"],axis=1)
        external = changed & ~selected
        if external.any():
            put(output/"REFUSAL.json", {"reason":"resolved_normal_changed_outside_protected_scope",
                 "requested_rows":rows.tolist(), "outside_resolved_changed":np.flatnonzero(external).tolist(),
                 "outside_max_deg":float(angle_errors(after["normal"][external],before["normal"][external]).max()),
                 "outside_encoded_changed":0,
                 "outside_owner_vertices":before["corners"][external].tolist(),"save_operations":0})
            raise ValueError("Strict protected-only factor reached an external corner after evaluation")
        assert all(np.array_equal(before[field],after[field]) for field in before if field != "normal")
        err0 = angle_errors(before["normal"][selected], historical["normal"][selected])
        err1 = angle_errors(after["normal"][selected], historical["normal"][selected])
        assert err1.max() < err0.max()
        return after, (prop, rows, previous), {
            "selected_rows": rows.tolist(),
            "encoded_changed": np.flatnonzero(np.any(actual!=previous,axis=1)).tolist(),
            "evaluated_changed": np.flatnonzero(np.any(after["normal"]!=before["normal"],axis=1)).tolist(),
            "outside_encoded_equal": True, "outside_evaluated_equal": True,
            "donor_reencoding_outside_changed": int(np.any(encoding[~selected]!=previous[~selected],axis=1).sum()),
            "before_max_error_to_v22_deg": float(err0.max()), "after_max_error_to_v22_deg": float(err1.max())}
    except Exception:
        field(base, prop, np.flatnonzero(selected), previous)
        raise
    finally:
        bpy.data.meshes.remove(donor)


def main(path):
    job = json.loads(path.read_bytes())
    output = path.parent
    start = perf_counter_ns()
    source = pin(bpy.data.filepath)
    assert source["sha256"] == job["source"]["sha256"]
    scene = bpy.context.scene
    obj = scene.objects[job["object_name"]]
    if obj.mode != "OBJECT":
        assert bpy.context.view_layer.objects.active == obj
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()
    package = types.ModuleType("_m6_visual_069")
    filename = Path(job["renderer"]["path"])
    assert pin(filename) == job["renderer"]
    package.__path__ = [str(filename.parent)]
    sys.modules[package.__name__] = package
    visual = importlib.import_module(package.__name__ + ".local_refine_visual")
    before = state(obj)
    old = load_np(job["historical_input"]["path"])
    assert pin(job["historical_input"]["path"]) == job["historical_input"]
    assert all(np.array_equal(before[k],old[k]) for k in ("corners","start","total","slots"))
    anchors, allowed, protected, hard_polygons = selected_domains(before, job)
    assert all(np.array_equal(before["faces"][a["triangle"]],old["faces"][a["triangle"]]) for a in anchors.values())
    assert digest(before["coords"]) == job["native_point_sha"]
    before_identity = identity(obj)
    reference = None
    normal_receipt = None
    actual = before
    if job["mode"] == "protected_factor":
        trial = protected.copy()
        narrowed = job.get("strict_refusal")
        if narrowed:
            assert pin(narrowed["path"]) == narrowed
            denial = json.loads(Path(narrowed["path"]).read_bytes())
            assert denial["reason"]=="resolved_normal_changed_outside_protected_scope"
            assert np.flatnonzero(protected).tolist()==denial["requested_rows"]
            owners = sorted(set(denial["outside_owner_vertices"]))
            assert set(owners)<=set(anchors["protected"]["vertices"])
            trial &= ~np.isin(before["corners"],owners)
            assert trial.any()
        else:
            owners = []
        actual, reference, normal_receipt = diagnostic(obj,before,trial,old,output)
        normal_receipt["complete_vertex_fans_excluded_after_evaluation_guard"] = owners
        normal_receipt["earlier_strict_refusal"] = narrowed
    assert identity(obj) == before_identity
    render_obj = obj
    proxy_mesh = None
    try:
        if job["mode"] in {"closed_candidate","proxy_control"}:
            deps = bpy.context.evaluated_depsgraph_get()
            evaluated = obj.evaluated_get(deps)
            proxy_mesh = bpy.data.meshes.new_from_object(evaluated, preserve_all_data_layers=True, depsgraph=deps)
            render_obj = bpy.data.objects.new(obj.name + " evaluated visual score", proxy_mesh)
            render_obj.matrix_world = evaluated.matrix_world
            render_obj.color = obj.color
            assert np.array_equal(array(proxy_mesh.corner_normals, "vector", 3, np.float32),actual["normal"])
            assert np.array_equal(array(proxy_mesh.vertices, "co", 3, np.float32),actual["coords"])
            visible = [o for o in sorted(scene.objects,key=lambda entry:entry.name_full)
                       if not o.hide_render and o.type not in visual.NO_GEOMETRY]
            assert obj in visible and all(o.type=="MESH" for o in visible)
            meshes = [render_obj if o==obj else o for o in visible]
            condition = "temporary evaluated mesh with matching geometry and corner directions under ordinary optics"
        else:
            meshes, condition, _ = visual.context(scene, obj, digest(actual["coords"]))
        pictures = visual._render(job["optics"], scene, meshes, output,
                                  ("front","target_angle","portrait","closeup"), lambda: None)
        tracing_start = perf_counter_ns()
        mapping = collect_rays(visual,job,scene,render_obj,meshes,pictures,output,anchors) if job["map"] else {}
        trace_ns = perf_counter_ns() - tracing_start if mapping else 0
        truth = state(obj)
        assert all(np.array_equal(actual[k],truth[k]) for k in actual)
        assert before_identity == identity(obj)
        with (output/"NATIVE.npz").open("xb") as out:
            np.savez_compressed(out, **actual, allowed=allowed, protected=protected, hard_polygons=hard_polygons)
    finally:
        if proxy_mesh is not None:
            bpy.data.objects.remove(render_obj)
            bpy.data.meshes.remove(proxy_mesh)
        if reference is not None:
            field(obj.data,*reference)
            restored = state(obj)
            assert all(np.array_equal(restored[k],before[k]) for k in before)
            assert np.array_equal(codec(obj.data)[1],reference[2])
    assert pin(bpy.data.filepath) == source and identity(obj) == before_identity
    put(output/"ACTUAL.json", {"mode": job["mode"], "images": pictures, "native": pin(output/"NATIVE.npz"),
                              "same_geometry_sha":digest(actual["coords"]), "source":source,
                              "captured_identity":before_identity, "anchors":anchors,
                              "pixels_raycast_only_geometric":mapping, "rays_wall_ns":trace_ns,
                              "visual_appearance_sha":condition, "normal_factor":normal_receipt,
                              "normal_rows_restored_exact":reference is not None,
                              "save_operations":0, "worker_wall_ns":perf_counter_ns()-start})


if __name__ == "__main__":
    main(Path(sys.argv[sys.argv.index("--")+1]))
