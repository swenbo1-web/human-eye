"""Check a shared texture location on two separated faces of one Blender mesh."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def render(tmp):
    import bpy

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 1
    scene.cycles.use_denoising = False
    scene.render.resolution_x = scene.render.resolution_y = 17
    scene.render.resolution_percentage = 100
    scene.render.dither_intensity = 0
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    data = json.loads((tmp / "input.json").read_bytes())
    x, y = data["pixel_xy_top_left"]
    size = 1024
    u, v = (x + .5) / size, 1 - (y + .5) / size
    # Identical UVs on nonadjacent components of one mesh, each covering a 4-by-4 texel neighbourhood.
    xy = [(-.01, -.01), (.01, -.01), (0, .01)]
    centers = (0, .1)
    mesh = bpy.data.meshes.new("Two separated islands")
    mesh.from_pydata([(cx + dx, dy, 0) for cx in centers for dx, dy in xy], [], [(0, 1, 2), (3, 4, 5)])
    obj = bpy.data.objects.new("Shared material control", mesh)
    scene.collection.objects.link(obj)
    uv = mesh.uv_layers.new(name="UVMap")
    for poly in mesh.polygons:
        for index, (dx, dy) in zip(poly.loop_indices, xy):
            uv.data[index].uv = (u + dx * 200 / size, v + dy * 200 / size)
    material = bpy.data.materials.new("One shared source")
    material.use_nodes = True
    mesh.materials.append(material)
    graph = material.node_tree
    source = graph.nodes.new("ShaderNodeTexImage")
    source.interpolation = "Closest"
    emit = graph.nodes.new("ShaderNodeEmission")
    graph.links.new(source.outputs["Color"], emit.inputs["Color"])
    out = next(n for n in graph.nodes if n.type == "OUTPUT_MATERIAL")
    graph.links.new(emit.outputs[0], out.inputs["Surface"])
    camera = bpy.data.cameras.new("Verification camera")
    viewer = bpy.data.objects.new("Verification camera", camera)
    scene.collection.objects.link(viewer)
    scene.camera = viewer
    camera.type = "ORTHO"
    camera.ortho_scale = .001
    maps = {k: bpy.data.images.load(str(tmp / (k + ".png"))) for k in ("original", "changed")}
    for state, image in (("before", "original"), ("shared_change", "changed"), ("restored", "original")):
        source.image = maps[image]
        for face, cx in enumerate(centers):
            viewer.location = (cx, 0, .2)
            bpy.context.view_layer.update()
            hit, _, _, first, who, _ = scene.ray_cast(bpy.context.evaluated_depsgraph_get(), viewer.location, (0, 0, -1))
            assert hit and first == face and who.name == obj.name
            scene.render.filepath = str(tmp / f"{state}-{face}.png")
            bpy.ops.render.render(write_still=True)


def verify():
    import numpy as np
    from PIL import Image

    qualified = json.loads((HERE / "SOURCE.json").read_bytes())
    paths = [p for p in qualified["inputs"] if Path(p).name == "Map-COL.jpg"]
    source, = map(Path, paths)
    assert digest(source) == qualified["inputs"][str(source)]
    x, y = qualified["pixel_xy_top_left"]
    with tempfile.TemporaryDirectory(prefix="m6-094-shared-texel-") as t:
        work = Path(t)
        with Image.open(source) as im:
            pixels = np.array(im.convert("RGB"))
        rgb = pixels[y, x].copy()
        replacement = np.array([160, 75, 65], dtype=np.uint8)
        altered = pixels.copy()
        altered[y, x] = replacement
        assert np.any(altered != pixels, axis=2).sum() == 1
        Image.fromarray(pixels).save(work / "original.png")
        Image.fromarray(altered).save(work / "changed.png")
        (work / "input.json").write_text(json.dumps(dict(pixel_xy_top_left=[x,y])), encoding="utf-8")
        cmd = ["D:/Tools/blender5.2/blender.exe", "-b", "--factory-startup", "--disable-autoexec", "-t", "4",
               "--python-exit-code", "13", "-P", str(Path(__file__).resolve()), "--", str(work)]
        result = subprocess.run(cmd, capture_output=True, timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if result.returncode:
            raise RuntimeError((result.stdout + result.stderr).decode(errors="replace")[-1800:])
        records = {}
        for state, expected in (("before", rgb), ("shared_change", replacement), ("restored", rgb)):
            pair = {}
            for side, label in enumerate(("test_face", "protected_face")):
                path = work / f"{state}-{side}.png"
                with Image.open(path) as im:
                    measured = np.array(im.convert("RGB"))[8, 8]
                assert np.array_equal(measured, expected), (state, label, measured, expected)
                pair[label] = dict(center_rgb=measured.tolist(), png_sha256=digest(path))
            records[state] = pair
    assert digest(source) == qualified["inputs"][str(source)]
    return dict(scope="Constructed same-object shared-UV control; Blender renders only, zero ordinary product calls.",
                mesh_islands=2, materials=1, source_image=str(source), native_texels_changed=1,
                pixel_xy_top_left=[x, y], observations=records, restored_both=True, private_blender_exit=result.returncode)


if __name__ == "__main__":
    if "--" in sys.argv:
        render(Path(sys.argv[sys.argv.index("--") + 1]))
    else:
        (HERE / "SHARED_TEXEL.json").write_text(json.dumps(verify(), indent=2) + "\n", encoding="utf-8", newline="\n")
