"""Create the fixed, isolated Lee colour and causal controls in Blender."""
import hashlib
import json
from pathlib import Path
import struct
import sys
import time
import zlib

import bpy
from mathutils import Matrix, Vector
import numpy as np


RUNS = Path("D:/HumanEye/runs")
GLB = RUNS / "M6-PLANNING-SKIN-TARGET-SOURCES/independent_001/LeePerrySmith.glb"
SOURCE = RUNS / "M6-PLANNING-APPEARANCE-SOURCES/source_001/Map-COL.jpg"
REGISTERED = RUNS / "M6-PLUGIN-HELD-OUT-SKIN-TARGET-075/fixture/runner_input/release_001/lee_perry_smith/healthy"
PINS = {
    GLB: "402b8a8ac9f03232e6d64b5962929703a069daf99d3c49ac8eb0e48bedc9c576",
    SOURCE: "e976d73b31407f8d0967412bf468019ed26a5d5a32cf5811aabff7e816458a65",
    REGISTERED / "CURRENT.blend": "3e21feb0f65116c109b8ad5fd02595b6c53cbbc87999445bd7a2a8f94d465108",
    REGISTERED / "REGISTRATION.json": "a08f8db4e81241168cf3b45f6038da58c9fbeac8209a1234d33a1e2e449c82af",
}
OBJECT = "Registered surface"
UV_MAP = "Published colour UV"
SIZE = 1024
VIEWS = ("front", "oblique")
LINEAGE = "Lee Perry-Smith / Infinite-Realities (CC BY 3.0); the original r169 source colour is registered on the preserved geometry"
CASES = dict(healthy="s00", texture="s01", normals="s02", light="s03", geometry="s04",
             foreground="s05", shared="s06", wrong_layer="s07")


def pin(path):
    with path.open("rb") as stream:
        return dict(path=str(path), sha256=hashlib.file_digest(stream, "sha256").hexdigest(),
                    bytes=path.stat().st_size)


def save(path, data):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(data, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")
    return pin(path)


def columns(collection, key, width, dtype):
    array = np.empty(len(collection) * width, dtype=dtype)
    collection.foreach_get(key, array)
    return array.reshape((-1, width))


def original_geo():
    data = GLB.read_bytes()
    length, = struct.unpack_from("<I", data, 12)
    header = json.loads(data[20:20 + length])
    source = header["meshes"][0]["primitives"][0]

    def array(index, dtype, width):
        acc = header["accessors"][index]
        view = header["bufferViews"][acc["bufferView"]]
        assert "byteStride" not in view
        start = 28 + length + view["byteOffset"] + acc.get("byteOffset", 0)
        return np.frombuffer(data, dtype, count=acc["count"] * width, offset=start).reshape((-1, width))

    faces = array(source["indices"], "<u2", 1).reshape(-1, 3)
    return array(source["attributes"]["POSITION"], "<f4", 3), faces, array(source["attributes"]["TEXCOORD_0"], "<f4", 2)[faces]


def read_rgb(image):
    assert not image.is_float
    values = np.empty(SIZE * SIZE * 4, dtype=np.float32)
    image.pixels.foreach_get(values)
    return np.rint(255 * values.reshape(SIZE, SIZE, 4)[:, :, :3]).astype(np.uint8)


def write_rgb(path, rgb):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
    rows = b"".join(b"\x00" + row.tobytes() for row in rgb[::-1])
    with path.open("xb") as file:
        file.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"sRGB", b"\0")
                   + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def setup_material(mesh, image):
    material = mesh.materials[0]
    material.use_nodes = True
    graph = material.node_tree
    bsdf = next(node for node in graph.nodes if node.type == "BSDF_PRINCIPLED")
    output = next(node for node in graph.nodes if node.type == "OUTPUT_MATERIAL" and node.is_active_output)
    graph.links.new(bsdf.outputs["BSDF"], output.inputs["Surface"])
    bsdf.inputs["Roughness"].default_value = .68
    texture = graph.nodes.new("ShaderNodeTexImage")
    texture.name = "Published colour"
    texture.interpolation = "Closest"
    texture.extension = "CLIP"
    texture.projection = "FLAT"
    texture.image = image
    uv = graph.nodes.new("ShaderNodeUVMap")
    uv.uv_map = UV_MAP
    graph.links.new(uv.outputs["UV"], texture.inputs["Vector"])
    graph.links.new(texture.outputs["Color"], bsdf.inputs["Base Color"])
    graph.nodes.active = texture
    return material


