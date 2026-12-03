"""Read visible same-material corner departures around ordinary coarse nominations."""
from time import perf_counter_ns

import bpy
from mathutils import Vector
import numpy as np

from . import local_refine_coarse_eye_native as coarse
from . import local_refine_coarse_eye_rank as rank
from . import local_refine_native as native
from . import local_refine_shading_native as shading


INNER_MM = 3.5
OUTER_MM = 7.5
FIRST_LAYER_ERROR_MM = .003
RING_P90_DEG = 5.
NORMAL_DEPARTURE_DEG = 5.
MAX_CORNERS = 32


def _uncustomized(obj, count):
    graph = bpy.context.evaluated_depsgraph_get()
    mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(graph),preserve_all_data_layers=True,depsgraph=graph)
    try:
        stored = mesh.attributes.get("custom_normal")
        if stored is not None:
            mesh.attributes.remove(stored)
            mesh.update()
        native.require(len(mesh.corner_normals) == count,"local_refine_shading_corner_reference_mismatch")
        return shading._column(mesh.corner_normals,"vector",3,np.float32).astype(float)
    finally:
        bpy.data.meshes.remove(mesh)


def _rotation(ordinary, authored):
    u,_,v = np.linalg.svd(ordinary.T @ authored)
    return u @ np.diag([1.,1.,np.sign(np.linalg.det(u @ v))]) @ v


def _same_layer(loop, scene, graph, obj, planes, points, vertices, polygon, face_center, epsilon, reach):
    source_face = int(polygon[loop])
    if source_face < 0:
        return False
    anchor = .8*points[vertices[loop]]+.2*face_center[source_face]
    for camera in planes:
        image = camera.pixels(anchor)
        if not np.all((image >= 0.) & (image < camera.size)):
            return False
        hit, at, direction, face, owner, _ = scene.ray_cast(
            graph,Vector(anchor+reach*camera.back),Vector(-camera.back),distance=2*reach)
        if (not hit or owner.original != obj or int(face) != source_face
                or np.asarray(direction) @ camera.back < .32 or np.linalg.norm(np.asarray(at)-anchor)>epsilon):
            return False
    return True


def _neighborhood(obj, data, points, planes, reach, epsilon, scale):
    face_centers = np.empty((len(obj.data.polygons),3))
    loop_polygon = np.full(len(data["loops"]),-1,dtype=int)
    for face in obj.data.polygons:
        face_centers[face.index] = points[list(face.vertices)].mean(axis=0)
        loop_polygon[list(face.loop_indices)] = face.index
    graph = bpy.context.evaluated_depsgraph_get()
    scene = bpy.context.scene
    return {"points":points,"world_corner_mm":points[data["loops"]]*scale,"plane":planes[0],
            "visible":lambda loop:_same_layer(loop,scene,graph,obj,planes,points,data["loops"],loop_polygon,
                                                   face_centers,epsilon,reach),"scale":scale}


def _visible(rows, mesh, spec):
    eligible = []
    for number,row in enumerate(rows):
        if number % 64 == 0:
            native.guard_deadline(spec)
        if mesh["visible"](int(row)):
            eligible.append(number)
    return np.asarray(eligible,dtype=int)


