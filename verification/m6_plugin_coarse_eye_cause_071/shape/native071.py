"""Own-process Blender reads and construction for the 071 scientific control."""

from hashlib import sha256
from collections import defaultdict, deque
import math
import os
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy
from mathutils import Vector
import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
from fixture071 import need, pin, put, read
from native066 import native_read


def scene_state(scene, obj):
    need(obj.type == "MESH" and obj.mode == "OBJECT", "Native source unavailable")
    dep = bpy.context.evaluated_depsgraph_get()
    array = native_read(obj)
    need(np.array_equal(array["base"], array["points"]), "Expected a directly editable static base")
    return dep, array


def native_id(array):
    identity = {}
    for name, value in array.items():
        binary = np.ascontiguousarray(value)
        identity[name] = {"shape": list(binary.shape), "sha256": sha256(binary.tobytes()).hexdigest()}
    return identity


def ray(scene, dep, point, direction):
    return scene.ray_cast(dep, Vector(point + direction * .4), Vector(-direction), distance=.8)


def hit_payload(hit):
    exists, point, normal, polygon, obj, _ = hit
    if not exists:
        return None
    return {"object": obj.original.name, "polygon": polygon, "point_m": list(point), "normal": list(normal)}


def register_pixel(scene, obj, dep, arrays, views, pixel):
    matrix = np.asarray(views["views"]["front"]["matrix"], dtype=np.float64)
    axis = matrix[:3, :3]
    camera_origin = matrix[:3, 3]
    width, height, scale = views["width"], views["height"], views["views"]["front"]["scale"]
    px, py = pixel
    nominal = camera_origin + scale * (axis[:, 0] * (px / width - .5) + axis[:, 1] * (.5 - py / height))
    direction = axis[:, 2]
    midpoint = (arrays["world"].min(axis=0) + arrays["world"].max(axis=0)) * .5
    nominal += direction * ((midpoint - nominal) @ direction)
    front_hit = ray(scene, dep, nominal, direction)
    need(front_hit[0] and front_hit[4].original == obj and float(np.asarray(front_hit[2]) @ direction) > .25,
         "Selected pixel missing front-facing skin")
    center = np.asarray(front_hit[1], dtype=np.float64)
    tilts = [np.asarray(views["views"][role]["matrix"])[:3, 2] for role in ("oblique_a", "oblique_b")]
    hits = [ray(scene, dep, center, tilt) for tilt in tilts]
    need(any(result[0] and result[4].original == obj and np.linalg.norm(np.asarray(result[1])-center) < 2e-6
             for result in hits), "Selected pixel failed both independent obliques")
    return axis, center, [front_hit, *hits]


def build(job, where, scene, obj):
    design = read(job["freeze"]["path"])
    views = read(design["view_configuration"]["path"])
    need(pin(design["view_configuration"]["path"]) == design["view_configuration"], "Coarse frame changed")
    need(not obj.modifiers and obj.data.shape_keys is None, "Expected a static native source")
    dep, before = scene_state(scene, obj)
    axis, center, native_hits = register_pixel(scene, obj, dep, before, views, design["center_px"])
    direction = axis[:, 2]
    front_hit = native_hits[0]
    angle = math.radians(design["angle_deg"])
    rotation = np.array([[math.cos(angle), -math.sin(angle)], [math.sin(angle), math.cos(angle)]])
    at = (before["world"] - center) @ axis[:, :2] * 1000
    square_r = np.sum(np.square(at @ rotation / np.asarray(design["radius_mm"])), axis=1)
    amount = design["peak_mm"] * np.maximum(1 - square_r, 0) ** 3
    facing_material = obj.data.polygons[front_hit[3]].material_index
    allowed = np.zeros(len(amount), dtype=bool)
    allowed[before["faces"][before["material"] == facing_material].ravel()] = True
    for index in np.flatnonzero((amount > 0) & allowed):
        point = before["world"][index]
        surface = ray(scene, dep, point, direction)
        allowed[index] = (surface[0] and surface[4].original == obj
                          and np.linalg.norm(np.asarray(surface[1]) - point) < 2e-6
                          and obj.data.polygons[surface[3]].material_index == facing_material)
    amount[~allowed] = 0.
    allowed = amount > 0
    need(allowed.sum() >= 20, "Manufactured field has insufficient native controls")
    delta = (-amount[:, None] * direction / 1000) @ np.linalg.inv(before["matrix"][:3, :3]).T
    local = np.ascontiguousarray(before["base"] + delta, dtype=np.float32)
    obj.data.vertices.foreach_set("co", local.ravel())
    obj.data.update()
    bpy.context.view_layer.update()
    _, after = scene_state(scene, obj)
    moved = np.any(before["points"] != after["points"], axis=1)
    need(np.array_equal(before["faces"], after["faces"]) and np.all(~moved | allowed),
         "Damage builder changed topology or outside coordinates")
    need(np.array_equal(before["loops"], after["loops"]) and np.array_equal(before["material"], after["material"]),
         "Corner or material registration changed")
    scored = where / "SCORE_ONLY.npz"
    with scored.open("xb") as stream:
        np.savez_compressed(stream, healthy_world=before["world"], damaged_world=after["world"],
                            faces=before["faces"], moved=moved, nominal_mm=amount, center_world_m=center)
    path = Path(job["output"])
    need(path.parent.is_dir() and not path.exists(), "Owned private output unavailable")
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(path), check_existing=False, copy=True)
    return {"output": pin(path), "native": native_id(after), "private_mask": pin(scored),
            "native_angles": [hit_payload(item) for item in native_hits],
            "actual_moved_vertices": int(moved.sum()),
            "affected_triangles": int(moved[before["faces"]].any(axis=1).sum()),
            "peak_mm": float(np.max(np.linalg.norm(after["world"] - before["world"], axis=1)) * 1000),
            "geometry_only": True, "authored_custom_normals": bool(obj.data.has_custom_normals)}


