"""Freeze anatomy, build private controls, and publish current-only Blender packets."""
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy
from mathutils import Matrix, Vector
import numpy as np

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from inspect075 import add_camera, column, import_scan, pin, put, read, render, set_render

# Only pixels on anatomical boundaries. Center readings remain private.
LANDMARKS={
    "artec":{"intake_view":"+Z",
             "left":{"outer":[158.,279.],"inner":[227.,282.],"lid":[193.,294.],"cheek":[182.,328.]},
             "right":{"outer":[354.,287.],"inner":[278.,284.],"lid":[317.,298.],"cheek":[335.,343.]}},
    "lee_perry_smith":{"intake_view":"-Y",
             "left":{"outer":[252.,210.],"inner":[289.,207.],"lid":[273.,216.],"cheek":[265.,255.]},
             "right":{"outer":[370.,211.],"inner":[335.,208.],"lid":[354.,217.],"cheek":[359.,255.]}}}
STUDY={"direction":"+normalized front outward",
       "aperture":{"center_uv":[0.,.190],"radii_uv":[.135,.105]},
       "fit_q":[1.12,1.58],"validation_q":[1.59,1.82],"hard_lid_under_v":.052,
       "min_nasal_u":-.205,"pitch_u":.0125,"repeat_u":.00035,"oblique_deg":30.,"front_min_dot":.25,
       "depth_variant_offsets_and_degrees":[[0.,0.,0.],[-.0125,-.009,-2.],[.0125,.009,2.],
                                              [-.0125,.009,2.],[.0125,-.009,-2.]],
       "face_position_bound_xyz":[[-.14,.14],[.075,.31]],"scene_units_per_U":.06,
       "permissions":"research geometry inside proven same-layer target only; marked natural boundary, nasal and other surfaces fixed"}
PRIVATE_CONTROLS={
    "narrow":{"center_uv":[.010,.192],"radii_uv":[.064,.045],"height_u":.016},
    "wide":{"center_uv":[.010,.192],"radii_uv":[.104,.075],"height_u":.020},
    "foreground":{"center_uv":[-.016,.169],"size_uv":[.018,.093],"ahead_u":.255},
}


def first(scene,point,axis,distance):
    back=Vector(axis)
    return scene.ray_cast(bpy.context.evaluated_depsgraph_get(),Vector(point)+distance*back,-back,distance=2*distance)


def norm(x):
    return np.asarray(x,dtype=float)/np.linalg.norm(x)


def mark_landmarks(scene,obj,intake,kind):
    cfg=LANDMARKS[kind]
    frame=intake["views"][cfg["intake_view"]]
    m=np.asarray(frame["camera"])
    back=m[:3,2]
    c=np.asarray(intake["center"])
    landmarks={}
    for side in ("left","right"):
        landmarks[side]={}
        for label,px in cfg[side].items():
            point=c+(px[0]/frame["size"]-.5)*frame["scale"]*m[:3,0]+(.5-px[1]/frame["size"])*frame["scale"]*m[:3,1]
            hit=first(scene,point,back,frame["scale"]*2.)
            if not hit[0] or hit[4].original!=obj:
                raise ValueError("Frozen anatomical boundary point missed its source")
            landmarks[side][label]={"px":px,"world":list(hit[1]),"source_polygon":int(hit[3]),"facing":float(hit[2].dot(Vector(back)))}
    raw=lambda side,key: np.asarray(landmarks[side][key]["world"])
    left=(raw("left","inner")+raw("left","outer"))/2.
    right=(raw("right","inner")+raw("right","outer"))/2.
    right_dir=norm(right-left)
    up=norm(m[:3,1]-right_dir*right_dir.dot(m[:3,1]))
    front=norm(np.cross(right_dir,up))
    if front.dot(back)<.7:
        raise ValueError("Anatomical frame unstable or reversed")
    origin=(raw("left","inner")+raw("right","inner"))/2.
    span=float(np.linalg.norm(raw("left","outer")-raw("right","outer")))
    native_to_normalized=np.column_stack((right_dir,up,front))/span
    for side in landmarks:
        for row in landmarks[side].values():
            row["normalized_world"]=( (np.asarray(row["world"])-origin)@native_to_normalized ).tolist()
    return {"marks":landmarks,"units":"U = 3-D separation of subject's two outer canthi",
            "native_per_U":span,"origin_native":origin.tolist(),"native_to_normalized":native_to_normalized.tolist(),
            "depth_axis_world":[0.,0.,1.],"world_artificial_Blend_units_per_U":STUDY["scene_units_per_U"],
            "target":"screen_right eye under frontal anatomy reorientation",
            "axis_convention":"per eye +u outward from mid-face, +v toward cheek from lower-lid center, +depth toward camera"}


