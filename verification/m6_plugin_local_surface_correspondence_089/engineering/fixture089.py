"""Stage actual private Blender scans and source-bound, unmarked original images."""
from argparse import ArgumentParser
from copy import deepcopy
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys

import numpy as np

VERIFY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(VERIFY / "m6_plugin_model_guided_reference_077"))
import render077 as renderer

pin, put, read = renderer.receipt, renderer.write, renderer.load
A_COMMIT = "569f81357e1c92fd18b3001d179c3bf8389e43af"


def ensure(condition, detail):
    if not condition:
        raise ValueError(detail)


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-LOCAL-SURFACE-CORRESPONDENCE-089")
BOOK = ROOT / "engineering_inputs/CASEBOOK.json"
PLAN = "5939ffc11d83e0447a852f4c4b044d6e0493b600"
STOCK = ROOT / "product_087/PRODUCT.json"
BASE_GALLERY = ROOT / "fixture/GALLERY.json"
STAGED_PAIRS = ROOT / "gallery/PAIR_INDEX.json"
OLD_VIEW_ROLES = ("front", "oblique", "left_near", "right_near")
REQUIRED_SIDE_VERTICES = 224
WORKER = Path(__file__).resolve()


def exact(pinned):
    path = Path(pinned["path"])
    ensure(pin(path) == pinned, f"Source changed: {path}")
    return path


def bootstrap():
    sys.path.insert(0, str(VERIFY / "m6_plugin_refine_reference_shape_intent_088/engineering"))
    from prepare088 import inherited

    inherited.ROOT, inherited.GALLERY = ROOT, BASE_GALLERY
    inherited.A_COMMIT, inherited.A_PRODUCT = A_COMMIT, STOCK
    inherited.prepare()
    BOOK.parent.mkdir(exist_ok=True)
    locked = subprocess.check_output(["git", "-C", str(VERIFY.parent), "show",
                                     f"{PLAN}:verification/m6_skin_material_correspondence_089/CASEBOOK.json"])
    if not BOOK.exists():
        with BOOK.open("xb") as output:
            output.write(locked)
    ensure(BOOK.read_bytes() == locked and read(STOCK)["product"]["commit"] == A_COMMIT, "Frozen input changed")
    book = read(BOOK)
    ensure(pin(BASE_GALLERY)["sha256"] == book["gallery_sha256"], "Old original gallery changed")
    for group in book["source_files"].values():
        for path in group.values():
            exact(path)
    return book


def _saved(scene, obj, folder, name):
    import bpy
    from native037 import _mesh_data

    blend, arrays = (folder / f"{name}.blend", folder / f"{name}_ARRAYS.npz")
    ensure(not blend.exists() and not arrays.exists(), f"Refuse to overwrite {name}")
    bpy.context.preferences.filepaths.save_version = 0
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(graph)
    observed = _mesh_data(evaluated.data, np.asarray(evaluated.matrix_world, dtype=np.float64))
    with arrays.open("xb") as stream:
        np.savez_compressed(stream, **observed)
    old_world = folder / f"{name}_HISTORY_WORLD.npz"
    if name not in ("ARTEC_CURRENT", "PLANE_CURRENT"):
        with old_world.open("xb") as stream:
            np.savez_compressed(stream, world_mm=observed["world"]*scene.unit_settings.scale_length*1000.,
                                faces=observed["triangles"])
    uv = [layer.name for layer in evaluated.data.uv_layers]
    materials = [slot.material.name if slot.material else None for slot in obj.material_slots]
    ensure(bpy.ops.wm.save_as_mainfile(filepath=str(blend), copy=True, compress=True, relative_remap=False) ==
           {"FINISHED"}, f"Private file was not saved: {blend}")
    return {"blend":pin(blend),"array":pin(arrays),"solver":pin(old_world) if old_world.exists() else None,
            "material_slots":materials,"uv_layers":uv,"vertices":len(observed["world"]),
            "triangles":len(observed["triangles"]),"native_coordinates_sha256":sha256(observed["local"].tobytes()).hexdigest(),
            "native_triangle_sha256":sha256(observed["triangles"].tobytes()).hexdigest()}


