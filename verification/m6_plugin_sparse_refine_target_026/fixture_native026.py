"""Private fixture creation and independent native marker/ray readback for 026."""
import hashlib
from heapq import heappop, heappush
import json
import os
from pathlib import Path
import sys
from types import ModuleType

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_dent_measure_and_view_023"))
from measure_fixture_native import data, digest, protected_registration, projected, sha, write


DETAIL = ("front", "target_angle")


def unit(vector):
    vector = np.asarray(vector, dtype=float)
    return vector / np.linalg.norm(vector)


def brush_support(mesh, proof):
    points = mesh["world"]
    faces = mesh["triangles"]
    eligible = np.zeros(len(points), dtype=bool)
    eligible[proof["transition_vertices"]] = True
    edges = np.unique(np.sort(faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1), axis=0)
    lengths = np.linalg.norm(points[edges[:, 0]] - points[edges[:, 1]], axis=1) * proof["units_m"]
    graph, boundary = [[] for _ in points], set()
    for (i, j), length in zip(edges, lengths, strict=True):
        if eligible[i] and eligible[j]:
            graph[i].append((j, length))
            graph[j].append((i, length))
        elif eligible[i] != eligible[j]:
            boundary.add(i if eligible[i] else j)

    def distances(seeds, cap):
        queue, accepted = sorted(seeds), {}
        while queue:
            distance, vertex = heappop(queue)
            if distance >= min(cap, accepted.get(vertex, cap)):
                continue
            accepted[vertex] = distance
            for other, length in graph[vertex]:
                candidate = distance + length
                if candidate < min(cap, accepted.get(other, cap)):
                    heappush(queue, (candidate, other))
        return accepted

    radius = proof["max_radius_m"]
    cutoff = min(radius / 2, .0018)
    anchor = np.asarray(proof["point_world"])
    seeds = [(np.linalg.norm(points[i] - anchor) * proof["units_m"], i)
             for i in proof["source_vertices"]]
    margin = distances([(0., i) for i in boundary], cutoff)
    weights = np.zeros(len(points))
    for i, distance in distances(seeds, radius).items():
        x, fade = distance / radius, margin.get(i, cutoff) / cutoff
        weights[i] = (1 - x)**4 * (4*x + 1) * fade**2 * (3 - 2*fade)
    return weights, edges, lengths


def ray_point(scene, obj, mesh, triangle, origin, back):
    graph = bpy.context.evaluated_depsgraph_get()
    got, location, normal, polygon, hit_obj, _ = scene.ray_cast(
        graph, Vector(origin), Vector(-back), distance=7.99)
    assert got and hit_obj.original == obj and polygon == mesh["polygons"][triangle]
    corners = mesh["world"][mesh["triangles"][triangle]]
    first, second = np.linalg.lstsq((corners[1:] - corners[0]).T, np.asarray(location) - corners[0],
                                   rcond=None)[0]
    bary = np.array([1 - first - second, first, second])
    assert bary.min() > 1e-4 and np.linalg.norm(bary @ corners - location) <= 2e-6
    assert np.dot(np.asarray(normal), back) >= .25
    return bary, np.asarray(location)


def yunhex_registration(scene, obj, mesh, job):
    definition = job["registration_source"]
    row = definition["anchor"]["reference"]["source_triangle"]
    front = definition["registered_camera"]
    width = front["resolution"][0]
    frame = np.asarray(front["matrix_world"])
    axis, outward = frame[:3, 2], np.array([1., 0., 0.])
    x, y = definition["anchor"]["pixel"]
    pixel_factor = front["ortho_scale"] / width
    origin = (frame[:3, 3] + (x - width/2)*pixel_factor*frame[:3, 0]
              + (width/2 - y)*pixel_factor*frame[:3, 1])
    bary, point = ray_point(scene, obj, mesh, row, origin, axis)
    x_coords, y_coords = projected(mesh["world"], front)
    lid_curve = np.asarray(job["holdout_regions"]["lower_lid"])
    eyelid = ((lid_curve[0, 0] <= x_coords) & (x_coords <= lid_curve[-1, 0]) &
              (np.abs(y_coords - np.interp(x_coords, lid_curve[:, 0], lid_curve[:, 1])) <= 4.))
    x0, y0, x1, y1 = job["holdout_regions"]["other_eye"]
    other = (x0 <= x_coords) & (x_coords <= x1) & (y0 <= y_coords) & (y_coords <= y1)
    x0, y0, x1, y1 = job["holdout_regions"]["transition"]
    transition = ((x0 < x_coords) & (x_coords < x1) & (y0 < y_coords) & (y_coords < y1)
                  & (mesh["world"][:, 0] > 0.) & ~(eyelid | other))
    local_graph = {}
    faces = mesh["triangles"]
    for a, b, c in faces[transition[faces].all(axis=1)]:
        for seed, neighbors in ((a, (b, c)), (b, (a, c)), (c, (a, b))):
            local_graph.setdefault(int(seed), set()).update(map(int, neighbors))
    pending = list(map(int, faces[row]))
    connected = set(pending)
    while pending:
        for v in local_graph.get(pending.pop(), ()):
            if v not in connected:
                connected.add(v)
                pending.append(v)
    assert eyelid.any() and other.any() and not np.any(eyelid & other) and len(connected) >= 12
    return dict(object_name=obj.name, source_triangle=row, source_vertices=faces[row].tolist(),
                source_corner_loops=mesh["loops"][row].tolist(), source_polygon=int(mesh["polygons"][row]),
                barycentric=bary.tolist(), point_world=point.tolist(), view_direction_outward=outward.tolist(),
                visibility_ray=dict(origin_world=origin.tolist(), direction_world=(-axis).tolist(),
                                    max_distance_world=1.),
                max_radius_m=.0085, units_m=float(scene.unit_settings.scale_length),
                frame=[scene.frame_current, scene.frame_subframe],
                hard_regions=dict(lower_lid=np.flatnonzero(eyelid).tolist(),
                                  contralateral_eye=np.flatnonzero(other).tolist()),
                transition_vertices=sorted(connected))