def grid():
    xs=np.arange(-20,21)*STUDY["pitch_u"]
    ys=np.arange(2,32)*STUDY["pitch_u"]
    gx,gy=np.meshgrid(xs,ys)
    uv=np.column_stack((gx.ravel(),gy.ravel()))
    center,radii=(STUDY["aperture"][k] for k in ("center_uv","radii_uv"))
    q=np.linalg.norm((uv-center)/radii,axis=1)
    hard=(uv[:,1]<STUDY["hard_lid_under_v"])|(uv[:,0]<STUDY["min_nasal_u"])
    fit=(q>=STUDY["fit_q"][0])&(q<=STUDY["fit_q"][1])&~hard
    check=(q>=STUDY["validation_q"][0])&(q<=STUDY["validation_q"][1])&~hard
    horizontal=(q<=1.) & (np.abs(uv[:,1]-.1875)<1e-8)
    vertical=(q<=1.) & (np.abs(uv[:,0])<1e-8)
    parallel=(q<=1.) & (np.abs(uv[:,1]-.25)<1e-8)
    return {"uv":uv,"target":q<=1,"fit_ring":fit,"validation_ring":check,"hard_protection":hard,
            "line_h":horizontal,"line_v":vertical,"line_p":parallel,"raster_shape":np.array(gx.shape)}


def compatible_scene(scene,obj,points,faces):
    active=bpy.context.view_layer.objects.active
    data=obj.data
    mesh=bpy.data.meshes.new("Registered geometry")
    mesh.from_pydata(points.tolist(),[],faces.tolist())
    mesh.materials.append(bpy.data.materials.new("Skin geometry"))
    mesh.polygons.foreach_set("use_smooth",np.ones(len(faces),dtype=bool))
    obj.data=mesh
    obj.parent=None
    obj.animation_data_clear()
    obj.matrix_world=Matrix.Identity(4)
    obj.name="Registered surface"
    if data.users==0:
        bpy.data.meshes.remove(data)
    # Only one visible scan object and its ordinary rendering cameras. No intact proxy.
    for image in list(bpy.data.images):
        if image.name!="Render Result":
            bpy.data.images.remove(image,do_unlink=True)
    bpy.context.view_layer.objects.active=active or obj
    scene.unit_settings.system="NONE"
    bpy.context.view_layer.update()
    actual=column(mesh.vertices,"co",3,np.float32).astype(float)
    mesh.calc_loop_triangles()
    observed=column(mesh.loop_triangles,"vertices",3,np.int32)
    if not np.array_equal(observed,faces):
        raise ValueError("Re-export changed source triangle rows")
    return actual


def lens(scene,positions,marks):
    scale=STUDY["scene_units_per_U"]
    region_center=np.array([0,-.43,0.])
    pitch=np.deg2rad(STUDY["oblique_deg"])
    directions={"front":(0.,0.,1.),"right":(np.sin(pitch),0.,np.cos(pitch)),"left":(-np.sin(pitch),0.,np.cos(pitch))}
    cameras={name:add_camera(scene,"View "+name,region_center*scale,axis,(0,1,0),scale*1.74)
             for name,axis in directions.items()}
    return directions,cameras


def local_origins(marks):
    return {s:np.asarray(marks["marks"][s]["lid"]["normalized_world"]) for s in ("right","left")}


