"""Open a 032 engineering file privately, check all three key states, and probe exact visibility."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from time import perf_counter_ns
from types import ModuleType

import bpy
import numpy as np
from mathutils import Vector


def read(path):
    return json.loads(Path(path).read_bytes())


def loaded_mesh(subject, parent, last, first, second):
    parent.value, last.value = first, second
    bpy.context.view_layer.update()
    return native.mesh_read(subject)


def state_verify(mesh, path):
    with np.load(path, allow_pickle=False) as expected:
        for k, v in (("local", mesh.points), ("world", mesh.world), ("matrix", mesh.matrix),
                     ("triangles", mesh.faces), ("loops", mesh.loops), ("polygons", mesh.polygons)):
            assert v.shape == expected[k].shape and v.tobytes() == expected[k].tobytes(), k
    return sha256(mesh.points.tobytes()).hexdigest()


def front_hit(point):
    scene = bpy.context.scene
    reach = float(proof["visibility_ray"]["max_distance_world"])
    hit, location, _, poly, owner, _ = scene.ray_cast(
        bpy.context.evaluated_depsgraph_get(), Vector(point - reach * ray), Vector(ray),
        distance=reach + native.POSITION_TOLERANCE_M / metres)
    return {"owner": owner.original.name if hit else None, "polygon": poly if hit else None,
            "distance_to_skin_mm": float(np.linalg.norm(np.asarray(location) - point) * metres * 1000) if hit else None}


def screen(point, radius):
    along = np.eye(3)[np.argmin(abs(ray))]
    u = np.cross(along, ray)
    u /= np.linalg.norm(u)
    v = np.cross(ray, u)
    center = point - (.004 / metres) * ray
    corners = [center + radius * (i*u + j*v) for i, j in ((-1,-1), (1,-1), (1,1), (-1,1))]
    mesh = bpy.data.meshes.new("Temporary visibility control")
    mesh.from_pydata(corners, [], [(0, 1, 2, 3)])
    mesh.update()
    obj = bpy.data.objects.new("Temporary visibility control", mesh)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.update()
    return obj


def run_case(label, vertex=None, wide=False):
    # The independent ray ends at the requested point itself. The stock product
    # checks interior samples of the neighboring native triangles.
    ids = np.asarray(proof["source_vertices"])
    bary = np.asarray(proof["barycentric"])
    point = bary @ trial.world[ids] if vertex is None else trial.world[vertex]
    selected_point = bary @ medium.world[ids] if vertex is None else medium.world[vertex]
    surrounding = ids if vertex is None else [vertex]
    offsets = []
    for i in surrounding:
        adjacent = trial.world[trial.faces[(trial.faces == i).any(axis=1)]]
        samples = .94 * trial.world[i] + .06 * adjacent.mean(axis=1)
        d = samples - point
        offsets.extend(np.linalg.norm(d - (d @ ray)[:, None]*ray, axis=1))
    radius = 1.4 * max(offsets) if wide else min(offsets) / 3
    cover = screen(point, radius) if label != "open" else None
    try:
        loaded_mesh(obj, parent, last, 0, 0)
        try:
            native.registered_surface(original, obj, proof)
            initial_registration = "surface_visible"
        except native.RefineRefused as exc:
            initial_registration = str(exc)
        loaded_mesh(obj, parent, last, 1, 0)
        baseline_hit = front_hit(selected_point)
        bind_center = front_hit(bary @ medium.world[ids])
        def before_visible(probes):
            return native.regional_visibility(spec, scope, obj, medium, probes)
        forecast, proposal = center_solver.extend_transition(
            cfg["measurement"], proof, original, medium, obj.name, obj.data.name, scope["keys"],
            medium.geometry(), weights, edges, lengths, permission=permit, completion="center_and_transition",
            target_fraction=.5, visible=before_visible)
        loaded_mesh(obj, parent, last, 1, 1)
        after_hit = front_hit(point)
        def after_visible(probes):
            return native.regional_visibility(spec, scope, obj, trial, probes, with_witness=True)
        held = np.isin(np.arange(len(trial.points)), stock_support)
        report = detector.report(cfg["measurement"], proof, scope, obj, trial, medium, permit["inspection_vertices"],
                                 permit["vertices"], held, visibility=after_visible, image_rows=[],
                                 image_points=lambda witness, images: [], detail="points")
        row = next((r for r in report["points"] if r["source_vertex"] == vertex), None)
        out = dict(label=label, target_vertex=vertex, center_face=proof["source_triangle"],
                   center_vertices=ids.tolist(), occluder_width_mm=2*radius*metres*1000 if cover else 0,
                   original_registration=initial_registration,
                   accepted_first_hit=baseline_hit, preview_first_hit=after_hit, accepted_center_hit=bind_center,
                   corner_samples_visible=after_visible(ids)[0].tolist(),
                   stock_report_center=report["center"]["classification"],
                   stock_report_center_mm=report["center"]["target_depth_mm"],
                   point_classification=row["classification"] if row else None,
                   point_witness=row["source_face_witness"] if row else None,
                   point_mm=row["signed_residual_mm"] if row else None,
                   forecast_status=proposal["status"],
                   forecast_target_movement_mm=float(np.linalg.norm(forecast[vertex])*metres*1000)
                   if forecast is not None and vertex is not None else None)
        if cover:
            assert baseline_hit["owner"] == after_hit["owner"] == cover.name
        else:
            assert baseline_hit["owner"] == after_hit["owner"] == obj.name
            assert report["center"]["target_depth_mm"] == published["transition_detection"]["center"]["target_depth_mm"]
            assert proposal["status"] == "proposed" and stock_support == proposal["writable_vertices"]
        return out
    finally:
        if cover:
            block = cover.data
            bpy.data.objects.remove(cover, do_unlink=True)
            bpy.data.meshes.remove(block)
            bpy.context.view_layer.update()


base, family = sys.argv[sys.argv.index("--") + 1:]
root = Path(base)
src = root / "candidate_loaded/src"
sys.dont_write_bytecode = True
# Blender's stock host loads its native modules in a separate package. Do not
# import the desktop MCP facade and its unrelated Pillow dependency in Blender.
native_package = ModuleType("m6_032_native")
native_package.__path__ = [str(src / "human_eye_plugin")]
sys.modules[native_package.__name__] = native_package
from m6_032_native import local_refine_native as native
from m6_032_native import local_refine_detection as detector
from m6_032_native import local_refine_center as center_solver

assert all(Path(mod.__file__).is_relative_to(src) for mod in (native, detector, center_solver))
dock = root / "engineering/candidate_002" / family
cfg = read(dock / "LIVE_CENTER_TRANSITION_032.json")["local_refine"]
proof, permit = cfg["registration"], cfg["center_permission"]
spec = {"registration": proof, "deadline_ns": perf_counter_ns() + 60_000_000_000}
request = read(root / "scoring" / (family+"_candidate_visual") / "preview/REQUEST.json")
assert Path(request["delivery"]["path"]).resolve() == Path(bpy.data.filepath).resolve()
obj = bpy.data.objects[proof["object_name"]]
keys = obj.data.shape_keys
parent, last = keys.key_blocks[request["accepted_layer"]], keys.key_blocks[request["stroke_layer"]]
assert len(keys.key_blocks) == 3 and keys.use_relative and last.relative_key == parent and parent.relative_key == keys.reference_key
assert (parent.value, last.value) == (1., 1.)
original = loaded_mesh(obj, parent, last, 0, 0)
medium = loaded_mesh(obj, parent, last, 1, 0)
trial = loaded_mesh(obj, parent, last, 1, 1)
states = {k: state_verify(v, request["assets030"][k]["path"]) for k, v in
          (("source", original), ("accepted", medium), ("preview", trial))}
published = read(dock / "ACTUAL_TRANSITION_PREVIEW.json")["result"]
stock_support = published["transition"]["writable_vertices"]
n = len(trial.points)
metres = proof["units_m"]
axis = np.array(proof["view_direction_outward"], dtype=float)
axis /= np.linalg.norm(axis)
ray = np.array(proof["visibility_ray"]["direction_world"], dtype=float)
ray /= np.linalg.norm(ray)
eligible = np.isin(np.arange(n), proof["transition_vertices"])
scope = {"keys": native.key_state(obj, skip=(parent.name, last.name)), "detection_baseline_sha": medium.geometry(),
         "metres": metres, "direction": axis, "eligible": eligible,
         "hard": {k: np.isin(np.arange(n), v) for k,v in proof["hard_regions"].items()}}
seeds = proof["source_vertices"]
weights, edges, lengths = native.brush(original, np.asarray(proof["barycentric"]) @ original.world[seeds],
    eligible, seeds, proof["max_radius_m"], metres)
test_vertex = {"face": 7310, "richie": 19021}[family]
observations = [run_case("open"), run_case("center_only"), run_case("point_only", test_vertex),
                run_case("wider_point_control", test_vertex, wide=True)]
assert all(obj.name != "Temporary visibility control" for obj in bpy.context.scene.objects)
assert state_verify(loaded_mesh(obj, parent, last, 1, 1), request["assets030"]["preview"]["path"]) == states["preview"]
stable = (medium.points == trial.points).all(axis=1)
fixed_loops = np.unique(trial.loops[stable[trial.faces]])
def angles(a, b):
    return np.degrees(np.arctan2(np.linalg.norm(np.cross(a,b), axis=1), np.sum(a*b, axis=1)))
corners = angles(medium.normals[fixed_loops].astype(float), trial.normals[fixed_loops].astype(float))
def geometric_normals(mesh):
    t = mesh.world[mesh.faces]
    return np.cross(t[:,1]-t[:,0], t[:,2]-t[:,0])
adjacent = stable[trial.faces].any(axis=1)
face_angles = angles(geometric_normals(medium)[adjacent], geometric_normals(trial)[adjacent])
fixed = dict(corner_count=int(np.count_nonzero(corners)), max_corner_deg=float(corners.max()),
             max_adjacent_face_deg=float(face_angles.max()))
print("M6_INDEPENDENT="+json.dumps(dict(blender=bpy.app.version_string, vertices=n, states=states,
      fixed_position_directions=fixed, findings=observations, saved_files=0), separators=(",", ":")))
