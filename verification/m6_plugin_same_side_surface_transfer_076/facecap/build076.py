"""Freeze the author neutral and bake one posed skin with bounded private damage."""
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy
from mathutils import Matrix, Vector
import numpy as np

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE))
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_held_out_skin_target_075"/"fixture"))
from inspect075 import add_camera,column,pin,put,read,render,set_render
from intake076 import import_head,points,SHAPE_VALUES

MARKS={"left":{"outer":[247.,369.],"inner":[336.,376.],"lid":[287.,383.],"cheek":[284.,440.]},
       "right":{"outer":[525.,377.],"inner":[438.,379.],"lid":[483.,386.],"cheek":[480.,440.]}}
CHART={"center":[0.,.142],"radii":[.135,.093],"fit_q":[1.13,1.57],"held_q":[1.58,1.84],
       "hard_lid_v":.055,"hard_nasal_u":-.162,"world_per_U":.06,"repeat_u":.00035,"min_dot":.25,
       "landmark_unfitted":"cheek point away from aperture and four canthi",
       "profile_uv":{"horizontal":[.142,-.13,.13],"vertical":[0.,.057,.23],"parallel":[.192,-.108,.108]}}
PRIVATE={"center_uv":[.010,.144],"radii_uv":[.115,.085],"depth_u":.026}


def ray(scene,graph,point,back,reach):
    back=Vector(back)
    return scene.ray_cast(graph,Vector(point)+reach*back,-back,distance=2.*reach)


def native_marks(scene,obj,intake):
    pos=intake["views"]["-Y"]["posed"]
    m=np.asarray(pos["camera"])
    size=pos["size"]
    target=np.asarray(intake["center"])
    graph=bpy.context.evaluated_depsgraph_get()
    rows={}
    for side in ("left","right"):
        rows[side]={}
        for k,px in MARKS[side].items():
            p=target+pos["scale"]*((px[0]/size-.5)*m[:3,0]+(.5-px[1]/size)*m[:3,1])
            found=ray(scene,graph,p,m[:3,2],pos["scale"]*2.)
            if not found[0] or found[4].original!=obj:
                raise ValueError("Frozen visible anatomy doesn't hit the head")
            rows[side][k]={"pixel":px,"native_coordinates":list(found[1]),"polygon":int(found[3]),
                           "normal_dot":float(found[2].dot(Vector(m[:3,2])))}
    marker=lambda side,k:np.asarray(rows[side][k]["native_coordinates"])
    left,right=[(marker(s,"outer")+marker(s,"inner"))/2. for s in ("left","right")]
    rightward=right-left
    rightward/=np.linalg.norm(rightward)
    top=m[:3,1]-m[:3,1].dot(rightward)*rightward
    top/=np.linalg.norm(top)
    back=np.cross(rightward,top)
    basis=np.column_stack((rightward,top,back))
    origin=(marker("left","inner")+marker("right","inner"))/2.
    span=float(np.linalg.norm(marker("right","outer")-marker("left","outer")))
    converted={}
    for s,side in rows.items():
        converted[s]={k:((np.asarray(x["native_coordinates"])-origin)@basis/span).tolist() for k,x in side.items()}
    return rows,converted,basis,origin,span


def assign(obj,coordinates,faces):
    mesh=bpy.data.meshes.new("Baked head surface")
    mesh.from_pydata(coordinates.tolist(),[],faces.tolist())
    mesh.polygons.foreach_set("use_smooth",np.ones(len(faces),dtype=bool))
    mat=bpy.data.materials.new("Neutral review material")
    mat.diffuse_color=(.65,.6,.56,1.)
    mesh.materials.append(mat)
    original=obj.data
    obj.data=mesh
    obj.matrix_world=Matrix.Identity(4)
    obj.name="Registered surface"
    if original.users==0:
        bpy.data.meshes.remove(original)
    for action in list(bpy.data.actions):
        bpy.data.actions.remove(action)
    for key in list(bpy.data.shape_keys):
        if key.users:
            raise ValueError("A shape key survived the pure current bake")
    for other in list(bpy.data.meshes):
        if other!=mesh and not other.users:
            bpy.data.meshes.remove(other)
    for img in list(bpy.data.images):
        if img.name!="Render Result":
            bpy.data.images.remove(img,do_unlink=True)
    bpy.context.view_layer.update()
    mesh.calc_loop_triangles()
    if not np.array_equal(column(mesh.loop_triangles,"vertices",3,np.int32),faces):
        raise ValueError("Native author source row changed")