def registered_chart(obj,anatomy,cameras,origins,frame):
    scale=STUDY["scene_units_per_U"]
    camera_fields={k:{"world_camera":np.asarray(cam.matrix_world,dtype=float).tolist(),
                      "scale":float(cam.data.ortho_scale),"full_resolution":[1440,1440]} for k,cam in cameras.items()}
    front=camera_fields["front"]
    matrix=np.asarray(front["world_camera"])
    pitch=scale/front["scale"]*1440
    def point_px(point):
        p=(np.asarray(point)*scale-matrix[:3,3])@matrix[:3,:3]
        return (p[:2]*[1440/front["scale"],-1440/front["scale"]]+720.).tolist()
    def gaze(side,variant):
        du,dv,degrees=variant
        radians=np.deg2rad(degrees)
        c,s=np.cos(radians),np.sin(radians)
        origin_uv=np.array([du+.19*s,dv+.19*(1-c)])
        point=origins[side]+[origin_uv[0]*(1 if side=="right" else -1),-origin_uv[1],0]
        sign=1 if side=="right" else -1
        return {"origin_px":point_px(point),"u_px":[float(sign*pitch*c),float(pitch*s)],
                "v_px":[float(-sign*pitch*s),float(pitch*c)]}
    eyes={f"screen_{side}":[point_px(anatomy["marks"][side][k]["normalized_world"]) for k in ("outer","inner")]
          for side in ("right","left")}
    return {"observation":{"object_name":obj.name,"skin_material_slots":[0],"frame":frame,"units_m":1.,
                           "eyes":eyes,"cameras":{"front":front,"oblique":camera_fields["right"]},"arm":"rules"},
            "chart":{"target":gaze("right",[0,0,0]),"peers":[gaze("left",r) for r in STUDY["depth_variant_offsets_and_degrees"]],
                     "span_world":scale,"repeat_u":STUDY["repeat_u"],
                     "peer_oblique":camera_fields["left"]},"units_are_artificial":True,
            "target_area_bound_uv":STUDY["face_position_bound_xyz"],"target_source_pose":frame}


def cast(scene,obj,uv,side,origins,directions,actual,faces):
    scale=STUDY["scene_units_per_U"]
    o=origins[side]
    base=np.column_stack((o[0]+uv[:,0]*(1. if side=="right" else -1.),
                          o[1]-uv[:,1],np.full(len(uv),o[2])))
    depth=np.full(len(base),np.nan); source_rows=np.full(len(base),-1,dtype=np.int32)
    points=np.full((len(base),3),np.nan); barycentric=np.full((len(base),3),np.nan)
    facing=np.full((len(base),2),np.nan); uncertainty=np.full(len(base),np.nan)
    front_only=np.full(len(base),-1,dtype=np.int32)
    missing={}
    for i,p in enumerate(base):
        front_hit=first(scene,p*scale,directions["front"],.28)
        if not front_hit[0]:
            missing[i]="no_front"; continue
        if front_hit[4].original!=obj:
            missing[i]="front_other_surface"; continue
        native=int(front_hit[3]); front_only[i]=native
        other=first(scene,np.asarray(front_hit[1]),directions[side],.28)
        if not other[0] or other[4].original!=obj:
            missing[i]="other_view_other_surface"; continue
        if native!=other[3]:
            missing[i]="other_view_source_face_differs"; continue
        witness=np.asarray(front_hit[1])
        epsilon=np.linalg.norm(witness-np.asarray(other[1]))/scale
        cosines=[front_hit[2].dot(Vector(directions["front"])),other[2].dot(Vector(directions[side]))]
        if min(cosines)<STUDY["front_min_dot"] or epsilon>STUDY["repeat_u"]:
            missing[i]="source_facing_or_reprojection_unknown"; continue
        a,b,c=actual[faces[native]]
        design=np.column_stack((b-a,c-a))
        weight=np.linalg.lstsq(design,witness-a,rcond=None)[0]
        weights=np.array([1-weight.sum(), *weight])
        if min(weights)<-.0002 or np.linalg.norm(a+design@weight-witness)/scale>STUDY["repeat_u"]:
            missing[i]="barycentric_unknown"; continue
        depth[i]=witness[2]/scale
        source_rows[i]=native
        points[i]=witness/scale
        barycentric[i]=weights
        facing[i]=cosines
        uncertainty[i]=epsilon
    return {"depth":depth,"source":source_rows,"points":points,"barycentric":barycentric,"normal_dots":facing,
            "repeat_errors":uncertainty,"front_only_triangles":front_only,"missing":missing}


def opacity_blocker(scene,origins):
    cfg=PRIVATE_CONTROLS["foreground"]
    center=origins["right"]+np.array([cfg["center_uv"][0],-cfg["center_uv"][1],cfg["ahead_u"]])
    w,h=np.asarray(cfg["size_uv"])*.5
    coords=(center+np.array([[-w,-h,0.],[w,-h,0.],[w,h,0.],[-w,h,0.]]))*STUDY["scene_units_per_U"]
    mesh=bpy.data.meshes.new("Near plane")
    mesh.from_pydata(coords.tolist(),[],[[0,1,2],[0,2,3]])
    obj=bpy.data.objects.new("Foreground object",mesh)
    scene.collection.objects.link(obj)
    return obj


