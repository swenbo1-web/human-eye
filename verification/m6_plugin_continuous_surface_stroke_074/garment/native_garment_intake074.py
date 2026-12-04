"""Read the original 017 garment source and real connected-layer opportunities."""
import json
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy
from mathutils import Vector
import numpy as np

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_visible_seam_reference_072"/"independent"))
from fixture import get_mesh,pin,put,read


def hit_at(scene,graph,center,direction,step=.75):
    origin=Vector(center+step*direction)
    hit,at,normal,polygon,source,_=scene.ray_cast(graph,origin,Vector(-direction),distance=2*step)
    if not hit:
        return None
    obj=source.original
    slot=obj.data.polygons[polygon].material_index if obj.type=="MESH" else None
    return {"object":obj.name_full,"object_type":obj.type,"polygon":int(polygon),"slot":slot,
            "point_world_m":list(at),"normal_world":list(normal),"facing":float(Vector(direction).dot(normal))}


def angles_at(scene,graph,center,directions):
    return {name:hit_at(scene,graph,center,axis) for name,axis in directions.items()}


def inspect(job,folder):
    began=perf_counter_ns()
    source=pin(bpy.data.filepath)
    if source!=job["source"]:
        raise ValueError("Nonmatching 017 scene")
    register=read(job["old_observation"]["path"])
    receipt=json.loads(register["reply"]["content"][0]["text"])
    view=receipt["view"]
    region=receipt["region"]
    roi=region["crop_window_xyxy"]
    right=np.asarray(view["camera_right"],dtype=float)
    up=np.asarray(view["up_world"],dtype=float)
    oblique=np.asarray(view["camera_back"],dtype=float)
    front=np.array([1.,0.,0.])
    directions={"front":front,"oblique":oblique}
    common=np.asarray(view["world_center"],dtype=float)
    step=view["world_step_per_pixel"]
    scene=bpy.context.scene
    graph=bpy.context.evaluated_depsgraph_get()
    poses={}
    for obj in scene.objects:
        if obj.type=="CAMERA":
            poses[obj.name_full]={"matrix_world":[list(row) for row in obj.matrix_world],
                                  "scale":obj.data.ortho_scale,"kind":obj.data.type}
    px=(roi[0]+roi[2])/2
    py=(roi[1]+roi[3])/2
    plane=common+right*(px-view["width"]/2.)*step+up*(view["height"]/2.-py)*step
    samples=[]
    anchors={"rough_region_center":plane,"old_public_visible_point":np.asarray(region["representative_world"])}
    for anchor,at in anchors.items():
        samples.append({"role":anchor,"candidate_world":at.tolist(),"actual_rays":angles_at(scene,graph,at,directions)})
    candidates=[]
    for oy in (-3.5,0.,3.5):
        for ox in (-3.5,0.,3.5):
            for dz in (0.,):
                screen=plane+right*step*ox+up*step*oy+oblique*dz
                found=hit_at(scene,graph,screen,oblique)
                if found:
                    point=np.asarray(found["point_world_m"])
                    named=angles_at(scene,graph,point,directions)
                    candidates.append({"screen_center_px":[px+ox,py+oy],"native":found,"same_point_views":named})
    entries={}
    for obj in scene.objects:
        if obj.type!="MESH":
            continue
        data=get_mesh(obj)
        obj.data.calc_loop_triangles()
        np.savez_compressed(folder/(obj.name_full+"_NATIVE.npz"),**data,faces=data["triangles"],world_mm=data["points"]*1000*scene.unit_settings.scale_length)
        entries[obj.name_full]={"mode":obj.mode,"matrix_world":[list(row) for row in obj.matrix_world],
             "mesh_data_users":obj.data.users,"modifiers":[name.name_full for name in obj.modifiers],
             "other_animation":bool(obj.animation_data),"mesh_animation":bool(obj.data.animation_data),
             "custom_corner_normals":obj.data.has_custom_normals,"shape_keys":bool(obj.data.shape_keys),
             "native_vertices":len(obj.data.vertices),"triangles":len(obj.data.loop_triangles),
             "polygons":len(obj.data.polygons),"total_edges":len(obj.data.edges),
             "slots":[{"index":i,"material":m.name_full if m else None} for i,m in enumerate(obj.data.materials)],
             "reading":pin(folder/(obj.name_full+"_NATIVE.npz"))}
    return {"source":source,"previous_observation":job["old_observation"],"rough_region_rois_only":roi,
            "views":poses,"offset_plane_world":plane.tolist(),"direction_view_basis":{"front":front.tolist(),"oblique":oblique.tolist(),
            "right":right.tolist(),"up":up.tolist()},"frame":[scene.frame_current,scene.frame_subframe],
            "units_m":scene.unit_settings.scale_length,"display_unit_system":scene.unit_settings.system,
            "reads":samples,"equal_rough_seed_reads":candidates,"real_meshes":entries,"wall_ns":perf_counter_ns()-began}


if __name__=="__main__":
    path=Path(sys.argv[sys.argv.index("--")+1]); job=read(path)
    put(path.parent/"RESULT.json",inspect(job,path.parent))
