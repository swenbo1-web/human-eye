"""Build an independent Face shading lesion before releasing the coarse observations."""
from hashlib import file_digest
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy
from mathutils import Vector
import numpy as np


HERE = Path(__file__).resolve().parent
PRODUCT = HERE.parents[2] / "human_eye_plugin"
INITIAL = Path("D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071/rank/face_capture_003/FACE_PUBLIC.json")
STUDY = {"asset_family":"Sumner/Popović Face, 018 healthy native scan f01", "target_pixel":[1090,692],
         "search_radius_px":55., "visible_distance_mm":.003, "rotation_deg":32.,
         "max_writable_loops":32,"min_damaged_triangles":8, "no_visible_change_dn":2,
         "min_damage_rgb_pixels_per_view":30,"min_repair_mean_error_fraction":.50,
         "max_outside_dn":2,"max_remaining_angle_deg":.10,
         "frame":"approved 071 orthographic native front, oblique; no base material or camera changes"}


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        return {"path":str(path),"sha256":file_digest(stream,"sha256").hexdigest(),"bytes":path.stat().st_size}


def read(path):
    return json.loads(Path(path).read_bytes())


def put(path, data):
    with Path(path).open("x",encoding="utf-8",newline="\n") as stream:
        json.dump(data,stream,ensure_ascii=False,indent=2,allow_nan=False)
        stream.write("\n")
    return pin(path)


def load_visual() -> object:
    spec = spec_from_file_location("visual072", PRODUCT/"local_refine_visual.py")
    visual = module_from_spec(spec)
    spec.loader.exec_module(visual)
    return visual


def column(rows,name,width,dtype):
    out=np.empty((len(rows),width),dtype=dtype)
    rows.foreach_get(name,out.ravel())
    return out if width>1 else out[:,0]


def normal_encoding(mesh):
    attr = mesh.attributes.get("custom_normal")
    if attr is None:
        return np.empty((0,2),dtype=np.int16)
    prop, = [p for p in ("value","vector") if p in attr.data[0].bl_rna.properties]
    return np.asarray([getattr(data,prop)[:] for data in attr.data],dtype=np.int16)


def get_mesh(obj):
    m = obj.data
    m.calc_loop_triangles()
    mat = np.asarray(obj.matrix_world)
    local = column(m.vertices,"co",3,np.float32)
    return {"local":local,"points":local.astype(float)@mat[:3,:3].T+mat[:3,3],
            "triangles":column(m.loop_triangles,"vertices",3,np.int32),
            "loops":column(m.loop_triangles,"loops",3,np.int32),
            "polygon":column(m.loop_triangles,"polygon_index",1,np.int32),
            "smooth":column(m.polygons,"use_smooth",1,np.bool_),
            "material":column(m.polygons,"material_index",1,np.int32),
            "corners":column(m.loops,"vertex_index",1,np.int32),
            "normal":column(m.corner_normals,"vector",3,np.float32),"encoding":normal_encoding(m),
            "edges":column(m.edges,"vertices",2,np.int32),
            "sharp":column(m.edges,"use_edge_sharp",1,np.bool_),
            **{f"uv_{idx}":column(uv.uv,"vector",2,np.float32) for idx,uv in enumerate(m.uv_layers)}}


def camera_values(config):
    return [(np.array(row["world_camera"],dtype=float),row["scale"],row["full_resolution"][0])
            for role in ("front","oblique") for row in [config["cameras"][role]]]


def pixels(points, camera):
    m,scale,n = camera
    row = (points-m[:3,3])@m[:3,:3]
    return row[...,:2]*[n/scale,-n/scale]+n/2.


def box(ends, n):
    a,b = np.asarray(ends,dtype=float)
    width = abs(a[0]-b[0])
    return [max(0,min(a[0],b[0])-.1*width),max(0,min(a[1],b[1])-.035*width),
            min(n,max(a[0],b[0])+.1*width),min(n,max(a[1],b[1])+.42*width)]