def install(obj,positions):
    obj.data.vertices.foreach_set("co",np.asarray(positions,dtype=np.float32).ravel())
    obj.data.update()
    bpy.context.view_layer.update()
    return column(obj.data.vertices,"co",3,np.float32).astype(float)


def save(out):
    if bpy.ops.wm.save_as_mainfile(filepath=str(out),check_existing=False,compress=True,copy=True)!={"FINISHED"}:
        raise ValueError("Private current Blender file was not saved")
    return pin(out)


def two_views(scene,obj,sample,axes,faces):
    graph=bpy.context.evaluated_depsgraph_get()
    accepted=np.zeros(len(sample),dtype=bool)
    for i,target in enumerate(sample):
        for axis in axes:
            hit=ray(scene,graph,target,axis,.30)
            if (not hit[0] or hit[4].original!=obj or hit[3]!=faces[i]
                    or hit[2].dot(Vector(axis))<CHART["min_dot"]
                    or np.linalg.norm(np.asarray(hit[1])-target)>CHART["repeat_u"]*CHART["world_per_U"]):
                break
        else:
            accepted[i]=True
    return accepted


def origin_uv(native,lid):
    return np.column_stack((native[:,0]-lid[0],lid[1]-native[:,1]))/CHART["world_per_U"]


def chart_groups(points,faces,lid,scene,obj,axes):
    uv=origin_uv(points,lid)
    q=np.linalg.norm((uv-CHART["center"])/CHART["radii"],axis=1)
    hard=(uv[:,1]<CHART["hard_lid_v"]) | (uv[:,0]<CHART["hard_nasal_u"])
    domains={"fit":(q>=CHART["fit_q"][0])&(q<=CHART["fit_q"][1])&~hard,
             "held":(q>=CHART["held_q"][0])&(q<=CHART["held_q"][1])&~hard,
             "evaluate":(q<=1.)&~hard}
    visible=np.zeros(len(uv),dtype=bool)
    possible=np.logical_or.reduce(list(domains.values()))
    for corner in range(3):
        rows=np.flatnonzero(possible[faces[:,corner]]&~visible[faces[:,corner]])
        source=faces[rows,corner]
        material=.982*points[source]+.018*points[faces[rows]].mean(axis=1)
        valid=two_views(scene,obj,material,axes,rows)
        visible[source[valid]]=True
    return uv,domains,visible


def profile_axes():
    m=CHART["profile_uv"]
    y,left,right=m["horizontal"]
    x,near,far=m["vertical"]
    p,start,stop=m["parallel"]
    return {"horizontal":np.column_stack((np.linspace(left,right,27),np.full(27,y))),
            "vertical":np.column_stack((np.full(19,x),np.linspace(near,far,19))),
            "parallel":np.column_stack((np.linspace(start,stop,23),np.full(23,p)))}


def profiles(scene,obj,axes,origin,mesh,faces):
    graph=bpy.context.evaluated_depsgraph_get()
    results={}
    for name,stations in profile_axes().items():
        refs=[]
        for u,v in stations:
            p=origin+[u*CHART["world_per_U"],-v*CHART["world_per_U"],0.]
            found=ray(scene,graph,p,axes[0],.30)
            row={"uv":[float(u),float(v)],"visible":False}
            if found[0] and found[4].original==obj:
                xyz=np.asarray(found[1])
                source=int(found[3])
                if two_views(scene,obj,xyz[None,:],axes,np.array([source]))[0]:
                    a,b,c=mesh[faces[source]]
                    uvw=np.linalg.lstsq(np.column_stack((b-a,c-a)),xyz-a,rcond=None)[0]
                    row.update(visible=True,source_id=source,world=xyz.tolist(),
                               barycentric=[float(1-uvw.sum()),*uvw.tolist()])
            refs.append(row)
        results[name]=refs
    return results


