"""Read actual current and approved Blender surfaces through one frozen registration."""
from __future__ import annotations

from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns, process_time_ns

import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_fengchi_native_refine_016"))
from native016 import components

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-CAUSE-018")
RENDER_ROLES = {"appearance": ("current_current", "reference_reference"),
                "lighting": ("current_reference", "reference_current")}
SUPPORTED = ("appearance", "lighting", "surface", "normals")
SCAN_ATTRS = ("scenes", "objects", "collections", "meshes", "lights", "cameras", "materials", "worlds",
              "node_groups", "images", "textures", "actions", "armatures", "curves", "texts", "libraries",
              "grease_pencils", "metaballs", "fonts", "volumes", "shape_keys", "particles")


def write(path, body):
    with path.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(body, stream, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        stream.write("\n")


def rows(items, prop, width, dtype):
    data = np.empty((len(items), width), dtype=dtype)
    items.foreach_get(prop, data.ravel())
    return data[:, 0] if width == 1 else data


def unit(vector):
    length = np.linalg.norm(vector)
    if not np.isfinite(length) or length <= 1e-12:
        raise ValueError("registered_normal_unavailable")
    return vector / length


def degree(a, b):
    return float(np.degrees(np.arctan2(np.linalg.norm(np.cross(a, b)), float(a @ b))))


def as_visible(scene, layer):
    return [obj for obj in scene.objects if obj.name in layer.objects and not obj.hide_render
            and obj.visible_get(view_layer=layer)]


def arrays(obj, deps):
    evaluated = obj.evaluated_get(deps)
    source, surface = obj.data, evaluated.data
    if (len(surface.vertices), len(surface.loops), len(surface.polygons)) != (
            len(source.vertices), len(source.loops), len(source.polygons)):
        raise ValueError("evaluated_native_source_topology_not_confirmed")
    ordered = rows(surface.loops, "vertex_index", 1, np.int32)
    if not np.array_equal(ordered, rows(source.loops, "vertex_index", 1, np.int32)):
        raise ValueError("evaluated_native_loop_order_changed")
    surface.calc_loop_triangles()
    tris = rows(surface.loop_triangles, "vertices", 3, np.int32)
    loops = rows(surface.loop_triangles, "loops", 3, np.int32)
    ids = rows(surface.loop_triangles, "polygon_index", 1, np.int32)
    if not np.array_equal(ordered[loops], tris):
        raise ValueError("source_triangle_corner_order_not_confirmed")
    xyz = rows(surface.vertices, "co", 3, np.float32)
    corner = rows(surface.corner_normals, "vector", 3, np.float32)
    matrix = np.asarray(evaluated.matrix_world, dtype=np.float64)
    world = xyz @ matrix[:3, :3].T + matrix[:3, 3]
    custom = source.attributes.get("custom_normal")
    authored = np.asarray([tuple(row.value) for row in custom.data], dtype=np.int16) if custom else np.empty((0, 2),np.int16)
    normals_world = corner.astype(np.float64) @ np.linalg.inv(matrix[:3, :3])
    return {"xyz": xyz, "world": world, "triangles": tris, "loops": loops, "polygons": ids, "corner_local": corner,
            "corner_world": normals_world, "matrix": matrix, "authored": authored,
            "native_loop_vertices":ordered,
            "native_polygon_loop_totals":rows(source.polygons,"loop_total",1,np.int32),
            "has_custom_normals": np.array(bool(source.has_custom_normals))}


def snapshot(scene, subject):
    layer = scene.view_layers[0]
    scene_name = scene.name
    with bpy.context.temp_override(scene=scene, view_layer=layer):
        deps = bpy.context.evaluated_depsgraph_get()
        visible = as_visible(scene,layer)
        meshes = [obj for obj in visible if obj.type == "MESH" and not getattr(obj, "is_shadow_catcher", False)]
        lights = [(obj.data, obj.evaluated_get(deps).matrix_world.copy()) for obj in visible if obj.type == "LIGHT"]
        if len(meshes) > 24 or len(lights) > 24:
            raise ValueError("visible_scene_scope_exceeds_registered_budget")
        bodies, local_triangles = [], 0
        for obj in meshes:
            data = arrays(obj, deps)
            evaluated = obj.evaluated_get(deps)
            local_triangles += len(data["triangles"])
            if local_triangles > 235_000:
                raise ValueError("native_scene_source_exceeds_registered_triangles")
            baked = bpy.data.meshes.new_from_object(evaluated, preserve_all_data_layers=True, depsgraph=deps)
            bodies.append((obj.name, data, baked))
    return {"scene": scene_name, "mesh_objects": bodies, "subject": subject, "lights": lights, "world": scene.world,
            "frame": int(scene.frame_current)}


def signature(state):
    h = sha256()
    for index, (_, body, _) in enumerate(state["mesh_objects"]):
        h.update(str(index).encode())
        for key in ("xyz", "triangles", "loops", "polygons", "corner_local", "matrix", "authored", "has_custom_normals"):
            h.update(body[key].tobytes())
    return h.hexdigest()


def native_archive(path, state):
    flattened = {f"{n:02d}_{key}": value for n, (_, body, _) in enumerate(state["mesh_objects"])
                 for key, value in body.items()}
    with path.open("xb") as out:
        np.savez_compressed(out, **flattened)


def camera_record(registration):
    camera = registration["camera"]
    matrix = np.asarray(camera["matrix_world"], dtype=np.float64)
    width, height = camera["resolution"]
    ortho = float(camera["ortho_scale"])
    if (matrix.shape != (4, 4) or not np.isfinite(matrix).all() or
            np.max(np.abs(matrix[:3, :3].T @ matrix[:3, :3] - np.eye(3))) > 1e-4 or
            not np.array_equal(matrix[3], [0,0,0,1]) or width != height or not 128 <= width <= 1024 or not 0.0001 < ortho < 200):
        raise ValueError("invalid_registered_square_orthographic_camera")
    return matrix, ortho, width, height


def projector(camera, pixel):
    matrix, ortho, width, height = camera
    x, y = pixel
    step = ortho / width
    offset = np.array([(x+.5-width/2)*step, (height/2-y-.5)*step, 0.])
    return matrix[:3, 3] + matrix[:3,:3] @ offset, -matrix[:3,2]


def index(state):
    indexed = []
    for name, data, _ in state["mesh_objects"]:
        principal = None
        if name == state["subject"] and len(data["triangles"]):
            labels = components(data["triangles"], len(data["world"]))
            ids, counts = np.unique(labels, return_counts=True)
            greatest = np.argsort(counts)
            if len(greatest) == 1 or counts[greatest[-1]] >= 2 * counts[greatest[-2]]:
                principal = labels == ids[greatest[-1]]
        tree = BVHTree.FromPolygons(data["world"].tolist(), data["triangles"].tolist(), all_triangles=True)
        indexed.append((name, data, tree, principal))
    return indexed


def first_hit(indexed, camera, pixel):
    origin, direction = projector(camera, pixel)
    hit = []
    for name, data, tree, principal in indexed:
        point, _, triangle, distance = tree.ray_cast(Vector(origin),Vector(direction))
        if triangle is not None and distance > 0:
            hit.append((float(distance), name, data, principal, int(triangle), np.asarray(point,dtype=np.float64)))
    if not hit:
        return None,"no_visible_surface_at_registered_pixel"
    hit.sort(key=lambda row:row[0])
    if len(hit)>1 and hit[1][0]-hit[0][0] <= 2e-6:
        return None,"front_surface_identity_tied"
    return hit[0],None


def intersection(hit, camera, pixel):
    distance,_,data,_,triangle,p=hit
    _,direction=projector(camera,pixel)
    vr, loops = data["triangles"][triangle], data["loops"][triangle]
    v = data["world"][vr]
    a,b = v[1:] - v[0]
    coeff,*_ = np.linalg.lstsq(np.column_stack((a,b)),p-v[0],rcond=None)
    bary = np.array([1.0-sum(coeff),*coeff])
    if np.min(bary)<-1e-4 or np.linalg.norm(bary@v-p)>4e-6:
        return {"status":"unknown","reason":"visible_world_hit_cannot_be_bound_to_exact_source_triangle"}
    geom = unit(np.cross(a,b))
    shade = unit(bary @ data["corner_world"][loops])
    if abs(float(geom @ direction)) < .20:
        return {"status":"unknown","reason":"visible_native_face_is_at_near_tangent_angle"}
    return {"status":"visible_main_surface","source_triangle":triangle,"source_polygon":int(data["polygons"][triangle]),
            "source_vertices":vr.tolist(),"source_corner_loops":loops.tolist(),"barycentric":bary.tolist(),
            "point_world":p.tolist(),"depth_world":distance,"geometric_normal_world":geom.tolist(),
            "interpolated_shading_normal_world":shade.tolist(),"shading_vs_face_angle_deg":degree(shade,geom)}


def observe_ray(hit, reason, subject, camera, pixel):
    if hit is None:
        return {"status":"unknown","reason":reason}
    _,name,_,principal,triangle,_=hit
    if name != subject:
        return {"status":"unknown","reason":"foreground_surface_blocks_or_replaces_registered_subject_view"}
    if principal is None:
        return {"status":"unknown","reason":"principal_surface_identity_not_proven"}
    if not principal[triangle]:
        return {"status":"unknown","reason":"visible_separate_layer_before_or_instead_of_main_surface"}
    return intersection(hit,camera,pixel)


def anchor_principal(ci,ri,subject_pair,camera,anchor,pixels):
    if not anchor:
        return ci,ri,None
    found=[]
    for indexed,subject in zip((ci,ri),subject_pair,strict=True):
        obj=next((row for row in indexed if row[0]==subject),None)
        # Honor the original unambiguous whole-mesh rule whenever it applies.
        if obj is None or obj[3] is not None:
            return ci,ri,None
        found.append(obj[1])
    a,b=found
    fields=("native_loop_vertices","native_polygon_loop_totals")
    if any(not np.array_equal(a[key],b[key]) for key in fields):
        return ci,ri,{"status":"unresolved","reason":"native_connectivity_differs"}
    pixel=anchor["pixel"]
    coords=list(zip(*pixels,strict=True))
    if (len(pixel)!=2 or any(type(v) is not int or not 0<=v<camera[2] for v in pixel) or
            any(not min(ax)-40<=position<=max(ax)+40 for ax,position in zip(coords,pixel,strict=True))):
        return ci,ri,{"status":"unresolved","reason":"anchor_outside_registered_eye_crop"}
    samples=[]
    for indexed,subject in zip((ci,ri),subject_pair,strict=True):
        hit,_=first_hit(indexed,camera,pixel)
        if hit is None or hit[1]!=subject:
            return ci,ri,{"status":"unresolved","reason":"registered_anchor_not_first_visible_subject"}
        sample=intersection(hit,camera,pixel)
        if sample["status"]!="visible_main_surface" or min(sample["barycentric"])<.025:
            return ci,ri,{"status":"unresolved","reason":"registered_anchor_not_interior_facing_native_surface"}
        samples.append(sample)
    current,reference=samples
    check=anchor["reference"]
    if (any(reference[key]!=check[key] for key in ("source_triangle","source_polygon","source_vertices","source_corner_loops")) or
            np.linalg.norm(np.asarray(reference["point_world"])-check["point_world"])>8e-6 or
            np.max(np.abs(np.asarray(reference["barycentric"])-check["barycentric"]))>.003):
        return ci,ri,{"status":"unresolved","reason":"approved_anchor_receipt_did_not_reconstruct"}
    if any(current[key]!=reference[key] for key in ("source_polygon","source_vertices","source_corner_loops")):
        return ci,ri,{"status":"unresolved","reason":"current_anchor_is_a_different_native_surface"}
    patched=[]
    domains=[]
    for indexed,subject,sample in zip((ci,ri),subject_pair,samples,strict=True):
        rebuilt=[]
        for name,data,tree,known in indexed:
            if name==subject:
                labels=components(data["triangles"],len(data["world"]))
                known=labels==labels[sample["source_triangle"]]
                local=np.unique(data["triangles"][known])
                domains.append(local)
            rebuilt.append((name,data,tree,known))
        patched.append(rebuilt)
    if not np.array_equal(*domains):
        return ci,ri,{"status":"unresolved","reason":"registered_anchor_component_membership_differs"}
    return (*patched,{"status":"confirmed_public_approved_anchor","pixel":pixel,
                      "component_source_vertex_count":len(domains[0]),"reference":reference,"current":current})


def stable_secondary(first,second):
    """Both actual first hits are the same unchanged secondary sheet, without reading behind either."""
    _,_,a,_,ai,ap=first
    _,_,b,_,bi,bp=second
    av,bv=a["triangles"][ai],b["triangles"][bi]
    return (a["polygons"][ai]==b["polygons"][bi] and
            np.array_equal(av,bv) and np.array_equal(a["loops"][ai],b["loops"][bi]) and
            np.array_equal(a["world"][av],b["world"][bv]) and np.linalg.norm(ap-bp)<=2e-6)


def paired_rows(current, reference, camera, pixels, metres, anchor):
    ci, ri = index(current), index(reference)
    ci,ri,anchor_proof=anchor_principal(ci,ri,(current["subject"],reference["subject"]),camera,anchor,pixels)
    cr = next((r[1] for r in ci if r[0] == current["subject"]),None)
    rr = next((r[1] for r in ri if r[0] == reference["subject"]),None)
    result = []
    matching_secondary=[]
    for pixel in pixels:
        qa,reason_a=first_hit(ci,camera,pixel)
        qb,reason_b=first_hit(ri,camera,pixel)
        a=observe_ray(qa,reason_a,current["subject"],camera,pixel)
        b=observe_ray(qb,reason_b,reference["subject"],camera,pixel)
        # Return no reference-only target detail for a location whose current
        # principal layer is not independently visible in the matched view.
        if a["status"]!="visible_main_surface" or b["status"]!="visible_main_surface":
            reason=a.get("reason") or b.get("reason")
            if (anchor_proof and anchor_proof["status"]=="confirmed_public_approved_anchor" and
                    a.get("reason")==b.get("reason")=="visible_separate_layer_before_or_instead_of_main_surface" and
                    stable_secondary(qa,qb)):
                reason="same_visible_secondary_layer_main_surface_unobserved"
                matching_secondary.append(pixel)
            result.append({"pixel":pixel,"status":"unknown","current_status":a["status"],
                           "reference_status":b["status"] if a["status"]=="visible_main_surface" else "not_used",
                           "reason":reason})
            continue
        g0,g1 = [np.asarray(r["geometric_normal_world"]) for r in (a,b)]
        s0,s1 = [np.asarray(r["interpolated_shading_normal_world"]) for r in (a,b)]
        same = (a["source_corner_loops"]==b["source_corner_loops"] and
                a["source_vertices"]==b["source_vertices"] and a["source_polygon"]==b["source_polygon"])
        authored = None
        if same:
            custom_metadata_known=all(not bool(body["has_custom_normals"]) or len(body["authored"]) for body in (cr,rr))
            if not custom_metadata_known:
                pass
            elif not len(cr["authored"]) and not len(rr["authored"]):
                authored = False
            elif not len(cr["authored"]) or not len(rr["authored"]):
                authored = True
            else:
                loops = a["source_corner_loops"]
                authored = not np.array_equal(cr["authored"][loops],rr["authored"][loops])
        depth = (a["depth_world"]-b["depth_world"])*metres
        result.append({"pixel":pixel,"status":"paired_visible_main_surface","current":a,"reference":b,
                       "current_minus_reference_view_depth_m":depth,
                       "same_native_triangle_corners":same,"authored_corner_normal_values_differ":authored,
                       "geometric_face_angle_difference_deg":degree(g0,g1),
                       "shading_angle_difference_deg":degree(s0,s1),
                       "shading_minus_geometry_vector_delta_norm":float(np.linalg.norm((s0-g0)-(s1-g1)))})
    return result,anchor_proof,matching_secondary


def looks(scene, context_source):
    source = context_source.view_settings
    dest = scene.view_settings
    dest.view_transform = source.view_transform
    dest.look = source.look
    dest.exposure = source.exposure
    dest.gamma = source.gamma


def render(scene_source, geometry, lamp, camera, path):
    scene = bpy.data.scenes.new("018 observation render")
    scene.render.engine = "BLENDER_EEVEE"
    scene.world = lamp["world"]
    scene.frame_set(geometry["frame"])
    looks(scene,scene_source)
    for _, body, baked in geometry["mesh_objects"]:
        obj = bpy.data.objects.new("018 render surface", baked)
        scene.collection.objects.link(obj)
        obj.matrix_world = Matrix(body["matrix"].tolist())
    for data, matrix in lamp["lights"]:
        obj = bpy.data.objects.new("018 render light", data)
        scene.collection.objects.link(obj)
        obj.matrix_world = matrix
    matrix, ortho, width, height = camera
    info = bpy.data.cameras.new("018 registered orthographic camera")
    info.type = "ORTHO"
    info.ortho_scale = ortho
    info.clip_start = .0001
    info.clip_end = 10000.
    scene.camera = bpy.data.objects.new("018 registered camera",info)
    scene.collection.objects.link(scene.camera)
    scene.camera.matrix_world=Matrix(matrix.tolist())
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.filepath = str(path)
    start=perf_counter_ns()
    bpy.ops.render.render(scene=scene.name,write_still=True)
    if not path.is_file():
        raise RuntimeError("registered_actual_evaluation_produced_no_image")
    return perf_counter_ns()-start


def all_ids():
    return {item for name in SCAN_ATTRS if hasattr(bpy.data,name) for item in getattr(bpy.data,name)}


@contextmanager
def temporary():
    original = all_ids()
    try:
        yield
    finally:
        created = all_ids() - original
        if created:
            bpy.data.batch_remove(ids=tuple(created))


def reference_scene(path, subject_name):
    with bpy.data.libraries.load(str(path),link=False) as (source,target):
        if len(source.scenes)!=1:
            raise ValueError("approved_reference_requires_one_registered_scene")
        if subject_name not in source.objects:
            raise ValueError("approved_reference_subject_selector_unresolved")
        target.scenes=source.scenes[:]
        target.objects=[subject_name]
    ref, = target.scenes
    subject, = target.objects
    if subject is None or ref.objects.get(subject.name)!=subject:
        raise ValueError("approved_reference_subject_not_in_the_registered_scene")
    return ref,subject.name


def run(path):
    begin,cpu=perf_counter_ns(),process_time_ns()
    job_path=Path(path).resolve(strict=True)
    if not job_path.is_relative_to(ROOT.resolve(strict=True)):
        raise ValueError("private_observation_output_not_owned")
    job=json.loads(job_path.read_bytes())
    before=Path(bpy.data.filepath).resolve(strict=True)
    current_scene=bpy.context.scene
    if (before!=Path(job["input_blend"]).resolve(strict=True) or os.getpid()!=job["blender_pid"]
            or bpy.context.preferences.filepaths.use_auto_save_temporary_files):
        raise ValueError("owned_current_asset_not_proven")
    ref=Path(job["reference_blend"]).resolve(strict=True)
    if not ref.is_relative_to(ROOT.resolve(strict=True)) or ref==before:
        raise ValueError("approved_reference_not_scoped")
    registration=job["registration"]
    camera=camera_record(registration)
    pixels=registration["pixels"]
    if (not 1 <= len(pixels) <= 64 or any(len(p)!=2 or any(type(v) is not int or not 0<=v<camera[2] for v in p) for p in pixels)
            or len({tuple(p) for p in pixels})!=len(pixels)):
        raise ValueError("invalid_registered_region_samples")
    if not job["atoms"] or set(job["atoms"])-set(SUPPORTED):
        raise ValueError("undeclared_observation_atoms")
    meter=float(current_scene.unit_settings.scale_length)
    frames={}
    saved=[]
    evidence=[]
    with temporary():
        ref_scene,ref_subject=reference_scene(ref,registration["reference_subject_name"])
        if abs(meter-float(ref_scene.unit_settings.scale_length))>1e-9 or meter<=0:
            raise ValueError("current_and_approved_reference_units_differ")
        source_clock=perf_counter_ns()
        states={"current":snapshot(current_scene,registration["subject_name"]),
                "reference":snapshot(ref_scene,ref_subject)}
        snapshot_ns=perf_counter_ns()-source_clock
        at=perf_counter_ns()
        evidence,anchor_proof,stable_thin=paired_rows(states["current"],states["reference"],camera,pixels,meter,
                                                     registration.get("principal_anchor"))
        query_ns=perf_counter_ns()-at
        if set(job["atoms"]) & {"surface","normals"}:
            for role,state in states.items():
                fn=f"{role.upper()}_NATIVE.npz"
                native_archive(job_path.parent/fn,state)
                saved.append({"role":role,"file":fn,"mesh_count":len(state["mesh_objects"]),
                              "subject_archive_index":next((i for i,(name,_,_) in enumerate(state["mesh_objects"])
                                                             if name==state["subject"]),None),
                              "lighting_object_count":len(state["lights"]),"geometry_sha256":signature(state)})
        guarded=any(row["status"]=="unknown" and row.get("reason") in {
            "foreground_surface_blocks_or_replaces_registered_subject_view", "front_surface_identity_tied",
            "visible_separate_layer_before_or_instead_of_main_surface"} for row in evidence)
        for atom in job["atoms"]:
            for variant in RENDER_ROLES.get(atom,()):
                geometry,lamp=variant.split("_")
                if guarded and geometry=="reference":
                    continue
                name=variant.upper()+".png"
                render_ns=render(current_scene,states[geometry],states[lamp],camera,job_path.parent/name)
                frames[variant]={"file": name,"geometry":geometry,"lighting":lamp,"render_ns":render_ns}
    if bpy.context.scene!=current_scene or Path(bpy.data.filepath).resolve(strict=True)!=before:
        raise RuntimeError("actual_private_scene_not_restored")
    display=current_scene.view_settings
    write(job_path.parent/"NATIVE.json",{"status":"observed","pid":os.getpid(),"camera":registration["camera"],
           "render_count":len(frames),"frames":frames,"native_witnesses":evidence,"native_archives":saved,
           "principal_anchor_check":anchor_proof,"stable_same_first_hit_secondary_pixels":stable_thin,
           "approved_reference_image_withheld_for_visibility":guarded,
           "common_display":{"view_transform":display.view_transform,"look":display.look,
                              "exposure":display.exposure,"gamma":display.gamma},
           "read_case_owned":True,"current_scene_restored":True,"snapshot_ns":snapshot_ns,"rays_ns":query_ns,
           "world_unit_to_m":meter,"wall_ns":perf_counter_ns()-begin,"cpu_ns":process_time_ns()-cpu})
    print("018 matched source evidence returned.",flush=True)


if "REQUEST" in globals():
    run(REQUEST)
elif __name__=="__main__":
    run(sys.argv[sys.argv.index("--")+1])
