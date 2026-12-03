"""Build the frozen 046 synthetic Face fixture. No repair solver or candidate source is used."""
from __future__ import annotations

import argparse
import ast
from collections import defaultdict
from hashlib import sha256
from heapq import heappop, heappush
import json
from shutil import copyfile
from pathlib import Path
import sys
from time import perf_counter_ns
from types import ModuleType

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_local_profile_037"))
from native037 import BLENDER, _run_blender, load, receipt, write

RUNS = Path("D:/HumanEye/runs")
ROOT = RUNS / "M6-PLUGIN-REFINE-TRANSITION-GUIDE-046/fixture_face_controlled_002"
FACE = RUNS / "M6-PLUGIN-DENT-REPAIR-022/fixture_face"
NATIVE = RUNS / "M6-PLUGIN-DENT-MEASURE-AND-VIEW-023/measurement_assets_002/face/read_reference"
IMAGE = RUNS / "M6-PLUGIN-EYE-CAUSE-018/fixtures/face/generation_002/reopen_reference"
OLD_GUIDES = RUNS / "M6-PLUGIN-SPARSE-REFINE-TARGET-026/fixture_026_face_d/public/face"
PINNED_INSPECTOR = RUNS / "M6-PLUGIN-REFINE-VISIBLE-CHANGE-025/candidate/src"
DRAFT = "914c8492:docs/M6_PLUGIN_REFINE_TRANSITION_GUIDE_046_TASK.md"

# Operator-simulated exit on the lateral eye-side skin in the already observed private
# pristine front view. The coordinates were marked before evaluating synthetic damage.
LINE_PIXELS = ((418., 218.), (419., 226.), (420., 234.), (418., 240.))
SEAM_CORRIDOR_PX = 3.75
RECIPE = {"peak_mm": .56, "axes_mm": [6.2, 4.05], "center_offset_mm": [-.4, .25],
          "lateral_tilt": .24, "lateral_tilt_scale_mm": 2.8,
          "outer_support_fade_mm": [4.3, 5.05]}


def ensure(condition, reason):
    if not condition:
        raise ValueError(reason)


def projection(world, cam):
    matrix = np.asarray(cam["matrix_world"])
    resolution = np.asarray(cam["resolution"])
    return resolution/2 + ((world-matrix[:3,3]) @ matrix[:3,:2]) * [1,-1] * resolution / cam["ortho_scale"]


def edges_of(faces):
    return np.unique(np.sort(faces[:, [0,1,1,2,2,0]].reshape((-1, 2)), axis=1), axis=0)


def point_to_polyline(xy, line):
    distance = np.full(len(xy), np.inf)
    for a, b in zip(line[:-1], line[1:], strict=True):
        d = b - a
        t = np.clip(((xy-a)*d).sum(axis=1) / (d @ d), 0, 1)
        distance = np.minimum(distance, np.linalg.norm(xy-a-t[:,None]*d, axis=1))
    return distance


def shortest(graph, source, target):
    queue = [(0., source)]
    seen, parent = {source: 0.}, {}
    while queue:
        total, point = heappop(queue)
        if point == target:
            result = [point]
            while point != source:
                point = parent[point]
                result.append(point)
            return result[::-1]
        if total != seen[point]:
            continue
        for neighbor, weight in graph[point]:
            cost = total + weight
            if cost < seen.get(neighbor, np.inf):
                seen[neighbor] = cost
                parent[neighbor] = point
                heappush(queue, (cost, neighbor))
    raise ValueError("Authored curve did not map to connected native edges")


def original_brush_support(world, faces, registration):
    # Reuse precisely the independently reviewed archive-only support calculation.
    module = HERE.parent / "m6_plugin_sparse_refine_target_026/fixture_native026.py"
    source = ast.parse(module.read_text(encoding="utf8"))
    rule = next(node for node in source.body
                if isinstance(node, ast.FunctionDef) and node.name == "brush_support")
    namespace = {"np":np,"heappush":heappush,"heappop":heappop}
    exec(compile(ast.Module(body=[rule],type_ignores=[]),str(module),"exec"),namespace)
    return namespace["brush_support"]({"world":world,"triangles":faces},registration)[0]