def projection(camera, points):
    matrix = np.array(camera["world_camera"], dtype=np.float64)
    projected = (points - matrix[:3, 3]) @ matrix[:3, :3]
    return (projected[:, :2] * np.array([1.0, -1.0]) / camera["scale"] + .5) * camera["full_resolution"][0]


def visible(scene, skin, point, face, camera):
    matrix = Matrix(camera["world_camera"])
    forward = matrix.to_3x3() @ Vector((0, 0, -1))
    point = Vector(point)
    hit, pos, _, face_id, first, _ = scene.ray_cast(bpy.context.evaluated_depsgraph_get(), point - forward * .1,
                                                  forward, distance=.2)
    return bool(hit and first.original == skin and face_id == face and (pos - point).length < 2e-6)


def scene_common():
    bpy.ops.wm.open_mainfile(filepath=str(REGISTERED / "CURRENT.blend"))
    skin = bpy.data.objects[OBJECT]
    mesh = skin.data
    mesh.calc_loop_triangles()
    positions, faces, original_uv = original_geo()
    actual_faces = columns(mesh.loop_triangles, "vertices", 3, np.int32)
    assert np.array_equal(actual_faces, faces)
    assert np.array_equal(columns(mesh.loop_triangles, "polygon_index", 1, np.int32).ravel(), np.arange(len(faces)))
    points = columns(mesh.vertices, "co", 3, np.float32).astype(np.float64)
    design = np.column_stack((positions, np.ones(len(positions))))
    transform = np.linalg.lstsq(design, points, rcond=None)[0]
    assert np.max(np.linalg.norm(design @ transform - points, axis=1)) < 1e-6
    layer = mesh.uv_layers.new(name=UV_MAP)
    loops = columns(mesh.loop_triangles, "loops", 3, np.int32)
    by_loop = np.empty((len(mesh.loops), 2), np.float32)
    by_loop[loops] = original_uv
    layer.data.foreach_set("uv", by_loop.ravel())
    layer.active_render = True
    assert len(mesh.materials) == 1 and not skin.modifiers
    assert all(p.material_index == 0 for p in mesh.polygons)
    scene = bpy.context.scene
    for obj in list(scene.objects):
        if obj.type in {"CAMERA", "LIGHT"}:
            bpy.data.objects.remove(obj, do_unlink=True)
    return scene, skin, points, faces, original_uv


def lights(scene, relit):
    world = bpy.data.worlds.new("Studio")
    scene.world = world
    world.use_nodes = True
    background = world.node_tree.nodes.get("Background")
    background.inputs[0].default_value = (.45, .45, .45, 1)
    background.inputs[1].default_value = .24
    layout = [((-.67, -.52, -1), 1.7, (.99, .94, .90)), ((.7, -.12, -1), .6, (.85, .90, 1))]
    if relit:
        layout = [((.83, .4, -1), 1.7, (.72, .85, 1)), ((-.4, -.24, -1), .36, (1, .88, .76))]
    items = []
    for index, (direction, energy, rgb) in enumerate(layout):
        data = bpy.data.lights.new(f"Studio key {index}", "SUN")
        data.energy = energy
        data.color = rgb
        data.angle = .0
        obj = bpy.data.objects.new(data.name, data)
        scene.collection.objects.link(obj)
        obj.rotation_euler = Vector(direction).to_track_quat("-Z", "Y").to_euler()
        items.append(dict(name=obj.name, type="SUN", rotation_euler=list(obj.rotation_euler), energy=data.energy,
                          color=list(data.color), angle=data.angle, matrix_world=[list(row) for row in obj.matrix_world]))
    return dict(world_rgba=list(background.inputs[0].default_value), strength=background.inputs[1].default_value, lights=items)


