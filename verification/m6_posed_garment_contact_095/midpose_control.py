"""Create an isolated keyed crossing and verify the endpoints, the intervening pose and its face witness."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import time

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
from qualify_source import SOURCE, bvh, coords, edge_through, registered_source, sha


def world(skin):
    bpy.context.view_layer.update()
    return coords(skin.evaluated_get(bpy.context.evaluated_depsgraph_get()))


def posed(scene, skin, frame):
    scene.frame_set(int(frame), subframe=frame-int(frame))
    return world(skin)


def fixture_target(points, tris, sleeve, arms):
    patch = tris[sleeve]
    edges = np.sort(patch[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2), axis=1)
    unique, count = np.unique(edges, axis=0, return_counts=True)
    interior = np.setdiff1d(patch, unique[count == 1])
    body = bvh(points, tris[arms])
    options = []
    for vi in interior:
        _, _, local_face, _ = body.find_nearest(points[vi])
        arm_id = int(arms[local_face])
        triangle = points[tris[arm_id]]
        centre = triangle.mean(0)
        normal = np.cross(triangle[1] - triangle[0], triangle[2] - triangle[0])
        normal /= np.linalg.norm(normal)
        adjacent = sleeve[np.any(patch == vi, axis=1)]
        for sleeve_id in adjacent:
            for other in tris[sleeve_id]:
                if vi == other or abs((points[other] - centre) @ normal) < .0003:
                    continue
                target = centre + .25 * (centre - points[other])
                distance = np.linalg.norm(target - points[vi])
                options.append((distance, int(vi), int(other), int(sleeve_id), arm_id, target))
    assert options
    return min(options, key=lambda row: row[:5])


def add_native_key(skin, vertex, target, base):
    if not skin.data.shape_keys:
        skin.shape_key_add(name="Basis")
    key = skin.shape_key_add(name="095 controlled sleeve pose", from_mix=False)
    key.value = 1
    point = key.data[vertex]
    rest = np.array(point.co)
    derivative = np.empty((3, 3))
    for axis in range(3):
        step = .1
        offset = np.zeros(3)
        offset[axis] = step
        point.co = rest + offset
        skin.data.shape_keys.update_tag()
        derivative[:, axis] = (world(skin)[vertex] - base[vertex]) / step
    assert np.linalg.cond(derivative) < 100
    offset = np.linalg.solve(derivative, target - base[vertex])
    point.co = rest + offset
    skin.data.shape_keys.update_tag()
    assert np.linalg.norm(world(skin)[vertex] - target) < 2e-5
    for frame, amount in ((49, 0), (49.5, 1), (50, 0)):
        key.value = amount
        key.keyframe_insert(data_path="value", frame=frame)
    return offset


def sample(scene, skin, tris, sleeve, arms, original, sf, af):
    result = {}
    for f, before in original.items():
        now = posed(scene, skin, f)
        pairs = sorted(bvh(now, tris[sleeve]).overlap(bvh(now, tris[arms])))
        proofs = {}
        for a, b in pairs:
            i, j = int(sleeve[a]), int(arms[b])
            hit = edge_through(now[tris[i]], now[tris[j]]) or edge_through(now[tris[j]], now[tris[i]])
            if hit is not None:
                proofs[i, j] = hit
        changed = np.flatnonzero(np.any(now != before, axis=1))
        assert np.array_equal(now[np.unique(tris[arms])], before[np.unique(tris[arms])])
        if f == 49.5:
            assert (sf, af) in proofs and len(changed) == 1
        else:
            assert len(pairs) == 0 and len(changed) == 0
        result[str(f)] = dict(candidate_pairs=len(pairs), strict_crossings=len(proofs),
                              classified_witness=proofs.get((sf, af)), moved_vertices=changed.tolist(),
                              pose_geometry_sha256=hashlib.sha256(now.tobytes()).hexdigest())
    return result


def run():
    scene, skin, _, _, tris, sleeve, arms, _, original_sha = registered_source()
    name = skin.name
    originals = {f: posed(scene, skin, f) for f in (49, 49.5, 50)}
    for pose in originals.values():
        assert not bvh(pose, tris[sleeve]).overlap(bvh(pose, tris[arms]))
    base = posed(scene, skin, 49.5)
    distance, vertex, neighbour, sf, af, target = fixture_target(base, tris, sleeve, arms)
    offset = add_native_key(skin, vertex, target, base)
    scene.frame_set(49)
    live = sample(scene, skin, tris, sleeve, arms, originals, sf, af)
    with tempfile.TemporaryDirectory(prefix="m6-095-midpose-") as temporary:
        copy = Path(temporary) / "fixture.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(copy), copy=True, compress=True)
        bpy.ops.wm.open_mainfile(filepath=str(copy))
        reopened = sample(bpy.context.scene, bpy.context.scene.objects[name], tris, sleeve, arms, originals, sf, af)
        assert live == reopened
    assert sha(SOURCE) == original_sha
    return dict(scope="Constructed isolated positive, not a crossing observed in the original clip.",
                source_sha256=original_sha, baseline_overlap_pairs={"49": 0, "49.5": 0, "50": 0},
                native_sleeve_vertex=vertex, edge_peer=neighbour, sleeve_face=sf, bare_arm_face=af,
                target_displacement_mm=distance*1000, native_key_offset=offset.tolist(), original_unchanged=True,
                source_pose_snapshots=len(originals), states=live, reopened_same_process=True)


if __name__ == "__main__":
    start = time.monotonic()
    result = run()
    result["seconds"] = round(time.monotonic()-start, 3)
    (HERE / "MIDPOSE_CONTROL.json").write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8", newline="\n")
