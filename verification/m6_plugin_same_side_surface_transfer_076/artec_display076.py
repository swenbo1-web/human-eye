"""Render a legible, same-camera comparison directly from the two on-disk Artec meshes."""
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy
from mathutils import Matrix
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from positive076 import ROOT, checked, pin, put, read


def shoot(result, role, output, source, captured):
    start = perf_counter_ns()
    bpy.ops.wm.open_mainfile(filepath=str(checked(source)), load_ui=False)
    scene = bpy.context.scene
    subject = scene.objects["Registered surface"]
    evaluated = subject.evaluated_get(bpy.context.evaluated_depsgraph_get())
    coords = np.empty(3*len(evaluated.data.vertices),np.float32)
    evaluated.data.vertices.foreach_get("co",coords)
    world = coords.reshape(-1,3).astype(float)
    matrix = np.asarray(evaluated.matrix_world)
    world = world @ matrix[:3,:3].T + matrix[:3,3]
    assert np.array_equal(world, captured)
    camera_data = bpy.data.cameras.new("Native registered comparison")
    camera_data.type = "ORTHO"
    camera = bpy.data.objects.new("Native registered comparison",camera_data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "Standard"
    shade = scene.display.shading
    shade.light = "STUDIO"
    shade.studio_light = "basic.sl"
    shade.color_type = "SINGLE"
    shade.single_color = (.63,.63,.63)
    shade.background_type = "WORLD"
    shade.show_shadows = True
    shade.show_cavity = False
    shade.show_specular_highlight = False
    images = {}
    for label in ("portrait","closeup"):
        frozen = result["pictures"][label+"_"+role]["camera"]
        assert frozen["crop"] is None
        camera.matrix_world = Matrix(frozen["world_camera"])
        camera_data.ortho_scale = frozen["scale"]
        scene.render.resolution_x, scene.render.resolution_y = frozen["full_resolution"]
        path = output/(label+"_"+role+".png")
        assert not path.exists()
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        image = bpy.data.images.load(str(path), check_existing=False)
        assert tuple(image.size) == tuple(frozen["full_resolution"])
        images[label] = {"file": pin(path), "fixed_camera": frozen, "brightness_source": "same native studio lighting"}
        bpy.data.images.remove(image)
    return {"source": pin(checked(source)), "images": images, "geometry_matches_independent_native": True,
            "wall_ns": perf_counter_ns()-start}


def main(output):
    output.mkdir(exist_ok=False)
    result = read(ROOT/"p"/"c02"/"continuous"/"RESULT.json")
    native = checked(result["readback"]["native"]["native"])
    with np.load(native,allow_pickle=False) as n:
        before, after = n["off_world"], n["world"]
    values = {role:shoot(result,role,output,source,points)
        for role,source,points in (("before",result["current"],before),("preview",result["delivery"],after))}
    put(output/"RESULT.json", values)


if __name__ == "__main__":
    main(Path(sys.argv[sys.argv.index("--")+1]))
