"""Independently qualify the frozen read-only native control scenes."""
from pathlib import Path
import sys
import json
import os
import time

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stage096 import pin, save, mesh_rows, arrays, pose_hash
from oracle095 import score


def anatomy(actor):
    result = []
    for item in actor.modifiers:
        row = {"type": item.type, "show_viewport": item.show_viewport, "show_render": item.show_render}
        if item.type == "ARMATURE":
            rig = item.object
            with_bendy_segments = [bone for bone in rig.data.bones if bone.bbone_segments > 1]
            affected = []
            for bone in with_bendy_segments:
                group = actor.vertex_groups.get(bone.name)
                if group is not None:
                    affected.append({"bone": bone.name, "segments": bone.bbone_segments,
                                     "vertex_group_index": group.index})
            row.update(object=rig.name,
                       preserve_volume=item.use_deform_preserve_volume,
                       vertex_groups=item.use_vertex_groups,
                       bone_envelopes=item.use_bone_envelopes,
                       masked_by_vertex_group=bool(item.vertex_group),
                       multi_modifier=item.use_multi_modifier,
                       segmented_bones=len(with_bendy_segments),
                       segmented_deform_groups=affected)
        result.append(row)
    return result


def one(entry, frame, expected_loaded=None):
    start = time.perf_counter_ns()
    source = Path(entry["blend"]["path"])
    assert pin(source) == entry["blend"]
    bpy.ops.wm.open_mainfile(filepath=str(source), load_ui=False)
    scene = bpy.context.scene
    assert float(scene.frame_current_final) == entry["initial_frame"]
    if expected_loaded is not None:
        assert float(scene.frame_current_final) == expected_loaded
    scene.frame_set(int(frame), subframe=frame - int(frame))
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    actor = scene.objects[entry["objects"]["sleeve"]]
    assert entry["objects"]["sleeve"] == entry["objects"]["arm"]
    mesh = actor.evaluated_get(graph)
    trs, polygons = mesh_rows(mesh.data)
    xyz, world = arrays(mesh)
    world_xyz = xyz.astype(float) @ world[:3, :3].T + world[:3, 3]
    with np.load(entry["registration"]["path"], allow_pickle=False) as data:
        registry = {key: data[key] for key in data.files}
    for role in ("sleeve", "arm"):
        row_ids = registry[role + "_rows"]
        assert np.array_equal(trs[row_ids], registry[role + "_triangles"])
        assert np.array_equal(polygons[row_ids], registry[role + "_polygons"])
    pho = entry["photos"][str(frame)]
    native_sha = pose_hash(entry, {actor.name: mesh})
    for image in pho.values():
        assert native_sha == image["pose_sha256"]
        assert pin(Path(image["path"])) == {key: image[key] for key in ("path", "sha256", "bytes")}
    sleeve, arm = (world_xyz[registry[name + "_triangles"]] for name in ("sleeve", "arm"))
    counts = score(sleeve, arm, registry, scene, graph, entry["views"])
    assert pin(source) == entry["blend"]
    return {"pose_frame": frame, "source": entry["blend"], "pose_sha256": native_sha,
            "modifiers": anatomy(actor), "observations": counts, "source_changed": False,
            "elapsed_ns": time.perf_counter_ns() - start}


if __name__ == "__main__":
    source, output = map(Path, sys.argv[sys.argv.index("--") + 1:])
    public = json.loads(source.read_bytes())["cases"]
    endpoint1 = one(public["near"], 49.34375, 49.34375)
    endpoint2 = one(public["reverse_near"], 49.65625, 49.65625)
    positive = one(public["midpose"], 49.5)
    save(output, {"pid": os.getpid(), "blender_version": bpy.app.version_string,
                  "near": endpoint1, "reverse_near": endpoint2, "midpose": positive})
