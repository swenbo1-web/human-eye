"""Check an actual editable corner independently of its interior witnesses."""

from collections import Counter, defaultdict
from pathlib import Path
from time import perf_counter_ns

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np

from . import local_refine_coarse_eye_native as coarse
from . import local_refine_guided_reference_native as guided
from . import local_refine_native as native
from .local_refine_material_correspondence import MATCH_EPSILON_MM, barycentric


# Ties are tested separately from the point reconstruction tolerance. A hit on
# any unrelated face closer than the intended endpoint is always a conflict.
FIRST_LAYER_TIE_MM = .00015
NATIVE_INTERIOR_FRACTION = .015
MAX_VISIBLE_TRIANGLES = 400_000
DEPTH_SCENE_CACHE = "_human_eye_full_historical_surface"


def complete_archive(spec, source):
    """A target-only archive must cover the exact registered single-mesh file."""
    if (source.get("rendered_meshes") != [source["object_name"]]
            or source.get("same_native_coordinates_and_faces") is not True
            or source.get("render_native_digest_unchanged") is not True):
        return False
    cache = bpy.app.driver_namespace
    key = (spec["session_id"], source["source"]["sha256"], source["object_name"])
    previous = cache.get(DEPTH_SCENE_CACHE)
    if previous is not None and previous[0] == key:
        return previous[1]
    try:
        with bpy.data.libraries.load(str(Path(source["source"]["path"])), link=False) as (contents, _):
            helpers = {*contents.cameras, *contents.lights}
            geometric_assets = ("curves","hair_curves","metaballs","volumes","pointclouds","grease_pencils")
            known = (set(contents.objects) == {source["object_name"], *helpers}
                     and source["object_name"] not in helpers and len(contents.scenes) == len(contents.meshes) == 1
                     and not contents.node_groups and not any(getattr(contents,name,()) for name in geometric_assets))
    except (OSError, RuntimeError):
        known = False
    native.guard_deadline(spec)
    cache[DEPTH_SCENE_CACHE] = key, known
    return known


def _tree(points, faces):
    return BVHTree.FromPolygons(points.tolist(), faces.tolist(), all_triangles=True)


def _live_surfaces(spec, graph, obj, live):
    world = live.world
    faces = live.faces
    layers = [(_tree(world,faces),world,faces)]
    total = len(faces)
    for instance in graph.object_instances:
        native.guard_deadline(spec)
        other = instance.object
        if not instance.show_self or other.type in {"EMPTY","LIGHT","LIGHT_PROBE","ARMATURE","CAMERA","LATTICE","SPEAKER"}:
            continue
        if not instance.is_instance and other.original == obj:
            continue
        if other.type != "MESH" or instance.is_instance:
            return None
        mesh = other.data
        mesh.calc_loop_triangles()
        total += len(mesh.loop_triangles)
        if total > MAX_VISIBLE_TRIANGLES:
            return None
        if len(mesh.loop_triangles):
            vertices = native.coordinates(mesh.vertices,"co",3,np.float64)
            matrix = np.asarray(instance.matrix_world,dtype=np.float64)
            points = vertices @ matrix[:3,:3].T + matrix[:3,3]
            triangles = native.coordinates(mesh.loop_triangles,"vertices",3,np.int32)
            layers.append((_tree(points,triangles),points,triangles))
    return layers


def _cast_live(scene, graph, obj, camera, point, polygons, epsilon):
    pixel = camera.pixels(point)
    if not guided._inside(camera,pixel):
        return False
    hit, world, normal, polygon, owner, _ = camera.ray(scene,graph,pixel)
    return (hit and owner.original == obj and polygon in polygons
            and np.asarray(normal) @ camera.back > .15 and np.linalg.norm(np.asarray(world)-point) <= epsilon)


def _cast_archive(archive, camera, point, rows, epsilon):
    pixel = camera.pixels(point)
    if not guided._inside(camera,pixel):
        return False
    pos, normal, row, _ = archive[0].ray_cast(Vector(camera.origin(pixel)),camera.direction,coarse.FAR)
    return (pos is not None and row in rows and normal.dot(Vector(camera.back)) > .15
            and np.linalg.norm(np.asarray(pos)-point) <= epsilon)


def _line_depth(point, outward, triangle):
    normal = np.cross(triangle[1]-triangle[0],triangle[2]-triangle[0])
    division = float(normal @ outward)
    if abs(division) <= 1e-9*np.linalg.norm(normal):
        return None
    depth = float((triangle[0]-point) @ normal)/division
    hit = point+depth*outward
    weights = barycentric(hit,triangle)
    if weights is None or min(weights) < -1e-7:
        return -np.inf
    return depth


def _clear_first_layer(point, camera, layers, incident, epsilon, tie):
    for layer, (tree, world, faces) in enumerate(layers):
        for _, _, row, _ in tree.find_nearest_range(Vector(point),epsilon):
            if layer == 0 and row in incident:
                continue
            depth = _line_depth(point,camera.back,world[faces[row]])
            if depth is None or depth >= -tie:
                return False
    return True


