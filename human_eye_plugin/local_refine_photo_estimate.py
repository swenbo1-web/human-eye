"""Conservative signed steps from paired photos. The historical atlas is unavailable."""
from hashlib import sha256
import json
from time import perf_counter_ns

import numpy as np


VIEWS = ("front", "oblique")
WINDOW = np.array([(0, 0)] + [(x, y) for x in (-1, 0, 1) for y in (-1, 0, 1) if x or y])
LIMIT = 8


def _require(ok, reason):
    if not ok:
        raise ValueError("local_refine_colour_" + reason)


def validate(spec):
    from . import local_refine_appearance_surface as surface
    from .local_refine_visual import image_pin

    config = spec["skin_appearance"]
    ref = config["reference"]
    path = surface.source_file(ref["registration"])
    _require(path.stat().st_size <= 16384, "photo_history_registration_too_large")
    doc = json.loads(path.read_bytes())
    _require(type(doc) is dict, "invalid_photo_registration")
    match = doc.get("matching_context")
    _require(type(match) is dict and set(match) == {"surface", "non_colour_material", "illumination",
             "render_settings", "pose"} and all(type(v) is bool for v in match.values()), "photo_provenance_incomplete")
    expected = {k: config[k] for k in ("frame", "uv_map", "object_name", "material_slot")}
    expected.update(kind="same_surface_photo_pair_v1", id=ref["id"], input_sha256=spec["expected_input_sha256"],
                    matching_context=match, current_native_sha256=config["current_native"]["sha256"],
                    historical_native_sha256=ref["native"]["sha256"], views={})
    images = []
    for name in VIEWS:
        now, old = config["photos"][name], ref["photos"][name]
        _require(now["camera"] == old["camera"], "historical_camera_mismatch")
        image = image_pin(surface.source_file(old["file"]))
        _require([image["width"], image["height"]] == now["camera"]["full_resolution"]
                 and image["sha256"] == old["file"]["sha256"], "historical_photo_mismatch")
        expected["views"][name] = dict(camera=now["camera"], current_sha256=now["file"]["sha256"],
                                       history_sha256=image["sha256"])
        images.append({**image, "role": "history_" + name, "state": "historical_photo", "camera": now["camera"]})
    _require(doc == expected and expected["views"]["front"]["camera"] != expected["views"]["oblique"]["camera"],
             "historical_photo_registration_mismatch")
    surface.source_file(ref["native"])
    return images, match


def correspond(current, wh, faces, cameras, main, box, guard):
    """Unique interior centres only. Complete support and scene visibility are tested separately."""
    coords, owners, points = [], [], []
    work = 0
    for f in sorted(faces):
        guard()
        uv = current["uv"][current["loops"][f]].astype(float) * wh
        basis = uv[1:] - uv[0]
        if abs(np.linalg.det(basis)) < 1.e-8:
            continue
        lo = np.floor(uv.min(0)).astype(int)
        hi = np.ceil(uv.max(0)).astype(int)
        work += int(np.prod(hi-lo))
        _require(int(np.prod(hi-lo)) <= 40000 and work <= 250000, "photo_inversion_budget")
        y, x = np.mgrid[lo[1]:hi[1], lo[0]:hi[0]].reshape(2, -1)
        xy = np.column_stack([x, y])
        ab = (xy + .5 - uv[0]) @ np.linalg.inv(basis)
        weights = np.column_stack((1.-ab.sum(1), ab))
        valid = weights.min(1) > 1.e-7
        coords.append(xy[valid])
        owners.append(np.full(valid.sum(), f, dtype=int))
        points.append(weights[valid] @ current["world_points"][current["faces"][f]])
    _require(points, "no_usable_photo_surface")
    keys, owners, xyz = map(np.concatenate, (coords, owners, points))
    _, inverse, counts = np.unique(keys, axis=0, return_inverse=True, return_counts=True)
    valid = counts[inverse.ravel()] == 1
    locations = {}
    for view in VIEWS:
        cam = cameras[view]
        basis = np.asarray(cam["world_camera"])
        size = np.asarray(cam["full_resolution"])
        local = (xyz - basis[:3, 3]) @ basis[:3, :3]
        xy = np.floor(size*.5 + local[:, :2] * [1, -1] * (size[0]/cam["scale"])).astype(int)
        valid &= (local[:, 2] < 0) & ((xy >= 1) & (xy < size-1)).all(1)
        if view == main:
            valid &= ((xy >= [box["x1"], box["y1"]]) & (xy < [box["x2"], box["y2"]])).all(1)
        locations[view] = xy
    return keys[valid], owners[valid], xyz[valid], {v: locations[v][valid] for v in VIEWS}