def support(job, where, scene, obj):
    """Establish whether the fixed aperture and support ring are measurable current skin."""
    framing = read(job["framing"]["path"])
    method = read(job["method"]["path"])
    nominate = read(job["nomination"]["path"])
    for key in ("framing", "method", "nomination"):
        need(pin(job[key]["path"]) == job[key], f"Frozen input changed: {key}")
    need(nominate["source_sha256"] == job["source"]["sha256"], "Nomination came from a different mesh")
    distances = method["distance_mm"]
    dep, arrays = scene_state(scene, obj)
    world, triangles, polygons = arrays["world"], arrays["faces"], arrays["polygons"]
    view_front = framing["views"]["front"]
    matrix = np.asarray(view_front["matrix"])
    axis = matrix[:3, :3]
    directions = [axis[:, 2], *[np.asarray(framing["views"][name]["matrix"])[:3, 2]
                  for name in ("oblique_a", "oblique_b")]]
    face = int(nominate["source_triangle"])
    need(0 <= face < len(triangles), "Nomination does not bind a native triangle")
    target = np.asarray(nominate["center_world_mm"]) / 1000
    tri = world[triangles[face]]
    base = (tri[1:] - tri[0]).T
    other = np.linalg.lstsq(base, target - tri[0], rcond=None)[0]
    weights = np.r_[1. - other.sum(), other]
    center = weights @ tri
    need(np.linalg.norm(target - center) * 1000 <= distances["nomination_rebind_error"]
         and np.min(weights) >= -.0001, "Nomination does not rebind to the intended triangle")
    skin = arrays["material"][face]

    def first_layers(point, face_id):
        same, first = [], []
        for direction in directions:
            record = ray(scene, dep, point, direction)
            same.append(bool(record[0] and record[4].original == obj and record[3] == polygons[face_id]
                             and np.linalg.norm(point - np.asarray(record[1])) * 1000 < distances["first_layer_error"]))
            first.append(hit_payload(record))
        return same, first

    exact, first = first_layers(center, face)
    need(exact[0] and any(exact[1:]), "Nomination point lacks front and oblique first-layer proof")
    xy = (world - center) @ axis[:, :2] * 1000
    radius = np.linalg.norm(xy, axis=1)
    pixel_center = np.asarray([framing["width"], framing["height"]], dtype=float) * .5
    meters_to_pixel = 1 / view_front["scale"] * np.asarray([framing["width"], -framing["height"]])
    projected = pixel_center + ((world - matrix[:3, 3]) @ axis[:, :2]) * meters_to_pixel
    target_pixel = pixel_center + ((center - matrix[:3, 3]) @ axis[:, :2]) * meters_to_pixel
    side = "screen_left_outer_inner_px" if target_pixel[0] < pixel_center[0] else "screen_right_inner_outer_px"
    corners = np.asarray(framing[side], dtype=float)
    y_on_line = np.interp(projected[:, 0], corners[:, 0], corners[:, 1])
    down = (projected[:, 1] - y_on_line) / (-meters_to_pixel[1]) * 1000
    min_x, max_x = corners[:, 0] + np.array([1, -1]) * distances["eye_halfwidth_inset"] / 1000 * meters_to_pixel[0]
    below_lid = (down >= distances["lower_lid_keepout_below_corner_line"])
    same_half = below_lid & (projected[:, 0] > min_x) & (projected[:, 0] < max_x)
    zone_read = same_half & (down <= distances["corner_line_read_only_limit"])
    zone_edit = same_half & (down <= distances["corner_line_scoped_edit_limit"])

    incident = defaultdict(list)
    pairmap = defaultdict(list)
    for f, a in enumerate(triangles):
        for v in a:
            incident[int(v)].append(f)
        for i, j in zip(a, np.roll(a, -1), strict=True):
            pairmap[tuple(sorted((int(i), int(j))))].append(f)
    normals = np.cross(world[triangles[:, 1]]-world[triangles[:, 0]], world[triangles[:, 2]]-world[triangles[:, 0]])
    normals /= np.maximum(np.linalg.norm(normals, axis=1)[:, None], 1e-18)
    centers = world[triangles].mean(axis=1)
    shortlist = (np.min(radius[triangles], axis=1) <= distances["ring_outer_radius"])
    shortlist &= zone_read[triangles].all(axis=1) & (arrays["material"] == skin)
    shortlist &= (normals @ axis[:, 2]) >= method["ray_face_normal_min_dot"]
    verified = np.zeros(len(triangles), dtype=bool)
    rays = {}
    for f in np.flatnonzero(shortlist):
        match, hits = first_layers(centers[f], int(f))
        verified[f] = match[0] and any(match[1:])
        rays[f"face:{f}"] = {"match": match, "hit": hits}
    adjacency = defaultdict(list)
    for pair in pairmap.values():
        if len(pair) == 2:
            a, b = pair
            if verified[a] and verified[b] and normals[a] @ normals[b] >= method["edge_face_normal_min_dot"]:
                adjacency[a].append(b)
                adjacency[b].append(a)
    component = set()
    pending = deque([face] if verified[face] else [])
    while pending:
        f = pending.popleft()
        if f not in component:
            component.add(f)
            pending.extend(adjacency[f])
    ring = np.zeros(len(world), bool)
    aperture = np.zeros(len(world), bool)
    proposed = radius <= distances["aperture_radius"]
    around = (radius >= distances["ring_inner_radius"]) & (radius <= distances["ring_outer_radius"])
    for v in np.flatnonzero((proposed & zone_edit) | (around & zone_read)):
        fs = incident[v]
        if not fs or not all(f in component for f in fs):
            continue
        good = True
        for f in fs:
            point = .98 * world[v] + .02 * centers[f]
            match, hits = first_layers(point, f)
            rays[f"corner:{f}:{v}"] = {"match": match, "hit": hits}
            good &= match[0] and any(match[1:])
        if good:
            aperture[v] = proposed[v]
            ring[v] = around[v]
    arrays.update(xy=xy, radius=radius, frame_axis=axis, nominated_center=center, nominated_weights=weights,
                  nominated_triangle=np.asarray(face), ring=ring, aperture=aperture, considered=proposed,
                  keepout=~zone_edit)
    capture = where / "CURRENT_ONLY.npz"
    with capture.open("xb") as stream:
        np.savez_compressed(stream, **arrays)
    rays_pin = put(where / "FIRST_LAYERS.json", rays)
    return {"capture": pin(capture), "nominated_polygon": int(polygons[face]),
            "nominated_point_m": center.tolist(), "nomination_pixel": target_pixel.tolist(),
            "nominated_barycentric": weights.tolist(), "source_material_index": int(skin),
            "side": side, "nominated_layers": {"match": exact, "hits": first},
            "aperture_points": int(aperture.sum()), "ring_points": int(ring.sum()), "source_layer_evidence": rays_pin,
            "centroid_candidates": int(shortlist.sum()), "two_view_centroids": int(verified.sum()),
            "connected_component_faces": len(component), "microscopic_occluder_coverage": "not_continuously_proven",
            "write_authority": "none"}