def native_line(world, tri, registration, camera, markers):
    xy = projection(world, camera)
    line = np.asarray(LINE_PIXELS)
    distance = point_to_polyline(xy, line)
    valid = np.zeros(len(world), dtype=bool)
    valid[registration["transition_vertices"]] = True
    hard = {i for ids in registration["hard_regions"].values() for i in ids}
    ensure(not any(valid[i] for i in hard), "Original move/protection permissions overlap")
    mark_faces = {m["triangle"] for m in markers}
    marked = {int(v) for face in mark_faces for v in tri[face]}
    valid[list(marked)] = False
    valid &= (distance <= SEAM_CORRIDOR_PX) & (original_brush_support(world,tri,registration) > 0)
    candidate = np.flatnonzero(valid)
    ensure(len(candidate) >= 4, "Native line cannot be registered")
    points = [int(candidate[np.argmin(np.linalg.norm(xy[candidate]-target, axis=1))]) for target in line]
    graph = defaultdict(list)
    for a, b in edges_of(tri):
        if valid[a] and valid[b]:
            length = float(np.linalg.norm(xy[a]-xy[b]))
            weight = length * (1+.6*(distance[a]+distance[b]))
            graph[int(a)].append((int(b), weight))
            graph[int(b)].append((int(a), weight))
    joined = [points[0]]
    for a, b in zip(points[:-1], points[1:], strict=True):
        joined.extend(shortest(graph, a, b)[1:])
    ensure(len(joined) == len(set(joined)) >= 4, "Native authored polyline repeats a site")
    edges = [[a,b] for a,b in zip(joined[:-1], joined[1:], strict=True)]
    rows = []
    for a,b in edges:
        proofs = np.flatnonzero(np.any(tri==a, axis=1) & np.any(tri==b, axis=1))
        ensure(len(proofs)==2, "Guide line is not strictly on the main source surface")
        rows.append(proofs.tolist())
    return {"vertex_ids":joined, "edges":edges, "edge_faces":rows,
            "front_pristine_pixels":[xy[point].tolist() for point in joined],
            "front_operator_polyline_600":[list(point) for point in LINE_PIXELS],
            "intent":"retain_existing_skin_on_lateral_exit", "mark_face_excluded_vertices": sorted(marked)}


def independent_dent(world, registration, line):
    # Analytic geometric fixture, independent of the brush/guide solver and its weights.
    x,y = ((world-np.asarray(registration["point_world"]))[:,:2] * registration["units_m"]*1000).T
    cfg = RECIPE
    q = ((x-cfg["center_offset_mm"][0])/cfg["axes_mm"][0])**2 + ((y-cfg["center_offset_mm"][1])/cfg["axes_mm"][1])**2
    amplitude = cfg["peak_mm"] * np.maximum(1-q, 0)**2
    amplitude *= 1 + cfg["lateral_tilt"] * np.tanh((x+.8)/cfg["lateral_tilt_scale_mm"])
    left,right = cfg["outer_support_fade_mm"]
    fade = np.clip((right-x)/(right-left), 0, 1)
    amplitude *= fade**2 * (3-2*fade)
    allowed = np.zeros(len(world), dtype=bool)
    allowed[registration["transition_vertices"]] = True
    amplitude[~allowed] = 0
    ensure(not np.any(amplitude[line["vertex_ids"]]), "Author curve intersects the synthetic displacement")
    return amplitude


