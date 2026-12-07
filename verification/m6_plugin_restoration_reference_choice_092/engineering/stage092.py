"""Stage only public 075 input and initial native geometry for 092."""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from time import perf_counter_ns

import numpy as np


HERE = Path(__file__).resolve().parent
VERIFY = HERE.parents[1]
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092")
PAST = ROOT.with_name("M6-PLUGIN-HELD-OUT-SKIN-TARGET-075")
FIXTURE = ROOT / "fixture"
INDEX = ROOT / "engineering_inputs/LEE_READY.json"
PLAN = "4aee0690dec6d4e556e60c3877f4a20f82ab1271"
CASEBOOK = "verification/m6_restoration_reference_choice_092/CASEBOOK.json"
BOOK_SHA = "0cd13de7db47c9ef7a2fc60b5dac5fede14d42b4be04b3bca4b68ea21aa9ccee"
A = "aaa07d3dc734b15d62c7b54e36535ebbd838224f"
PRODUCT = ROOT / "product_091_A/PRODUCT.json"
sys.path.insert(0, str(VERIFY/"m6_plugin_model_guided_reference_077"))
from render077 import BLENDER, ORIGIN, _modules, load as read, receipt as pin, write


def put(path, data):
    write(path, data)
    return pin(path)


def ensure(test, message):
    if not test:
        raise ValueError(message)


def exact(record):
    path = Path(record["path"])
    actual = pin(path)
    ensure(all(actual[k] == record[k] for k in ("sha256", "bytes")), path)
    return path


def copy(record, dest):
    with exact(record).open("rb") as src, dest.open("xb") as out:
        shutil.copyfileobj(src, out)
    result = pin(dest)
    ensure(result["sha256"] == record["sha256"], dest)
    return result


def _view(packet, name):
    view = packet["pictures"][name]
    return {"world_camera": view["camera"], "scale": view["scale"],
            "full_resolution":[1440,1440], "crop":None}