def _connected_corner(vertex, faces):
    """The accepted incident faces must form one fan through real shared edges."""
    rim = defaultdict(set)
    edges = set()
    for face in faces:
        edge = [int(i) for i in face if i != vertex]
        if len(edge) != 2 or edge[0] == edge[1]:
            return False
        a,b = edge
        key = (min(a,b),max(a,b))
        if key in edges:
            return False
        edges.add(key)
        rim[a].add(b)
        rim[b].add(a)
    if not rim or any(len(neighbours)>2 for neighbours in rim.values()):
        return False
    visited, queue = set(), [next(iter(rim))]
    while queue:
        next_vertex = queue.pop()
        if next_vertex not in visited:
            visited.add(next_vertex)
            queue.extend(rim[next_vertex]-visited)
    return len(visited)==len(rim)


def trial_visibility(spec, source, scene, graph, obj, live, archive, index, region,
                     cameras, historical_cameras, current_slots, *, archive_worker=None):
    started = perf_counter_ns()
    visible = np.zeros(len(region),dtype=bool)
    note = {"requested_vertices":int(np.count_nonzero(region)), "certified_vertices":0,
            "interior_witness_checks":0,"vertices_with_interior_witness":0,"exact_view_checks":0,
            "first_layer_tie_mm":FIRST_LAYER_TIE_MM,"complete_sources":False}

    def finish(reasons):
        return visible,{**note,"unknown_by_reason":dict(reasons),"wall_ns":perf_counter_ns()-started}

    if archive_worker is None and not complete_archive(spec,source):
        return finish({"historical_full_visible_scene_unverified": note["requested_vertices"]})
    if archive_worker is not None:
        note["historical_archive_worker"] = archive_worker
    layers = _live_surfaces(spec,graph,obj,live)
    if layers is None:
        return finish({"current_full_visible_scene_unverified": note["requested_vertices"]})
    note["complete_sources"] = True
    old_layers = [(archive[0],archive[2],archive[1])]
    epsilon, tie = MATCH_EPSILON_MM/index.factor, FIRST_LAYER_TIE_MM/index.factor
    incident = defaultdict(list)
    world = layers[0][1]
    for row in np.flatnonzero(region[live.faces].any(axis=1)):
        native.guard_deadline(spec)
        row = int(row)
        if index.material[row] not in current_slots:
            continue
        patch = index.patch(row)
        if patch is not None:
            for corner in live.faces[row][region[live.faces[row]]]:
                incident[int(corner)].append((row,patch))

    reasons = Counter()
    for vertex in np.flatnonzero(region):
        native.guard_deadline(spec)
        allowed = incident.get(vertex,())
        old_corner = index.corners[vertex]
        rows = {row for row,_ in allowed}
        old_rows = {old for _,patch in allowed for old in patch[1]
                    if old_corner in archive[1][old] and archive[4][old] in source["skin_material_slots"]}
        if (old_corner < 0 or len({index.material[row] for row in rows}) != 1
                or not _connected_corner(vertex,live.faces[list(rows)])
                or not _connected_corner(old_corner,archive[1][list(old_rows)])):
            reasons["original_corner_has_no_unique_connected_material_fan"] += 1
            continue
        old_point = archive[2][old_corner]
        witness = False
        for row,patch in allowed:
            for old in sorted(patch[1] & old_rows):
                donor = archive[2][archive[1][old]]
                point = (1.-NATIVE_INTERIOR_FRACTION)*old_point+NATIVE_INTERIOR_FRACTION*donor.mean(axis=0)
                weights = barycentric(point,patch[0])
                note["interior_witness_checks"] += 1
                if weights is None or min(weights) <= 0:
                    continue
                current_point = weights @ world[live.faces[row]]
                if (all(_cast_archive(archive,camera,point,{old},epsilon) for camera in historical_cameras)
                        and all(_cast_live(scene,graph,obj,camera,current_point,{live.polygons[row]},epsilon)
                                for camera in cameras)):
                    witness = True
                    break
            if witness:
                break
        if not witness:
            reasons["paired_native_interior_not_visible"] += 1
            continue
        note["vertices_with_interior_witness"] += 1
        polygons = {live.polygons[row] for row in rows}
        state = ((cameras,world[vertex],layers,rows,
                  lambda camera: _cast_live(scene,graph,obj,camera,world[vertex],polygons,epsilon),"current"),
                 (historical_cameras,old_point,old_layers,old_rows,
                  lambda camera: _cast_archive(archive,camera,old_point,old_rows,epsilon),"historical"))
        for views,point,layer,eligible,first,source_name in state:
            for role,camera in zip(("front","oblique"),views,strict=True):
                note["exact_view_checks"] += 1
                if not first(camera) or not _clear_first_layer(point,camera,layer,eligible,epsilon,tie):
                    reasons["exact_"+source_name+"_"+role+"_first_layer_unverified"] += 1
                    break
            else:
                continue
            break
        else:
            visible[vertex] = True
            note["certified_vertices"] += 1
    if np.any(region & ~visible):
        note["held_vertices"] = np.flatnonzero(region & ~visible).tolist()
    native.guard_deadline(spec)
    return finish(reasons)