def freeze(root):
    root.mkdir(parents=True, exist_ok=False)
    private = root / "private"
    private.mkdir()
    qualified = load(FACE/"QUALIFIED.json")["cases"]["normal"]
    source, registration = qualified["asset"], qualified["registration"]
    ensures = (source, registration)
    for item in ensures:
        ensure(receipt(item["path"], item["sha256"]) == item, "022 normal archive changed")
    archive = load(NATIVE/"NATIVE.json")
    ensure(archive["source_sha256"] == source["sha256"] and archive["source_unchanged"], "Independent pristine provenance changed")
    raw, visual_ref = (receipt(NATIVE/"NATIVE.npz"), receipt(OLD_GUIDES/"VISUAL.json"))
    ref = load(IMAGE/"RESULT.json")
    view = ref["views"]["front"]
    photo = receipt(view["image"]["path"],view["image"]["sha256"])
    old = load(OLD_GUIDES/"SPARSE_TARGETS.json")["guides"][0]["points"]
    proof = load(registration["path"])
    marks = [{"triangle": entry["triangle"], "barycentric": (proof["barycentric"]
               if entry["triangle"] == proof["source_triangle"] else entry["barycentric"])} for entry in old]
    ensure([row["triangle"] for row in marks] == [14244,14240,14247], "The previously registered marker identities changed")
    with np.load(raw["path"], allow_pickle=False) as geom:
        world, tri = geom["world"], geom["triangles"]
        guide = native_line(world, tri, proof, view, marks)
        points = independent_dent(world, proof, guide)
        ensure(len(np.flatnonzero(points)) >= 24, "Shallow synthetic patch has insufficient native extent")
        ids = {k for edges in guide["edge_faces"] for k in edges}
        exclude = set(guide["mark_face_excluded_vertices"]) | set(tri[sorted(ids)].ravel().tolist())
        fixed_ids = {i for rows in proof["hard_regions"].values() for i in rows}
        allowed=set(proof["transition_vertices"])
        roi = [i for i,v in enumerate(world) if i in allowed and i not in exclude and i not in fixed_ids
               and np.linalg.norm(v[:2] - np.asarray(proof["point_world"])[:2]) <= .0075 / proof["units_m"]]
        ensure(sum(points[index] > .105 for index in roi) >= 16, "Fixed denominator omits the actual synthetic transition")
        ensure(all((np.asarray(mark["barycentric"]) @ points[tri[mark["triangle"]]]) > .105 for mark in marks),
               "An old registered marker has too little synthesized recession")
        score_seed_face_ids = np.flatnonzero(np.all(np.isin(tri, roi),axis=1)).tolist()
    job = {"contract":DRAFT,"source":source,"pristine_native_array":raw,"registration":registration,
           "visual":visual_ref,"pristine_public_photo":photo,"guide_line":guide,"markers":marks,
           "scoring_rows":roi,"score_seed_face_ids":score_seed_face_ids,"recipe":RECIPE,"generator":receipt(__file__),
           "light_only_control":{"name":"Lamp 01","energy_factor":.48,"inspection_size":384},
           "return_line_source":"Operator-simulated lateral exit traced on the archived pristine 600 px front image. Native ordered-edge mapping uses its observed camera and permissions. No healthy target positions are supplied to the candidate.",
           "area_rule":"Reference triangle area apportioned over native corners. Exclude all marker face corners and the corners of both incident native faces of every line edge.",
           "fixture_scope":"Shallow analytic recession on the same posed Face archive, engineering fixture only."}
    write(private/"PREWRITE.json",job)
    print("frozen preregistration",len(guide["edges"]),"line edges",len(roi),"private scores",flush=True)