def _open(pinned):
    import bpy

    ensure(bpy.ops.wm.open_mainfile(filepath=str(exact(pinned)),load_ui=False,use_scripts=False) ==
           {"FINISHED"}, pinned)
    return bpy.context.scene


def projected(world, camera):
    optical = np.asarray(camera["world_camera"])
    oriented = (world-optical[:3,3]) @ optical[:3,:3]
    pixels = oriented[..., :2] * (np.asarray(camera["full_resolution"])/camera["scale"])
    pixels = pixels * np.array([1., -1.]) + np.asarray(camera["full_resolution"])*.5
    return pixels, oriented[...,2]


def _remesh(xyz, tri, split, smooth, obj):
    import bpy

    old = obj.data
    selected = np.flatnonzero(split) if split is not None else []
    if split is not None:
        parent = tri[selected]
        center = np.arange(len(xyz), len(xyz)+len(parent))
        xyz = np.concatenate((xyz, xyz[parent].astype(float).mean(axis=1).astype(np.float32)))
        original = tri[~split]
        children = [np.stack((parent[:,i],parent[:,(i+1)%3],center),axis=1) for i in range(3)]
        tri = np.concatenate([original,*children])
    random = np.random.default_rng(589013 if split is not None else 589012)
    vertex_order = random.permutation(len(xyz))
    inverse = np.empty_like(vertex_order)
    inverse[vertex_order] = np.arange(len(vertex_order))
    native = inverse[tri[random.permutation(len(tri))]].astype(np.int32)
    native = native[np.arange(len(native))[:,None], (np.arange(3)+random.integers(0,3,(len(native),1)))%3]
    baked = bpy.data.meshes.new("Historical scan surface")
    baked.vertices.add(len(xyz))
    baked.vertices.foreach_set("co", np.ascontiguousarray(xyz[vertex_order]).ravel())
    baked.loops.add(3*len(native))
    baked.loops.foreach_set("vertex_index",native.ravel())
    baked.polygons.add(len(native))
    baked.polygons.foreach_set("loop_start",np.arange(0,3*len(native),3,dtype=np.int32))
    baked.polygons.foreach_set("use_smooth", np.full(len(native),smooth,dtype=np.bool_))
    baked.update(calc_edges=True)
    ensure(not baked.validate(verbose=False), "Historical evaluated mesh needed repair")
    baked.materials.append(old.materials[0])
    obj.data = baked
    ensure(not old.users, "Historical original mesh must not remain connected")
    bpy.data.meshes.remove(old)
    return len(selected)


def _plane_mesh(flip):
    import bpy

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.frame_set(1)
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.
    mesh = bpy.data.meshes.new("Unmarked planar surface")
    xyz = [(-.002,-.002,0),(.002,-.002,0),(.002,.002,0),(-.002,.002,0)]
    tris = [(0,1,3),(1,2,3)] if flip else [(0,1,2),(0,2,3)]
    mesh.from_pydata(xyz,[],tris)
    mesh.update(calc_edges=True)
    material = bpy.data.materials.new("Neutral plane surface")
    material.diffuse_color = (.66,.66,.66,1.)
    mesh.materials.append(material)
    subject = bpy.data.objects.new("Unmarked planar surface",mesh)
    scene.collection.objects.link(subject)
    bpy.context.view_layer.objects.active = subject
    return scene, subject


