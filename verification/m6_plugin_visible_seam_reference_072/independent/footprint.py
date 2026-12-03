"""Project independently frozen truth and prepare the healthy lighting negative control."""
from pathlib import Path
import sys

import bpy
from mathutils import Vector
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from fixture import box, camera_values, get_mesh, optics, pin, pixels, put, read, render, save_source


def ray_map(obj, scene, graph, coords, cam, rows):
    matrix,scale,n = cam
    base = matrix[:3,3]
    direction = Vector(-matrix[:3,2])
    dx = matrix[:3,0]*scale/n
    dy = -matrix[:3,1]*scale/n
    width,height=coords[2]-coords[0],coords[3]-coords[1]
    out=np.full((height,width),-1,np.int32)
    for j,y in enumerate(range(coords[1],coords[3])):
        start=base+(y+.5-n/2)*dy + (coords[0]+.5-n/2)*dx
        for i in range(width):
            hit,_,_,poly,owner,_=scene.ray_cast(graph,Vector(start+i*dx),direction,distance=2.)
            if hit and owner.original == obj and int(poly) in rows:
                out[j,i]=int(poly)
    return out


def masks(fixture, output):
    output.mkdir()
    config=read(fixture/"public/APPROVED.json")
    assert pin(bpy.data.filepath)==config["asset"]
    private=fixture/"private"
    site=read(private/"SITE.json")
    obj=bpy.context.scene.objects[config["object_name"]]
    scene,graph=bpy.context.scene,bpy.context.evaluated_depsgraph_get()
    data=get_mesh(obj)
    triangles=data["triangles"][site["triangle_faces"]]
    polys=set(data["polygon"][site["triangle_faces"]].tolist())
    if len(polys)!=len(triangles) or any(obj.data.polygons[i].loop_total!=3 for i in polys):
        raise ValueError("Expected one native triangle per known Face polygon")
    p=data["points"][triangles]; raw_area=.5*np.linalg.norm(np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0]),axis=1)*1e6
    cases={}
    for role,cam in zip(("front","oblique"),camera_values(config),strict=True):
        f=pixels(p,cam)
        x0,y0=np.maximum(0,np.floor(f.reshape(-1,2).min(axis=0)-4)).astype(int)
        x1,y1=np.minimum(cam[2],np.ceil(f.reshape(-1,2).max(axis=0)+4)).astype(int)
        coords=[int(x0),int(y0),int(x1),int(y1)]
        mask=ray_map(obj,scene,graph,coords,cam,polys)
        path=output/(role+".npz")
        np.savez_compressed(path,pixels=mask,box=coords,truth_triangles=sorted(polys))
        active=np.argwhere(mask>=0) + [y0,x0]
        roi={name:box(eye,cam[2]) for name,eye in config["eyes"].items()} if role=="front" else {}
        bands={name:int(np.sum((active[:,1]+.5>=bounds[0])&(active[:,1]+.5<bounds[2])
                               &(active[:,0]+.5>=bounds[1])&(active[:,0]+.5<bounds[3]))) for name,bounds in roi.items()}
        cases[role]={"mask":pin(path),"raster_box":coords,"exact_visible_first_hit_pixels":int(len(active)),
                     "rough_band_truth_pixels":bands,"visible_native_faces":len(set(mask[mask>=0].tolist()))}
    put(output/"MASKS.json",{"surface_source":config["asset"],"whole_true_damage_mm2":float(raw_area.sum()),
        "all_truth_face_areas_mm2":{int(face):float(area) for face,area in zip(site["triangle_faces"],raw_area,strict=True)},
        "views":cases})


def healthy_light(fixture, output):
    output.mkdir()
    config=read(fixture/"public/APPROVED.json")
    assert pin(bpy.data.filepath)==read(fixture/"private/FROZEN.json")["source"]
    scene=bpy.context.scene
    obj=scene.objects[config["object_name"]]
    source=pin(bpy.data.filepath)
    before=get_mesh(obj)
    current=save_source(output/"scene_healthy")
    based=render(output/"healthy",obj,optics(config))
    changed=read(fixture/"public/IMAGE_SOURCES.json")["cause_preserved"]
    light=scene.objects[changed["light"]].data
    assert light.energy==changed["original_watts"]
    light.energy=changed["changed_watts"]
    light_scene=save_source(output/"scene_lighting_only")
    light_render=render(output/"lighting_only",obj,optics(config))
    after=get_mesh(obj)
    assert all(np.array_equal(before[k],after[k]) for k in before)
    rgb={"geometry_and_normals_exact":True,"healthy_source":source,"light_control":light_scene,"light_changed":changed}
    put(output/"HEALTHY_APPROVED.json",{**config,"asset":current})
    put(output/"LIGHT_APPROVED.json",{**config,"asset":light_scene})
    put(output/"IMAGE_SOURCES.json",{"current":light_scene,"cameras":config["cameras"],"eyes":config["eyes"],
        "front":light_render["front"]["png"],"oblique":light_render["target_angle"]["png"],
        "repeat":light_render["front"]["png"],"light_only":based["front"]["png"],"cause_preserved":rgb})


if __name__ == "__main__":
    i=sys.argv.index("--")
    op=sys.argv[i+1]
    {"masks":masks,"healthy-light":healthy_light}[op](Path(sys.argv[i+2]),Path(sys.argv[i+3]))
