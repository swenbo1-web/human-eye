"""Read a private approved source in Blender and sample native first-surface depths."""

import json
from pathlib import Path
import sys
import time
from collections import defaultdict, deque

import bpy
from mathutils import Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree
import numpy as np


NX, NY = 25, 13


def emit(path, value):
    with path.open("x", encoding="utf8") as stream:
        json.dump(value, stream, indent=2, allow_nan=False)


def proof(scene, depsgraph, tree, polygon_by_triangle, subject, origins, direction):
    hit, location, normal, polygon, owner, _ = scene.ray_cast(depsgraph, origins, -direction, distance=2.0)
    if not hit:
        return "no_hit", None, None
    if owner.original != subject:
        return "foreign_first_surface", None, None
    independent, _, triangle, _ = tree.ray_cast(origins, -direction, 2.0)
    if independent is None:
        return f"native_identity_unknown_no_tree_hit", None, None
    if (location - independent).length > 0.000015:
        return "native_identity_unknown_position", None, None
    if normal.dot(direction) < 0.40:
        return "grazing_or_back_facing", None, None
    # scene.ray_cast can report the pre-evaluation face row (or -1).
    # The separately built evaluated-world tree supplies the stable native row.
    native_polygon = polygon_by_triangle[triangle]
    labels = "verified_native_id_offset" if native_polygon != polygon else "verified"
    return labels, location, native_polygon


def connectivity(mesh, seed):
    material = mesh.polygons[seed].material_index
    mixed = defaultdict(list)
    for poly in mesh.polygons:
        if poly.material_index == material:
            for edge in poly.edge_keys:
                mixed[tuple(sorted(edge))].append(poly.index)
    seen, todo = {seed}, deque([seed])
    while todo:
        face = mesh.polygons[todo.popleft()]
        for edge in face.edge_keys:
            for adj in mixed[tuple(sorted(edge))]:
                if adj not in seen:
                    seen.add(adj)
                    todo.append(adj)
    return material, seen