def bake_holdout(job, native, obj, scene, mesh):
    proof = yunhex_registration(scene, obj, mesh, job)
    # The fixed registered skin brush envelope makes a shallow physically feasible
    # dent. An independently declared cross-screen tilt introduces a modest
    # asymmetry without using outputs of either repair method.
    weights, edges, lengths = brush_support(mesh, proof)
    scale = proof["units_m"]
    tangent_mm = (mesh["world"][:, 1] - proof["point_world"][1]) * scale * 1000
    recipe = job["damage_topology"]
    taper = 1 + recipe["tilt"] * np.clip(tangent_mm / recipe["tilt_halfwidth_mm"], -1, 1)
    depth = weights * taper * (recipe["base_amplitude_mm"] / 1000)
    assert len(np.flatnonzero(depth)) >= 7 and depth.max() < .00102
    assert float(np.max(np.abs(depth[edges[:, 0]] - depth[edges[:, 1]]) / lengths)) < .55
    before = native.contact.snapshot(bpy.context.evaluated_depsgraph_get())
    delta_world = -depth[:, None] * np.asarray(proof["view_direction_outward"]) / scale
    delta_local = delta_world @ np.linalg.inv(mesh["matrix"][:3, :3]).T
    assert obj.data.shape_keys is None
    obj.data.vertices.foreach_set("co", (mesh["local"] + delta_local).astype(np.float32).ravel())
    obj.data.update()
    bpy.context.view_layer.update()
    after = native.contact.snapshot(bpy.context.evaluated_depsgraph_get())
    contact = native.contact.verify(before, after, obj.name)
    destination = Path(job["output"])
    assert destination.parent == Path(job["owned_area"]) and not destination.exists()
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(destination), copy=True, relative_remap=False, compress=True)
    return {"saved_sha256": sha(destination), "maximum_depth_mm": float(depth.max()*1000),
            "total_depth_mm": float(depth.sum()*1000), "nonzero_vertices": int(np.count_nonzero(depth)),
            "maximum_analytic_edge_slope": float(np.max(np.abs(depth[edges[:, 0]] - depth[edges[:, 1]]) / lengths)),
            "contact": contact}


def build_camera(source, visual, role, visual_config):
    visual._set_camera(bpy.context.scene, source, visual_config["views"][role], visual_config["size"])


def projection(camera, options, world):
    """Blender's camera projection, via its independent world-to-camera helper."""
    co = world_to_camera_view(bpy.context.scene, camera, Vector(world))
    full = np.array([co.x, 1. - co.y]) * options["size"]
    offset = np.asarray(options["views"][camera.name.split(" ")[-1]]["crop"] or [0, 0, 0, 0])[:2]
    return full - offset, full


def separate_projection(job, native, scene, obj, mesh, proof, weights, folder):
    visual_config = job["visual"]
    old_render = (scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage)
    scene.render.resolution_x = scene.render.resolution_y = visual_config["size"]
    scene.render.resolution_percentage = 100
    cameras = {}
    for role in (*DETAIL, "portrait"):
        info = bpy.data.cameras.new("Studio guide " + role)
        info.type = "ORTHO"
        obj_cam = bpy.data.objects.new(info.name, info)
        scene.collection.objects.link(obj_cam)
        cameras[role] = obj_cam
        build_camera(obj_cam, native.visual, role, visual_config)
    try:
        return make_guides(job, scene, obj, mesh, proof, weights, folder, cameras)
    finally:
        for cam in cameras.values():
            cam_data = cam.data
            bpy.data.objects.remove(cam, do_unlink=True)
            bpy.data.cameras.remove(cam_data, do_unlink=True)
        scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = old_render