def _candidate(nomination, data, ordinary, mesh, settings, spec):
    seed = nomination["source_triangle"]
    loops,corner_rows = data["triangle_loops"][seed],data["triangles"][seed]
    if (int(data["polygon_map"][seed]) != nomination["source_polygon"]
            or not np.all(data["corner_material"][loops] == nomination["material_slot"])):
        raise ValueError("local_refine_shading_coarse_source_unverified")
    slot = int(data["corner_material"][loops[0]])
    centre = mesh["points"][corner_rows].mean(axis=0)
    offsets = mesh["world_corner_mm"]-centre*mesh["scale"]
    lengths = np.linalg.norm(offsets,axis=1)
    # The diagnostic reference comes only from simultaneously visible smooth skin of this material.
    eligible = data["smooth_corner"] & (data["corner_material"] == slot)
    samples = np.flatnonzero((lengths >= INNER_MM) & (lengths <= OUTER_MM) & eligible)
    ring = samples[_visible(samples,mesh,spec)]
    camera = mesh["plane"]
    sectors = (offsets[ring] @ camera.right >= 0).astype(int)+2*(offsets[ring] @ camera.up >= 0)
    counts = np.bincount(sectors,minlength=4)
    evidence = {"source_triangle":seed,"source_polygon":nomination["source_polygon"],"screen_side":nomination["side"],
                "ring_quarter_counts":counts.tolist(),"ring_p90_deg":None,"proposed_readonly_corners":[],
                "permission_intersection_corner_count":0,"write_permission":False}
    if len(ring)<24 or min(counts)<4:
        return evidence,None
    authored = data["normals"].astype(float)
    errors = []
    for sector in range(4):
        fit = ring[sectors!=sector]
        held = ring[sectors==sector]
        errors.extend(shading._angles(ordinary[held] @ _rotation(ordinary[fit],authored[fit]),authored[held]).tolist())
    p90 = float(np.quantile(errors,.9))
    evidence["ring_p90_deg"] = p90
    if p90>RING_P90_DEG:
        return evidence,None
    search = np.flatnonzero((lengths<INNER_MM) & eligible)
    target = ordinary[search] @ _rotation(ordinary[ring],authored[ring])
    difference = shading._angles(target,authored[search])
    outliers = np.flatnonzero(difference>NORMAL_DEPARTURE_DEG)
    chosen = outliers[_visible(search[outliers],mesh,spec)].tolist()
    evidence["inside_angular_outliers"] = len(outliers)
    evidence["same_layer_outlier_count"] = len(chosen)
    if len(chosen)>MAX_CORNERS:
        evidence["status"] = "bounded_corner_scope_unverified"
        return evidence,None
    queries = [int(search[i]) for i in chosen]
    evidence["proposed_readonly_corners"] = queries
    if chosen:
        evidence["largest_visible_departure_deg"] = float(difference[chosen].max())
    protection = spec["registration"]["hard_regions"]
    hard = set().union(*protection.values())
    allowed = set(spec["registration"]["transition_vertices"]) - hard
    approved = [i for i in chosen if int(data["loops"][int(search[i])]) in allowed]
    evidence["anchor_inside_write_scope"] = set(corner_rows.tolist()) <= allowed
    evidence["permission_intersection_corner_count"] = len(approved)
    targets = [{"loop":int(search[i]),"normal":target[i].tolist()} for i in approved]
    if (not settings["writable"] or not targets or not evidence["anchor_inside_write_scope"]):
        return evidence,None
    permission = {"id":"registered-under-eye-shading-scope","loops":[row["loop"] for row in targets]}
    reference = {"id":"current-visible-smooth-skin-ring","kind":"current_visible_smooth_skin_ring",
                 "source_sha256":native.fingerprint([data["state_sha256"],seed,ring.tolist(),counts.tolist(),p90,targets]),
                 "directions":targets}
    return evidence,{"triangle":seed,"polygon":nomination["source_polygon"],"corners":corner_rows.tolist(),
                    "anchor_loops":loops.tolist(),"barycentric":[1/3]*3,"material_slot":slot,
                    "geometry_axis":camera.right.tolist(),"geometry_halfspan_mm":INNER_MM,
                    "reference":reference,"permission":permission}


def discover(spec, obj, data):
    """Generate evidence and a separate authority intersection from one actual native state."""
    started = perf_counter_ns()
    settings = spec["eye_shading"]
    config = settings["automatic"]
    matrix = np.asarray(obj.matrix_world,dtype=float)
    world = data["points"] @ matrix[:3,:3].T + matrix[:3,3]
    gram = matrix[:3,:3].T @ matrix[:3,:3]
    comparable = np.linalg.det(matrix[:3,:3])>0 and np.allclose(gram,np.eye(3)*np.trace(gram)/3,rtol=1e-6,atol=1e-10)
    visible = coarse.capture(obj,config,guard=lambda:native.guard_deadline(spec))
    snapshot = visible["rank_input"]
    native.require(np.array_equal(data["triangles"],snapshot["triangles"]),"local_refine_shading_coarse_source_unverified")
    ranked = rank.rank_prepared(rank.prepare_eye(snapshot))
    if comparable:
        detached = _uncustomized(obj,len(data["loops"]))
        planes = tuple(coarse.Camera(config["cameras"][role]) for role in ("front","oblique"))
        scale = 1000*config["units_m"]
        reach = min(.45,.5*spec["registration"]["visibility_ray"]["max_distance_world"])
        surface = _neighborhood(obj,data,world,planes,reach,FIRST_LAYER_ERROR_MM/scale,scale)
    evidence,patches = [],{}
    for nomination in ranked["candidates"]:
        native.guard_deadline(spec)
        if comparable:
            row,patch = _candidate(nomination,data,detached,surface,settings,spec)
        else:
            row = {"source_triangle":nomination["source_triangle"],"source_polygon":nomination["source_polygon"],
                   "screen_side":nomination["side"],"proposed_readonly_corners":[],"ring_p90_deg":None,
                   "status":"angle_transform_unverified","write_permission":False,
                   "permission_intersection_corner_count":0}
            patch = None
        row["native_source_read"] = coarse._read_action(spec,obj.name,nomination["source_triangle"])
        evidence.append(row)
        if patch:
            patches[patch["triangle"]] = patch
    return {"nominations":evidence,"native_coverage":visible["coverage"],"spatial_budget":ranked["area_budget"],
            "geometry_sha256":data["static_sha256"],"baseline_shading_sha256":data["state_sha256"],
            "writes":0,"write_permission":False,"work_ns":perf_counter_ns()-started,
            "shape_target":"unknown_from_shading_test"},patches