def ramp_damage(pos,lid):
    uv=origin_uv(pos,lid)
    q=np.linalg.norm((uv-CHART["center"])/CHART["radii"],axis=1)
    r2=np.sum(((uv-PRIVATE["center_uv"])/PRIVATE["radii_uv"])**2,axis=1)
    strength=np.maximum(1.-r2,0.)**3*PRIVATE["depth_u"]*CHART["world_per_U"]
    authorized=(q<=1.)&(uv[:,1]>CHART["hard_lid_v"])&(uv[:,0]>CHART["hard_nasal_u"])
    if np.any((strength>0.)&~authorized):
        raise ValueError("Frozen damage must not cross the lid, nose or outer aperture")
    result=pos.copy()
    result[:,2]-=strength
    return result


def add_occluder(scene,lid):
    center=lid+np.array([.012,-.141,.23])*CHART["world_per_U"]
    quad=np.array([[-.015,-.051,0],[.015,-.051,0],[.015,.051,0],[-.015,.051,0]])
    mesh=bpy.data.meshes.new("Actual foreground")
    mesh.from_pydata((center+quad*CHART["world_per_U"]).tolist(),[],[[0,1,2],[0,2,3]])
    obj=bpy.data.objects.new("Foreground strip",mesh)
    scene.collection.objects.link(obj)
    bpy.context.view_layer.update()
    return obj


def optics(scene,converted):
    scale=CHART["world_per_U"]
    angle=np.deg2rad(26.)
    directions=[np.array([0.,0.,1.]),np.array([np.sin(angle),0.,np.cos(angle)])]
    cameras=[add_camera(scene,"Review "+role,[0.,-.42*scale,0.],axis,(0,1,0),1.83*scale)
             for role,axis in zip(("front","oblique"),directions)]
    for camera in cameras:
        camera.data.clip_start=.002
    configs=[{"world_camera":np.asarray(cam.matrix_world,dtype=float).tolist(),
              "scale":float(cam.data.ortho_scale),"full_resolution":[1440,1440]} for cam in cameras]
    front=configs[0]
    m=np.asarray(front["world_camera"])
    def px(t):
        coordinates=(np.asarray(t)*scale-m[:3,3])@m[:3,:3]
        return (coordinates[:2]*[1440/front["scale"],-1440/front["scale"]]+720.).tolist()
    eyes={f"screen_{side}":[px(converted[side][k]) for k in ("outer","inner")] for side in ("left","right")}
    observation={"object_name":"Registered surface","skin_material_slots":[0],
                 "frame":[scene.frame_current,scene.frame_subframe],"units_m":scene.unit_settings.scale_length,
                 "eyes":eyes,"cameras":dict(zip(("front","oblique"),configs)),"arm":"rules"}
    return directions,cameras,observation


def case(runpath,case,scene,obj,coordinates,faces,history,old_visible,origin,cameras,axes,observation,look):
    runpath.mkdir(parents=True,exist_ok=False)
    actual=install(obj,coordinates)
    blocker=add_occluder(scene,origin) if case=="foreground" else None
    uv,groups,valid=chart_groups(actual,faces,origin,scene,obj,axes)
    matched=valid&old_visible
    sections=profiles(scene,obj,axes,origin,actual,faces)
    scene.display.shading.studio_light=look
    labels=("front","oblique")
    frames={s:render(scene,runpath/(s+".png"),camera) for s,camera in zip(labels,cameras)}
    scene.camera=cameras[0]
    native=runpath/"CURRENT.npz"
    np.savez_compressed(native,world_mm=actual*1000.,faces=faces,
                        current_two_view=valid,old_two_view=old_visible,uv=uv,
                        **{k:v&matched for k,v in groups.items()})
    domain={k:np.flatnonzero(v&matched).tolist() for k,v in groups.items()}
    trusted={"observation":observation,"history":history,
             **domain,"repeat_mm":CHART["repeat_u"]*CHART["world_per_U"]*1000.,"pose_hint":"changed_expression"}
    setting=put(runpath/"REGISTRATION.json",{"same_side_review":trusted,"research_chart":CHART,
                     "case":case,"explicit_scope":"read_only","geometry_units":"artificial scene millimetres, 60 per U"})
    seal=put(runpath/"PACKET.json",{"case":case,"copy":save(runpath/"CURRENT.blend"),
                          "native":pin(native),"registration":setting,"observation":observation,"look":look,
                          "conditional_domains":{key:{"projected_gross":int(groups[key].sum()),
                              "actual_two_view_current":int((valid&groups[key]).sum()),
                              "same_material_old_and_current":len(domain[key])} for key in domain},
                          "frames":frames,"sections":put(runpath/"SECTIONS.json",sections)})
    if blocker:
        mesh=blocker.data
        bpy.data.objects.remove(blocker,do_unlink=True)
        bpy.data.meshes.remove(mesh)
    return seal,actual