def is_visible(scene,graph,obj,point,polygon,camera):
    m,_,_ = camera
    back=Vector(m[:3,2])
    ok,hit,normal,row,owner,_=scene.ray_cast(graph,Vector(point)+.45*back,-back,distance=.9)
    return (ok and owner.original == obj and int(row)==polygon and normal.dot(back) >= .32
            and (hit-Vector(point)).length*1000. <= STUDY["visible_distance_mm"])


def choose(obj, config, data):
    scene, graph = bpy.context.scene,bpy.context.evaluated_depsgraph_get()
    points,faces,polys,indices = (data[name] for name in ("points","triangles","polygon","loops"))
    cams = camera_values(config)
    region = box(config["eyes"]["screen_right"],cams[0][2])
    projected = pixels(points,cams[0]); px = projected[faces].mean(axis=1)
    d=np.linalg.norm(px-STUDY["target_pixel"],axis=1)
    for row in np.argsort(d,kind="stable"):
        if d[row] > STUDY["search_radius_px"]:
            break
        vertices = faces[row]
        sel = np.flatnonzero(np.isin(data["corners"],vertices))
        incident = np.flatnonzero(np.isin(indices,sel).any(axis=1))
        f2=projected[faces[incident]]
        if not (STUDY["min_damaged_triangles"]<=len(incident) and len(sel)<=STUDY["max_writable_loops"]
                and np.all(f2[:,:,0] > region[0]) and np.all(f2[:,:,0] < region[2])
                and np.all(f2[:,:,1] > max(640.,region[1])) and np.all(f2[:,:,1] < region[3])
                and np.all(data["material"][polys[incident]]==0) and np.all(data["smooth"][polys[incident]])):
            continue
        if all(is_visible(scene,graph,obj,points[faces[t]].mean(axis=0),int(polys[t]),camera)
               for t in incident for camera in cams):
            return int(row), sel, incident
    raise ValueError("No native all-incident two-view Face support inside fixed site search")


def optics(config):
    result = {}
    for role,reading in config["cameras"].items():
        mat = np.asarray(reading["world_camera"])
        pos,back,up = mat[:3,3],mat[:3,2],mat[:3,1]
        result["front" if role=="front" else "target_angle"] = {
            "position":pos.tolist(),"target":(pos-.5*back).tolist(),"back":back.tolist(),
            "up":up.tolist(),"scale":reading["scale"],"crop":None}
    size = config["cameras"]["front"]["full_resolution"][0]
    result["portrait"]=dict(result["front"])
    return {"views":result,"size":size,"coarse_current_scene":True}


def render(folder,obj,cameras,source_geometry="fixture-only"):
    folder.mkdir()
    visual = load_visual()
    source = bpy.context.scene
    before=perf_counter_ns()
    meshes, appearance, _=visual.context(source,obj,source_geometry)
    cameras=visual.validate(cameras)
    views={}
    with visual._studio(cameras,source,meshes) as (studio, camera):
        for role in ("front","target_angle"):
            tick=perf_counter_ns()
            conf = visual._set_camera(studio,camera,cameras["views"][role],cameras["size"])
            temporary=folder/(role+"_raw.png")
            studio.render.filepath=str(temporary)
            bpy.ops.render.render(write_still=True,scene=studio.name)
            path=folder/(("front" if role=="front" else "oblique")+".png")
            visual._without_render_annotations(temporary,path)
            views[role]={"png":pin(path),"camera":conf,"render_ns":perf_counter_ns()-tick}
    put(folder/"RENDER.json",{"views":views,"appearance":appearance,"wall_ns":perf_counter_ns()-before})
    return views


def rotation(current,bias,angles):
    tangent=bias-(current@bias)[:,None]*current
    tangent /= np.linalg.norm(tangent,axis=1,keepdims=True)
    return current*np.cos(angles)[:,None]+tangent*np.sin(angles)[:,None]


def save_source(folder):
    folder.mkdir()
    dest = folder/"scene.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(dest),compress=True)
    return pin(dest)


