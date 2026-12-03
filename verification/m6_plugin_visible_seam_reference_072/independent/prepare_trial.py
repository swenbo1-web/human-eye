"""Freeze a minimal shading layer from current geometry and the adjacent smooth skin."""
from pathlib import Path
import sys

import bpy
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from fixture import box, camera_values, get_mesh, is_visible, optics, pin, pixels, put, read


def angle(left,right):
    return np.degrees(np.arctan2(np.linalg.norm(np.cross(left,right),axis=-1),np.sum(left*right,axis=-1)))


def automatic_smooth(obj, count):
    mesh=obj.data.copy()
    try:
        mesh.attributes.remove(mesh.attributes["custom_normal"])
        mesh.update()
        result=np.empty((count,3),dtype=np.float32)
        mesh.corner_normals.foreach_get("vector",result.ravel())
        return result.astype(float)
    finally:
        bpy.data.meshes.remove(mesh)


def fit(readings, rules, anchor, loops, smooth, obj, config):
    scene, graph=bpy.context.scene,bpy.context.evaluated_depsgraph_get()
    points, triangles = readings["points"],readings["triangles"]
    centre=points[triangles[anchor]].mean(axis=0)
    distances=np.linalg.norm(points[readings["corners"]]-centre,axis=1)*1000
    near_ids=np.flatnonzero((distances>=3.5)&(distances<=7.5))
    loop_polygon={}
    for face,poly in zip(readings["loops"],readings["polygon"],strict=True):
        loop_polygon.update((int(row),int(poly)) for row in face if distances[row]>=3.5 and distances[row]<=7.5)
    cams = camera_values(config)
    lateral=(points[readings["corners"]]-centre)@np.asarray(cams[0][0][:3,0])
    superior=(points[readings["corners"]]-centre)@np.asarray(cams[0][0][:3,1])
    quadrants=(lateral>=0).astype(int)+2*(superior>=0)
    ring_rows=[]
    for loop in near_ids:
        polygon=loop_polygon.get(int(loop))
        if (polygon is None or readings["material"][polygon] != 0 or not readings["smooth"][polygon]
                or loop in loops):
            continue
        poly=obj.data.polygons[polygon]
        point=.8*points[readings["corners"][loop]]+.2*points[list(poly.vertices)].mean(axis=0)
        if all(is_visible(scene,graph,obj,point,polygon,camera) for camera in cams):
            ring_rows.append(int(loop))
    natural=readings["normal"].astype(float)
    if len(ring_rows)<rules["min_ring_rows"] or any(np.sum(quadrants[ring_rows]==q)<4 for q in range(4)):
        raise ValueError("Same material smooth ring cannot verify four visible sectors")
    # Predict authored displacement from the current smooth geometry plus a single
    # small ring rotation. It may be a valid fit only if the withheld sectors agree.
    def estimate(rows):
        a,_,b=np.linalg.svd(smooth[rows].T@natural[rows]); sign=np.eye(3); sign[2,2]=np.linalg.det(a@b)
        return a@sign@b
    error=[]
    for q in range(4):
        retained=np.asarray([r for r in ring_rows if quadrants[r]!=q])
        held=np.asarray([r for r in ring_rows if quadrants[r]==q])
        fit=estimate(retained)
        error.extend(angle(smooth[held]@fit,natural[held]).tolist())
    final=estimate(ring_rows)
    directions=smooth[loops]@final
    chamber={"loops":ring_rows,"quarters":[int(np.sum(quadrants[ring_rows]==q)) for q in range(4)],
             "fit_matrix":final.tolist(),"residual_p90_deg":float(np.quantile(error,.9)),
             "residual_max_deg":float(np.max(error)), "requires_p90_below_deg":rules["max_ring_p90_deg"],
             "baseline_in_patch_error":angle(natural[loops],directions).tolist(),
             "uses_hidden_healthy":False,"ring_mm":[3.5,7.5]}
    return directions,chamber