def stage(root):
    frozen = root/"private/PREWRITE.json"
    job = load(frozen)
    source = job["source"]
    ensure(job["generator"]==receipt(__file__) and source==receipt(source["path"],source["sha256"]), "Fixture preregistration changed")
    stage = root/"private/write_and_read"
    stage.mkdir()
    copy = root/"private/Pristine.blend"
    ensure(not copy.exists(),"Isolated input already exists")
    copyfile(source["path"], copy)
    duplicate = receipt(copy,source["sha256"])
    job = {**job,"source":duplicate,"operation":"write","destination":str((root/"public").resolve())}
    _run_blender(BLENDER,job,stage,130,worker=__file__,required_result="NATIVE.json")
    saved = load(stage/"NATIVE.json")
    qualified = root/"private/independent_reopen"
    qualified.mkdir()
    _run_blender(BLENDER,{**job,"operation":"reopen","source":saved["damaged_blend"],"saved_native_sha256":saved["array_file"]["sha256"]},
                 qualified,95,worker=__file__,required_result="NATIVE.json")
    closed = load(qualified/"NATIVE.json")
    with np.load(closed["array_file"]["path"],allow_pickle=False) as cold, np.load(saved["array_file"]["path"],allow_pickle=False) as first:
        ensure(all(np.array_equal(cold[key], first[key]) for key in ("local","world","triangles","loops","polygons","matrix")),
               "Controlled source independent reopen differs")
    ensure(saved["pid"]!=closed["pid"], "Writer is not an independent reopened source")
    public=root/"public"
    pid_receipts={"writer":receipt(stage/"CLOSED.json"),"reopen":receipt(qualified/"CLOSED.json")}
    write(root/"QUALIFIED.json",{"status":"pass","damaged_blend":saved["damaged_blend"],"public_config":receipt(public/"INPUTS.json"),
                                "private_endpoint":receipt(qualified/"NATIVE.json"),"private_preregistration":receipt(frozen),
                                "separate_pids":[saved["pid"],closed["pid"]],"process_receipts":pid_receipts,
                                "candidate_runs":0,
                                "shape_scope":"One independently authored synthetic Face controlled fixture"})
    print("fixture pass", public/"INPUTS.json",flush=True)


def stage_controls(root):
    frozen = root/"private/PREWRITE.json"
    job = load(frozen)
    ensure(job["generator"] == receipt(__file__), "Control preregistration does not match worker")
    base = root/"private/Pristine.blend"
    control = root/"private/control_writer"
    control.mkdir()
    shared = {**job,"destination":str((root/"controls").resolve())}
    _run_blender(BLENDER,{**shared,"operation":"control","source":receipt(base,job["source"]["sha256"])},
                 control,110,worker=__file__,required_result="NATIVE.json")
    writer = load(control/"NATIVE.json")
    raws = {"writer":receipt(control/"CLOSED.json")}
    arrays = []
    frames=[]
    for case in ("normal","light_only"):
        folder = root/"private"/f"control_reopen_{case}"
        folder.mkdir()
        approved = load(root/"controls"/case/"INPUTS.json")
        _run_blender(BLENDER,{**shared,"operation":"control_reopen","case":case,"source":approved["asset"]},
                     folder,95,worker=__file__,required_result="NATIVE.json")
        case_native = load(folder/"NATIVE.json")
        ensure(case_native["geometry_sha256"]==writer["geometry_sha256"] and case_native["pid"]!=writer["pid"],
               "Control scene identity changed at independent reopen")
        arrays.append(case_native["array_file"])
        frames.append(case_native)
        raws[case] = receipt(folder/"CLOSED.json")
    with np.load(arrays[0]["path"],allow_pickle=False) as a, np.load(arrays[1]["path"],allow_pickle=False) as b:
        ensure(all(np.array_equal(a[key], b[key]) for key in a.files),"Light-only changed actual geometry")
    name=job["light_only_control"]["name"]
    ensure(frames[0]["lights"][name] != frames[1]["lights"][name],"No measured light change")
    with np.load(frames[0]["image_arrays"]["path"],allow_pickle=False) as a, np.load(
        frames[1]["image_arrays"]["path"],allow_pickle=False) as b:
        impact=np.max(np.abs(a["rgba"][:,:,:3]-b["rgba"][:,:,:3]),axis=2)
        significant=int(np.count_nonzero(impact>=4/255))
    ensure(significant>0,"Existing material/light configuration did not change the observed frame")
    write(root/"CONTROLS_QUALIFIED.json",{"status":"pass","control_inputs":{key:receipt(root/"controls"/key/"INPUTS.json")
                  for key in ("normal","light_only")},"same_geometry":True,"light_diff":{name:[frames[0]["lights"][name],frames[1]["lights"][name]]},
                  "same_camera_pixels_delta_ge_4_of_255":significant,"source_render":[r["render_png"] for r in frames],
                  "process_receipts":raws,"no_repair_targets":True})
    print("controls qualified", root/"CONTROLS_QUALIFIED.json",flush=True)


