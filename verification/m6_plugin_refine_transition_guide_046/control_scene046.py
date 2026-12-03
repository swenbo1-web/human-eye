"""Owned Blender setup for the physical negative cases, using public inputs."""
from __future__ import annotations

from pathlib import Path


def prepared_script(registration, guide, marks, mode, path):
    values = {"reg": registration, "guide": guide, "marks": marks, "mode": mode, "out": str(Path(path))}
    return "parameters = " + repr(values) + "\n" + """
import bpy, json, math
from mathutils import Vector

reg, guide, marks, mode, out = (parameters[k] for k in ("reg", "guide", "marks", "mode", "out"))
scene = bpy.context.scene
obj = scene.objects[reg["object_name"]]
source = obj.data
source.calc_loop_triangles()
main = source.loop_triangles[reg["source_triangle"]]
mark_rows = [row["triangle"] for row in marks]
mark_polygons = {source.loop_triangles[row].polygon_index for row in mark_rows}
skin = source.polygons[main.polygon_index].material_index
raw_guide = [source.loop_triangles[index] for index in guide["faces"]]
reserved = mark_polygons | {main.polygon_index}
row = {"status": "pass", "controlled": mode, "output_guide": guide, "source_polygon": main.polygon_index,
       "source_material_slot": skin, "marker_triangles": mark_rows, "frame": [scene.frame_current, scene.frame_subframe]}
if mode == "marker_conflict":
    triangle = source.loop_triangles[mark_rows[0]]
    row["output_guide"] = {"vertices": list(triangle.vertices[:2]), "faces": [int(triangle.index)]}
    row["guide_is_original_edge_and_intersects_mark"] = True
elif mode == "wrong_layer":
    trial = next(t for t in raw_guide if t.polygon_index not in reserved)
    polygon = source.polygons[trial.polygon_index]
    assert polygon.material_index == skin and source.materials[skin] is not None
    changed_material = source.materials[skin].copy()
    changed_material.name = "046 QA separate otherwise identical material layer"
    source.materials.append(changed_material)
    polygon.material_index = len(source.materials) - 1
    bpy.context.view_layer.update()
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    expected_material = ev.data.polygons[trial.polygon_index].material_index
    assert expected_material == polygon.material_index != skin
    assert all(ev.data.polygons[p].material_index == skin for p in reserved)
    row.update(changed_original_guide_face=int(trial.index), changed_polygon=int(trial.polygon_index),
               changed_material=expected_material, source_and_all_marker_polygons_keep_registered_layer=True)
elif mode == "occluded":
    view = reg["visibility_ray"]
    direction = Vector(view["direction_world"]).normalized()
    units = reg["units_m"]
    radius = .00024 / units
    separation = .003 / units
    reach = min(view["max_distance_world"], .07 / units)
    assert reach > separation * 4
    first, second = guide["vertices"][:2]
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    m = ev.data
    m.calc_loop_triangles()
    world = lambda i: ev.matrix_world @ m.vertices[i].co
    center = (world(first) + world(second)) / 2
    def point(triangle_index, barycentric):
        ids = m.loop_triangles[triangle_index].vertices
        return sum((world(i) * float(w) for i, w in zip(ids, barycentric)), Vector())
    tests = {"source_anchor": point(reg["source_triangle"], reg["barycentric"]), "guide_edge_midpoint": center}
    tests.update({"mark_" + str(i): point(mark["triangle"], mark["barycentric"]) for i, mark in enumerate(marks)})
    def ray(site):
        dg = bpy.context.evaluated_depsgraph_get()
        start = site - direction * (reach / 2)
        hit, location, normal, face, owner, matrix = scene.ray_cast(dg, start, direction, distance=reach)
        return {"origin_world": list(start), "site_world": list(site), "direction_world": list(direction),
                "hit_object": owner.original.name if hit else None, "hit_polygon": int(face) if hit else None,
                "hit_world": list(location) if hit else None}
    visible = {name: ray(vertex) for name, vertex in tests.items()}
    assert all(witness["hit_object"] == obj.name for witness in visible.values())
    normal = -direction
    axis = Vector((1, 0, 0)) if abs(normal.x) < .9 else Vector((0, 1, 0))
    u = normal.cross(axis).normalized()
    v = normal.cross(u).normalized()
    horizon = center + normal * separation
    rings = [horizon + radius * (u * math.cos(i * math.tau / 12) + v * math.sin(i * math.tau / 12))
             for i in range(12)]
    disk_name = "046 QA foreground disk"
    assert disk_name not in scene.objects
    mesh = bpy.data.meshes.new(disk_name)
    mesh.from_pydata(rings, [], [list(range(len(rings)))])
    mesh.update()
    disk = bpy.data.objects.new(disk_name, mesh)
    scene.collection.objects.link(disk)
    bpy.context.view_layer.update()
    occluded = {name: ray(vertex) for name, vertex in tests.items()}
    assert occluded["guide_edge_midpoint"]["hit_object"] == disk_name
    assert all(witness["hit_object"] == obj.name for name, witness in occluded.items() if name != "guide_edge_midpoint")
    row.update(guide_edge=[first, second], guide_original_face=guide["faces"][0], disk=disk.name,
               disk_vertices_world=[list(p) for p in rings], before=visible, after=occluded)
else:
    raise ValueError("Unknown physical control")
with open(out, "x", encoding="utf8") as snapshot:
    json.dump(row, snapshot, ensure_ascii=False, indent=2)
print("046_PHYSICAL_CONTROL_FIXED")
"""