def prepare(fixture, output):
    output.mkdir()
    config=read(fixture/"public/APPROVED.json")
    assert pin(bpy.data.filepath)==config["asset"]
    site=read(fixture/"private/SITE.json")
    tri=site["anchor"]
    rules={"min_ring_rows":24,"max_ring_p90_deg":5.,"soft_scope":"exact incident corners; no geometry movement",
           "candidate_amount":"full", "branch_after_nondetection":"operator requests this verified point"}
    put(output/"FROZEN_RULE.json",rules)
    obj=bpy.context.scene.objects[config["object_name"]]
    data=get_mesh(obj)
    detached=automatic_smooth(obj,len(data["corners"]))
    directions, quality=fit(data,rules,tri,site["loops"],detached,obj,config)
    guide_pin=put(output/"CURRENT_RING_GUIDE.json",quality)
    if quality["residual_p90_deg"] > rules["max_ring_p90_deg"]:
        raise ValueError("No independently supported local shading target within fixed ring residual")
    front,side=camera_values(config); vis=optics(config)
    ids=data["triangles"][tri]; face_loops=data["loops"][tri]
    centre=data["points"][ids].mean(axis=0); frame=config["frame"]; back=front[0][:3,2]
    projected=pixels(data["points"],front)
    near=pixels(data["points"][data["triangles"][site["triangle_faces"]].ravel()],front)
    pleft=box(config["eyes"]["screen_left"],front[2])
    lower_lid=(projected[:,0]>650.) & (projected[:,1]<640.) & (projected[:,1]>550.)
    left=(projected[:,0]>pleft[0]) & (projected[:,0]<pleft[2]) & (projected[:,1]>pleft[1]) & (projected[:,1]<pleft[3])
    adjacent=np.flatnonzero((np.linalg.norm(data["points"]-centre,axis=1)*1000<=11.) & (np.arange(len(data["points"]))>=0))
    protected={"lower_lid":np.flatnonzero(lower_lid).tolist(),"contralateral_eye":np.flatnonzero(left).tolist(),
               "adjacent_nontarget_skin":[int(v) for v in adjacent if v not in ids]}
    if set(ids.tolist()) & set().union(*[set(rows) for rows in protected.values()]):
        raise ValueError("Proposed editable scope overlaps its own fixed protection")
    reg={"object_name":obj.name,"source_triangle":tri,"source_polygon":int(data["polygon"][tri]),
         "source_vertices":ids.tolist(),"source_corner_loops":face_loops.tolist(),"barycentric":[1/3]*3,
         "point_world":centre.tolist(),"view_direction_outward":back.tolist(),
         "visibility_ray":{"origin_world":(centre+.45*back).tolist(),"direction_world":(-back).tolist(),
                           "max_distance_world":.9},
         "matrix_world":[list(row) for row in obj.matrix_world],"hard_regions":protected,
         "transition_vertices":ids.tolist(),"max_radius_m":.008,"units_m":config["units_m"],"frame":frame}
    vis["closeup"]={"center_triangle":tri,"target":centre.tolist(),"scale":.026,
                    "markers":[{"triangle":tri,"polygon":reg["source_polygon"],"vertices":ids.tolist(),
                                "corner_loops":face_loops.tolist(),"barycentric":[1/3]*3}],"outward":back.tolist()}
    patch={"triangle":tri,"polygon":reg["source_polygon"],"corners":ids.tolist(),"anchor_loops":face_loops.tolist(),
           "barycentric":[1/3]*3,"material_slot":0,"geometry_axis":front[0][:3,0].tolist(),"geometry_halfspan_mm":3.5,
           "reference":{"id":"current-visible-skin-ring","source_sha256":guide_pin["sha256"],"kind":"approved_same_pose",
                        "directions":[{"loop":i,"normal":row.tolist()} for i,row in zip(site["loops"],directions,strict=True)]},
           "permission":{"id":"private-072-skin-shading","loops":site["loops"]}}
    put(output/"INPUTS.json",{"cases":{"face_independent":{"asset":config["asset"],"registration":reg,
       "visual":vis,"patches":[patch],"angle_model_source":guide_pin}},
       "frozen_selection_bounds_front_px":[near.min(axis=0).tolist(),near.max(axis=0).tolist()]})


if __name__ == "__main__":
    i=sys.argv.index("--")
    prepare(Path(sys.argv[i+1]),Path(sys.argv[i+2]))