def signals(locations, images, guard):
    evidence = []
    for view in VIEWS:
        guard()
        x, y = (locations[view][:, None, :] + WINDOW).transpose(2, 0, 1)
        before, history = images[view]
        evidence.append(history[y, x].astype(np.int16) - before[y, x])
    return np.stack(evidence, axis=1)


def step(residuals):
    """No cross-channel fill. Move half the smallest agreeing difference."""
    lower, upper = residuals.min((1, 2)), residuals.max((1, 2))
    return np.where(lower >= LIMIT, lower // 2, np.where(upper <= -LIMIT, -((-upper) // 2), 0))


def infer(spec, current, obj, scene, cameras, main, before, items):
    import bpy
    from . import local_refine_photo_patch as patch
    from . import local_refine_native as native
    from . import local_refine_appearance_surface as source
    from . import local_refine_colour_render as rendering

    start = perf_counter_ns()
    settings = spec["skin_appearance"]
    reference = settings["reference"]
    slot = settings["material_slot"]
    wh = before.shape[1::-1]

    def guard():
        native.guard_deadline(spec)

    allowed = [i for i in settings["writable_polygons"] if i < len(current["materials"])
               and current["materials"][i] == slot]
    _require(current["texel_interpolation"] == "Linear" and np.all(before[:, :, 3] == 255),
             "photo_requires_opaque_linear_sampling")
    keys, owners, xyz, locations = correspond(current, wh, allowed,
        {k: v["camera"] for k, v in items.items()}, main, spec["box"], guard)
    images = {}
    for role in VIEWS:
        side = rendering._pixels(items[role], items[role]["width"], spec["deadline_ns"])
        old = rendering._pixels(reference["photos"][role]["file"], items[role]["width"], spec["deadline_ns"])
        _require(old[1] == side[1], "photographic_colour_space_mismatch")
        images[role] = side[0], old[0]
    delta = step(signals(locations, images, guard))
    support = np.flatnonzero(delta.any(1))
    _require(len(support) <= 12000, "photo_candidate_budget")
    neighbourhood = patch.envelope(keys, delta)
    _require(len(neighbourhood) <= 12000, "photo_neighbourhood_budget")
    paired = patch.paired_signals(xyz[neighbourhood], {k: v["camera"] for k, v in items.items()}, images)
    graph = bpy.context.evaluated_depsgraph_get()
    tol = native.POSITION_TOLERANCE_M / settings["units_m"]
    mask = np.zeros(before.shape[:2], dtype=bool)
    steps, source_faces, evidence, missing = {}, {}, {}, []
    for i, readings in zip(neighbourhood, paired, strict=True):
        guard()
        x, y = map(int, keys[i])
        for cam in cameras.values():
            hit = source.at_pixel(scene, graph, cam, cam.pixels(xyz[i]), obj, current, slot)
            if (hit["status"] != "registered_skin" or hit["source_polygon"] != owners[i]
                    or np.linalg.norm(xyz[i] - hit["position_world"]) > tol
                    or np.max(np.abs(hit["uv"] - (keys[i]+.5) / wh)) > 2.**-20):
                missing.append([x, wh[1]-1-y])
                break
        else:
            mask[y, x] = True
            source_faces[x, y] = int(owners[i])
            evidence[x, y] = readings
            if delta[i].any():
                steps[x, y] = delta[i]
    record = dict(method="verified_four_connected_median", minimum_signed_rgb8=LIMIT, samples_per_channel=18,
                  maximum_hops=2, minimum_projection_ratio=.25, unique_centres=len(keys),
                  consistent_centres=len(support), unavailable_centres=len(support)-len(steps),
                  tested_envelope=len(neighbourhood), unknown_centres_top_left=missing,
                  correction_sha256=sha256(np.column_stack((keys[support], delta[support])).astype("<i4").tobytes()).hexdigest(),
                  estimate_ns=perf_counter_ns()-start, true_original_texture="unknown")
    return mask, (steps, source_faces, evidence), record
