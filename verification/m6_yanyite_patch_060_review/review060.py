"""Independent read-only review of the 060 captures, tool traffic and attainable motion."""
import hashlib
import heapq
import json
import subprocess
from pathlib import Path

import numpy as np


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-YANYITE-PATCH-060")
PRIVATE = ROOT.with_name(ROOT.name + "-PRIVATE-SCORE")
HERE = Path(__file__).resolve().parent
PRODUCT = "1e0ecce5604be8af1b61c3426a8c66f1be8a370a"
DELIVERY = "fa354e9386b568a75f25a74a4c4d54612de14b28"


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory(root, expected):
    index = root / "RAW_INVENTORY.json"
    assert digest(index) == expected
    manifest = read(index)
    files = manifest["files"]
    assert len({item["relative"] for item in files}) == len(files) == manifest["entries"]
    for item in files:
        path = (root / item["relative"]).resolve(strict=True)
        assert path.is_relative_to(root.resolve()) and path == Path(item["path"]).resolve()
        assert path.stat().st_size == item["bytes"] and digest(path) == item["sha256"], path
    assert sum(row["bytes"] for row in files) == manifest["file_bytes"]
    return {"files": len(files), "bytes": manifest["file_bytes"], "index_sha256": expected}


def plugin(product, source):
    assert product["commit"] == PRODUCT
    identity = product["identity"]
    assert identity["source_sha256"] == "29757569e15d910fae4ce1b6af8ac92e124349b620c4a0bdcfd8008a9dd6fdac"
    files = [*identity["source_files"], {"path": "pyproject.toml", "sha256": digest(source / "pyproject.toml")}]
    assert len(files) == len({row["path"] for row in files}) == product["module_count"] == 175
    specs = "".join(f"{PRODUCT}:{row['path']}\n" for row in files)
    raw = subprocess.run(["git", "cat-file", "--batch"], cwd=HERE, input=specs.encode(),
                         capture_output=True, check=True).stdout
    offset = 0
    for item in files:
        end = raw.index(b"\n", offset)
        _, kind, length = raw[offset:end].split()
        offset = end + 1
        blob = raw[offset:offset + int(length)]
        assert kind == b"blob" and hashlib.sha256(blob).hexdigest() == item["sha256"] == digest(source / item["path"])
        offset += len(blob) + 1
    assert offset == len(raw)
    return identity["source_sha256"]


def ordinary(folder, blocked):
    tx, rx = ([json.loads(line) for line in (folder / "ordinary" / name).read_bytes().splitlines()]
              for name in ("TX.jsonl", "RX.jsonl"))
    assert [item["id"] for item in tx] == [item["id"] for item in rx] == list(range(1, len(tx) + 1))
    calls = [item["params"] for item in tx if item["method"] == "tools/call"]
    actions = [call["arguments"].get("op", call["name"]) for call in calls]
    assert actions == ["human_eye_scene_observe", "bind"] + ([] if blocked else ["measure_sparse"])
    body = json.loads(rx[-1]["result"]["content"][0]["text"])
    if blocked:
        assert rx[-1]["result"]["isError"] and not body["host_mutation_started"]
        assert "principal_surface_occluded_unresolved_or_wrong_orientation" in body["error"]
        foreground = read(folder / "ACTUAL_FOREGROUND.json")
        assert foreground["first_before"]["object"] != foreground["first_after"]["object"]
        assert not foreground["saved_scene"]
    else:
        bound = json.loads(rx[-2]["result"]["content"][0]["text"])
        assert bound["status"] == "bound" and bound["source_triangle"] == 38033
        assert body["target_evidence"]["scope_ref"] == bound["scope_ref"]
        assert body["target_evidence"]["reason"] == "local_refine_sparse_source_triangle_not_inside_supported_skin"
        assert not body["target_evidence"]["points"] and not body["wrote_shape_key"]
    with np.load(folder / "NATIVE_BEFORE.npz") as before, np.load(folder / "NATIVE_AFTER_MEASURE.npz") as after:
        assert set(before.files) == set(after.files)
        for key in before:
            np.testing.assert_array_equal(before[key], after[key])
    states = []
    for name in ("NATIVE_ORIGINAL.json", "AFTER_MEASURE.json"):
        response = read(folder / name)["response"]["result"]["result"]
        states.append(json.loads(response.removeprefix("QA021=")))
    assert states[0] == states[1] and states[0]["keys"] == [] and states[0]["frame"] == 1
    terminal = read(folder / "native/TERMINAL_OWNERSHIP.json")
    stdio = read(folder / "ordinary/CLOSED.json")
    assert terminal["exit_code"] == stdio["exit_code"] == 0 and terminal["process_reaped"]
    assert terminal["source_unchanged"] and terminal["owned_copy_unchanged"] and not terminal["released_port"]["any_listener"]
    outcome = read(folder / "RESULT.json")
    source = Path(read(folder / "ordinary/SPAWN.json")["cwd"])
    return {"actions": actions, "requests_including_startup": len(tx), "whole_seconds": outcome["wall_ns"] / 1e9,
            "source": plugin(outcome["product"], source), "file_and_native_arrays_unchanged": True}