def configured_cameras(bpy, scene, config, visual, build_camera):
    cameras={}
    for role in config["views"]:
        data=bpy.data.cameras.new("046 "+role)
        data.type="ORTHO"
        camera=bpy.data.objects.new("046 "+role,data)
        scene.collection.objects.link(camera)
        build_camera(camera,visual,role,config)
        cameras[role]=camera
    bpy.context.view_layer.update()
    return cameras


def target_points(mesh, marks, cameras, config, project):
    rows=[]
    for mark in marks:
        world=np.asarray(mark["barycentric"])@mesh["world"][mesh["triangles"][mark["triangle"]]]
        pixels={}
        for role in ("front","target_angle"):
            camera=cameras[role]
            point,full=project(camera,config,world)
            direct=projection(world.reshape((1,3)),{"matrix_world":[list(row) for row in camera.matrix_world],
                               "resolution":[config["size"],config["size"]],"ortho_scale":camera.data.ortho_scale})[0]
            ensure(np.linalg.norm(full-direct)<.001,"Ortho camera does not match independently projected pixels")
            pixels[role]=(np.round(point*8)/8).tolist()
        rows.append({**mark,"target_pixels":pixels})
    return rows


def publish_case(bpy, public, job, native, obj, registration, visual_config, target_rows, stable_hash, case):
    digest=native.mesh_read(obj).geometry()
    stable={k:registration[k] for k in ("object_name","frame","units_m","source_triangle",
             "source_vertices","source_corner_loops","source_polygon")}
    stable.update(geometry_sha256=digest,camera_registration_sha256=stable_hash(visual_config),
                  registration_sha256=stable_hash(registration))
    target=public/"Scene.blend"
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(target),copy=True,relative_remap=False,compress=True)
    saved=receipt(target)
    write(public/"REGISTRATION.json",registration)
    write(public/"VISUAL.json",visual_config)
    write(public/"SPARSE_TARGETS.json",{"guides":[{"target_id":"guide","provenance":"simulated_operator_intent",
                                          "registration":stable,"points":target_rows}]})
    line=job["guide_line"]
    write(public/"TRANSITION_GUIDE.json",{"vertices":line["vertex_ids"],"faces":[min(pair) for pair in line["edge_faces"]]})
    write(public/"NO_REFERENCE.json",{"read_radius_mm":18.,"tolerance_mm":.10,"lateral_limit_mm":.15,
                                      "evidence_error_mm":.003,"reference":None})
    write(public/"INPUTS.json",{"id":case,"target_id":"guide","source":"Face_022_pristine_pose_046_controlled",
          "asset":saved,"registration":receipt(public/"REGISTRATION.json"),"visual":receipt(public/"VISUAL.json"),
          "sparse_targets":receipt(public/"SPARSE_TARGETS.json"),"current_only":receipt(public/"NO_REFERENCE.json"),
          "transition_guide":receipt(public/"TRANSITION_GUIDE.json"),"base_geometry_sha256":digest})
    return saved,digest