def textural_plate(scene, name, geometry, material, uv=None):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(geometry, [], [[0, 1, 2], [0, 2, 3]])
    mesh.update()
    mesh.materials.append(material)
    if uv is not None:
        layer = mesh.uv_layers.new(name=UV_MAP)
        coords = np.array(uv, dtype=np.float32)
        for polygon in mesh.polygons:
            for loop in polygon.loop_indices:
                layer.data[loop].uv = coords[mesh.loops[loop].vertex_index]
        layer.active_render = True
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    return obj


def camera_objects(scene, cameras):
    result = {}
    for name, camera in cameras.items():
        data = bpy.data.cameras.new(name)
        data.type = "ORTHO"
        data.ortho_scale = camera["scale"]
        data.clip_start = .001
        data.clip_end = 1
        obj = bpy.data.objects.new(name, data)
        scene.collection.objects.link(obj)
        obj.matrix_world = Matrix(camera["world_camera"])
        result[name] = obj
    scene.camera = result["front"]
    return result


def configure_render(scene, resolution):
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 3
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = False
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.seed = 1425
    scene.cycles.max_bounces = 2
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 8
    scene.render.resolution_x = scene.render.resolution_y = resolution
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.dither_intensity = 0
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0
    scene.view_settings.gamma = 1


def contract_points(scene, skin, points, faces, uv, cameras):
    world = points @ np.array(skin.matrix_world.to_3x3()).T + np.array(skin.matrix_world.translation)
    centers = world[faces].mean(axis=1)
    # The named native calibration point establishes where cropped evaluation is registered.
    # License is derived solely from the screen-visible region, with no damage file available.
    anchor = centers[6873]
    boxes = {}
    inside = np.ones(len(faces), dtype=bool)
    nearby = np.ones(len(faces), dtype=bool)
    for name, camera in cameras.items():
        pix = projection(camera, world)
        center = projection(camera, anchor[None, :])[0]
        offsets = np.abs(pix[faces] - center)
        scale = camera["full_resolution"][0] / 1440
        inside &= np.all(offsets <= np.array([100, 81]) * scale, axis=(1, 2))
        nearby &= np.all(offsets <= np.array([151, 114]) * scale, axis=(1, 2))
        x, y = center
        boxes[name] = dict(x1=int(x - 111*scale), y1=int(y - 93*scale), x2=int(x + 112*scale), y2=int(y + 94*scale))
    writable = [int(i) for i in np.flatnonzero(inside) if all(
        visible(scene, skin, centers[i], int(i), cameras[view]) for view in VIEWS)]
    protected = sorted(set(np.flatnonzero(nearby).tolist()) - set(writable))
    assert 10 < len(writable) <= 100 and protected and 6873 in writable, (len(writable), len(protected))
    return world, anchor, writable, protected, boxes


def tri_square_members(uv, coordinates):
    """Return even boundary-touching UV support as possible owners."""
    lo, hi = uv.min(axis=1), uv.max(axis=1)
    edge = np.roll(uv, -1, axis=1) - uv
    axes = np.stack((edge[:, :, 1], -edge[:, :, 0]), axis=-1)
    projections = np.einsum("fab,fcb->fac", axes, uv)
    minimum, maximum = projections.min(axis=2), projections.max(axis=2)
    bound = np.abs(axes).sum(axis=2) / 2
    for xy in coordinates:
        ids = np.flatnonzero(np.all((hi >= xy) & (lo <= (xy + 1)), axis=1))
        dot = axes[ids] @ (xy + .5)
        mask = np.all((dot + bound[ids] >= minimum[ids] - 1e-12)
                      & (dot - bound[ids] <= maximum[ids] + 1e-12), axis=1)
        yield ids[mask]