def first_hit(world, faces, point, camera):
    matrix = np.array(camera["matrix_world"])
    back = matrix[:3, 2] / np.linalg.norm(matrix[:3, 2])
    origin = point + np.dot(matrix[:3, 3] - point, back) * back
    direction = -back
    a, b, c = world[faces].transpose(1, 0, 2)
    e1, e2 = b - a, c - a
    h = np.cross(direction, e2)
    det = np.einsum("ij,ij->i", e1, h)
    candidates = np.flatnonzero(abs(det) > 1e-15)
    q = origin - a[candidates]
    cross = np.cross(q, e1[candidates])
    u = np.einsum("ij,ij->i", q, h[candidates]) / det[candidates]
    v = cross @ direction / det[candidates]
    depth = np.einsum("ij,ij->i", e2[candidates], cross) / det[candidates]
    hit = (u >= -1e-10) & (v >= -1e-10) & (u + v <= 1 + 1e-10) & (depth > 0)
    nearest = np.flatnonzero(hit)[np.argmin(depth[hit])]
    assert np.linalg.norm(origin + depth[nearest] * direction - point) < 1e-9
    return int(candidates[nearest])


def paths(graph, seeds):
    result = {}
    queue = list(seeds)
    heapq.heapify(queue)
    while queue:
        distance, vertex = heapq.heappop(queue)
        if vertex in result:
            continue
        result[vertex] = distance
        for neighbour, length in graph[vertex]:
            if neighbour not in result:
                heapq.heappush(queue, (distance + length, neighbour))
    return result


def brush(world_mm, faces, registration):
    allowed = set(registration["transition_vertices"])
    graph = {vertex: [] for vertex in allowed}
    rim = set()
    edges = np.unique(np.sort(faces[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2), axis=1), axis=0)
    for left, right in edges:
        if left in allowed and right in allowed:
            length = np.linalg.norm(world_mm[left] - world_mm[right])
            graph[left].append((right, length))
            graph[right].append((left, length))
        elif (left in allowed) != (right in allowed):
            rim.add(left if left in allowed else right)
    anchor = np.array(registration["point_world"]) * 1000
    radius = registration["max_radius_m"] * 1000
    distance = paths(graph, [(np.linalg.norm(world_mm[v] - anchor), v) for v in registration["source_vertices"]])
    margin = paths(graph, [(0, v) for v in rim])
    weights = {}
    for vertex, length in distance.items():
        if vertex in rim or length >= radius:
            continue
        x = length / radius
        fade = min(margin[vertex] / min(1.8, radius / 2), 1)
        weights[int(vertex)] = (1 - x)**4 * (4*x + 1) * fade**2 * (3 - 2*fade)
    return sorted(map(int, rim)), weights