def native(job):
    import bpy

    engine, visual, coarse = _modules()
    from mathutils import Vector
    configs = read(job)
    sources, arrays, photos, optics, visible, picked, drawer = {}, {}, {}, {}, {}, {}, {}
    for role, config in configs["files"].items():
        scene_file = exact(config["source"])
        ensure(bpy.ops.wm.open_mainfile(filepath=str(scene_file), load_ui=False, use_scripts=False) == {"FINISHED"},
               scene_file)
        scene = bpy.context.scene
        obs = config["registration"]["observation"]
        obj = scene.objects[obs["object_name"]]
        bpy.context.view_layer.update()
        mesh = engine.mesh_read(obj)
        graph = bpy.context.evaluated_depsgraph_get()
        slots = engine.coordinates(obj.evaluated_get(graph).data.polygons, "material_index", 1, np.int32)
        drawing = scene.display.shading
        drawer[role] = {"engine":scene.render.engine,"display_light":drawing.light,
            "studio_light":drawing.studio_light,"studio_rotate":drawing.studiolight_rotate_z,
            "surface_material_slots":[m.name for m in obj.data.materials],
            "display_rgba":[list(m.diffuse_color) for m in obj.data.materials],
            "normal_sha256": sha256(engine.coordinates(obj.evaluated_get(graph).data.corner_normals, "vector", 3,
                                                        np.float32).tobytes()).hexdigest(),
            "frame": [scene.frame_current, scene.frame_subframe]}
        with np.load(exact(config["arrays"]), allow_pickle=False) as old:
            ensure(np.array_equal(old["current_mesh_xyz"],mesh.world) and
                   np.array_equal(old["current_faces"],mesh.faces), "Archived native arrays differ from real Blender")
        dest = scene_file.parent/"NATIVE.npz"
        np.savez_compressed(dest,world=mesh.world,triangles=mesh.faces,polygons=mesh.polygons,
                            triangle_loops=mesh.loops,material_slots=slots[mesh.polygons])
        arrays[role] = pin(dest)
        frame_views = {"front": _view(config["packet"],"front"),
                       "oblique":{**obs["cameras"]["oblique"],"crop":None},
                       "left_near": {**config["registration"]["chart"]["peer_oblique"],"crop":None}}
        actual_names = {view: next(key for key in ("front","left","right") if np.allclose(
                        frame["world_camera"],_view(config["packet"],key)["world_camera"],rtol=0.,atol=3e-6))
                        for view,frame in frame_views.items()}
        optics[role] = actual_names
        geometry = mesh.geometry()
        views = {}
        for name, frame in frame_views.items():
            image = config["photos"][actual_names[name]]
            identity = json.dumps([config["source"]["sha256"],geometry,name,frame,image["sha256"]],
                                  sort_keys=True,separators=(",",":")).encode()
            views[name] = {**frame,"file":image,"image_ref":"reference-image:"+sha256(identity).hexdigest(),
                           "coordinates":ORIGIN}
        meshes, appearance, _stamp = visual.context(scene,obj,geometry)
        sources[role] = {"source":config["source"],"object_name":obj.name,
            "frame":drawer[role]["frame"],"units_m":obs["units_m"],"origin":config["description"],
            "geometry_sha256":geometry,"appearance_sha256":appearance,"native":arrays[role],
            "independent_native":config["arrays"],"same_native_coordinates_and_faces":True,
            "rendered_meshes":[item.name for item in meshes],"skin_material_slots":obs["skin_material_slots"],
            "views":views,"render_native_digest_unchanged":mesh.geometry()==geometry}
        front, oblique = [coarse.Camera(frame_views[name]) for name in ("front","oblique")]
        chart = config["registration"]["chart"]["target"]
        origin = np.asarray(chart["origin_px"])
        basis = np.asarray([chart["u_px"],chart["v_px"]])
        center_pixel = np.asarray([0.,.1875])@basis+origin
        observations = front.pixels(mesh.world)
        uv = (observations-origin)@np.linalg.inv(basis)
        study = config["packet"]["study"]
        q = np.linalg.norm((uv-study["aperture"]["center_uv"])/study["aperture"]["radii_uv"],axis=1)
        public = (uv[:,1]>=study["hard_lid_under_v"]) & (uv[:,0]>=study["min_nasal_u"])
        bounded = np.all((uv>=np.asarray(study["face_position_bound_xyz"])[:,0]) &
                         (uv<=np.asarray(study["face_position_bound_xyz"])[:,1]),axis=1)
        fit = public & (q>=study["fit_q"][0]) & (q<=study["fit_q"][1])
        held = public & (q>=study["validation_q"][0]) & (q<=study["validation_q"][1])
        edit = bounded & public & (q<=1.)
        witnesses = np.zeros(len(mesh.points),bool)
        for i in np.flatnonzero(edit | fit | held):
            p = mesh.world[i]
            valid = True
            for camera in (front,oblique):
                hit, at, normal, poly, owner, _ = camera.ray(scene,graph,camera.pixels(p))
                valid = (hit and owner.original==obj and slots[poly] in obs["skin_material_slots"]
                         and i in obj.data.polygons[int(poly)].vertices and np.asarray(normal)@camera.back>.20
                         and np.linalg.norm(np.asarray(at)-p)*1000.<.008)
                if not valid:
                    break
            witnesses[i] = valid
        hit, at, norm, polygon, owner, _ = front.ray(scene,graph,center_pixel)
        ensure(hit and owner.original==obj, "Public chart center did not hit the registered skin")
        face, bary = coarse._triangle(np.asarray(at),np.flatnonzero(mesh.polygons==polygon),
                                      {"world":mesh.world,"triangles":mesh.faces},8e-6)
        paired,reason,pixel = coarse._other_view(obj,scene,graph,oblique,np.asarray(at),int(polygon),8e-6)
        picked[role]={"face":face,"barycentric":list(bary),"world":list(at),"two_view":paired,"unknown":reason,
                      "pixel":center_pixel.tolist(),"oblique_pixel":pixel,"slot":int(slots[polygon]),
                      "vertices":mesh.faces[face].tolist()}
        visible[role] = {kind:np.flatnonzero(mask&witnesses).tolist() for kind,mask in
                         (("requested_licensed",edit),("fit",fit),("held",held))}
        photos[role] = {name:frame["file"] for name,frame in views.items()}
    current, donor = picked["a"], picked["b"]
    same = bool(current["face"]==donor["face"] and current["slot"]==donor["slot"]
            and current["vertices"]==donor["vertices"] and current["two_view"] and donor["two_view"]
            and np.max(np.abs(np.asarray(current["barycentric"])-donor["barycentric"]))<.002)
    licensed, fit, held = [sorted(set(visible["a"][kind])&set(visible["b"][kind])) for kind in
                           ("requested_licensed","fit","held")]
    eligible = same and all(v in licensed for v in current["vertices"]) and len(fit)>=12 and len(held)>=8
    registration = configs["files"]["a"]["registration"]
    study = configs["files"]["a"]["packet"]["study"]
    obs = registration["observation"]
    archive_path = FIXTURE/"b/HISTORY_WORLD.npz"
    with np.load(arrays["b"]["path"],allow_pickle=False) as older:
        np.savez_compressed(archive_path,world_mm=older["world"]*1000.,faces=older["triangles"])
    chart = registration["chart"]["target"]
    px = np.asarray(current["pixel"])
    box = [int(px[0]-65),int(px[1]-55),int(px[0]+66),int(px[1]+56)]
    permit = {"observation":obs,"box":box,"side":"screen_right","method":"same_side_continuous",
              "direction":[row[2] for row in obs["cameras"]["front"]["world_camera"][:3]],"licensed":licensed,
              "support":fit,"upper_lid_y":int(chart["origin_px"][1]+study["hard_lid_under_v"]*chart["v_px"][1]),
              "radius_mm":8.1,"aperture_mm":8.1,"ring_mm":[9.072,12.798],"total_mm":16.,"peak_mm":.60,
              "references":[{"name":"Registered same-side scan",**pin(archive_path)}],
              "same_side_history":{"held":held,"repeat_mm":study["repeat_u"]*60.,
                                   "historical_blend_sha256":sources["b"]["source"]["sha256"]}}
    archive=pin(archive_path)
    galleries={}
    for label,roles in {"same_side":{"current":"a","historical":"b"},
                        "opposite":{"current":"a"},"light":{"current":"c","historical":"b"}}.items():
        galleries[label] = put(FIXTURE/f"{label}_GALLERY.json",{"cases":{"artec":{"sources":{
            name:sources[role] for name,role in roles.items()}}}})
    put(INDEX,{"galleries":galleries,"sources":sources,"points":picked,"optics_source_roles":optics,
               "native_display":drawer,"public_registration":registration,"eligible_for_configured_write_trial":eligible,
               "public_permit":permit,"history_solver":archive,
               "licensing_method":"Public current chart first-layer licensed vertices observed at exact projections in both registered views in both sources. Disjoint public fit/held line-independent annuli. Dose caps reused from 076 (scene millimetres). No private scoring arrays or health difference masks."})


