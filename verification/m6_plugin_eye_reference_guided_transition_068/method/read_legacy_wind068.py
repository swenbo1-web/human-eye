"""Independently verify four public V22 section observations in an owned Blender."""

import json
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy
from mathutils import Vector
import numpy as np


def run(plan):
    start = perf_counter_ns()
    scene = bpy.context.scene
    obj = scene.objects[plan["source_object"]]
    graph = bpy.context.evaluated_depsgraph_get()
    geom = obj.evaluated_get(graph)
    mesh = geom.data
    mesh.calc_loop_triangles()
    faces = np.empty(len(mesh.loop_triangles)*3,dtype=np.int32)
    mesh.loop_triangles.foreach_get("vertices",faces)
    faces = faces.reshape(-1,3)
    polygons = np.empty(len(faces),dtype=np.int32)
    mesh.loop_triangles.foreach_get("polygon_index",polygons)
    index = np.empty(len(mesh.vertices)*3,dtype=np.float32)
    mesh.vertices.foreach_get("co",index)
    matrix = np.array(geom.matrix_world,dtype=np.float64)
    points = index.reshape(-1,3) @ matrix[:3,:3].T+matrix[:3,3]
    unit = float(scene.unit_settings.scale_length)*1000
    poses = np.array([[1,0,0],[.965925826,.258819045,0]],dtype=np.float64)
    samples = []
    for row in plan["section"]:
        expected = row["triangle"]
        if not np.array_equal(faces[expected],row["triangle_vertices"]):
            raise ValueError("V22 does not preserve registered native section face identity")
        point = np.array(row["original_world"],dtype=np.float64)
        hits = []
        for angle in poses:
            pick = point if not hits else np.array(hits[0]["world"])
            good, where, normal, polygon, owner, _ = scene.ray_cast(graph,Vector(pick+.24*angle),
                                                                    Vector(-angle),distance=.55)
            if (not good or owner.original != obj or mesh.polygons[polygon].material_index != 4
                    or float(normal.x) <= .20):
                hits.append(None)
                break
            hits.append({"polygon":int(polygon),"world":list(where),"normal":list(normal)})
        row["v22_two_view_hits"] = hits
        if len(hits) == 2 and all(site is not None for site in hits):
            world_match = np.linalg.norm(np.array(hits[0]["world"])-hits[1]["world"])*unit
            expected_current_location = np.array(row["barycentric"]) @ points[faces[expected]]
            planar_mismatch = np.linalg.norm((np.array(hits[0]["world"])-expected_current_location)[1:])*unit
            first_identity = hits[0]["polygon"] == int(polygons[expected])
            compatible = world_match <= .025 and planar_mismatch <= .8 and first_identity
            row["v22_same_projection_verified"] = bool(compatible)
            row["v22_same_surface_distance_mm"] = float(world_match)
            row["v22_registered_material_plane_mismatch_mm"] = float(planar_mismatch)
        samples.append(row)
    return {"native_object":obj.name,"original_layer":mesh.materials[4].name,
            "source_bytes_sha256":plan["sha256"], "pose":[scene.frame_current,scene.frame_subframe],
            "unit_mm_per_source":unit,"samples":samples,"wall_ns":perf_counter_ns()-start}


if __name__ == "__main__":
    plan = Path(sys.argv[sys.argv.index("--")+1])
    design = json.loads(plan.read_bytes())
    with plan.with_name("V22_SECTIONS.json").open("x",encoding="utf8") as stream:
        json.dump(run(design),stream,indent=2,allow_nan=False)
