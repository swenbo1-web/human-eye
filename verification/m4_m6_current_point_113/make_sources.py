"""Make independent synthetic current registrations in a private background Blender.

The sealed generator parameters belong to the evaluator. Only the saved
mesh, its two photographs and the captured current arrays are registered.
"""
import hashlib
import json
import math
from pathlib import Path
import random
import sys
from types import ModuleType

import bpy
from mathutils import Matrix
import numpy as np

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m4_m6_reference_observation_112"))
from capture import arrays, capture, matrix
from stage import need, pin, save, verified
sys.path.insert(0, str(HERE))
from commission_current import preflight_current_mesh


def generate(shape):
    curved = shape["carrier"] == "bow"
    cols, rows = (77, 61) if curved else (65, 67)
    rng = random.Random(shape["meshing"])
    points, faces = [], []
    for r in range(rows):
        for c in range(cols):
            interior = 0 < c < cols-1 and 0 < r < rows-1
            du, dv = (rng.uniform(-.19, .19) if interior else 0. for _ in range(2))
            u, v = 2*(c+du)/(cols-1)-1, 2*(r+dv)/(rows-1)-1
            if curved:
                x, y = .19*math.sin(u*.226), v*.043
                z = .19*(math.cos(u*.226)-1.) + .03*y
            else:
                x, y = .043*u, .043*v
                z = x/8
            cx, cy = shape["origin_m"]
            angle = shape["angle"]
            a = (x-cx)*math.cos(angle)+(y-cy)*math.sin(angle)
            b = (y-cy)*math.cos(angle)-(x-cx)*math.sin(angle)
            h = shape["height_m"]*math.exp(-.5*((a/.0055)**2+(b/.008)**2))
            points.append((x, y, z+h))
            if c and r:
                d = r*cols+c
                i, j, k = d-cols-1, d-cols, d-1
                if rng.getrandbits(1):
                    faces.extend(((i,j,k), (j,d,k)))
                else:
                    faces.extend(((i,j,d), (i,d,k)))
    return points, faces


def new_scene(shape, folder, build_mesh=None):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.use_auto_save_temporary_files = False
    sc = bpy.context.scene
    sc.frame_set(1)
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.scale_length = 1.
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.render.resolution_percentage = 100
    sc.render.resolution_x = sc.render.resolution_y = 640
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    sc.render.image_settings.color_depth = "8"
    sc.render.film_transparent = False
    sc.render.use_sequencer = False
    sc.render.use_compositing = False
    sc.render.use_stamp = False
    sc.display.shading.light = "STUDIO"
    sc.display.shading.color_type = "MATERIAL"
    sc.display.shading.show_xray = False
    sc.display.shading.show_backface_culling = False
    sc.display.shading.show_shadows = True
    sc.display.shading.show_cavity = False
    sc.view_settings.view_transform = "Standard"
    pts, faces = (generate if build_mesh is None else build_mesh)(shape)
    model = bpy.data.meshes.new("Sample")
    model.from_pydata(pts, [], faces)
    model.update()
    mat = bpy.data.materials.new("Surface")
    mat.diffuse_color = (.58, .64, .70, 1)
    mat.use_backface_culling = False
    model.materials.append(mat)
    obj = bpy.data.objects.new("Registered surface", model)
    sc.collection.objects.link(obj)
    for role, degrees in (("front", 0), ("oblique", 30)):
        lens = bpy.data.cameras.new(role)
        lens.type = "ORTHO"
        lens.sensor_fit = "AUTO"
        lens.ortho_scale = .10
        lens.clip_start, lens.clip_end = .01, .9
        camera = bpy.data.objects.new(role, lens)
        sc.collection.objects.link(camera)
        spin = Matrix.Rotation(math.radians(degrees), 4, "Y")
        camera.matrix_world = spin @ Matrix.Translation((0.,0.,.25))
    sc.camera = sc.objects["front"]
    bpy.context.view_layer.update()
    path = folder/"INPUT.blend"
    need("FINISHED" in bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True),
         "save_current_failed")
    return pin(path)


def acquire(folder, shape, native, visual, *, build_mesh=None):
    folder.mkdir()
    file = new_scene(shape, folder, build_mesh)
    path = verified(file)
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
    sc = bpy.context.scene
    obj = sc.objects["Registered surface"]
    bpy.context.view_layer.update()
    geometry = native.mesh_read(obj).geometry()
    appearance = visual.context(sc, obj, geometry)[1]
    mesh = arrays(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    preflight_current_mesh(len(mesh["world"]), mesh["triangles"])
    array_path = folder/"NATIVE.npz"
    np.savez_compressed(array_path, **mesh)
    source = dict(object_name=obj.name, source=file, native=pin(array_path), frame=[1,0.0],
                  units_m=1.0, rendered_meshes=[obj.name], skin_material_slots=[0],
                  geometry_sha256=geometry, appearance_sha256=appearance, views={})
    for role in ("front", "oblique"):
        camera = sc.objects[role]
        sc.camera = camera
        bpy.context.view_layer.update()
        image = folder/(role+".png")
        sc.render.filepath = str(image)
        need("FINISHED" in bpy.ops.render.render(write_still=True), "frame_not_rendered")
        body = image.read_bytes()
        need(0 < len(body) <= 4*1024*1024 and body[:8] == b"\x89PNG\r\n\x1a\n", "png")
        fingerprint = hashlib.sha256(body).hexdigest()
        source["views"][role] = dict(file=pin(image), full_resolution=[640,640],
            world_camera=matrix(camera.matrix_world), scale=camera.data.ortho_scale, crop=None,
            coordinates="top-left continuous pixel coordinates; x right, y down",
            image_ref="reference-image:"+fingerprint)
        need(native.mesh_read(obj).geometry() == geometry and
             visual.context(sc, obj, geometry)[1] == appearance, "render_changed_source")
    # Reopen the saved file. Certify the original camera state independently of the render pass.
    capture(dict(files=dict(source=file, native=source["native"]), object_name=obj.name),
            folder/"CAPTURE.json")
    reopened = bpy.context.scene
    obj = reopened.objects[source["object_name"]]
    need(reopened.camera.name == "front" and native.mesh_read(obj).geometry() == geometry and
         visual.context(reopened, obj, geometry)[1] == appearance and pin(path) == file, "stale_capture")
    save(folder/"SOURCE.json", source)


def run(root, plan):
    package = ModuleType("m6_registration")
    package.__path__ = [str(root/"source_helpers"/"human_eye_plugin")]
    sys.modules["m6_registration"] = package
    from m6_registration import local_refine_native, local_refine_visual

    groups = json.loads(verified(plan["draw"]).read_bytes())
    for name in plan["names"]:
        acquire(root/name, groups[name], local_refine_native, local_refine_visual)
    print("Registration complete", len(groups))


if __name__ == "__main__":
    root = Path(sys.argv[sys.argv.index("--")+1])
    run(root, json.loads((root/"GENERATION.json").read_bytes()))
