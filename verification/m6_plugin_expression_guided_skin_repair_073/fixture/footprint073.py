"""Read exact frontmost native faces for the hidden held-expression damage denominator."""
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy
from mathutils import Vector
import numpy as np

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_visible_seam_reference_072"/"independent"))
from fixture import pin,put,read,get_mesh,camera_values,pixels


def calculate(job,leaf):
    began=perf_counter_ns()
    source=pin(bpy.data.filepath)
    if source!=job["source"]:
        raise ValueError("Truth aperture source changed")
    config=read(job["approved"]["path"])
    scene=bpy.context.scene
    obj=scene.objects[config["object_name"]]
    data=get_mesh(obj)
    override=job.get("actual_preview_coords")
    if override:
        if pin(override["path"])!=override:
            raise ValueError("Captured actual preview bytes changed")
        with np.load(override["path"],allow_pickle=False) as opened:
            if not np.array_equal(opened["faces"],data["triangles"]):
                raise ValueError("Captured preview topology differs on the isolated current source")
            actual=opened["world_mm"]
        matrix=np.asarray(obj.matrix_world,dtype=float)
        local=(actual/1000.-matrix[:3,3])@np.linalg.inv(matrix[:3,:3]).T
        obj.data.vertices.foreach_set("co",np.ascontiguousarray(local,dtype=np.float32).ravel())
        obj.data.update(); bpy.context.view_layer.update()
        data=get_mesh(obj)
        if not np.array_equal(data["points"]*1000.,actual):
            raise ValueError("The isolated visibility checker did not reproduce the actual visible coordinates")
    with np.load(job["truth"]["path"],allow_pickle=False) as truth:
        if not np.array_equal(truth["faces"],data["triangles"]):
            raise ValueError("Truth native geometry correspondence lost")
        faces=(truth["nominal_inward_mm"]>0)[truth["faces"]].any(axis=1)
        source_positions=truth["healthy_world"]
    cameras=camera_values(config)
    dep=bpy.context.evaluated_depsgraph_get()
    front_mask={}
    for ordinal,(camera,name) in enumerate(zip(cameras,("front","oblique"),strict=True)):
        matrix,scale,resolution=camera
        view_positions=pixels(source_positions[data["triangles"][faces]],camera)
        lo=np.maximum(0,np.floor(view_positions.min(axis=(0,1))).astype(int)-20)
        hi=np.minimum(resolution,np.ceil(view_positions.max(axis=(0,1))).astype(int)+20)
        signs=np.full((hi[1]-lo[1],hi[0]-lo[0]),-1,dtype=np.int32)
        right,up,back=matrix[:3,0],matrix[:3,1],matrix[:3,2]
        for y in range(lo[1],hi[1]):
            for x in range(lo[0],hi[0]):
                at=matrix[:3,3]+scale*(right*((x+.5)/resolution-.5)+up*(.5-(y+.5)/resolution))
                ok,pos,n,local,owner,_=scene.ray_cast(dep,Vector(at),Vector(-back),distance=3.)
                if ok and owner.original==obj and faces[local]:
                    signs[y-lo[1],x-lo[0]]=local
        output=leaf/(name+"_FOOTPRINT.npz")
        np.savez_compressed(output,source_rows=signs,bounds=np.r_[lo,hi])
        allowed=signs>=0
        ix,iy=np.meshgrid(np.arange(lo[0],hi[0]),np.arange(lo[1],hi[1]))
        hit_both={side:int(np.sum(allowed&((ix<resolution/2) if side=="screen_left" else (ix>=resolution/2))))
                  for side in ("screen_left","screen_right")}
        front_mask[name]={"bounds":np.r_[lo,hi].tolist(),"pixel_count":int(allowed.sum()),
                          "native_triangles_when_first":int(len(np.unique(signs[allowed]))),
                          "screen_side_pixels":hit_both,"map":pin(output)}
    return {"source":source,"actual_preview_coords":override,"pixel_maps":front_mask,"native_true_faces":int(faces.sum()),
            "wall_ns":perf_counter_ns()-began}


if __name__=="__main__":
    path=Path(sys.argv[sys.argv.index("--")+1]); job=read(path)
    put(path.parent/"RESULT.json",calculate(job,path.parent))
