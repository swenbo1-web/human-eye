"""Recover construction provenance on a real Wind file; use it only for observation."""
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np


HERE = Path(__file__).resolve().parent
WIND = Path("D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071/wind")
HISTORY = Path("D:/codex data/2026-09-22/fps-blender-models/work/eye_symmetry_v18_topology.json")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def unit(v):
    return v / np.linalg.norm(v)


def cast_in_blender():
    import bpy
    from mathutils import Vector

    scene = bpy.context.scene
    reg = json.loads((WIND / "public/APPROVED.json").read_bytes())
    history = json.loads(HISTORY.read_bytes())
    registry = Path("D:/HumanEye/runs/M6-PLUGIN-LOCAL-REFINE-ENTRY-021/fixture/REGISTRATION.json")
    edit_scope = json.loads(registry.read_bytes())
    witness = json.loads((WIND / "witnesses_001/witness/ACTUAL.json").read_bytes())
    obj = scene.objects[reg["object_name"]]
    graph = bpy.context.evaluated_depsgraph_get()
    mesh = obj.evaluated_get(graph).data
    mesh.calc_loop_triangles()
    tris = np.array([list(t.vertices) for t in mesh.loop_triangles])
    poly = np.array([t.polygon_index for t in mesh.loop_triangles])
    loops = np.array([list(t.loops) for t in mesh.loop_triangles])
    shading = np.array([list(n.vector) for n in mesh.corner_normals])
    uv = np.array([list(item.vector) for item in mesh.uv_layers[0].uv])
    local = np.array([list(v.co) for v in mesh.vertices])
    transform = np.array(obj.matrix_world)
    world = local @ transform[:3, :3].T + transform[:3, 3]
    camera = np.array(reg["cameras"]["front"]["world_camera"])
    size = reg["cameras"]["front"]["full_resolution"][0]
    scale = reg["cameras"]["front"]["scale"]
    normal_matrix = np.linalg.inv(transform[:3, :3]).T
    reflection = np.diag([1., -1., 1.])
    mirror_world = transform[:3, :3] @ reflection @ np.linalg.inv(transform[:3, :3])
    copied = {int(b): int(a) for a, b in history["mirrored_vertices"].items()}
    kept = {int(old): new for new, old in enumerate(history["kept_original_faces"])}
    pairs = {len(kept) + n: kept[old] for n, old in enumerate(history["mirrored_source_faces"])}
    by_vertices = {tuple(sorted(tri)): i for i, tri in enumerate(tris)}
    assert np.array_equal(tris, np.load(WIND / "controls_001/baseline/NATIVE.npz")["faces"])
    for target, donor in pairs.items():
        mapped = [copied[v] for v in mesh.polygons[target].vertices]
        original = list(mesh.polygons[donor].vertices)
        assert len(mapped) == len(original) and any(mapped == (original[n:] + original[:n])[::-1] for n in range(len(mapped)))
    core_triangles = [i for i, p in enumerate(poly) if p in pairs]
    shared_triangles = {i for i in core_triangles if
                        (j := by_vertices.get(tuple(sorted(copied[v] for v in tris[i])))) is not None and poly[j] == pairs[poly[i]]}
    src = np.array([copied[i] for i in copied])
    dst = np.array(list(copied))
    expected = local[src].copy()
    expected[:, 1] = 2 * history["reflection_y"] - expected[:, 1]
    mismatch = np.linalg.norm((local[dst]-expected) @ transform[:3, :3].T, axis=1)*1000
    mm = float(scene.unit_settings.scale_length) * 1000
    assert mm == 1000

    def ray(start, direction, distance):
        hit, pos, _, face, owner, _ = scene.ray_cast(graph, Vector(start), Vector(direction), distance=distance)
        if not hit:
            return None
        return np.array(pos), (int(face) if owner.original == obj else -2)

    def layers(start, direction, distance):
        first = ray(start, direction, distance)
        if first is None:
            return None
        pos, index = first
        second = ray(pos + direction * (.003/mm), direction, .008)
        return {"first": index, "first_point": pos.tolist(), "material": int(mesh.polygons[index].material_index) if index >= 0 else None,
                "second": second[1] if second else None, "gap_mm": float(np.linalg.norm(second[0]-pos))*mm if second else None}

    def surface_triangle(p, position):
        matches = []
        for i in np.flatnonzero(poly == p):
            a, b, c = world[tris[i]]
            v, *_ = np.linalg.lstsq(np.column_stack((b-a, c-a)), position-a, rcond=None)
            bary = np.array([1-v.sum(), *v])
            err = np.linalg.norm(bary @ world[tris[i]] - position)*mm
            if bary.min() > -1e-4 and err < .002:
                matches.append((int(i), bary))
        return matches

    records = []
    probe = json.loads((HERE/"IMAGE_PROBE.json").read_bytes())["results"]["shading_disabled"][0]["strongest_edge"]
    for px, py in [(924, 787), (924, 788), (985, 814), (1030, 809), *probe]:
        right, up, back = camera[:3, :3].T
        start = camera[:3, 3] + right*((px+.5)/size-.5)*scale + up*(.5-(py+.5)/size)*scale
        target = layers(start, -back, 8.)
        assert target and target["first"] >= 0
        p = target["first"]
        position = np.array(target["first_point"])
        matches = surface_triangle(p, position)
        assert len(matches) == 1
        i, bary = matches[0]
        rec = {"pixel": [px, py], "target": target, "target_triangle": i, "historical_core_member": p in pairs}
        corner_ids = set(mesh.polygons[p].vertices)
        rec["historical_scope_readback"] = {
            "quad_or_triangle_vertices": sorted(corner_ids),
            "lid_vertices": sorted(corner_ids & set(edit_scope["hard_regions"]["lower_lid"])),
            "in_transition_registry": sorted(corner_ids & set(edit_scope["transition_vertices"])),
            "distance_to_old_center_mm": float(np.linalg.norm(position-np.array(edit_scope["point_world"]))*mm),
        }
        rec["target_views"] = {}
        for name, view in reg["cameras"].items():
            view_back=unit(np.array(view["world_camera"])[:3,2])
            result=layers(position+view_back,-view_back,2.)
            assert result
            rec["target_views"][name] = {"visible_same_polygon": result["first"]==p,
                                         "distance_mm":float(np.linalg.norm(np.array(result["first_point"])-position))*mm}
        if p in pairs:
            vertices = [copied[v] for v in tris[i]]
            donor = pairs[p]
            rec["donor_polygon"] = int(donor)
            dst_poly, src_poly = mesh.polygons[p], mesh.polygons[donor]
            src_uv = {v: uv[l] for v,l in zip(src_poly.vertices,src_poly.loop_indices)}
            common_uv = np.array([src_uv[copied[v]] for v in dst_poly.vertices])
            rec["corresponding_corner_uv_max_abs"] = float(np.max(np.abs(common_uv-uv[list(dst_poly.loop_indices)])))
            rec["same_native_triangle"] = i in shared_triangles
            # A quad may be split along the opposite diagonal on the donor. Find the material
            # point on its actual triangles via the existing corner UV parametrization.
            donor_uv = bary @ np.array([src_uv[v] for v in vertices])
            locations = []
            for t in np.flatnonzero(poly == donor):
                a,b,c = uv[loops[t]]
                mat = np.column_stack((b-a,c-a))
                if abs(np.linalg.det(mat)) < 1e-12:
                    continue
                rs = np.linalg.solve(mat, donor_uv-a)
                weights = np.array([1-rs.sum(), *rs])
                if np.min(weights) >= -1e-8:
                    locations.append((int(t), weights))
            rec["donor_uv_matches"] = len(locations)
            if len(locations) != 1 or rec["corresponding_corner_uv_max_abs"] > 1e-6:
                records.append(rec)
                continue
            j, donor_bary = locations[0]
            dp = donor_bary @ world[tris[j]]
            target_corner = unit(bary @ shading[loops[i]])
            donor_corner = unit(donor_bary @ shading[loops[j]])
            target_geom = unit(np.cross(*(world[tris[i]][1:]-world[tris[i]][0])))
            donor_geom = unit(np.cross(*(world[tris[j]][1:]-world[tris[j]][0])))

            def angle(a, b):
                return float(np.degrees(np.arctan2(np.linalg.norm(np.cross(a,b)), np.dot(a,b))))

            target_for_src = {copied[v]: v for v in dst_poly.vertices}
            alt_points = world[[target_for_src[v] for v in tris[j]]]
            alt_geom = -unit(np.cross(*(alt_points[1:]-alt_points[0])))
            target_loop_for_src = {copied[v]: l for v,l in zip(dst_poly.vertices,dst_poly.loop_indices)}
            alt_normal = unit(normal_matrix @ (donor_bary @ shading[[target_loop_for_src[v] for v in tris[j]]]))
            alt_pos = donor_bary @ alt_points
            rec.update(donor_triangle=int(j), donor_point=dp.tolist(), donor_uv=donor_uv.tolist(), donor_barycentric=donor_bary.tolist(),
                       geometric_normal_difference_deg=angle(target_geom, unit(mirror_world @ donor_geom)),
                       shading_direction_difference_deg=angle(unit(normal_matrix @ target_corner),unit(normal_matrix @ reflection @ donor_corner)),
                       same_corners_other_diagonal={"type":"offline piecewise triangle interpolation at same UV",
                                                  "distance_to_actual_target_point_mm":float(np.linalg.norm(alt_pos-position))*mm,
                                                  "front_axis_shift_mm":float(np.dot(alt_pos-position, back))*mm,
                                                  "geometric_normal_difference_to_donor_deg":angle(alt_geom, unit(mirror_world @ donor_geom)),
                                                  "shading_direction_difference_to_donor_deg":angle(alt_normal,unit(normal_matrix @ reflection @ donor_corner))})
            rec["views"] = {}
            for name, view in reg["cameras"].items():
                cm = np.array(view["world_camera"])
                view_back = unit(cm[:3, 2])
                for key, direction in [("actual", view_back), ("locally_reflected", unit(mirror_world @ view_back))]:
                    origin = dp + direction*1.0
                    result = layers(origin, -direction, 2.)
                    assert result is not None
                    result["mapped_point_behind_first_mm"] = float(np.dot(np.array(result["first_point"])-dp, direction)*mm)
                    result["same_surface_point"] = result["first"] == poly[j] and abs(result["mapped_point_behind_first_mm"]) < .002
                    rec["views"][name+"_"+key] = result
        records.append(rec)
    assert [records[k]["target_triangle"] for k in (0,2,3)] == [x["point"]["triangle"] for x in witness["records"]]
    assert abs(records[1]["target"]["gap_mm"] - .237286) < .002
    output = {"source_sha256": reg["asset"]["sha256"], "historical_map_sha256": sha(HISTORY), "historical_scope_sha256": sha(registry), "verified_vertex_pairs": len(copied),
              "verified_polygons_reversed_winding": len(pairs), "triangles_in_core": len(core_triangles),
              "triangles_with_same_donor_triangulation": len(shared_triangles),
              "bridge_polygons_without_this_identity": len(mesh.polygons)-len(kept)-len(pairs),
              "versus_archived_mirror_distances_mm_min_median_max": [float(np.min(mismatch)), float(np.median(mismatch)), float(np.max(mismatch))],
              "mesh_modifiers": [m.type for m in obj.modifiers], "linked_armature": obj.find_armature() is not None,
              "shape_keys": [(x.name, float(x.value)) for x in obj.data.shape_keys.key_blocks],
              "selection": "First four are known 071 optical witnesses plus an adjacent pixel. Last two are the maximum reversed edge selected from the highest scoring coarse image window, before donor lookup. Retrospective asset.",
              "records": records}
    Path(sys.argv[-1]).write_text(json.dumps(output, indent=2, ensure_ascii=False), encoding="utf8")


