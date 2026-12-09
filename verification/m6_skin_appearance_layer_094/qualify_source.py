"""Run in a private background Blender. Qualify the published texture on the registered Lee mesh."""
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tempfile

import bpy
from mathutils import Matrix, Vector
import numpy as np


HERE = Path(__file__).resolve().parent
SOURCES = Path("D:/HumanEye/runs/M6-PLANNING-SKIN-TARGET-SOURCES/independent_001")
REGISTERED = Path("D:/HumanEye/runs/M6-PLUGIN-HELD-OUT-SKIN-TARGET-075/fixture/runner_input/release_001/lee_perry_smith/healthy")
TEXTURE = Path("D:/HumanEye/runs/M6-PLANNING-APPEARANCE-SOURCES/source_001/Map-COL.jpg")
GLB = SOURCES / "LeePerrySmith.glb"
SCENE = REGISTERED / "CURRENT.blend"
FACE = 6873


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def column(collection, field, width, dtype):
    values = np.empty(len(collection) * width, dtype=dtype)
    collection.foreach_get(field, values)
    return values.reshape(-1, width)


def topology(mesh):
    mesh.calc_loop_triangles()
    return column(mesh.loop_triangles, "vertices", 3, np.int32)


def source_uv():
    blob = GLB.read_bytes()
    length, = struct.unpack_from("<I", blob, 12)
    header = json.loads(blob[20:20 + length])
    start = 28 + length
    primitive = header["meshes"][0]["primitives"][0]
    def read(index, dtype, width):
        acc = header["accessors"][index]
        view = header["bufferViews"][acc["bufferView"]]
        assert "byteStride" not in view
        off = start + view["byteOffset"] + acc.get("byteOffset", 0)
        return np.frombuffer(blob, dtype=dtype, count=acc["count"] * width, offset=off).reshape(-1, width)
    index = read(primitive["indices"], "<u2", 1).reshape(-1, 3)
    return read(primitive["attributes"]["TEXCOORD_0"], "<f4", 2)[index]


def file_rgb(path, x, y):
    python = "D:/hefe/.human-eye/releases/9.7.2+20261028.support.discovery.r1/.venv/Scripts/python.exe"
    reader = ("from PIL import Image; import sys, json\n"
              "with Image.open(sys.argv[1]) as im:\n"
              " print(json.dumps(im.convert('RGB').getpixel(tuple(map(int, sys.argv[2:])))))")
    raw = subprocess.check_output([python, "-B", "-c", reader, str(path), str(x), str(y)], timeout=30)
    return np.array(json.loads(raw), dtype=int)


