"""Build and verify a private geometric holdout without sharing its healthy mesh."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from time import perf_counter_ns
from zipfile import ZipFile

import bpy
from mathutils import Vector
import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_visible_seam_reference_072"/"independent"))
from fixture import get_mesh,optics,render,read,put,pin,pixels,camera_values

AUTHOR = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-CAUSE-018/fixtures/face/SOURCE.json")
INTAKE = Path("D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071/rank/face_capture_003/FACE_PUBLIC.json")
HOLDOUT = "face-poses/face-08-smile.obj"


def load_author(archive, member):
    vertices,faces = [],[]
    with archive.open(member) as handle:
        for line in handle:
            if line.startswith(b"v "):
                vertices.append([float(value) for value in line.split()[1:4]])
            elif line.startswith(b"f "):
                faces.append([int(word.split(b"/")[0])-1 for word in line.split()[1:4]])
    return np.asarray(vertices)*10.,np.asarray(faces,dtype=np.int32)


def mesh_from(obj,positions,triangles):
    material = obj.data.materials[0]
    mesh = bpy.data.meshes.new("Face Surface")
    mesh.from_pydata((positions/1000.).tolist(),[],triangles.tolist())
    mesh.materials.append(material)
    mesh.polygons.foreach_set("use_smooth",np.ones(len(triangles),dtype=np.bool_))
    mesh.update()
    obj.data = mesh
    bpy.context.view_layer.update()


def save(path):
    path.parent.mkdir(exist_ok=False)
    if bpy.ops.wm.save_as_mainfile(filepath=str(path),check_existing=False,compress=True,copy=True) != {"FINISHED"}:
        raise RuntimeError("Native private fixture copy could not be saved")
    return pin(path)


def point_at(camera,xy):
    m,scale,resolution = camera
    return m[:3,3]+scale*(m[:3,0]*(xy[0]/resolution-.5)+m[:3,1]*(.5-xy[1]/resolution))


def first(scene,graph,obj,at,camera):
    m,_,_ = camera
    camera_back = Vector(m[:3,2])
    hit = scene.ray_cast(graph, Vector(at)+.4*camera_back,-camera_back,distance=.8)
    return hit if hit[0] and hit[4].original == obj and hit[2].dot(camera_back)>.24 else None


def certified(scene,graph,obj,points,camera,polygons):
    for position in points:
        found=first(scene,graph,obj,position,camera)
        if found is None or found[3] not in polygons or (found[1]-Vector(position)).length>.000004:
            return False
    return True


def positions_at(scene,graph,obj,config,xy):
    cams = camera_values(config)
    m = cams[0][0]
    screen_pos = point_at(cams[0],xy)
    middle = np.asarray(obj.matrix_world.translation)
    screen_pos += m[:3,2]*((middle-screen_pos)@m[:3,2])
    seed = first(scene,graph,obj,screen_pos,cams[0])
    if seed is None:
        raise ValueError("Frozen geometric site missed front skin")
    if not certified(scene,graph,obj,[seed[1]],cams[1],{seed[3]}):
        raise ValueError("Frozen geometric site lacks an independent oblique read")
    return np.asarray(seed[1],dtype=float),int(seed[3])


def visible_vertices(scene,graph,obj,pts,faces,cams,candidate):
    groups = {int(index):set() for index in candidate}
    for row,face in enumerate(faces):
        for index in face:
            if index in groups:
                groups[index].add(row)
    return np.array([index for index,neighbors in groups.items() if
                       all(certified(scene,graph,obj,[pts[index]],camera,neighbors) for camera in cams)],dtype=np.int32)


def stage(source,job,folder):
    before = perf_counter_ns()
    author = read(AUTHOR)
    archive_record = author["archive"]
    if pin(archive_record["path"]) != archive_record:
        raise ValueError("Archived authored expressions changed")
    config = read(INTAKE)["case_current"]["f01"]
    if config["asset"] != source:
        raise ValueError("Ordinary Face studio source changed")
    public,private = folder/"public",folder/"private_score"
    public.mkdir(); private.mkdir()
    design = read(job["design"]["path"])
    config["eyes"] = design["eyes"]
    obj = bpy.context.scene.objects["Subject"]
    with ZipFile(archive_record["path"]) as archive:
        held_mm,tri = load_author(archive,HOLDOUT)
        if held_mm.shape!=(29299,3) or tri.shape!=(57836,3):
            raise ValueError("Held author mesh incompatible")
        mesh_from(obj,held_mm,tri)
        if job["mode"]=="intake":
            render(private/"intake",obj,optics(config))
            manifest={"scene":save(private/"held_preview"/"scene.blend"),"recipe":job["design"],
                    "views":pin(private/"intake"/"RENDER.json")}
            return manifest
        refs=[]
        (public/"references").mkdir()
        donors = sorted(name for name in archive.namelist() if name.startswith("face-poses/face-0")
                        and name.endswith(".obj") and name!=HOLDOUT)
        if len(donors)!=8:
            raise ValueError("Expected the other eight source scans only")
        for index,name in enumerate(donors,1):
            points,faces = load_author(archive,name)
            file = public/"references"/(f"expression_{index:02d}.npz")
            np.savez_compressed(file,world_mm=points,faces=faces)
            refs.append({"member":name,"file":pin(file),"world_units":"mm"})
    scene,graph = bpy.context.scene,bpy.context.evaluated_depsgraph_get()
    current = get_mesh(obj)
    axis = camera_values(config)[0][0][:3,:3]
    center,face = positions_at(scene,graph,obj,config,design["local_center_px"])
    damage_center,damage_face = positions_at(scene,graph,obj,config,design["private_manufacture_center_px"])
    point = current["points"]
    frame_px = pixels(point,camera_values(config)[0])
    local_xy = (point-center)@axis[:,:2]*1000.
    radius=np.linalg.norm(local_xy,axis=1)
    top = design["edit_top_limit_px"]
    local_visible = visible_vertices(scene,graph,obj,point,tri,camera_values(config),
                       np.flatnonzero((radius<=design["ring_mm"][1])&(frame_px[:,1]>=top)))
    admissible=np.zeros(len(point),dtype=bool); admissible[local_visible]=True
    aperture = admissible & (radius<=design["aperture_mm"])
    support = admissible & (radius>=design["ring_mm"][0])
    sectors=(local_xy[:,0]>=0).astype(int)+2*(local_xy[:,1]>=0).astype(int)
    if aperture.sum()<35 or support.sum()<60 or np.bincount(sectors[support],minlength=4).min()<6:
        raise ValueError("Public aperture or support ring has too little two-view skin")
    offset=(point-damage_center)@axis[:,:2]*1000.
    rad=np.sum((offset/np.asarray(design["private_manufacture_axes_mm"]))**2,axis=1)
    dose=design["private_manufacture_peak_mm"]*np.maximum(0,1-rad)**2
    if np.any((dose>0)&~aperture):
        raise ValueError("Frozen synthetic dent would affect a protected or out-of-aperture point")
    if (dose>.003).sum()<20 or (aperture&(dose==0)).sum()<16:
        raise ValueError("Damage or independent healthy in-scope denominator inadequate")
    refs_meta=put(public/"REFERENCES.json",{"references":refs,"archive_sha256":archive_record["sha256"],
                  "author":author["authors"],"measurement_note":"Template centimetres converted to model-space mm"})
    permit={"coarse_bbox_px":design["local_bbox_px"],"anchor_px":design["local_center_px"],
           "anchor_mm":(center*1000).tolist(),"anchor_triangle":face,"frame":axis.tolist(),
           "editable":np.flatnonzero(aperture).tolist(),"support":np.flatnonzero(support).tolist(),
           "hard_protection_rule":{"front_image_y_lt_px":top},"min_same_layer_visibility":.24,
           "aperture_mm":design["aperture_mm"],"ring_mm":design["ring_mm"],
           "amount_mm":design["amount_mm"],"peak_mm":design["peak_mm"],
           "authorization":{"direction":"outward_from_face","direction_world":axis[:,2].tolist(),
                            "reason":"explicit fixed research operator instruction for this private fixture only"},
           "references":refs_meta,"fit_source_excludes_held":True}
    permit_id=put(public/"EDIT_SCOPE.json",permit)
    archive_original=save(private/"author_held"/"scene.blend")
    with (private/"SCORE_ONLY.npz").open("xb") as stream:
        np.savez_compressed(stream,healthy_world=point,faces=tri,nominal_inward_mm=dose,
                            center_world_m=damage_center,hard_protected=frame_px[:,1]<top,
                            permitted=aperture,unmarked=np.linalg.norm(offset,axis=1)>1.15,
                            axis=axis,oblique=camera_values(config)[1][0])
    cameras=optics(config)
    healthy_render=render(private/"author_views",obj,cameras)
    # A named, differently pinned unchanged mesh is the ordinary negative. It uses the same license.
    healthy=save(public/"control_h"/"scene.blend")
    set_coords=point-dose[:,None]*axis[:,2]/1000.
    obj.data.vertices.foreach_set("co",np.ascontiguousarray(set_coords,dtype=np.float32).ravel())
    obj.data.update(); bpy.context.view_layer.update()
    changed=get_mesh(obj)
    if not np.array_equal(changed["triangles"],tri):
        raise ValueError("Manufactured deformation changed native faces")
    actual=save(public/"case"/"scene.blend")
    current_view=render(public/"case_views",obj,cameras)
    # Lighting controls preserve healthy geometry. Draw no inference from changed presentation only.
    obj.data.vertices.foreach_set("co",np.ascontiguousarray(point,dtype=np.float32).ravel())
    obj.data.update(); bpy.context.view_layer.update()
    lamp=min((lamp for lamp in scene.objects if lamp.type=="LIGHT"),key=lambda x:(-x.data.energy,x.name))
    power=lamp.data.energy
    lamp.data.energy=power*.67
    light=save(public/"control_l"/"scene.blend")
    light_view=render(public/"lighting_views",obj,cameras)
    for role,record in (("CURRENT",actual),("HEALTHY_CONTROL",healthy),("LIGHT_CONTROL",light)):
        put(public/(role+".json"),{**config,"asset":record,"scope":permit_id})
    put(public/"CURRENT_RENDER.json",current_view)
    return {"scope":permit_id,"current":actual,"held_private":archive_original,"reference_pack":refs_meta,
            "areas":{"editable_points":int(aperture.sum()),"ring_points":int(support.sum()),
                     "ring_sectors":np.bincount(sectors[support],minlength=4).tolist(),"true_points":int((dose>.003).sum()),
                     "in_scope_healthy_points":int((aperture&(dose==0)).sum())},
            "current_render":current_view,"private_healthy_render":healthy_render,"light_render":light_view,
            "light_only_control":{"lamp":lamp.name,"old_watts":power,"new_watts":lamp.data.energy},
            "private_score":pin(private/"SCORE_ONLY.npz"),"private_source_face":damage_face,
            "wall_ns":perf_counter_ns()-before}


if __name__=="__main__":
    path=Path(sys.argv[sys.argv.index("--")+1]); job=read(path)
    if pin(bpy.data.filepath)!=job["source"]:
        raise ValueError("Caller source digest changed")
    put(path.parent/"RESULT.json",stage(job["source"],job,path.parent))