def main(job_path):
    start = perf_counter_ns()
    job = read(job_path)
    scene = bpy.context.scene
    obj = bpy.data.objects["Subject"]
    need(pin(bpy.data.filepath) == job["source"], "Opened bytes differ")
    need(scene.unit_settings.scale_length == 1 and scene.frame_current == 1, "Expected the frozen source pose and units")
    where = Path(job_path).parent
    mode = job["mode"]
    if mode == "build":
        data = build(job, where, scene, obj)
    elif mode == "snapshot":
        _, arrays = scene_state(scene, obj)
        data = {"native": native_id(arrays), "materials": [slot.name for slot in obj.material_slots]}
        if job.get("with_arrays"):
            capture = where / "NATIVE.npz"
            with capture.open("xb") as stream:
                np.savez_compressed(stream, **arrays)
            data["capture"] = pin(capture)
    elif mode == "support":
        data = support(job, where, scene, obj)
    elif mode == "register_operator_control":
        dep, arrays = scene_state(scene, obj)
        framing = read(job["framing"]["path"])
        _, center, hits = register_pixel(scene, obj, dep, arrays, framing, job["pixel"])
        triangles = np.flatnonzero(arrays["polygons"] == hits[0][3])
        need(len(triangles) == 1, "Research control pixel did not map one-to-one to native triangle")
        data = {"source_triangle": int(triangles[0]), "center_world_mm": (center * 1000).tolist(),
                "source_sha256": job["source"]["sha256"], "actual_first_layers": [hit_payload(hit) for hit in hits],
                "selection": "separate manufactured location supplied as a research control, not ranked"}
    else:
        raise ValueError(f"No supported worker job for {mode}")
    put(where / "NATIVE.json", {"pid": os.getpid(), "source": job["source"], "mode": mode,
                              "wall_ns": perf_counter_ns()-start, **data})


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1])
