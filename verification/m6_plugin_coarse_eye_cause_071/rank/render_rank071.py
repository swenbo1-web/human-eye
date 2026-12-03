"""Private score-only, fixed-camera raster of one immutable holdout state."""
from pathlib import Path
import sys

import bpy
from mathutils import Matrix

sys.path.insert(0,str(Path(__file__).resolve().parent))
from fixtures071 import pin, put, read, verify


def render(job):
    config = job["config"]
    source = verify(config["asset"])
    if pin(bpy.data.filepath)!=source:
        raise RuntimeError("wrong render source")
    scene = bpy.context.scene
    scene.frame_set(config["frame"][0],subframe=config["frame"][1])
    folder = Path(job["output"])
    camera = bpy.data.objects.new("071 Score Camera",bpy.data.cameras.new("071 Score Camera"))
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera.data.type = "ORTHO"
    camera.data.clip_end = 4.
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 16
    scene.cycles.seed = 71
    scene.cycles.use_denoising = True
    scene.render.image_settings.file_format="PNG"
    scene.render.image_settings.color_mode="RGBA"
    scene.render.resolution_percentage=100
    scene.render.threads_mode="FIXED"
    scene.render.threads=4
    images={}
    for side in ("front","oblique"):
        cam = config["cameras"][side]
        camera.matrix_world = Matrix(cam["world_camera"])
        camera.data.ortho_scale = cam["scale"]
        scene.render.resolution_x,scene.render.resolution_y=cam["full_resolution"]
        path=folder/(side+".png")
        if path.exists():
            raise FileExistsError(path)
        scene.render.filepath=str(path)
        bpy.ops.render.render(write_still=True)
        images[side]={"png":pin(path),"camera_world":[list(row) for row in camera.matrix_world],
                       "ortho_scale":camera.data.ortho_scale,
                       "full_resolution":[scene.render.resolution_x,scene.render.resolution_y]}
    put(folder/"RENDER.json",{"source_before":source,"source_after":pin(bpy.data.filepath),
              "views":images,"cycles_cpu_samples":scene.cycles.samples,
              "actual_lights":[{"name":obj.name,"data_type":obj.data.type,"energy":obj.data.energy}
                               for obj in scene.objects if obj.type=="LIGHT"]})


if __name__=="__main__":
    render(read(sys.argv[sys.argv.index("--")+1]))