def marker_visibility(scene, obj, mesh, cameras, triangle, bary, axis):
    point = bary @ mesh["world"][mesh["triangles"][triangle]]
    graph = bpy.context.evaluated_depsgraph_get()
    found = {}
    for role in DETAIL:
        matrix = np.asarray(cameras[role].matrix_world)
        back = unit(matrix[:3, 2])
        depth = np.dot(point - matrix[:3, 3], back)
        origin = point - (0.01 + depth)*back
        hit, location, normal, polygon, hit_obj, _ = scene.ray_cast(
            graph, Vector(origin), Vector(-back), distance=-depth - 0.01 + 2e-6)
        on_target = hit and hit_obj.original == obj and polygon == mesh["polygons"][triangle]
        error = float(np.linalg.norm(np.asarray(location) - point)) if hit else None
        guard = on_target and error <= 2e-6 and np.dot(normal, axis) >= .25 and np.dot(normal, back) > .025
        found[role] = dict(visible=bool(guard), endpoint_error_world=error,
                           hit_object=hit_obj.original.name if hit_obj else None, hit_polygon=int(polygon),
                           expected_polygon=int(mesh["polygons"][triangle]))
    return found


def marker_visible(scene, obj, mesh, cameras, triangle, bary, axis):
    return all(row["visible"] for row in marker_visibility(scene, obj, mesh, cameras, triangle, bary, axis).values())


def make_guides(job, scene, obj, mesh, proof, weights, folder, cameras):
    visual_config = job["visual"]
    anchor = np.asarray(proof["point_world"])
    axis = unit(proof["view_direction_outward"])
    face_ids = mesh["triangles"]
    candidates = np.flatnonzero((weights[face_ids] > .005).all(axis=1))
    face_centers = mesh["world"][face_ids[candidates]].mean(axis=1)
    front_right = np.asarray(cameras["front"].matrix_world)[:3, 0]
    seed_triangle = proof["source_triangle"]
    seed_bary = np.asarray(proof["barycentric"])
    assert np.all(weights[face_ids[seed_triangle]] > 0)
    seed_view = marker_visibility(scene, obj, mesh, cameras, seed_triangle, seed_bary, axis)
    seed_visible = all(row["visible"] for row in seed_view.values())
    sources = [(seed_triangle, seed_bary)] if seed_visible else []
    offsets = job["marker_offsets_mm"] if seed_visible else [0., *job["marker_offsets_mm"]]
    for offset_mm in offsets:
        desired = anchor + front_right * offset_mm / 1000 / proof["units_m"]
        distances = np.linalg.norm(face_centers - desired, axis=1)
        centroid = np.full(3, 1/3)
        for i in np.argsort(distances, kind="stable"):
            triangle = int(candidates[i])
            if triangle not in [old for old, _ in sources] and marker_visible(scene, obj, mesh, cameras, triangle, centroid, axis):
                sources.append((triangle, centroid))
                break
    if not 1 <= len(sources) <= 3:
        raise ValueError(f"No eligible native marker. Anchor checks {seed_view}. Camera {[(k,repr(c.matrix_world)) for k,c in cameras.items()]}.")
    with np.load(job["truth_arrays"], allow_pickle=False) as truth:
        for field in ("matrix", "triangles", "loops", "polygons"):
            assert np.array_equal(truth[field], mesh[field])
        target_world = truth["world"]
    rows, evidence = [], []
    for triangle, bary in sources:
        native_ids = face_ids[triangle]
        current = bary @ mesh["world"][native_ids]
        healthy = bary @ target_world[native_ids]
        deficiency = (healthy-current) @ axis
        intended = job["fraction"] * max(0., deficiency)
        desired = current + intended * axis
        start, raw_pixels, quantized, leverage, portal = {}, {}, {}, {}, {}
        for role in (*DETAIL, "portrait"):
            config = visual_config["views"][role]
            camera = cameras[role]
            pix, full = projection(camera, visual_config, current)
            design_pix, desired_full = projection(camera, visual_config, desired)
            shifted, _ = projection(camera, visual_config, current + .001 * axis / proof["units_m"])
            portal[role] = dict(full_current=full.tolist(), full_target=desired_full.tolist(),
                                crop=config["crop"], screen_side="screen_left" if full[0] < visual_config["size"]/2 else "screen_right",
                                projected_shift_px=(design_pix - pix).tolist())
            if role in DETAIL:
                start[role], raw_pixels[role] = pix.tolist(), design_pix.tolist()
                quantized[role] = (np.round(design_pix * 8) / 8).tolist()
                leverage[role] = (shifted - pix).tolist()
        row = dict(triangle=triangle, barycentric=bary.tolist(), target_pixels=quantized)
        rows.append(row)
        evidence.append(dict(triangle=triangle, native_vertices=native_ids.tolist(), barycentric=bary.tolist(),
                             current_world=current.tolist(), independent_healthy_world=healthy.tolist(),
                             healthy_axial_deficiency_mm=float(deficiency * proof["units_m"] * 1000),
                             desired_operator_step_mm=float(intended * proof["units_m"] * 1000),
                             exact_target_pixels=raw_pixels, start_pixels=start,
                             axial_shift_px_per_mm=leverage, views=portal,
                             brush_envelope=float(bary @ weights[native_ids])))
    index = job["lane"]
    binding_fields = ("object_name", "frame", "units_m", "source_triangle",
                      "source_vertices", "source_corner_loops", "source_polygon")
    registration = {k: proof[k] for k in binding_fields}
    registration.update(geometry_sha256=job["geometry_sha256"],
                        camera_registration_sha256=stable_hash({k:v for k,v in visual_config.items() if k != "first_view_set"}),
                        registration_sha256=stable_hash(proof))
    variant = dict(target_id="guide", provenance="simulated_operator_intent", registration=registration,
                   points=rows)
    guides = [variant]
    if index == "face":
        malformed = json.loads(json.dumps(variant))
        malformed["target_id"] = "contradictory"
        # A frozen six-pixel horizontal change in the front near-zero-leverage
        # image is inconsistent with axial displacement.
        malformed["points"][0]["target_pixels"]["front"][0] += 6.
        guides.append(malformed)
    write(folder/"SPARSE_TARGETS.json", {"guides":guides})
    point_rows = np.array(sorted({v for e in evidence for v in e["native_vertices"]}), dtype=np.int32)
    return dict(guide_count=len(guides), points=evidence, target_vertex_ids=point_rows.tolist(), registered_anchor_view_checks=seed_view,
                brush_vertex_ids=np.flatnonzero(weights).tolist(),
                view_matrices={role:[list(r) for r in cam.matrix_world] for role,cam in cameras.items()})


