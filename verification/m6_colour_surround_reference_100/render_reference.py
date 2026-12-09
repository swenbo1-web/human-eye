"""Render private counterfactuals using the current file and publicly registered colour data."""
import json
from pathlib import Path
import sys
from time import perf_counter

import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent / "m6_skin_appearance_layer_094_review"))
from cold import base_input, geometry


def run(work):
    job = json.loads((work / "job.json").read_bytes())
    bpy.ops.wm.open_mainfile(filepath=job["source"])
    scene = bpy.context.scene
    obj = scene.objects[job["object"]]
    original_state = geometry(obj)[0]
    original = obj.data.materials[job["material_slot"]]
    assert all(p.material_index == job["material_slot"] for p in obj.data.polygons)
    base = base_input(original)
    assert (base.type, base.interpolation, base.extension) == ("TEX_IMAGE", "Closest", "CLIP")
    other = scene.objects.get("Independent UV user")
    if other:
        assert base_input(other.material_slots[0].material).image == base.image
    isolated = original.copy()
    node = base_input(isolated)
    obj.data.materials.append(isolated)
    slot = len(obj.data.materials) - 1
    scenes = []
    for label, image_path, faces in (
        ("original", None, []),
        ("proposal", str(work / "eligible.png"), job["eligible_faces"]),
        ("reference", job["registered_texture"], range(len(obj.data.polygons))),
        ("adverse", str(work / "away.png"), job["eligible_faces"]),
    ):
        start = perf_counter()
        for poly in obj.data.polygons:
            poly.material_index = job["material_slot"]
        if image_path:
            image = bpy.data.images.load(image_path, check_existing=False)
            assert image.colorspace_settings.name == base.image.colorspace_settings.name == "sRGB"
            node.image = image
            for face in faces:
                obj.data.polygons[face].material_index = slot
        bpy.context.view_layer.update()
        for role in ("front", "oblique"):
            scene.camera = scene.objects[role]
            scene.render.filepath = str(work / f"{label}_{role}.png")
            bpy.ops.render.render(write_still=True)
        assert original_state == geometry(obj)[0]
        if other:
            assert base_input(other.material_slots[0].material).image == base.image
        scenes.append(dict(role=label, seconds=perf_counter() - start))
    info = dict(scenes=scenes, geometry=original_state, other_user=bool(other))
    (work / "native.json").write_text(json.dumps(info), encoding="utf-8")


def trace(work):
    job = json.loads((work / "witnesses.json").read_bytes())
    bpy.ops.wm.open_mainfile(filepath=job["source"])
    scene = bpy.context.scene
    obj = scene.objects[job["object"]]
    camera = scene.objects["front"]
    assert camera.data.type == "ORTHO"
    assert camera.data.shift_x == camera.data.shift_y == 0
    render = scene.render
    assert render.resolution_x == render.resolution_y == 1440 and render.resolution_percentage == 100
    assert render.pixel_aspect_x == render.pixel_aspect_y
    transform = camera.matrix_world
    scale = camera.data.ortho_scale
    graph = bpy.context.evaluated_depsgraph_get()
    direction = transform.to_3x3() @ Vector((0, 0, -1))
    protected = set(job["protected_faces"])
    writable = set(job["writable_faces"])
    groups = {}
    for pixel in job["pixels"]:
        x, y = pixel["xy"]
        tags = []
        central = None
        for dx, dy in ((.5, .5), (.12, .12), (.88, .12), (.12, .88), (.88, .88)):
            local_x = ((x + dx) / render.resolution_x - .5) * scale
            local_y = (.5 - (y + dy) / render.resolution_y) * scale
            origin = transform @ Vector((local_x, local_y, 0))
            hit, point, _, index, first, _ = scene.ray_cast(graph, origin, direction, distance=1.)
            if not hit or first.original != obj:
                tags.append("other_or_background")
            elif index in protected:
                tags.append("protected_skin")
            elif index in writable:
                tags.append("permitted_skin")
            else:
                tags.append("unregistered_skin")
            if dx == dy == .5 and hit:
                central = dict(object=first.original.name, source_face=index, world_m=list(point))
        key = tags[0] if len(set(tags)) == 1 else "mixed_subpixels"
        group = groups.setdefault(key, dict(count=0, first_by_strongest_change=None))
        group["count"] += 1
        if group["first_by_strongest_change"] is None:
            group["first_by_strongest_change"] = dict(pixel, central=central, sampled_roles=tags)
    (work / "projections.json").write_text(json.dumps(groups), encoding="utf-8")


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:]
    work = Path(args[0])
    if len(args) == 1:
        run(work)
    else:
        assert args[1:] == ["trace"]
        trace(work)