def run(path):
    started=perf_counter_ns()
    job=read(path)
    if pin(job["intake"]["path"])!=job["intake"]:
        raise ValueError("Input intake changed")
    intake=read(job["intake"]["path"])
    public=Path(job["public"])
    private=Path(job["private"])
    public.mkdir(parents=True,exist_ok=False)
    private.mkdir(parents=True,exist_ok=False)
    scene,obj,_=import_head(job["source"])
    before=points(obj,{})
    each={key:points(obj,{key:weight}) for key,weight in SHAPE_VALUES.items()}
    healthy=points(obj,SHAPE_VALUES)
    eyes,converted,basis,origin,span=native_marks(scene,obj,intake)
    frozen=put(private/"ANATOMY_AND_DESIGN.json",{"actual_marks":eyes,"normalized_marks":converted,"frame":basis.tolist(),
                        "origin":origin.tolist(),"span_num_native":span,"chart":CHART,"private_damage_plan":PRIVATE,
                        "original":job["original"],"source":job["source"],"parameters":SHAPE_VALUES})
    transformed=lambda mesh: (mesh-origin)@basis*CHART["world_per_U"]/span
    pose=transformed(healthy)
    old=transformed(before)
    faces=column(obj.data.loop_triangles,"vertices",3,np.int32)
    assign(obj,pose,faces)
    scene.unit_settings.scale_length=1.
    set_render(scene,1440)
    axes,cameras,obs=optics(scene,converted)
    lid=np.asarray(converted["right"]["lid"])*CHART["world_per_U"]
    default=scene.display.shading.studio_light
    other=next(x.name for x in bpy.context.preferences.studio_lights if x.type=="STUDIO" and x.name!=default)
    history_dir=public/"historical_neutral"
    history_dir.mkdir()
    actual_old=install(obj,old)
    _,_,old_visible=chart_groups(actual_old,faces,lid,scene,obj,axes)
    historical=history_dir/"WORLD.npz"
    np.savez_compressed(historical,world_mm=actual_old*1000,faces=faces)
    source=pin(historical)
    scene.camera=cameras[0]
    historical_blend=save(history_dir/"HISTORICAL.blend")
    put(history_dir/"SOURCE.json",{"reference":source,"blender":historical_blend,"pose":"author neutral, all 52 weights zero",
                                  "original":job["original"],"decoded_source":job["source"],"bits":"no shape keys or image textures"})
    damaged=ramp_damage(pose,lid)
    refs,states={},{}
    for condition,state,look,root in (("damaged",damaged,default,public),("foreground",damaged,default,public),
                      ("healthy",pose,default,private/"controls_pending"),("different_light",pose,other,private/"controls_pending")):
        refs[condition],states[condition]=case(root/condition,condition,scene,obj,state,faces,source,old_visible,lid,cameras,axes,obs,look)
    true=states["healthy"]
    expected_path=private/"HEALTHY_POSE_TRUTH.npz"
    np.savez_compressed(expected_path,world_mm=true*1000.,faces=faces)
    changed=np.linalg.norm(states["damaged"]-true,axis=1)
    native=put(private/"SEAL.json",{"original":job["original"],"true_healthy_pose":pin(expected_path),
          "anatomy_and_conditions":frozen,"changed_native_rows":int((changed>0).sum()),
          "actual_deepest_u":float(changed.max()/CHART["world_per_U"]),
          "pose_compared_to_neutral_rows":int(np.any(actual_old!=true,axis=1).sum()),
          "original_key_peaks_artificial_mm":{k:float(np.linalg.norm(transformed(v)-old,axis=1).max()*1000.) for k,v in each.items()},
          "cases":refs,"history":source,"wall_ns":perf_counter_ns()-started})
    put(public/"FROZEN_INPUTS.json",{"damaged":refs["damaged"],"foreground":refs["foreground"],"history":source,
                                    "declared_unit_mm_per_U":60.,"pose":"different_expression","read_only":True,
                                    "controls_released_after_affected_seal":True,
                                    "original_SHA":job["original"]["sha256"],"immutable_geometry":job["source"]["sha256"]})


if __name__=="__main__":
    run(Path(sys.argv[sys.argv.index("--")+1]))