def stable_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False,
                                     separators=(",", ":")).encode("utf8")).hexdigest()


def run(request):
    request = Path(request)
    job = json.loads(request.read_bytes())
    folder = request.parent
    original = Path(bpy.data.filepath).resolve()
    assert original == Path(job["input"]).resolve() and sha(original) == job["input_sha"]
    # Import the pinned product 025 reader/camera only for exact digest and pose.
    # The corresponding native pixels/triangles are computed independently above.
    package = ModuleType("_frozen_025")
    package.__path__ = [str(Path(job["base_source"])/"human_eye_plugin")]
    sys.modules[package.__name__] = package
    native = __import__("_frozen_025.local_refine_native", fromlist=["mesh_read"])
    scene = bpy.context.scene
    obj = scene.objects["Subject"]
    mesh = data(obj)
    recipe = baked = None
    if job.get("stage") == "write_holdout":
        baked = bake_holdout(job, native, obj, scene, mesh)
        mesh = data(obj)
    if job["lane"] == "face":
        proof = job["registration"]
        native.registered_surface(native.mesh_read(obj), obj, proof)
    elif job["lane"] == "richie":
        proof = protected_registration(scene, obj, mesh, job["registration_source"])
    else:
        proof = yunhex_registration(scene, obj, mesh, job)
        native.registered_surface(native.mesh_read(obj), obj, proof)
    weights, edges, lengths = brush_support(mesh, proof)
    geometry_sha256 = native.mesh_read(obj).geometry()
    if job.get("truth_arrays"):
        recipe = separate_projection({**job, "geometry_sha256":geometry_sha256},
                                     native, scene, obj, mesh, proof, weights, folder)
    assert sha(original) == job["input_sha"]
    write(folder/"REGISTRATION.json", proof)
    np.savez_compressed(folder/"NATIVE.npz", **{k:v for k,v in mesh.items() if k!="pose"},
                        weights=weights, edges=edges, edge_lengths_m=lengths)
    write(folder/"NATIVE.json", dict(pid=os.getpid(), source_sha256=sha(original), source_unchanged=True,
          object_name=obj.name, mesh_name=obj.data.name, frame=proof["frame"],
          units_m=proof["units_m"], matrix_world=mesh["matrix"].tolist(),
          topology_sha256=digest(mesh["triangles"],mesh["loops"],mesh["polygons"]),
          same_source_identity=job["same_source_identity"], pose_keys=mesh["pose"],
          vertex_count=len(mesh["world"]), triangle_count=len(mesh["triangles"]),
          geometry_sha256=geometry_sha256, support=int(np.count_nonzero(weights)),
          registration=proof, guide_evidence=recipe, bake=baked))


if __name__ == "__main__":
    run(sys.argv[sys.argv.index("--")+1])