def projection(point, direction, cam):
    mat = np.array(cam["world_camera"])
    inverse = np.linalg.inv(mat[:3, :3])
    size = np.array(cam["full_resolution"])
    rate = size * [1, -1] / float(np.float32(cam["scale"]))
    crop = np.array(cam["crop"][:2])
    original = size/2 + (inverse @ (point - mat[:3, 3]))[:2] * rate - crop
    per_mm = (inverse @ (direction/1000))[:2] * rate
    return original, per_mm


def interval(point, direction, target, cameras):
    lower, upper = -np.inf, np.inf
    for role, goal in target["target_pixels"].items():
        original, per_mm = projection(point, direction, cameras[role]["camera_readback"])
        for delta, speed in zip(np.asarray(goal) - original, per_mm, strict=True):
            if abs(speed) < 1e-7:
                assert abs(delta) < .5
                continue
            lo, hi = sorted(((delta - .5)/speed, (delta + .5)/speed))
            lower, upper = max(lo, lower), min(hi, upper)
    assert 0 < lower < upper
    return [float(lower), float(upper)]


def guide_witnesses(screen, world, faces, cameras, knots, weights, cap):
    # Two positive interior witnesses suffice for the old one-direction brush.
    # The positions are prescribed knots of the public line, not private reference points.
    result = []
    constrained = set()
    for knot_ix, face_id in [(0, 37851), (2, 38035)]:
        vertices = faces[face_id]
        a, b, c = screen[vertices]
        x, y = np.linalg.solve(np.column_stack((b-a, c-a)), knots[knot_ix]-a)
        bary = np.array([1-x-y, x, y])
        assert min(bary) > .01
        point = bary @ world[vertices]
        assert all(first_hit(world, faces, point, camera) == face_id for camera in cameras.values())
        free = {int(v):float(coefficient) for v, coefficient in zip(vertices, bary, strict=True) if v in weights}
        constrained.update(free)
        result.append({"knot_index_zero_based": knot_ix, "xy": knots[knot_ix].tolist(), "face": face_id,
                       "free_positive_coefficients": free,
                       "unconstrained_original_brush_predicted_change_mm": cap * sum(weights[v]*g for v,g in free.items())})
    assert constrained == set(weights)
    return result