def install_positions(obj,positions):
    obj.data.vertices.foreach_set("co",np.asarray(positions,dtype=np.float32).ravel())
    obj.data.update()
    bpy.context.view_layer.update()
    return column(obj.data.vertices,"co",3,np.float32).astype(float)


def save_copy(out):
    if bpy.ops.wm.save_as_mainfile(filepath=str(out),check_existing=False,compress=True,copy=True)!={"FINISHED"}:
        raise ValueError("Failed ordinary-compatible pure current fixture save")
    return pin(out)


def current_packet(out,case,obj,healthy,faces,anatomy,origins,directions,cameras,expected_matrix,shade):
    out.mkdir(parents=True,exist_ok=False)
    scene=bpy.context.scene
    scale=STUDY["scene_units_per_U"]
    normalized=healthy/scale
    position=healthy.copy()
    control=PRIVATE_CONTROLS.get(case)
    if case in ("narrow","wide","foreground"):
        dent=PRIVATE_CONTROLS["wide"] if case=="foreground" else control
        u=normalized[:,0]-origins["right"][0]
        v=origins["right"][1]-normalized[:,1]
        rad=np.sum(((np.column_stack((u,v))-dent["center_uv"])/dent["radii_uv"])**2,axis=1)
        change=np.maximum(1-rad,0.)**3*dent["height_u"]
        position[:,2]-=change*scale
    actual=install_positions(obj,position)
    blocker=opacity_blocker(scene,origins) if case=="foreground" else None
    bpy.context.view_layer.update()
    scene.display.shading.studio_light=shade[case]
    detail=grid()
    uv=detail["uv"]
    current=cast(scene,obj,uv,"right",origins,directions,actual,faces)
    variants=[]
    peer_rows=[]
    for dx,dy,angle in STUDY["depth_variant_offsets_and_degrees"]:
        trig=np.deg2rad(angle)
        centered=uv-np.array([0.,.19])
        back=centered@np.array([[np.cos(trig),np.sin(trig)],[-np.sin(trig),np.cos(trig)]])+[dx,.19+dy]
        peer=cast(scene,obj,back,"left",origins,directions,actual,faces)
        variants.append(peer["depth"])
        peer_rows.append(peer["source"])
    variants=np.asarray(variants)
    areas=np.zeros(len(uv),dtype=np.float64)
    visible=current["source"]>=0
    areas[visible]=STUDY["pitch_u"]**2/current["normal_dots"][visible,0]
    protected=detail["hard_protection"]
    visible_positions=current["points"]
    valid=visible & np.isfinite(visible_positions).all(axis=1)
    destination=out/"CURRENT.npz"
    np.savez_compressed(destination,**detail,current=current["depth"],peer=variants[0],
                        peer_variants=variants,valid=valid,peer_valid=np.isfinite(variants).all(axis=0),
                        areas=areas,source_ids=current["source"],barycentric=current["barycentric"],
                        visibility_repeat_u=current["repeat_errors"],current_points=visible_positions,
                        peer_source_ids=np.asarray(peer_rows),current_mesh_xyz=actual,current_faces=faces,
                        fixed_world_frame=expected_matrix)
    views={name:render(scene,out/(name+".png"),camera) for name,camera in cameras.items()}
    scene.camera=cameras["front"]
    saved=save_copy(out/"CURRENT.blend")
    registration=put(out/"REGISTRATION.json",registered_chart(obj,anatomy,cameras,origins,expected_matrix))
    report={"study":STUDY,"subject":obj.name,"scan":anatomy["source"],"copy":saved,"same_pose":list(expected_matrix),
            "depth_frame":"fixed normalized Blender world +Z, left and right use same depth datum",
            "native_positions":len(actual),"native_triangles":len(faces),"nominal_spacing_u":STUDY["pitch_u"],
            "resolution":"no interpolation into rows of unknown first-layer or into synthetic native anchors",
            "repeat_u":STUDY["repeat_u"],"real_arrays":pin(destination),"pictures":views,
            "probe_missing":current["missing"],"bounds_uv":STUDY["face_position_bound_xyz"],"registration":registration,
            "support":{name:{"n":int(mask.sum()),"n_first_layer":int((mask&valid).sum()),
                              "n_paired":int((mask&valid&np.isfinite(variants).all(axis=0)).sum()),
                              "n_independent_rows":int(np.unique(current["source"][mask&valid]).size)}
                       for name,mask in detail.items() if name in ("target","fit_ring","validation_ring","line_h","line_v","line_p")},
            "hard_protected_sites":int(protected.sum()),"case_role":case,"approval_status":"read_only_pending_native_write_authority"}
    result=put(out/"PACKET.json",report)
    if blocker is not None:
        m=blocker.data
        bpy.data.objects.remove(blocker,do_unlink=True)
        bpy.data.meshes.remove(m)
    return result,actual


