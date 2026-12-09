"""Freeze one native same-cloth curved-anchor control independently of candidate fitting."""
from pathlib import Path
from hashlib import sha256
import json
import os
import sys
import time

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_pose_local_garment_repair_096" / "fixture"))

from score096 import check_parts, open_asset, set_frame, snapshot
from stage096 import pin, save
from render095 import pose_hash

# This script authors a controlled source for independent qualification. The
# ordinary product receives only the resulting native source and public role registration.
LOWER = 49.34375
UPPER = 49.3828125
CENTRE = (LOWER + UPPER) / 2
AMPLITUDE_MM = .8
PROBE_LOCAL = .05


def prove_own_modifier(actor):
    mods = list(actor.modifiers)
    item, = mods
    assert item.type == "ARMATURE" and item.show_viewport and item.use_vertex_groups
    assert not any((item.use_deform_preserve_volume, item.use_bone_envelopes, item.vertex_group,
                    item.use_multi_modifier, any(b.bbone_segments != 1 for b in item.object.data.bones)))
    return {"type": item.type, "source_rig": item.object.name, "preserve_volume": False,
            "bone_envelopes": False, "segmented_bones": 0}


def pose_digest(scene, actor, frame, entry):
    graph = set_frame(scene, frame)
    return pose_hash(entry, {actor.name: actor.evaluated_get(graph)})


def direction_state(world, tris, registry, vertex):
    surface = world[tris[(tris == vertex).any(1)]]
    normal = np.cross(surface[:, 1] - surface[:, 0], surface[:, 2] - surface[:, 0]).sum(axis=0)
    assert np.linalg.norm(normal) > 0.
    normal /= np.linalg.norm(normal)
    arm = world[registry["arm_triangles"]].reshape(-1, 3)
    indices = np.arange(len(arm), dtype=np.int32).reshape(-1, 3)
    tree = BVHTree.FromPolygons(arm.tolist(), indices.tolist(), all_triangles=True)
    closest, _, _, clearance = tree.find_nearest(Vector(world[vertex]))
    assert closest is not None and clearance > 0.
    away = (world[vertex] - closest)
    return normal if normal @ away >= 0. else -normal


def small_fit_anchor(native, sleeve_rows, authorized, tris):
    possible = [int(v) for v in np.unique(tris[sleeve_rows]) if v not in authorized]
    membership = {v: sum(v in row for row in tris[sleeve_rows]) for v in possible}
    candidate = min(possible, key=lambda v: (-membership[v], int(v)))
    return candidate


def test_bent_source(public, private, destination):
    src = json.loads(public.read_bytes())["cases"]["midpose"]
    original = Path(src["blend"]["path"])
    assert pin(original) == src["blend"]
    with np.load(src["registration"]["path"], allow_pickle=False) as npz:
        reg = {key: npz[key] for key in npz.files}
    scope = json.loads(Path(src["edit_scope"]["path"]).read_bytes())
    scene, actor, _, tris = open_asset(original, src, reg)
    modifier = prove_own_modifier(actor)
    peak_cross = check_parts(snapshot(scene, actor, 49.5), reg)
    rows = sorted({hit["sleeve_triangle"] for hit in peak_cross["strict_crossing_pairs"]})
    assert len(peak_cross["strict_crossing_pairs"]) == 7 and rows
    center_track = snapshot(scene, actor, CENTRE)
    protected = small_fit_anchor(center_track, rows, set(scope["sleeve_interior_vertices"]), tris)
    assert protected in scope["sleeve_boundary_vertices"] and protected not in reg["arm_triangles"]
    bend = direction_state(center_track, tris, reg, protected) * AMPLITUDE_MM * .001
    station = [LOWER + (UPPER - LOWER) * i / 10 for i in range(11)]
    # Use exact dyadic times for Blender; include endpoints and definite former clear flanks.
    station = sorted({49., 49.5, 50., 49.34375, 49.65625, *[round(x*4096)/4096 for x in station]})
    before = {t: snapshot(scene, actor, t) for t in station}
    old_rel = actor.data.shape_keys.reference_key
    stamp = "097 controlled sleeve support variation"
    layer = actor.shape_key_add(name=stamp, from_mix=False)
    assert layer.relative_key == old_rel
    layer.value = 1.
    relative = np.asarray(layer.data[protected].co, dtype=np.float64)
    derivatives = []
    for axis in np.eye(3, dtype=np.float64):
        layer.data[protected].co = relative + axis * PROBE_LOCAL
        actor.data.shape_keys.update_tag()
        derivatives.append((snapshot(scene, actor, CENTRE)[protected] - center_track[protected]) / PROBE_LOCAL)
    derivative = np.asarray(derivatives, dtype=np.float64).T
    assert np.linalg.cond(derivative) < 50.
    key_delta = np.linalg.solve(derivative, bend)
    layer.data[protected].co = relative + key_delta
    # Factor expressed in global time only for this QA input, no consumer input exposes it.
    layer.driver_add("value").driver.expression = (
        f"max(0.0, 1.0 - ((frame - {CENTRE!r}) / {((UPPER - LOWER) * .5)!r})**2)**2")
    actor.data.shape_keys.update_tag()
    values = []
    for t in station:
        actual = snapshot(scene, actor, t)
        previous = before[t]
        changed = np.flatnonzero(np.any(actual != previous, axis=1)).tolist()
        assert set(changed) <= {protected}
        a, b = [check_parts(pts, reg) for pts in (previous, actual)]
        old = {(x["sleeve_triangle"], x["arm_triangle"]) for x in a["strict_crossing_pairs"]}
        new = {(x["sleeve_triangle"], x["arm_triangle"]) for x in b["strict_crossing_pairs"]}
        values.append({"frame": t, "changed": changed,
                       "native_bend_actual_mm": float(np.linalg.norm(actual[protected] - previous[protected]) * 1000),
                       "old_crossing_pairs": sorted(old), "new_crossing_pairs": sorted(new),
                       "strict_pairs_added_by_fixture": sorted(new - old),
                       "fixture_pose_world_sha256": sha256(actual.tobytes()).hexdigest()})
    assert any(row["native_bend_actual_mm"] > .7 for row in values)
    assert all(not row["strict_pairs_added_by_fixture"] for row in values)
    set_frame(scene, src["initial_frame"])
    leaf = destination / "anchor_bend"
    leaf.mkdir(parents=True, exist_ok=False)
    temporary = leaf / "INPUT.blend"
    assert bpy.ops.wm.save_as_mainfile(filepath=str(temporary), compress=False) == {"FINISHED"}
    new = {**src, "blend": pin(temporary)}
    scene, actor, _, _ = open_asset(temporary, new, reg)
    assert float(scene.frame_current_final) == src["initial_frame"]
    for key, photos in src["photos"].items():
        digest = pose_digest(scene, actor, float(key), new)
        assert all(photo["pose_sha256"] == digest for photo in photos.values())
    assert pin(original) == src["blend"]
    save(private, {"before_source": src["blend"], "private_geometry_control_id": protected,
                   "peak_control_width_frames": [LOWER, UPPER], "direction_local_edit": key_delta.tolist(),
                   "exact_lbs_modifier": modifier, "upper_pose_world_observation": values,
                   "ordinary_source": new["blend"], "pid": os.getpid()})
    save(destination / "PUBLIC.json", {"cases": {"anchor_bend": new}, "public_provenance": pin(public),
                                       "public_scope": "same cloth garment and original source roles at newly verified evaluated state"})


if __name__ == "__main__":
    paths = [Path(arg).resolve() for arg in sys.argv[sys.argv.index("--") + 1:]]
    test_bent_source(*paths)
