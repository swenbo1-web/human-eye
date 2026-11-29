"""Author and independently read the fixed DATA001 study scenes in real Blender."""
from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy
from mathutils import Matrix, Vector
import numpy as np


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-CAUSE-018/fixtures/face")
FRONT, OBLIQUE = (0.0, 0.0, 1.0), (.32, .025, 1.0)
RESOLUTION = 600
SCALE = 0.184
CAMERA_TARGET = (.0027, .0282, .046)
# A known area on the screen-right lower orbit of the public source scan.
CENTER = (.0335, .049)
RADII = (.0105, .0083)
GEOMETRY = .0028
NORMAL_DEGREES = 23.0
PLATE_Z = .104
PLATE_X, PLATE_Y = (.017, .075), (.026, .080)
REGIONAL_APPROVED_W = .62
REGIONAL_CURRENT_W = .07


def pin(path):
    path = Path(path).resolve(strict=True)
    raw = path.read_bytes()
    return {"path": str(path), "bytes": len(raw), "sha256": sha256(raw).hexdigest()}


def save(path, body):
    with Path(path).open("x", encoding="utf8") as stream:
        json.dump(body, stream, ensure_ascii=False, allow_nan=False, indent=2)


def cropped_topology(v, faces):
    keep = np.ones(len(faces), dtype=bool)
    covered = np.ones(len(v), dtype=bool)
    for vector in FRONT, OBLIQUE:
        axis = np.asarray(vector)
        hit = v[:, :2] + (PLATE_Z-v[:, 2:]) * axis[:2] / axis[2]
        covered &= ((hit[:, 0] >= PLATE_X[0]+.002) & (hit[:,0] <= PLATE_X[1]-.002)
                    & (hit[:,1] >= PLATE_Y[0]+.002) & (hit[:,1] <= PLATE_Y[1]-.002) & (v[:,2] < PLATE_Z))
    keep &= ~covered[faces].all(axis=1)
    all_ids, indices = np.unique(faces[keep].ravel(), return_inverse=True)
    return all_ids, keep, indices.reshape(-1,3)


def field(v, occluded=False):
    radii = np.asarray(RADII) * (.52 if occluded else 1)
    x = (v[:, :2]-CENTER) / radii
    r = np.linalg.norm(x, axis=1)
    return np.maximum(1-r*r, 0)**3


def camera_pose(camera, back):
    target = Vector(CAMERA_TARGET)
    back = Vector(back).normalized()
    right = Vector((0, 1, 0)).cross(back).normalized()
    up = back.cross(right)
    camera.location = target + .60 * back
    camera.rotation_euler = Matrix((right, up, back)).transposed().to_euler()
    bpy.context.view_layer.update()
    return {"matrix_world": [list(k) for k in camera.matrix_world], "ortho_scale": camera.data.ortho_scale,
            "resolution": [RESOLUTION, RESOLUTION]}


def lamp(scene, name, kind, position, aim, power, spread):
    data = bpy.data.lights.new(name, kind)
    light = bpy.data.objects.new(name, data)
    scene.collection.objects.link(light)
    light.location = position
    light.rotation_euler = (Vector(aim) - light.location).to_track_quat("-Z", "Y").to_euler()
    data.energy = power
    data.use_shadow = False
    if kind == "AREA":
        data.shape, data.size = "DISK", spread
    else:
        data.spot_size, data.spot_blend, data.shadow_soft_size = spread, .86, .008
    return light


def material(name, color):
    result = bpy.data.materials.new(name)
    result.diffuse_color = (*color, 1.0)
    result.use_nodes = True
    graph = result.node_tree.nodes.get("Principled BSDF")
    graph.inputs["Base Color"].default_value = (*color, 1.0)
    graph.inputs["Roughness"].default_value = .8
    graph.inputs["Specular IOR Level"].default_value = .19
    return result