def render_control(bpy,scene,camera,case,output):
    scene.camera=camera
    scene.render.resolution_x=scene.render.resolution_y=case["inspection_size"]
    scene.render.resolution_percentage=100
    scene.render.image_settings.file_format="PNG"
    picture=output/"FRONT.png"
    scene.render.filepath=str(picture)
    bpy.ops.render.render(write_still=True)
    image=bpy.data.images.load(str(picture),check_existing=False)
    pixels=np.zeros(case["inspection_size"]**2*4,dtype=np.float32)
    image.pixels.foreach_get(pixels)
    with (output/"PIXELS.npz").open("xb") as stream:
        np.savez_compressed(stream,rgba=pixels.reshape((case["inspection_size"],case["inspection_size"],4)))
    return {"render_png":receipt(picture),"image_arrays":receipt(output/"PIXELS.npz")}


def worker(path, output):
    import bpy
    job=load(path)
    active=Path(bpy.data.filepath).resolve()
    ensure(receipt(active)==job["source"], "Wrong source bound to controlled fixture process")
    sys.path.insert(0,str(HERE.parent/"m6_plugin_sparse_refine_target_026"))
    from fixture_native026 import build_camera, data, marker_visibility, projection as project, stable_hash
    package=ModuleType("_m6_046_archive_visual")
    package.__path__=[str(PINNED_INSPECTOR/"human_eye_plugin")]
    sys.modules[package.__name__]=package
    native=__import__("_m6_046_archive_visual.local_refine_native",fromlist=["mesh_read"])
    visual=__import__("_m6_046_archive_visual.local_refine_visual",fromlist=["_set_camera"])
    scene=bpy.context.scene
    registration=load(job["registration"]["path"])
    obj=scene.objects[registration["object_name"]]
    mesh=data(obj)
    public=Path(job["destination"])
    extra={}
    if job["operation"] in ("write","control"):
        with np.load(job["pristine_native_array"]["path"],allow_pickle=False) as existing:
            ensure(all(np.array_equal(mesh[k],existing[k]) for k in ("world","local","matrix","triangles","loops","polygons")),
                   "Opened normal source differs from independently frozen native pristine")
        visual_config=load(job["visual"]["path"])
        cameras=configured_cameras(bpy,scene,visual_config,visual,build_camera)
        axis=np.asarray(registration["view_direction_outward"])
        triangles=mesh["triangles"]
        geom_positions=mesh["world"].copy()
        guides=job["guide_line"]
        for edge,rows in zip(guides["edges"],guides["edge_faces"],strict=True):
            for tri in rows:
                corners=triangles[tri]
                uv=np.asarray([.49 if vert in edge else .02 for vert in corners])
                ensure(all(v["visible"] for v in marker_visibility(scene,obj,mesh,cameras,tri,uv,axis).values()),
                       f"Authored guide edge {edge} is not continuously on the first skin around its original faces")
        for m in job["markers"]:
            ensure(all(v["visible"] for v in marker_visibility(scene,obj,mesh,cameras,m["triangle"],np.asarray(m["barycentric"]),axis).values()),
                   "Missing an original registered marker on pristine scene")
        target_rows=target_points(mesh,job["markers"],cameras,visual_config,project)
        for camera in cameras.values():
            bpy.data.objects.remove(camera,do_unlink=True)
        bpy.context.view_layer.update()
        if job["operation"] == "control":
            lamp=scene.objects[job["light_only_control"]["name"]]
            lights={lamp.name:float(lamp.data.energy)}
            for case in ("normal","light_only"):
                if case=="light_only":
                    lamp.data.energy *= job["light_only_control"]["energy_factor"]
                    bpy.context.view_layer.update()
                destination=public/case
                destination.mkdir(parents=True)
                saved,digest=publish_case(bpy,destination,job,native,obj,registration,
                                         visual_config,target_rows,stable_hash,case)
            extra["original_light_energies"]=lights
            extra["light_only_energies"]={lamp.name:float(lamp.data.energy)}
        else:
            cameras=configured_cameras(bpy,scene,visual_config,visual,build_camera)
            public.mkdir()
            plan=independent_dent(geom_positions,registration,guides)
            before=native.contact.snapshot(bpy.context.evaluated_depsgraph_get())
            ensure(obj.data.shape_keys is None and not mesh["pose"], "Expected untouched editable native controls")
            displacement=-(plan/1000/registration["units_m"])[:,None]*axis
            local=displacement@np.linalg.inv(mesh["matrix"][:3,:3]).T
            obj.data.vertices.foreach_set("co",(mesh["local"]+local).astype(np.float32).ravel())
            obj.data.update()
            bpy.context.view_layer.update()
            mesh=data(obj)
            after=native.contact.snapshot(bpy.context.evaluated_depsgraph_get())
            verified=native.contact.verify(before,after,obj.name)
            write(output/"FIXTURE_CONTACT.json",verified)
            ensure(verified["status"]=="pass","Synthetic input has new contact or orientation failures")
            for m in job["markers"]:
                ensure(all(v["visible"] for v in marker_visibility(scene,obj,mesh,cameras,m["triangle"],np.asarray(m["barycentric"]),axis).values()),
                       "Authored mark lost first-layer visibility after independent synthesis")
            old_anchor=np.asarray(registration["barycentric"]) @ mesh["world"][triangles[registration["source_triangle"]]]
            registration.update(point_world=old_anchor.tolist())
            native.registered_surface(native.mesh_read(obj),obj,registration)
            for camera in cameras.values():
                bpy.data.objects.remove(camera,do_unlink=True)
            bpy.context.view_layer.update()
            saved,digest=publish_case(bpy,public,job,native,obj,registration,visual_config,
                                     target_rows,stable_hash,"face_controlled_046")
            write(output/"SYNTHESIS_COUNTS.json",{"peak_mm":float(plan.max()),"moved":int(np.count_nonzero(plan)),
                          "holdout_nonzero":int(np.count_nonzero(plan[job["scoring_rows"]])),
                          "holdout_above_tolerance":int(np.sum(plan[job["scoring_rows"]]>.105))})
    else:
        saved=job["source"]
        digest=native.mesh_read(obj).geometry()
        if job["operation"]=="control_reopen":
            public=public/job["case"]
            visual_config=load(job["visual"]["path"])
            cameras=configured_cameras(bpy,scene,visual_config,visual,build_camera)
            lamp=scene.objects[job["light_only_control"]["name"]]
            extra={"lights":{lamp.name:float(lamp.data.energy)},**render_control(bpy,scene,cameras["front"],
                                                                          job["light_only_control"],output)}
        public_inputs=load(public/"INPUTS.json")
        ensure(public_inputs["base_geometry_sha256"]==digest,"Independent reopened fixture geometry digest differs")
    with (output/"NATIVE.npz").open("xb") as stream:
        np.savez_compressed(stream,**{k:v for k,v in mesh.items() if k!="pose"})
    ensure(receipt(active)==job["source"],"Fixture worker changed its original input file")
    write(output/"NATIVE.json",{"status":"captured","pid":__import__("os").getpid(),"source":job["source"],
                               "array_file":receipt(output/"NATIVE.npz"),"geometry_sha256":digest,
                               "damaged_blend":saved,"wall_ns":perf_counter_ns(),**extra})


if __name__ == "__main__":
    if "--" in sys.argv:
        job_path, output = [Path(part) for part in sys.argv[sys.argv.index("--")+1:]]
        worker(job_path, output)
    else:
        cli=argparse.ArgumentParser(description=__doc__)
        cli.add_argument("mode",choices=("freeze","stage","controls"))
        cli.add_argument("--root",type=Path,default=ROOT)
        opt=cli.parse_args()
        {"freeze":freeze,"stage":stage,"controls":stage_controls}[opt.mode](opt.root)