def run():
    cfg = json.loads((WIND / "public/APPROVED.json").read_bytes())
    source = Path(cfg["asset"]["path"])
    assert sha(source) == cfg["asset"]["sha256"]
    with tempfile.TemporaryDirectory(prefix="m6_071_review_") as td:
        copy = Path(td)/"private.blend"
        out = Path(td)/"native.json"
        shutil.copyfile(source, copy)
        argv = ["D:/Tools/blender5.2/blender.exe","-b","--factory-startup","--disable-autoexec","-t","2",
                str(copy),"--python-exit-code","13","-P",str(Path(__file__).resolve()),"--",str(out)]
        proc = subprocess.run(argv, capture_output=True, timeout=90, creationflags=subprocess.CREATE_NO_WINDOW)
        if proc.returncode:
            raise RuntimeError((proc.stdout+proc.stderr).decode("utf8", errors="replace")[-3500:])
        assert sha(source) == sha(copy) == cfg["asset"]["sha256"]
        result = json.loads(out.read_bytes())
    (HERE/"DONOR.json").write_text(json.dumps(result, indent=2, ensure_ascii=False)+"\n", encoding="utf8", newline="\n")
    print(result["verified_polygons_reversed_winding"], result["triangles_with_same_donor_triangulation"],
          result["versus_archived_mirror_distances_mm_min_median_max"])
    for row in result["records"]:
        print(row["pixel"], row["target"]["first"], row.get("donor_polygon"), row.get("geometric_normal_difference_deg"),
              row.get("shading_direction_difference_deg"), {k:(v["first"],v["second"],v["gap_mm"],v["same_surface_point"]) for k,v in row.get("views",{}).items()})


if __name__ == "__main__":
    if "--" in sys.argv:
        cast_in_blender()
    else:
        run()