def public_geometry():
    intake = ROOT / "intake/public_open_001/current"
    native = read(intake / "NATIVE.json")
    assert native["unit_scale_metres"] == 1 and (native["vertices"], native["triangles"]) == (27304, 53264)
    meshes = [name for name, data in native["visible_objects"].items() if data["type"] == "MESH" and data["viewport_visible"]]
    assert meshes == [native["object"]] and native["object"] == "Character"
    ann = ROOT / "annotation_001"
    frozen = read(ann / "frozen_public/PUBLIC_FREEZE.json")
    reg = read(ann / "frozen_public/REGISTRATION.json")
    targets = read(ann / "frozen_public/SPARSE_TARGETS.json")["guides"][0]["points"]
    stroke = ROOT / "engineering/diagnostic_001/A"
    cap = read(stroke / "ORDINARY_BIND.json")["body"]["strength_caps_mm"]["moderate"]
    assert cap == 1.02 and read(stroke / "ARMED_SERVICE.json")["local_refine"]["trial_limits"] == {
        "strengths": ["moderate"], "attempts": 1}
    array = np.load(intake / "NATIVE.npz")
    world, faces = array["world"], array["triangles"]
    rim, weights = brush(world*1000, faces, reg)
    assert len(reg["transition_vertices"]) == 23 and len(rim) == 18
    assert sorted(weights) == frozen["support"] == [18188, 18283, 18284, 18288]
    total = sum(weights.values()) * cap
    angles = read(ann / "narrow_002/current/CAMERAS.json")
    outward = np.array(reg["view_direction_outward"])
    marks, fixed, coefficient_matrix = [], set(), []
    for m, target, archived in zip(frozen["marks"], targets, read(ann / "OPTICAL_AND_SUPPORT_001.json")["targets"], strict=True):
        row = m["triangle"]
        vertices = faces[row]
        np.testing.assert_array_equal(vertices, m["vertices"])
        bary = np.array(target["barycentric"])
        bary = bary / bary.sum()
        bary[-1] = 1 - bary[:2].sum()
        point = bary @ world[vertices]
        np.testing.assert_allclose(point, m["world"], rtol=0, atol=1e-12)
        assert all(first_hit(world, faces, point, c) == row for c in native["cameras"].values())
        bounds = interval(point, outward, target, angles)
        np.testing.assert_allclose(bounds, archived["common_interval_mm"], rtol=0, atol=1e-8)
        corners = {int(v): float(b) for v, b in zip(vertices, bary, strict=True)}
        movable, = [v for v in corners if v in weights]
        fixed.update(v for v in corners if v not in weights)
        coefficient_matrix.append([corners.get(v, 0.) for v in sorted(weights)])
        loose = min(cap, total) * corners[movable]
        assert loose < bounds[0] and loose + .002 < bounds[1] - .105
        marks.append({"face": row, "free_corner": movable, "free_coefficient": corners[movable],
                      "target_interval_mm": bounds, "individual_relaxed_ceiling_mm": loose,
                      "original_fixed_brush_predicted_axial_mm": cap * weights[movable] * corners[movable]})
    assert np.linalg.matrix_rank(coefficient_matrix) == 2
    hard = set(reg["hard_regions"]["lower_lid"])
    native_edges = array["edges"]
    lid_links = sorted((int(a), int(b)) for pair in native_edges for a, b in (pair, pair[::-1]) if a in fixed and b in hard)
    assert len(fixed) == 5 and len(lid_links) == 4
    # Distance to the authored screen polyline is independent of the native edge list.
    guide = read(ann / "CHOICES_CURRENT.json")["guide"]
    view = native["cameras"]["front"]
    matrix = np.array(view["matrix_world"])
    size = np.array(view["resolution"])
    screen = size/2 + ((world - matrix[:3, 3]) @ np.linalg.inv(matrix[:3, :3]).T)[:, :2] * size / view["ortho_scale"] * [1, -1]
    candidates = set(weights) - {int(v) for m in frozen["marks"] for v in m["vertices"]}
    corridor = set()
    knots = np.array(guide["screen_xy"])
    for vertex in candidates:
        for a, b in zip(knots[:-1], knots[1:], strict=True):
            t = np.clip((screen[vertex] - a) @ (b-a) / ((b-a) @ (b-a)), 0, 1)
            if np.linalg.norm(screen[vertex] - a - t*(b-a)) <= guide["corridor_px"]:
                corridor.add(vertex)
                break
    assert sorted(corridor) == [18188, 18284] and not any(a in corridor and b in corridor for a, b in native_edges)
    witnesses = guide_witnesses(screen, world, faces, native["cameras"], knots, weights, cap)
    blocked = set(frozen["unresolved_current_rows"])
    usable = sorted(set(frozen["public_inspection_rows"]) - blocked)
    mark_vertices = np.unique(faces[[m["triangle"] for m in frozen["marks"]]])
    unmarked = [row for row in usable if not np.isin(faces[row], mark_vertices).any()]
    unmarked_affected = [row for row in unmarked if np.isin(faces[row], list(weights)).any()]
    assert len(usable) == 35 and len(unmarked) == 11 and len(unmarked_affected) == 3
    array.close()
    return {"mesh": [27304, 53264], "public_freeze_sha256": digest(ann / "frozen_public/PUBLIC_FREEZE.json"),
            "allowed_count": 23, "zero_boundary_count": len(rim), "active_weights": weights,
            "hard_lower_lid_edges": lid_links, "native_marker_rows": marks, "rows_rank_on_original_support": 2,
            "corridor_free_controls_without_connecting_edge": sorted(corridor), "per_vertex_cap_mm": cap,
            "whole_stroke_total_cap_mm": total, "rays_at_marks": 6, "guide_knot_witnesses": witnesses,
            "eligible_inspection_rows_outside_mark_corner_fans": unmarked,
            "old_support_touches_unmarked_rows": unmarked_affected, "trial_performed_in_060": False}