def build(output):
    public,private=output/"public",output/"private"
    public.mkdir(); private.mkdir()
    config=read(INITIAL)["case_current"]["f01"]
    assert pin(bpy.data.filepath)==config["asset"]
    put(private/"FROZEN.json",{"design":STUDY,"source":config["asset"],"camera_origin":pin(INITIAL)})
    cameras=optics(config)
    obj=bpy.context.scene.objects[config["object_name"]]
    healthy=get_mesh(obj)
    anchor,selected,incident=choose(obj,config,healthy)
    emit={"anchor":anchor,"triangle_faces":incident.tolist(),"loops":selected.tolist(),
          "vertices":healthy["triangles"][anchor].tolist(),"orientations_match_default":healthy["encoding"].size==0,
          "anchor_px":pixels(healthy["points"][healthy["triangles"][anchor]].mean(axis=0),camera_values(config)[0]).tolist(),
          "surrounding_reference":"current mesh native smooth normals with custom rows toggled; healthy data is held back"}
    put(private/"SITE.json",emit)
    np.savez_compressed(private/"healthy.npz",**healthy)
    render(private/"healthy",obj,cameras)
    changed=healthy["normal"].astype(float)
    center = healthy["triangles"][anchor]
    weights={v:w for v,w in zip(center,(1.,.78,.62),strict=True)}
    step=np.array([weights[healthy["corners"][row]] for row in selected])
    world_local=np.asarray(obj.matrix_world)[:3,:3].T@np.asarray([-.32,.91,.25])
    changed[selected]=rotation(changed[selected],world_local,np.radians(STUDY["rotation_deg"]*step))
    obj.data.normals_split_custom_set(changed.tolist())
    obj.data.update(); bpy.context.view_layer.update()
    damaged=get_mesh(obj)
    native_equal={key:np.array_equal(healthy[key],damaged[key]) for key in healthy if key not in {"normal","encoding"}}
    if not all(native_equal.values()):
        raise RuntimeError(f"The isolated fixture modified non-normal rows: {native_equal}")
    np.savez_compressed(private/"damaged.npz",**damaged)
    current=save_source(public/"current")
    visible=render(public/"same_frame",obj,cameras)
    # Independent repeated raster from the frozen current disk source.
    bpy.ops.wm.open_mainfile(filepath=current["path"],load_ui=False)
    obj=bpy.context.scene.objects[config["object_name"]]
    repeated=render(public/"repeat",obj,cameras)
    obj.data.attributes.remove(obj.data.attributes["custom_normal"])
    obj.data.update(); bpy.context.view_layer.update()
    neutral=render(public/"normal_bypass",obj,cameras)
    bpy.ops.wm.open_mainfile(filepath=current["path"],load_ui=False)
    obj=bpy.context.scene.objects[config["object_name"]]
    scene=bpy.context.scene
    show=sorted((light for light in scene.objects if light.type=="LIGHT"),key=lambda l:-l.data.energy)[0]
    torch={"light":show.name,"original_watts":show.data.energy,"changed_watts":show.data.energy*.6}
    show.data.energy=torch["changed_watts"]
    lighting_asset=save_source(public/"light_only_scene")
    lighting=render(public/"light_change",obj,cameras)
    put(public/"APPROVED.json",{**config,"asset":current})
    put(public/"LIGHT_APPROVED.json",{**config,"asset":lighting_asset})
    put(public/"IMAGE_SOURCES.json",{"current":current,"cameras":config["cameras"],"eyes":config["eyes"],
           "front":visible["front"]["png"],"oblique":visible["target_angle"]["png"],
           "repeat":repeated["front"]["png"],"normal_only":neutral["front"]["png"],"light_only":lighting["front"]["png"],
           "families":"independent Sumner/Popović Face", "cause_preserved":torch})
    put(private/"PROVENANCE.json",{"only_geometry_arrays_checked":native_equal,"original":pin(config["asset"]["path"]),
        "qualifying_candidate_was_selected_before_any_rank":True,"primary_authorized_layer":"custom normals only"})


if __name__ == "__main__":
    build(Path(sys.argv[sys.argv.index("--")+1]))