def damaged_pixels(uv, writable):
    center = np.array([574.5, 647.5])
    allowed = set(writable)
    coords = np.array([(x, y) for y in range(632, 664) for x in range(559, 591)
                       if np.sum(((np.array([x, y]) + .5 - center) / [9., 7.]) ** 2) <= 1])
    result = {tuple(map(int, xy)): owners.tolist() for xy, owners in zip(coords, tri_square_members(uv * SIZE, coords))
              if len(owners) and all(face in allowed for face in owners)}
    assert len(result) > 50, len(result)
    return result, center


def data_signature(values):
    return hashlib.sha256(np.ascontiguousarray(values).tobytes()).hexdigest()


def native_arrays(skin, path):
    mesh = skin.data
    mesh.calc_loop_triangles()
    scene = bpy.context.scene
    lighting = list(scene.world.color)
    lamps = sorted((obj for obj in scene.objects if obj.type == "LIGHT"), key=lambda obj: obj.name)
    for lamp in lamps:
        lighting.extend([float(lamp.hide_render), lamp.data.energy, *lamp.data.color, *np.array(lamp.matrix_world).ravel()])
    rows = dict(points=columns(mesh.vertices, "co", 3, np.float32),
                faces=columns(mesh.loop_triangles, "vertices", 3, np.int32),
                uv=columns(mesh.uv_layers[UV_MAP].data, "uv", 2, np.float32),
                normals=columns(mesh.corner_normals, "vector", 3, np.float32),
                world=np.array(skin.matrix_world, dtype=np.float64),
                materials=columns(mesh.polygons, "material_index", 1, np.int32).ravel(),
                lighting=np.array(lighting, dtype=np.float64))
    with path.open("xb") as stream:
        np.savez_compressed(stream, **rows)
    return pin(path), {key: data_signature(array) for key, array in rows.items()}