def read_source(job, where):
    scene = bpy.context.scene
    subject = scene.objects[job["subject"]]
    camera = job["camera"]
    transform = Matrix(camera["matrix_world"])
    normal, right, up = transform.to_3x3().col[2], transform.to_3x3().col[0], transform.to_3x3().col[1]
    scale = camera["ortho_scale"] / max(camera["resolution"])
    w, h = camera["resolution"]

    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = subject.evaluated_get(depsgraph)
    mesh = evaluated.data
    coords = [evaluated.matrix_world @ v.co for v in mesh.vertices]
    mesh.calc_loop_triangles()
    tree = BVHTree.FromPolygons(coords, [list(tri.vertices) for tri in mesh.loop_triangles], all_triangles=True)
    triangle_faces = [tri.polygon_index for tri in mesh.loop_triangles]

    material_scale = scene.unit_settings.scale_length
    if not 0.0001 <= material_scale <= 100:
        raise ValueError("Invalid source unit scale")

    def at_pixel(x, y):
        return transform.translation + right * ((x - w/2) * scale) + up * ((h/2 - y) * scale)

    rows = []
    depths, valid, polygons, rays = [], [], [], []
    for anchor in job["eyes"]:
        metrics_start = time.perf_counter_ns()
        cx, cy = anchor["center"]
        w_pixels = abs(anchor["outer_canthus"][0] - anchor["inner_canthus"][0])
        width = w_pixels * scale
        side = 1 if anchor["outer_canthus"][0] > anchor["inner_canthus"][0] else -1
        reason, center, seed = proof(scene, depsgraph, tree, triangle_faces, subject, at_pixel(cx, cy), normal)
        # A grid center can land exactly on a shared edge. Use one auditable
        # fractional-pixel recast of that same anatomical point.
        if reason.startswith("native_identity_unknown"):
            cx, cy = cx + .173, cy + .267
            reason, center, seed = proof(scene, depsgraph, tree, triangle_faces, subject, at_pixel(cx, cy), normal)
        if center is None or not 0.008 <= width*material_scale <= 0.070:
            raise ValueError(f"Unqualified patch center or size for {anchor['id']}: {reason}, {width}")
        material, component = connectivity(mesh, seed)
        turns = [Quaternion(up, np.deg2rad(angle)) @ normal for angle in (-12, 12)]
        sampled = np.full((NY, NX), np.nan, dtype=np.float64)
        witness = np.full((NY, NX), -1, dtype=np.int32)
        all_rays = np.full((NY, NX, 3), np.nan, dtype=np.float64)
        counts = defaultdict(int)
        for iy, y in enumerate(np.linspace(-1, 1, NY)):
            for ix, x in enumerate(np.linspace(-1, 1, NX)):
                pos = at_pixel(cx + side*x*w_pixels*.20, cy + y*w_pixels*.085)
                reason, hit, polygon = proof(scene, depsgraph, tree, triangle_faces, subject, pos, normal)
                if hit is None:
                    counts[reason] += 1
                    continue
                if polygon not in component:
                    counts["wrong_native_layer"] += 1
                    continue
                matches = []
                for other_dir in turns:
                    oblique_origin = hit + other_dir * .45
                    state, oblique_hit, oblique_polygon = proof(
                        scene, depsgraph, tree, triangle_faces, subject, oblique_origin, other_dir)
                    matches.append(state.startswith("verified") and oblique_polygon == polygon and
                                   (oblique_hit - hit).length < 0.000025)
                if not all(matches):
                    counts["oblique_first_surface_unknown"] += 1
                    continue
                sampled[iy,ix] = (hit - center).dot(normal) / width
                witness[iy,ix] = polygon
                all_rays[iy,ix] = hit
                counts["verified"] += 1
                if reason == "verified_native_id_offset":
                    counts["verified_native_id_offset"] += 1
        sizes = sampled[np.isfinite(sampled)]
        rows.append({"eye": anchor["id"], "center_pixel": [cx,cy], "center_native_polygon": seed, "material_slot": material,
                     "material_name": (mesh.materials[material].name if len(mesh.materials) > material and mesh.materials[material] else None),
                     "component_faces": len(component), "counts": dict(counts),
                     "width_mm": width * material_scale * 1000, "center_world": list(center),
                     "observed_normalized_depth_range": [float(sizes.min()),float(sizes.max())] if sizes.size else None,
                     "wall_ns": time.perf_counter_ns() - metrics_start})
        depths.append(sampled)
        valid.append(np.isfinite(sampled))
        polygons.append(witness)
        rays.append(all_rays)
    np.savez(where / "SURFACES.npz", depth=np.asarray(depths), valid=np.asarray(valid),
             source_polygon=np.asarray(polygons), hit_world=np.asarray(rays))
    emit(where / "NATIVE.json", {"id": job["id"], "subject": subject.name, "frame": scene.frame_current,
                                 "vertex_count": len(mesh.vertices), "native_polygons": len(mesh.polygons),
                                 "material_scale": material_scale, "camera": camera, "conditions": rows})


def survey(where):
    scene = bpy.context.scene
    subject = max((obj for obj in scene.objects if obj.type == "MESH"), key=lambda obj: len(obj.data.vertices))
    survey_cam = bpy.data.cameras.new("Survey")
    camera = bpy.data.objects.new("Survey", survey_cam)
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera.location = (.66, 0, .923)
    camera.rotation_euler = Vector((-1,0,0)).to_track_quat("-Z","Y").to_euler()
    survey_cam.type = "ORTHO"
    survey_cam.ortho_scale = .155
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "SINGLE"
    scene.display.shading.show_shadows = False
    scene.display.shading.show_cavity = False
    scene.render.resolution_x = scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(where / "FRONT.png")
    bpy.context.view_layer.update()
    bpy.ops.render.render(write_still=True)
    emit(where / "SURVEY.json", {"subject": subject.name, "frame": scene.frame_current, "camera": {
        "matrix_world": [list(row) for row in camera.matrix_world], "ortho_scale": survey_cam.ortho_scale,
        "resolution": [720,720]}})


if __name__ == "__main__":
    job = Path(sys.argv[sys.argv.index("--") + 1])
    args = json.loads(job.read_bytes())
    if args.get("survey"):
        survey(job.parent)
    else:
        read_source(args, job.parent)