def main():
    files = (GLB, TEXTURE, SCENE, REGISTERED / "REGISTRATION.json", SOURCES / "LeePerrySmith_License.txt")
    pins = {str(p): sha(p) for p in files}
    assert pins[str(GLB)] == "402b8a8ac9f03232e6d64b5962929703a069daf99d3c49ac8eb0e48bedc9c576"
    assert pins[str(TEXTURE)] == "e976d73b31407f8d0967412bf468019ed26a5d5a32cf5811aabff7e816458a65"
    assert pins[str(SCENE)] == "3e21feb0f65116c109b8ad5fd02595b6c53cbbc87999445bd7a2a8f94d465108"
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(GLB))
    source, = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    orig_faces = topology(source.data)
    native_positions = column(source.data.vertices, "co", 3, np.float32)
    uv = column(source.data.uv_layers.active.data, "uv", 2, np.float32)
    loops = column(source.data.loop_triangles, "loops", 3, np.int32)
    original_uv = source_uv()
    # The publisher's r169 example loads the external colour image with TextureLoader's
    # ordinary Y flip. Blender glTF imports a flipped V for embedded glTF textures.
    imported = uv[loops].copy()
    imported[:, :, 1] = 1 - imported[:, :, 1]
    v_error = float(np.max(np.abs(imported - original_uv)))
    assert v_error < 2e-7, v_error
    bpy.ops.wm.open_mainfile(filepath=str(SCENE))
    scene = bpy.context.scene
    skin = bpy.data.objects["Registered surface"]
    mesh = skin.data
    registered_faces = topology(mesh)
    assert np.array_equal(registered_faces, orig_faces)
    points = column(mesh.vertices, "co", 3, np.float32).astype(float)
    design = np.column_stack((native_positions, np.ones(len(points))))
    transform = np.linalg.lstsq(design, points, rcond=None)[0]
    fit_error_mm = float(np.linalg.norm(design @ transform - points, axis=1).max() * 1000)
    assert fit_error_mm < .001 and not mesh.uv_layers, fit_error_mm
    # Give only this unsaved memory copy the publisher's texture coordinates.
    coords = mesh.uv_layers.new(name="Published colour UV")
    registered_loops = column(mesh.loop_triangles, "loops", 3, np.int32)
    by_loop = np.empty((len(mesh.loops), 2), dtype=np.float32)
    by_loop[registered_loops] = original_uv
    coords.data.foreach_set("uv", by_loop.ravel())
    tex = bpy.data.images.load(str(TEXTURE))
    assert list(tex.size) == [1024, 1024] and tex.colorspace_settings.name == "sRGB"
    mat = mesh.materials[0]
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    texnode = nodes.new("ShaderNodeTexImage")
    texnode.image = tex
    texnode.interpolation = "Closest"
    uvnode = nodes.new("ShaderNodeUVMap")
    uvnode.uv_map = coords.name
    links.new(uvnode.outputs["UV"], texnode.inputs["Vector"])
    shader = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    links.new(texnode.outputs["Color"], shader.inputs["Base Color"])
    assert shader.inputs["Base Color"].links[0].from_node == texnode
    emit = nodes.new("ShaderNodeEmission")
    links.new(texnode.outputs["Color"], emit.inputs["Color"])
    output = next(n for n in nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output)
    links.new(emit.outputs[0], output.inputs["Surface"])
    weights = np.array([1/3, 1/3, 1/3])
    world = points[registered_faces[FACE]].T @ weights
    image_uv = original_uv[FACE].T @ weights
    px, py = np.floor(image_uv * np.array(tex.size)).astype(int)
    off = 4 * (int(py) * tex.size[0] + int(px))
    expected = file_rgb(TEXTURE, int(px), int(tex.size[1] - 1 - py))
    assert np.array_equal(expected, np.rint(255 * np.array(tex.pixels[off:off + 3])).astype(int))
    cameras = json.loads((REGISTERED / "REGISTRATION.json").read_bytes())["observation"]["cameras"]
    cam = bpy.data.cameras.new("Source verification")
    obj = bpy.data.objects.new("Source verification", cam)
    scene.collection.objects.link(obj)
    scene.camera = obj
    cam.type = "ORTHO"
    cam.ortho_scale = .00008
    cam.clip_start = .001
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 1
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = False
    scene.render.resolution_x = scene.render.resolution_y = 33
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.dither_intensity = 0
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0
    scene.view_settings.gamma = 1
    observations = {}
    with tempfile.TemporaryDirectory(prefix="m6-094-source-check-") as tmp:
        for name, camera in cameras.items():
            pose = Matrix(camera["world_camera"])
            forward = pose.to_3x3() @ Vector((0, 0, -1))
            origin = Vector(world) - forward * .10
            pose.translation = origin
            obj.matrix_world = pose
            bpy.context.view_layer.update()
            hit, point, _, face, first, _ = scene.ray_cast(bpy.context.evaluated_depsgraph_get(), origin, forward, distance=.25)
            assert hit and first.name == skin.name and face == FACE, (name, face)
            file = Path(tmp) / (name + ".png")
            scene.render.filepath = str(file)
            bpy.ops.render.render(write_still=True)
            measured = file_rgb(file, 16, 16)
            assert np.max(np.abs(expected - measured)) <= 2, (name, expected, measured)
            observations[name] = dict(face=face, point_error_mm=(point - Vector(world)).length * 1000,
                                      rendered_rgb=measured.tolist(), diagnostic_png_sha256=sha(file))
    assert pins == {str(p): sha(p) for p in files}
    receipt = dict(inputs=pins, publisher="Lee Perry-Smith / Infinite-Realities, CC BY 3.0, three.js r169",
                   colour_url="https://raw.githubusercontent.com/mrdoob/three.js/r169/examples/models/gltf/LeePerrySmith/Map-COL.jpg",
                   geometry_vertex_count=len(points), native_faces=len(orig_faces), ordered_uv_corners=len(uv),
                   geometry_affine_fit_max_mm=fit_error_mm, imported_UV_vs_published_max_after_V_flip=v_error,
                   scene_native_uv_layers_before=0, source_map_size=[1024,1024], colour_space="sRGB",
                   pixel_xy_top_left=[int(px), 1023 - int(py)], published_file_rgb=expected.tolist(),
                   two_ordinary_camera_directions_in_independent_source_probe=observations,
                   scope="Isolated source qualification. Tight emission crops establish texel identity. No repair, production call or natural test.")
    (HERE / "SOURCE_FILE_RGB.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