def stage(root, resolution):
    start = time.perf_counter()
    root.mkdir(parents=True, exist_ok=False)
    issue = root / "sources"
    issue.mkdir()
    denied = root / "private"
    denied.mkdir()
    assert {path: pin(path)["sha256"] for path in PINS} == PINS
    source_image = bpy.data.images.load(str(SOURCE), check_existing=False)
    baseline = read_rgb(source_image)
    assert baseline[647, 574].tolist() == [227, 170, 163]
    reference = issue / "image_reference.png"
    write_rgb(reference, baseline)
    verify_png = bpy.data.images.load(str(reference), check_existing=False)
    assert np.array_equal(read_rgb(verify_png), baseline)
    source = json.loads((REGISTERED / "REGISTRATION.json").read_bytes())["observation"]["cameras"]
    cameras = {name: {**source[name], "full_resolution": [resolution, resolution], "crop": None} for name in VIEWS}
    scene, skin, points, faces, uv = scene_common()
    world, anchor, writable, protected, boxes = contract_points(scene, skin, points, faces, uv, cameras)
    damage, center = damaged_pixels(uv, writable)
    altered = baseline.copy()
    for x, y in damage:
        mix = max(.42, 1 - .48 * np.linalg.norm((np.array([x, y]) + .5 - center) / [9., 7.]))
        altered[y, x] = np.clip(altered[y, x].astype(float) + mix * np.array([4, -49, -38]), 0, 255).round()
    current_colour = issue / "image_current.png"
    write_rgb(current_colour, altered)
    assert np.count_nonzero(np.any(altered != baseline, axis=2)) == len(damage)
    policy = dict(licensed_faces=writable, protected_faces=protected, boxes=boxes,
                  sources=[pin(path) for path in PINS], reference=pin(reference),
                  damage_ellipse=dict(center=tuple(center), radii=[9., 7.]),
                  changed_texel_denominator=len(damage),
                  exact_recovery_gate="all licensed uniquely proven changed texels at reference RGB, all other and inactive branches exact",
                  png_acceptance="visible positive compared with matched control, residual against same-frame same-light native repeat noise",
                  generated_before_product_run=True)
    save(denied / "FROZEN.json", policy)
    save(denied / "EXPECTED_PIXELS.json", dict(damage=[dict(x=x, y=y, healthy=baseline[y, x].tolist(),
         altered=altered[y, x].tolist(), conservative_source_faces=owners) for (x, y), owners in damage.items()]))
    public = {}
    for case, tag in CASES.items():
        leaf = root / tag
        leaf.mkdir()
        scene, skin, points, faces, uv = scene_common()
        mesh = skin.data
        image_file = current_colour if case in {"texture", "foreground", "shared", "wrong_layer"} else reference
        image = bpy.data.images.load(str(image_file), check_existing=False)
        image.name = "Registered base colour"
        assert np.array_equal(read_rgb(image), altered if image_file == current_colour else baseline)
        image.pack()
        material = setup_material(mesh, image)
        assert hashlib.sha256(bytes(image.packed_file.data)).hexdigest() == pin(image_file)["sha256"]
        scene_data = lights(scene, case == "light")
        camera_objects(scene, cameras)
        configure_render(scene, resolution)
        if case == "normals":
            normals = columns(mesh.corner_normals, "vector", 3, np.float32)
            rot = np.array(Matrix.Rotation(.52, 3, "Y"))
            # One isolated shading-only change; the mesh and original active texture are untouched.
            row_ids = np.concatenate([list(mesh.polygons[face].loop_indices) for face in writable])
            normals[row_ids] = normals[row_ids] @ rot.T
            mesh.normals_split_custom_set(normals.tolist())
        if case == "geometry":
            distance = np.linalg.norm(world[:, :2] - anchor[:2], axis=1)
            weights = np.maximum(0, 1 - (distance / .0037) ** 2) ** 2
            assert np.any(weights > 0)
            for vertex in np.flatnonzero(weights):
                mesh.vertices[int(vertex)].co.z -= float(.00125 * weights[vertex])
            mesh.update()
        if case == "foreground":
            x, y, z = anchor
            matte = bpy.data.materials.new("Matte foreground")
            matte.diffuse_color = (.09, .1, .11, 1)
            textural_plate(scene, "Foreground card", [(x-.008,y-.008,z+.008), (x+.008,y-.008,z+.008),
                          (x+.008,y+.008,z+.008), (x-.008,y+.008,z+.008)], matte)
        if case == "shared":
            x, y, z = -.033, -.023, .029
            ux, uy = center / SIZE
            s = 13 / SIZE
            textural_plate(scene, "Independent UV user", [(x-.006,y-.006,z),(x+.006,y-.006,z),
                           (x+.006,y+.006,z),(x-.006,y+.006,z)], material,
                           [(ux-s,uy-s),(ux+s,uy-s),(ux+s,uy+s),(ux-s,uy+s)])
        if case == "wrong_layer":
            second = bpy.data.materials.new("Second skin material")
            second.use_nodes = True
            second.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = (.48,.21,.15,1)
            mesh.materials.append(second)
            for face in writable:
                mesh.polygons[face].material_index = 1
        bpy.context.view_layer.update()
        bpy.context.preferences.filepaths.save_version = 0
        blend = leaf / "INPUT.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(blend))
        native, signatures = native_arrays(skin, leaf / "NATIVE.npz")
        lighting = save(leaf / "STUDIO.json", scene_data)
        entry = dict(blend=pin(blend), source_gallery=None, object_name=OBJECT, material_slot=0, uv_map=UV_MAP,
                     views={name: dict(meta, file=None) for name, meta in cameras.items()}, coarse_boxes=boxes,
                     writable_faces=writable, protected_faces=protected, texel_interpolation="Closest",
                     lineage=LINEAGE, colour_source=dict(current=dict(image=pin(image_file), packed_sha256=pin(image_file)["sha256"]),
                       reference=dict(image=pin(reference), provenance=dict(public_texture=pin(SOURCE),
                       source_glb=pin(GLB), native_health=pin(REGISTERED / "CURRENT.blend")))),
                     native=native, native_signatures=signatures, studio=lighting,
                     frame=[scene.frame_current, scene.frame_subframe], units_m=scene.unit_settings.scale_length)
        save(leaf / "REGISTRATION.json", entry)
        public[case] = entry
    save(root / "BASE.json", dict(cases=public, elapsed_ns=int((time.perf_counter()-start)*1e9), image_dimensions=[resolution,resolution]))