def build_worker(job, folder):
    import bpy
    from native037 import _mesh_data

    current, historical = (job["sources"][role] for role in ("current","historical"))
    scene = _open(historical["source"])
    subject = scene.objects[historical["object_name"]]
    old = _mesh_data(subject.data,np.asarray(subject.matrix_world))
    current_scene = _open(current["source"])
    live = current_scene.objects[current["object_name"]]
    now = _mesh_data(live.data,np.asarray(live.matrix_world))
    ensure(np.array_equal(old["triangles"],now["triangles"]) and
           np.array_equal(now["matrix"],np.eye(4)) and np.array_equal(old["matrix"],now["matrix"]),
           "Original material order or private scene matrix changed")
    front = current["views"]["front"]
    world_camera = np.asarray(front["world_camera"])
    vec = now["world"]-old["world"]
    depth = vec @ world_camera[:3,2]
    ensure(np.count_nonzero(depth) == REQUIRED_SIDE_VERTICES and
           np.linalg.norm(vec-depth[:,None]*world_camera[:3,2],axis=1).max()<1e-9,
           "Frozen original moved faces or axial direction changed")
    moved = np.asarray(now["world"]+(.5*np.abs(depth))[:,None]*world_camera[:3,0],dtype=np.float32)
    live.data.vertices.foreach_set("co",moved.ravel())
    live.data.update()
    files = {"current":_saved(current_scene,live,folder,"ARTEC_CURRENT")}
    face_center = old["world"][old["triangles"]].mean(axis=1)
    image_centers = projected(old["world"],front)[0][old["triangles"]].mean(axis=1)
    depths = projected(face_center,front)[1]
    x,y = image_centers.T
    patch=(960<=x)&(x<=1045)&(515<=y)&(y<=610)&(abs(depths-depths[73260])<.010)
    ensure(patch.sum()==264, ("Original private triangulation region count changed",int(patch.sum())))
    files["same_index"] = {"blend":historical["source"],"array":historical["native"],"solver":job["historical_solver"]}
    for name in ("reordered","retessellated"):
        scene = _open(historical["source"])
        subject = scene.objects[historical["object_name"]]
        original = subject.data
        smooth = np.empty(len(original.polygons),dtype=np.bool_)
        original.polygons.foreach_get("use_smooth",smooth)
        ensure(np.all(smooth==smooth[0]) and not original.shape_keys,"Original surface is not uniformly smooth/plain")
        count = _remesh(old["local"],old["triangles"],patch if name=="retessellated" else None,bool(smooth[0]),subject)
        files[name] = _saved(scene,subject,folder,name.upper())
        files[name]["subdivided_parents"] = count
        calibrated = job["expected_donor_geometry"][name]
        ensure(files[name]["vertices"]==calibrated["vertices"] and files[name]["triangles"]==calibrated["triangles"] and
               files[name]["native_coordinates_sha256"]==calibrated["vertices_sha256"] and
               files[name]["native_triangle_sha256"]==calibrated["triangles_sha256"] and
               not files[name]["uv_layers"], files[name])
    for role in ("current","historical"):
        scene, plane = _plane_mesh(role=="historical")
        files["plane_"+role] = _saved(scene,plane,folder,"PLANE_"+role.upper())
    put(folder/"CONSTRUCTED.json",{"pid":os.getpid(),
        "schema":"private native preparation; no correspondence arrays in public mesh or gallery",
        "frozen_sources":{r:job["sources"][r]["source"] for r in job["sources"]},
        "side_shift_vertices":int(np.count_nonzero(depth)),"side_shift_peak_mm":float(np.max(abs(depth))*.5*1000),
        "files":files})


def render_worker(job, folder):
    import os

    renderer.WORKTREE = Path(job["product_source"])
    modules = renderer._modules()
    group = job["group"]
    sources = {}
    for role in ("current","historical"):
        own = folder / role
        own.mkdir()
        sources[role],_ = renderer._source({"modules":modules, "observation":group["observation"],
            "part":group["sources"][role]}, own, group["camera_frames"])
    put(folder/"CASES.json",{"pid":os.getpid(),"sources":sources,"registered_source":job["source_manifest"]})


def prepare_render_job(gallery_inputs, folder, *, name, baseline=STOCK):
    """Render stock gallery from real public source pins including independent arrays."""
    folder.mkdir(parents=True, exist_ok=False)
    runtime = read(baseline)
    group = gallery_inputs
    manifest = put(folder/"PUBLIC_REGISTRATION.json",group)
    result = renderer._run_blender(renderer.BLENDER,
        {"phase":"render","source":group["sources"]["current"]["source"],"source_manifest":manifest,
         "product_source":runtime["path"],"group":group},folder,180,worker=WORKER,required_result="CASES.json")
    case = "wind" if name.startswith("plane") else "artec"
    info = read(folder/"CASES.json")
    put(folder/"GALLERY.json",{"cases":{case:{**info,"process":result}},"coordinates":renderer.ORIGIN,
        "display":"source-bound Workbench originals 1440 pixels", "renderer":pin(WORKER),
        "trusted_visual_module":pin(Path(runtime["path"])/"human_eye_plugin/local_refine_visual.py")})
    return pin(folder/"GALLERY.json")


