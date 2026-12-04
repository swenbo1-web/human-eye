"""Compare the pre-transplant Wind mesh export with the registered V21 in a private Blender.

Uses the archive's native polygon loops and Blender tessellation. Casts only within the
old mesh, with the verified V21 pose for comparison. No scene or file is saved.
"""
from pathlib import Path
import hashlib
import json
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
WORK = Path("D:/codex data/2026-09-22/fps-blender-models/work")
RAW = Path("D:/HumanEye/runs/M6-PLUGIN-HELD-OUT-SKIN-TARGET-075/wind")


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def first(tree, point, direction):
    point = np.asarray(point, dtype=float)
    direction = np.asarray(direction, dtype=float)
    direction /= np.linalg.norm(direction)
    result, _, triangle, _ = tree.ray_cast(Vector(point + 2 * direction), Vector(-direction), 4)
    if result is None:
        return None, None
    return np.asarray(result, dtype=float), triangle


def main():
    archive_file = WORK / "mesh_uv_original.json"
    map_file = WORK / "eye_symmetry_v18_topology.json"
    archive, lineage = read(archive_file), read(map_file)
    frozen = read(RAW / "FROZEN.json")
    source = Path(frozen["cases"]["before"]["path"])
    assert digest(source) == frozen["cases"]["before"]["sha256"]
    bpy.ops.wm.open_mainfile(filepath=str(source), load_ui=False, use_scripts=False)
    obj = bpy.context.scene.objects[archive["name"]]
    live = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    matrix = np.asarray(obj.matrix_world)
    local = np.array([v.co[:] for v in live.vertices])
    old = np.asarray(archive["vertices"])
    kept = lineage["kept_original_faces"]
    old_faces = archive["polygons"]
    assert len(old) == 27560 and len(old_faces) == 28442
    assert len(archive["loops"]) == len(archive["uv"])
    for poly, loops in zip(old_faces, archive["polyloops"], strict=True):
        assert poly == [archive["loops"][i] for i in loops]
    same_order = {orig: i for i, orig in enumerate(kept) if orig < len(old_faces)
                  and list(live.polygons[i].vertices) == old_faces[orig]}
    assert len(same_order) == 28071 and max(kept) == len(old_faces)
    unchanged = (old == local[:len(old)]).all(axis=1)
    assert unchanged.sum() == 25749 and np.linalg.matrix_rank(old[unchanged] - old[unchanged].mean(axis=0)) == 3
    mesh = bpy.data.meshes.new("private pre-transplant polygons")
    mesh.from_pydata(archive["vertices"], [], old_faces)
    mesh.update()
    mesh.calc_loop_triangles()
    assert len(mesh.loop_triangles) == 50225
    triangles = [tuple(t.vertices) for t in mesh.loop_triangles]
    owners = [t.polygon_index for t in mesh.loop_triangles]
    q = read(RAW / "reading_001/before/NATIVE_RECHECK_REQUEST.json")
    center_world = np.asarray(q["registration"]["point_world"])
    center_local = np.linalg.solve(matrix[:3, :3], center_world - matrix[:3, 3])
    old_world = (old - center_local) @ matrix[:3, :3].T
    old_tree = BVHTree.FromPolygons(old_world.tolist(), triangles, all_triangles=True)
    live.calc_loop_triangles()
    current_vertices = (local - center_local) @ matrix[:3, :3].T
    live_tree = BVHTree.FromPolygons(current_vertices.tolist(), [tuple(t.vertices) for t in live.loop_triangles], all_triangles=True)
    oblique = np.array(q["cameras"]["target_angle"]["world_camera"])[:3, 2]
    readbacks = read(RAW / "reading_001/before/READINGS.json")
    lines = {}
    for label, line in readbacks["lines"].items():
        records = []
        for point in line["target"]["points"]:
            yz = np.asarray(point["plane_world_yz"]) - center_world[1:]
            query = [0., *yz]
            old_point, itri = first(old_tree, query, [1., 0., 0.])
            live_point, live_tri = first(live_tree, query, [1., 0., 0.])
            assert old_point is not None and live_point is not None
            witness = point.get("front") or point.get("front_first")
            if witness is not None and witness["owner"] == "subject":
                assert live.loop_triangles[live_tri].polygon_index == witness["polygon"]
                assert abs((live_point[0] + center_world[0] - witness["world"][0]) * 1000) <= .002
            check, second = first(old_tree, old_point, oblique)
            face = owners[itri]
            triangle = old_world[triangles[itri], :]
            bary = np.linalg.solve(np.vstack((triangle[:,1:].T, np.ones(3))), [*yz, 1.])
            assert np.min(bary) > -1e-4 and np.max(bary) < 1.0001
            exact_old_x = float(bary @ triangle[:,0])
            assert abs(exact_old_x - old_point[0]) * 1000 <= .002
            live_x = (witness["world"][0] - center_world[0]) if witness and witness["owner"] == "subject" else live_point[0]
            delta = float((exact_old_x - live_x) * 1000)
            match_position = float(np.linalg.norm(old_point - check) * 1000) if check is not None else None
            records.append({"offset_mm": point["offset_mm"], "archive_face": face, "current_face": live.loop_triangles[live_tri].polygon_index,
                            "archived_triangle_vertices": triangles[itri], "old_face_retained_in_v21": face in same_order,
                            "old_first_same_oblique_polygon": second is not None and owners[second] == face,
                            "old_oblique_hit_distance_mm": match_position, "current_qualified_skin": point["status"] == "measured",
                            "archive_relative_to_v21_mm_at_screen_position": delta,
                            "old_x_mm_centered": exact_old_x * 1000, "v21_x_mm_centered": float(live_x * 1000)})
        x = np.array([r["old_x_mm_centered"] for r in records])
        center = len(x)//2
        known = [r["current_qualified_skin"] for r in records]
        lines[label] = {"stations": records, "center": records[len(records)//2],
                        "archive_front_and_oblique_same_polygon": sum(r["old_first_same_oblique_polygon"] for r in records),
                        "distinct_archived_polygons": len({r["archive_face"] for r in records}),
                        "archive_center_inward_from_own_chord_mm": float((x[0]+x[-1])/2-x[center]),
                        "current_qualified_positions": sum(known),
                        "v21_center_inward_from_own_chord_mm": line["target"]["sag_mm"][center] if known[0] and known[-1] and known[center] else None,
                        "same_material_pair_verified": False}
    assert digest(source) == frozen["cases"]["before"]["sha256"]
    result = {"original_export": str(archive_file), "original_sha256": digest(archive_file),
              "v18_topology_map": str(map_file), "map_sha256": digest(map_file), "v21_source": str(source),
              "v21_sha256": digest(source), "vertices": len(old), "polygons": len(old_faces), "native_triangles": len(triangles),
              "old_faces_with_exact_v21_directed_loops": len(same_order),
              "later_kept_polygon_absent_in_export": [i for i in kept if i >= len(old_faces)],
              "original_vertices_unchanged_in_v21_local_frame": int(unchanged.sum()),
              "archive_contains_face_material_ids": "material_slots" in archive or "mat" in archive,
              "lines": lines, "units_note": "V21 verified Blender units converted to mm. Deltas compare front surfaces at the same projected position, not proven homologous material.",
              "external_inputs_modified": False, "saved": False}
    (HERE / "WIND_PRETRANSPLANT.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf8", newline="\n")


if __name__ == "__main__":
    main()
