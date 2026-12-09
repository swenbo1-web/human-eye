"""Isolate two-bounce lighting from the first-visible surface on the real saved Lee file."""
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent / "m6_skin_appearance_layer_094_review"))
from cold import base_input, geometry


def photograph(scene, switch, work, name):
    for label, setting in (("source", 0), ("restored", 1)):
        switch.default_value = setting
        bpy.context.view_layer.update()
        scene.render.filepath = str(work / f"{name}_{label}.png")
        bpy.ops.render.render(write_still=True)


def run(work):
    job = json.loads((work / "job.json").read_bytes())
    bpy.ops.wm.open_mainfile(filepath=job["file"])
    scene = bpy.context.scene
    camera = scene.objects["front"]
    scene.camera = camera
    skin = scene.objects[job["object"]]
    before = geometry(skin)[0]
    used = {p.material_index for p in skin.data.polygons}
    material, = [skin.data.materials[i] for i in used if base_input(skin.data.materials[i]).type == "MIX_RGB"]
    switch = base_input(material).inputs[0]
    assert switch.default_value == 1 and not switch.is_linked
    ref = job["camera"]
    pose = np.array(ref["world_camera"])
    owner_vertices = {v for i in job["owners"] for v in skin.data.polygons[i].vertices}
    differences = []
    size = np.array(ref["full_resolution"])
    for index in sorted(owner_vertices):
        point = skin.matrix_world @ skin.data.vertices[index].co
        u, v, depth = world_to_camera_view(scene, camera, point)
        assert depth > 0
        projected = (np.array(point) - pose[:3, 3]) @ pose[:3, :3]
        predicted = size / 2 + projected[:2] * [1, -1] * (size[0] / ref["scale"])
        differences.append(np.abs(size * [u, 1-v] - predicted).max())
    actual = dict(projection_checked_vertices=len(differences),
                  max_camera_error_px=max(differences), original_bounces=scene.cycles.max_bounces,
                  samples=scene.cycles.samples, seed=scene.cycles.seed,
                  denoising=scene.cycles.use_denoising, camera_shift=[camera.data.shift_x, camera.data.shift_y])
    assert actual["max_camera_error_px"] < .002 and not actual["denoising"]
    assert scene.cycles.max_bounces == 2
    photograph(scene, switch, work, "studio")
    scene.cycles.max_bounces = 0
    photograph(scene, switch, work, "zero_bounces")
    scene.cycles.max_bounces = 2
    for i in sorted(used):
        mat = skin.data.materials[i]
        graph = mat.node_tree
        base = base_input(mat)
        light = graph.nodes.new("ShaderNodeEmission")
        result, = [node for node in graph.nodes if node.type == "OUTPUT_MATERIAL" and node.is_active_output]
        graph.links.new(base.outputs["Color"], light.inputs["Color"])
        graph.links.new(light.outputs[0], result.inputs["Surface"])
    photograph(scene, switch, work, "visible_colour")
    assert before == geometry(skin)[0]
    (work / "optics.json").write_text(json.dumps(actual), encoding="utf-8")


if __name__ == "__main__":
    run(Path(sys.argv[sys.argv.index("--") + 1]))