def stage(job):
    begin=perf_counter_ns()
    root=Path(job["release"])
    root.mkdir(exist_ok=False,parents=True)
    stage_private=Path(job["scoring_pending"])
    stage_private.mkdir(exist_ok=False,parents=True)
    intake=read(job["intake"]["path"])
    if pin(job["intake"]["path"])!=job["intake"] or pin(job["source"]["path"])!=job["source"]:
        raise ValueError("Intake or source was not fixed")
    obj,original,faces,topology=import_scan(job["source"],job["kind"])
    scene=bpy.context.scene
    anatomy=mark_landmarks(scene,obj,intake,job["kind"])
    anatomy.update(source=job["source"],camera_landmark_intake=job["intake"])
    put(stage_private/"ANATOMY_FROZEN.json",anatomy)
    put(stage_private/"PRIVATE_CONDITION_FREEZE.json",{"controls":PRIVATE_CONTROLS,"study":STUDY,"source":job["source"],
        "matching":{"same_source_topology":True,"current_payload_excludes_intake_mesh_or_truth_per_case":True}})
    position=(original-anatomy["origin_native"])@np.asarray(anatomy["native_to_normalized"])*STUDY["scene_units_per_U"]
    healthy=compatible_scene(scene,obj,position,faces)
    set_render(scene,1440)
    origins=local_origins(anatomy)
    directions,cameras=lens(scene,healthy,anatomy["marks"])
    studios=[x.name for x in bpy.context.preferences.studio_lights if x.type=="STUDIO"]
    shade={k:scene.display.shading.studio_light for k in ("narrow","wide","foreground","healthy","different_light")}
    shade["different_light"]=next(s for s in studios if s!=shade["wide"])
    changed={}
    refs={}
    for case in ("narrow","wide","foreground","healthy","different_light"):
        dst=root if case in ("narrow","wide","foreground") else stage_private/"CONTROLS_PENDING"
        dst.mkdir(exist_ok=True)
        refs[case],actual=current_packet(dst/case,case,obj,healthy,faces,anatomy,origins,directions,cameras,[scene.frame_current,scene.frame_subframe],shade)
        changed[case]=int(np.any(actual!=healthy,axis=1).sum())
    actual=install_positions(obj,healthy)
    truth=cast(scene,obj,grid()["uv"],"right",origins,directions,actual,faces)
    healthy_out=stage_private/"INDEPENDENT_TRUTH.npz"
    np.savez_compressed(healthy_out,healthy_depth=truth["depth"],healthy_points=truth["points"],
                        healthy_face_ids=truth["source"],healthy_mesh_xyz=healthy,source_faces=faces)
    put(stage_private/"SEAL.json",{"raw_healthy":pin(healthy_out),"public_cases":{k:v for k,v in refs.items() if k in ("narrow","wide","foreground")},
        "private_controls_pending":{k:v for k,v in refs.items() if k not in ("narrow","wide","foreground")},
        "changed_native_positions":changed,"lighting":shade,"wall_ns":perf_counter_ns()-begin})
    put(root/"BLIND_INPUTS.json",{"cases":{k:v for k,v in refs.items() if k in ("narrow","wide","foreground")},
        "source":job["source"],"units":anatomy["units"],"study":STUDY,
        "attribution":job["attribution"],"actual_pose":[scene.frame_current,scene.frame_subframe],
        "accepted_source_right_left_extent":anatomy["native_per_U"],"normal_current_controls_released_after_affected_predictions":True})


if __name__=="__main__":
    stage(read(Path(sys.argv[sys.argv.index("--")+1])))