def plate(scene):
    depth = PLATE_Z
    x0, x1 = PLATE_X
    y0, y1 = PLATE_Y
    verts = [(x0,y0,depth),(x1,y0,depth),(x1,y1,depth),(x0,y1,depth),
             (x0,y0,depth-.003),(x1,y0,depth-.003),(x1,y1,depth-.003),(x0,y1,depth-.003)]
    native = bpy.data.meshes.new("Layer surface")
    native.from_pydata(verts, (), ((0,1,2,3),(7,6,5,4),(4,5,1,0),(5,6,2,1),(6,7,3,2),(7,4,0,3)))
    native.update()
    obj = bpy.data.objects.new("Layer", native)
    scene.collection.objects.link(obj)
    native.materials.append(material("Material 02", (.17,.19,.205)))


def scene_for(job):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    world = bpy.data.worlds.new("World")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (.18,.19,.21,1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = .35
    seed, role = job["source"], job["scenario"]
    if pin(seed["path"]) != seed:
        raise ValueError("Native Blender did not receive the exact DATA001 source packet")
    with np.load(seed["path"], allow_pickle=False) as row:
        vertices, faces, normals, normal_ids = (row[key] for key in ("vertices", "faces", "source_normals", "face_normal_ids"))
    points = .01 * vertices
    all_ids, all_faces, model_faces = np.arange(len(points)), np.ones(len(faces), dtype=bool), faces
    if role == "masked":
        all_ids, all_faces, model_faces = cropped_topology(points, faces)
    weights = field(points)
    if role == "hidden_counterfactual":
        weights = field(points, True)
        safe_ids, _, _ = cropped_topology(points, faces)
        if np.any(weights[safe_ids]):
            raise ValueError("The held counterfactual changes vertices still present in the public asset")
    mesh = bpy.data.meshes.new("Surface")
    mesh.from_pydata(points[all_ids].tolist(), (), model_faces.tolist())
    mesh.update()
    head = bpy.data.objects.new("Subject", mesh)
    scene.collection.objects.link(head)
    head.data.materials.append(material("Material 01", (.48,.51,.56)))
    for poly in mesh.polygons:
        poly.use_smooth = True
    base_normals = normals[normal_ids[all_faces].ravel()]
    base_normals /= np.linalg.norm(base_normals, axis=1)[:, None]
    if role == "normal_only":
        # Tilt the existing authored shading normals spherically away from the broad above-left lamp.
        mod = weights[faces.ravel()]
        bias = np.array((.48, -.85, -.12))
        tangent = bias - (base_normals @ bias)[:,None]*base_normals
        tangent /= np.maximum(np.linalg.norm(tangent, axis=1)[:,None], 1e-10)
        angle = np.radians(NORMAL_DEGREES)*mod
        base_normals = base_normals*np.cos(angle)[:,None] + tangent*np.sin(angle)[:,None]
    mesh.normals_split_custom_set(base_normals.tolist())
    if role in ("geometry", "hidden_counterfactual"):
        posed = points.copy()
        posed[:,2] -= GEOMETRY*weights
        mesh.vertices.foreach_set("co", posed.astype(np.float32).ravel())
        mesh.update()
    if role in ("masked", "full_occluded", "hidden_counterfactual"):
        plate(scene)
    cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    scene.collection.objects.link(cam)
    cam.data.type, cam.data.ortho_scale, cam.data.clip_end = "ORTHO", SCALE, 4
    scene.camera = cam
    camera_pose(cam, FRONT)
    lamp(scene, "Lamp 01", "AREA", (-.105,.165,.215), (0,.040,.06), 9.3, .19)
    lamp(scene, "Lamp 02", "AREA", (.150,.048,.152), (0,.035,.065), 2.7, .11)
    lamp(scene, "Lamp 03", "SPOT", (CENTER[0]-.022,CENTER[1]+.013,.207), (*CENTER,.070),
         REGIONAL_CURRENT_W if role == "light_only" else REGIONAL_APPROVED_W, .255)
    render = scene.render
    render.engine = "BLENDER_EEVEE"
    render.resolution_x = render.resolution_y = RESOLUTION
    render.resolution_percentage = 100
    render.pixel_aspect_x = render.pixel_aspect_y = 1
    render.image_settings.file_format = "PNG"
    render.image_settings.color_mode = "RGB"
    render.film_transparent = False
    render.use_compositing = False
    render.use_sequencer = False
    render.threads_mode, render.threads = "FIXED", 2
    scene.eevee.taa_render_samples = 8
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.exposure = -3.2
    bpy.context.view_layer.objects.active = head
    bpy.context.preferences.filepaths.save_version = 0
    return {"original_source_vertices_kept": len(all_ids), "original_source_faces_kept": int(all_faces.sum()),
            "original_source_vertices_removed": len(points)-len(all_ids),
            "field_vertices": int(np.count_nonzero(weights)) if role in ("geometry","normal_only","hidden_counterfactual") else 0}


def arr(collection, key, width, dtype):
    target = np.empty((len(collection), width), dtype=dtype)
    collection.foreach_get(key, target.ravel())
    return target.squeeze(axis=1) if width == 1 else target


def native_readback(out):
    root = bpy.data.objects["Subject"]
    mesh = root.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    mesh.calc_loop_triangles()
    authored = root.data.attributes.get("custom_normal")
    if authored is None:
        raise ValueError("Expected preserved native custom normals")
    lights = {}
    for obj in bpy.context.scene.objects:
        if obj.type == "LIGHT":
            lights[obj.name] = {"type": obj.data.type, "world_matrix": [list(r) for r in obj.matrix_world],
                                "power": obj.data.energy, "color": list(obj.data.color), "use_shadow": obj.data.use_shadow}
    proof = out / "EVALUATED.npz"
    with proof.open("xb") as stream:
        np.savez_compressed(stream, points=arr(mesh.vertices,"co",3,np.float32),
                  native_triangles=arr(mesh.loop_triangles,"vertices",3,np.int32),
                  triangle_loops=arr(mesh.loop_triangles,"loops",3,np.int32),
                  polygons=arr(mesh.loop_triangles,"polygon_index",1,np.int32),
                  geo_normals=arr(mesh.polygons,"normal",3,np.float32),
                  corner_normals=arr(mesh.corner_normals,"vector",3,np.float32),
                  authored_corner_normals=np.asarray([tuple(word.value) for word in authored.data], dtype=np.int16))
    return {"evaluated":pin(proof), "lights": lights,
            "objects":[{"name":o.name,"type":o.type,"linked":bool(o.library),"properties":list(o.keys())}
                       for o in bpy.context.scene.objects],
            "texts":list(bpy.data.texts.keys()),"libraries":list(bpy.data.libraries.keys()),"unit_scale":1.0}


def main(request_path):
    began = perf_counter_ns()
    requested = Path(request_path).resolve(strict=True)
    job = json.loads(requested.read_bytes())
    out = requested.parent
    if not out.is_relative_to(ROOT.resolve()):
        raise ValueError("The current native output escaped its own private run")
    result = {"pid": os.getpid(), "blender": bpy.app.version_string}
    if job["action"] == "build":
        candidate = Path(job["filename"]).resolve()
        if not candidate.is_relative_to(ROOT.resolve()) or candidate.exists():
            raise ValueError("New isolated .blend custody required")
        result.update(scene_for(job))
        bpy.ops.wm.save_as_mainfile(filepath=str(candidate),compress=True,relative_remap=False)
        result["created"] = pin(candidate)
    else:
        actual = pin(bpy.data.filepath)
        if actual != job["input"]:
            raise ValueError("Actual independent Blender reopen loaded a different file")
        frames = {}
        result.update(native_readback(out))
        scene = bpy.context.scene
        for name, back in (("front", FRONT), ("oblique", OBLIQUE)):
            dest = out / (name+".png")
            camera = camera_pose(scene.camera, back)
            start = perf_counter_ns()
            scene.render.filepath = str(dest)
            bpy.ops.render.render(write_still=True)
            frames[name] = {**camera, "image": pin(dest), "render_ns":perf_counter_ns()-start}
        result.update(reopened=actual,views=frames)
    result["wall_ns"] = perf_counter_ns()-began
    save(out/"RESULT.json", result)


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--")+1])
