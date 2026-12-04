"""Read a bounded set of historical Wind files, without modifying or saving a scene."""
import hashlib
import json
from pathlib import Path

import bpy
import numpy as np


OUT = Path(__file__).resolve().parent
PROJECT = Path("D:/codex data/2026-09-22/fps-blender-models")
RUNS = Path("D:/HumanEye/runs")
REG = RUNS / "M6-PLUGIN-LOCAL-REFINE-ENTRY-021/fixture/REGISTRATION.json"
HISTORY = PROJECT / "work/eye_symmetry_v18_topology.json"
FILES = [
    "outputs/character_orbit_seam_v21.blend",
    "work/scene_before_resume_20260923_211851.blend",
    "work/scene_before_resume_20260924_233042.blend",
    "work/scene_before_resume_20260926_164758.blend",
    "work/scene_before_resume_20260927_114032.blend",
    "work/user_stretch_20260930_recovery.blend",
    "outputs/character_orbit_refined_v22.blend",
    "outputs/character_orbit_symmetry_v23.blend",
    "outputs/character_v21_eye_skin_repair.blend",
    "outputs/FengChi_Manny.blend",
]


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def native_topology(mesh):
    order = np.empty(len(mesh.loops), dtype=np.int32)
    mesh.loops.foreach_get("vertex_index", order)
    sizes = np.empty(len(mesh.polygons), dtype=np.int32)
    mesh.polygons.foreach_get("loop_total", sizes)
    return hashlib.sha256(order.tobytes() + sizes.tobytes()).hexdigest()


def local_points(mesh):
    values = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
    mesh.vertices.foreach_get("co", values)
    return values.reshape(-1, 3).astype(float)


def main():
    reg = json.loads(REG.read_bytes())
    history = json.loads(HISTORY.read_bytes())
    kept, mirrored = len(history["kept_original_faces"]), len(history["mirrored_source_faces"])
    anchor_polygon = reg["source_polygon"]
    rows = []
    base = None
    native_triangle = set(reg["source_vertices"])
    weights = np.array(reg["barycentric"])
    for relative in FILES:
        path = PROJECT / relative
        original_sha = sha(path)
        bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
        scene = bpy.context.scene
        objects = [o for o in scene.objects if o.type == "MESH"]
        row = {"file":relative, "sha256":original_sha, "scene_mesh_count":len(objects),
               "mesh_vertex_counts":sorted(len(o.data.vertices) for o in objects)}
        obj = scene.objects.get(reg["object_name"])
        if base is not None and (obj is None or obj.type != "MESH"):
            matches = [o for o in objects if len(o.data.vertices)==len(base) and native_topology(o.data)==signature]
            obj = matches[0] if len(matches)==1 else None
        if obj is None or obj.type != "MESH":
            if base is None:
                raise ValueError("The registered baseline mesh must be opened first")
            row["identity"] = "no_unique_matching_registered_mesh"
        else:
            graph = bpy.context.evaluated_depsgraph_get()
            evaluated = obj.evaluated_get(graph)
            mesh = evaluated.data
            sign = native_topology(mesh)
            local = local_points(mesh)
            matrix = np.asarray(evaluated.matrix_world, dtype=float)
            points = local @ matrix[:3, :3].T + matrix[:3, 3]
            mesh.calc_loop_triangles()
            if base is None:
                base = points.copy()
                base_local = local.copy()
                outside = np.ones(len(local), dtype=bool)
                outside[reg["transition_vertices"]] = False
                base_slot = mesh.polygons[anchor_polygon].material_index
                signature = sign
                base_matrix = np.asarray(evaluated.matrix_world,dtype=float).copy()
                triangle = mesh.loop_triangles[reg["source_triangle"]]
                assert anchor_polygon >= kept + mirrored
                assert triangle.polygon_index == anchor_polygon and set(triangle.vertices) == native_triangle
                assert np.linalg.norm(weights @ points[reg["source_vertices"]] - reg["point_world"]) < .000002
            same = sign==signature and len(points)==len(base)
            row.update(object=obj.name, native_vertices=len(points), native_polygons=len(mesh.polygons),
                       same_directed_polygons=same, same_matrix=np.array_equal(np.asarray(evaluated.matrix_world),base_matrix))
            same_triangle = same and any(tri.polygon_index==anchor_polygon and set(tri.vertices)==native_triangle
                                         for tri in mesh.loop_triangles)
            row["same_triangle_on_registered_polygon"] = bool(same_triangle)
            if same_triangle and scene.unit_settings.scale_length==reg["units_m"] and mesh.polygons[anchor_polygon].material_index==base_slot:
                stationary = np.all(base_local[outside]==local[outside],axis=1)
                row["unchanged_outside_vertices_in_local_space"] = int(stationary.sum())
                row["compared_outside_vertices"] = len(stationary)
                coordinates = base_local[outside][stationary]
                if len(coordinates) >= 4 and np.linalg.matrix_rank(coordinates-coordinates.mean(0))==3:
                    local_delta_in_original_frame = (local-base_local) @ base_matrix[:3,:3].T * 1000 * reg["units_m"]
                    motion = weights @ local_delta_in_original_frame[reg["source_vertices"]]
                    row["source_frame_anchor_outward_change_mm"] = float(motion @ reg["view_direction_outward"])
                    row["source_frame_transition_peak_mm"] = float(np.linalg.norm(
                        local_delta_in_original_frame[reg["transition_vertices"]],axis=1).max())
            comparable = same_triangle and row["same_matrix"] and scene.unit_settings.scale_length==reg["units_m"]
            if comparable:
                d = (points-base)*1000*reg["units_m"]
                anchor_delta = weights @ d[reg["source_vertices"]]
                row.update(identity="same_source_triangle_and_scene_transform",
                           signed_anchor_outward_change_mm=float(anchor_delta @ np.array(reg["view_direction_outward"])),
                           anchor_motion_mm=float(np.linalg.norm(anchor_delta)),
                           max_motion_in_registered_transition_mm=float(np.linalg.norm(d[reg["transition_vertices"]],axis=1).max()))
            else:
                row["identity"] = "insufficient_for_same_frame_material_point_measurement"
        assert sha(path)==original_sha
        rows.append(row)
    assert len(base)==28318 and kept+mirrored<=anchor_polygon<29320
    result = {"engine":bpy.app.version_string,"registered_triangle":reg["source_triangle"],"registered_polygon":anchor_polygon,
              "copied_core_vertex_pairs":len(history["mirrored_vertices"]), "copied_core_polygons":mirrored,
              "bridge_polygon_range_inclusive":[kept+mirrored,29319],
              "anchor_has_direct_mirrored_polygon_mapping":False,
              "interpretation":"Historical position differences and lineage only. None of these comparisons records artistic approval of the healthy target.",
              "registration_sha256":sha(REG),"construction_map_sha256":sha(HISTORY),"files":rows}
    (OUT/"WIND_HISTORY.json").write_text(json.dumps(result,indent=2,ensure_ascii=False)+"\n",encoding="utf8",newline="\n")
    print("WIND_HISTORY_OK", len(rows), [(r["file"],r.get("signed_anchor_outward_change_mm")) for r in rows])


if __name__ == "__main__":
    main()