def public_part(file, role, text, *, unregistered=False):
    return {"source":file["blend"],"origin":text,"readback":file["array"],
            "array_fields":["world","triangles"],"millimetre_arrays":False,"materials_unregistered":unregistered}


def plane_observation():
    a=np.pi/6
    front=np.eye(4)
    front[:3,3]=[0,0,.04]
    oblique=np.array([[np.cos(a),0,np.sin(a),np.sin(a)*.04],
                      [0,1,0,0],[-np.sin(a),0,np.cos(a),np.cos(a)*.04],[0,0,0,1]])
    frames={name:{"world_camera":matrix.tolist(),"scale":.006,"full_resolution":[1440,1440]}
            for name,matrix in (("front",front),("oblique",oblique))}
    return {"object_name":"Unmarked planar surface","skin_material_slots":[0],"frame":[1,0.],"units_m":1.,
        "eyes":{"screen_left":[[330,550],[525,550]],"screen_right":[[915,550],[1110,550]]},
        "arm":"rules","cameras":frames}


def dev(generation):
    book=bootstrap()
    old=read(BASE_GALLERY)["cases"]["artec"]["sources"]
    source=ROOT/"gallery"/generation
    source.mkdir(parents=True,exist_ok=False)
    control=book["planning_source_probe"]["private_native_blender"]["artec/historical"]
    native=source/"native_inputs"
    native.mkdir()
    result=renderer._run_blender(renderer.BLENDER,{"phase":"build","source":old["current"]["source"],"sources":old,
            "historical_solver":pin(ROOT/"fixture/HISTORY_WORLD.npz"),"expected_donor_geometry":{
            name:control[name] for name in ("reordered","retessellated")}},
            native,150,worker=WORKER,required_result="CONSTRUCTED.json")
    files=read(native/"CONSTRUCTED.json")["files"]
    real_observation=renderer._config()["artec"]["observation"]
    views={key:{k: old["current"]["views"][key][k] for k in ("world_camera","scale","full_resolution")}
           for key in OLD_VIEW_ROLES}
    proof={}
    for name in ("same_index","reordered","retessellated"):
        parts={
          "current":public_part(files["current"],"current","Private current scan with controlled registered eye-region change."),
          "historical":public_part(files[name],"historical",
                "Verified same controlled scan and pose before the change. Registered material surface." )}
        frozen={"observation":real_observation,"camera_frames":views,"sources":parts}
        proof[name]={"gallery":prepare_render_job(frozen,source/name,name=name),
                     "history_solver":files[name]["solver"],"case":"artec", "continuity_from_builder":name!="same_index"}
    obs=plane_observation()
    plane_cameras={**obs["cameras"],"left_near":obs["cameras"]["oblique"],"right_near":obs["cameras"]["oblique"]}
    parts={role:public_part(files["plane_"+role],role,"Unmarked uniform 4 mm plane. No material registration.",
                            unregistered=role=="historical") for role in ("current","historical")}
    proof["plane"]={"gallery":prepare_render_job({"observation":obs,"camera_frames":plane_cameras,"sources":parts},
                                              source/"plane",name="plane"),
                     "case":"wind","preview_allowed":False, "history_solver":files["plane_historical"]["solver"],
                     "observation":obs}
    proof["wind"]={"gallery":pin(BASE_GALLERY),"case":"wind","preview_allowed":False}
    put(source/"PAIR_INDEX.json",{"status":"passed","pairs":proof,"private_build":pin(native/"CONSTRUCTED.json"),
                                  "private_build_process":result,"contract_casebook":pin(BOOK)})
    print(source/"PAIR_INDEX.json",flush=True)


if __name__=="__main__":
    if "--" in sys.argv:
        index=sys.argv.index("--")
        job_path, folder=map(Path,sys.argv[index+1:])
        job=read(job_path)
        if job["phase"]=="build":
            build_worker(job,folder)
        else:
            render_worker(job,folder)
    else:
        cli=ArgumentParser(description=__doc__)
        cli.add_argument("generation")
        args=cli.parse_args()
        dev(args.generation)