def area(tri):
    return np.linalg.norm(np.cross(tri[..., 1, :] - tri[..., 0, :], tri[..., 2, :] - tri[..., 0, :]), axis=-1) / 2


def scoring_sources():
    folder = PRIVATE / "diagnostic_001"
    open_paths = [ROOT / "intake/current_uv_001", folder / "current_replay",
                  folder / "reference_initial", folder / "reference_replay"]
    opened = [np.load(p / "NATIVE.npz") for p in open_paths]
    for first, repeat in [(opened[0], opened[1]), (opened[2], opened[3])]:
        for key in first.files:
            np.testing.assert_array_equal(first[key], repeat[key])
    src, ref = opened[0], opened[2]
    rows = np.flatnonzero(np.any(src["triangle_loops"] != ref["triangle_loops"], axis=1))
    np.testing.assert_array_equal(rows, [37932, 37933])
    np.testing.assert_array_equal(src["polygons"][rows], [21407, 21407])
    corners = np.unique(src["triangle_loops"][rows])
    np.testing.assert_array_equal(corners, np.unique(ref["triangle_loops"][rows]))
    np.testing.assert_array_equal(src["loop_uvs"][corners], ref["loop_uvs"][corners])
    diags = [np.intersect1d(*mesh["triangle_loops"][rows]) for mesh in (src, ref)]
    assert not set(diags[0]) & set(diags[1])
    uv = src["loop_uvs"].astype(float)
    a, b = uv[diags[0]]
    c, d = uv[diags[1]]
    parameters = np.linalg.solve(np.column_stack((b-a, c-d)), c-a)
    assert np.all((0 < parameters) & (parameters < 1))
    areas = []
    for mesh, diag, t in zip((src, ref), diags, parameters, strict=True):
        coords = mesh["world"][mesh["loop_vertices"][corners]] * 1000
        u, v = mesh["world"][mesh["loop_vertices"][diag]] * 1000
        middle = u + t * (v-u)
        pieces = np.stack((np.tile(middle, (4, 1)), coords, np.roll(coords, -1, axis=0)), axis=1)
        original_area = area(mesh["world"][mesh["triangles"][rows]]*1000).sum()
        assert abs(area(pieces).sum() - original_area) < 1e-11
        areas.append(float(original_area))
    public = read(ROOT / "annotation_001/frozen_public/PUBLIC_FREEZE.json")
    region = public["public_inspection_rows"]
    missing = public["unresolved_current_rows"]
    assert len(region) == 37 and missing == [49366, 49367] and not set(region) & set(rows)
    data = area(ref["world"][ref["triangles"]] * 1000)
    for capture in opened:
        capture.close()
    return {"quad": 21407, "area_mm2_current_reference": areas, "outside_inspection": True,
            "inspection_area_mm2": float(data[region].sum()), "unverified_mm2": float(data[missing].sum()),
            "no_scored_post_edit_surface": True}


if __name__ == "__main__":
    results = {"delivered": DELIVERY, "tested_plugin": PRODUCT,
               "public": inventory(ROOT, "d558e889be3a0713dfc362eb819f2587624c7e71f64bdf877ce1c4f07db2c009"),
               "private": inventory(PRIVATE, "e18552d0999752e5e504c903bb26aa6e9de4da03cd2b1a116e54b4f5ea382d78"),
               "ordinary": {k: ordinary(ROOT / "engineering" / case / "A", k == "occluded")
                            for k, case in [("clear", "diagnostic_001"), ("occluded", "diagnostic_foreground_001")]},
               "public_geometry": public_geometry(), "independent_sources": scoring_sources()}
    print(json.dumps(results, indent=2, allow_nan=False))