def prepare():
    from tempfile import TemporaryDirectory

    sys.path.insert(0,str(VERIFY/"m6_plugin_eye_surface_reconstruction_066"))
    from run066 import export_product
    if not PRODUCT.is_file():
        export_product(A, PRODUCT.parent)
    ensure(read(PRODUCT)["product"]["commit"]==A,"Product A has changed")
    ROOT.mkdir(parents=True,exist_ok=True)
    INDEX.parent.mkdir(exist_ok=True)
    data = subprocess.check_output(["git","show",f"{PLAN}:{CASEBOOK}"],cwd=VERIFY.parent)
    ensure(sha256(data).hexdigest()==BOOK_SHA,"Frozen case book digest")
    book = json.loads(data)
    configs={}
    for identifier,role,desc in (("a","damaged","Current scan, both eyes are visible."),
                                ("b","archived_shape","An earlier scan of this character in the same pose."),
                                ("c","other_light","Current image of this character, both eyes are visible.")):
        src=book["lee_public_inputs"][role]
        folder=FIXTURE/identifier
        folder.mkdir(parents=True,exist_ok=False)
        configs[identifier]={"source":copy(src["scene"],folder/"INPUT.blend"),
            "arrays":src["arrays"],"description":desc,
            "photos":{id_:copy(src["photos"][view],folder/f"{id_}.png")
                      for view,id_ in (("front","a"),("left","b"),("right","c"))},
            "registration":read(exact(src["registration"])),"packet":read(exact(src["public_packet"]))}
        configs[identifier]["photos"]={view:configs[identifier]["photos"][id_]
                            for view,id_ in (("front","a"),("left","b"),("right","c"))}
    job=FIXTURE/"COLD_JOB.json"
    put(job,{"files":configs})
    command=[str(BLENDER),"--background","--factory-startup","--disable-autoexec","--python-exit-code","17","--python",
             str(Path(__file__).resolve()),"--","native",str(job)]
    start=perf_counter_ns()
    with TemporaryDirectory(prefix="lee_factory_",dir=FIXTURE) as profile:
        env={**os.environ,**dict.fromkeys(("BLENDER_USER_CONFIG","BLENDER_USER_SCRIPTS","BLENDER_USER_DATAFILES","TMP","TEMP"),profile)}
        with (FIXTURE/"BLENDER.log").open("xb") as log:
            proc=subprocess.Popen(command,cwd=profile,env=env,stdout=log,stderr=subprocess.STDOUT,
                                  creationflags=subprocess.CREATE_NO_WINDOW)
            try:
                proc.wait(100)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(10)
    put(FIXTURE/"PROCESS.json",{"pid":proc.pid,"exit_code":proc.returncode,"owned_handle_waited":True,
                               "command":command,"wall_ns":perf_counter_ns()-start})
    ensure(proc.returncode==0 and INDEX.is_file(), f"Native stage failed: {FIXTURE/'BLENDER.log'}")


if __name__=="__main__":
    if "--" in sys.argv:
        native(Path(sys.argv[-1]))
    else:
        prepare()