def role_image_ref(case, role, path):
    text = json.dumps([case, role, pin(path)["sha256"]], separators=(",", ":")).encode()
    return "reference-image:" + hashlib.sha256(text).hexdigest()


def process_render(root, chosen):
    registration = json.loads((root / "BASE.json").read_bytes())
    all_cases = registration["cases"]
    start = time.perf_counter()
    for case in chosen:
        entry = all_cases[case]
        directory = Path(entry["blend"]["path"]).parent
        bpy.ops.wm.open_mainfile(filepath=entry["blend"]["path"])
        scene = bpy.context.scene
        snapshots = {}
        for role, camera in entry["views"].items():
            scene.camera = bpy.data.objects[role]
            outfile = directory / (role + ".png")
            assert not outfile.exists(), outfile
            scene.render.filepath = str(outfile)
            pre = time.perf_counter_ns()
            bpy.ops.render.render(write_still=True)
            snapshots[role] = dict(camera, file=pin(outfile), image_ref=role_image_ref(case, role, outfile),
                                   coordinates="continuous top-left pixel x/y", elapsed_ns=time.perf_counter_ns()-pre)
        save(directory / "VIEWS.json", snapshots)
    print(json.dumps(dict(rendered=chosen, elapsed_ns=int((time.perf_counter()-start)*1e9))))


def gallery_source(entry, views, origin):
    native = entry["native_signatures"]
    geo = hashlib.sha256(json.dumps([native["points"], native["faces"], native["world"]]).encode()).hexdigest()
    appearance = hashlib.sha256(json.dumps([native["uv"], native["normals"], entry["studio"]["sha256"],
                               entry["colour_source"]["current"]["packed_sha256"]]).encode()).hexdigest()
    return dict(source=entry["blend"], object_name=entry["object_name"], frame=entry["frame"],
                units_m=entry["units_m"], origin=origin, geometry_sha256=geo, appearance_sha256=appearance,
                native=entry["native"], skin_material_slots=[entry["material_slot"]], views=views)


def publish(root):
    registration = json.loads((root / "BASE.json").read_bytes())
    all_cases = registration["cases"]
    for entry in all_cases.values():
        directory = Path(entry["blend"]["path"]).parent
        entry["views"] = json.loads((directory / "VIEWS.json").read_bytes())
    health = all_cases["healthy"]
    for entry in all_cases.values():
        directory = Path(entry["blend"]["path"]).parent
        frame = gallery_source(entry, entry["views"], "Live registered scan")
        old = gallery_source(health, health["views"], "Older same-source archived scan and registered original colour")
        entry["colour_source"]["reference"].update(native=health["native"], blend=health["blend"], studio=health["studio"],
                                                     native_signatures=health["native_signatures"], views=health["views"])
        entry["source_gallery"] = save(directory / "GALLERY.json", dict(cases={"artec": {"sources": {
            "current": frame, "historical": old}}}))
    save(root / "PUBLIC.json", registration)


if __name__ == "__main__":
    command, target, *items = sys.argv[sys.argv.index("--") + 1:]
    root = Path(target)
    if command == "stage":
        stage(root, int(items[0]))
    elif command == "render":
        process_render(root, items)
    elif command == "publish":
        publish(root)
    else:
        raise ValueError(command)
