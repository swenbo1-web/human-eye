"""Independently score the saved Artec draft and inspect native screen sections."""
from pathlib import Path
import sys
from time import perf_counter_ns

from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from positive076 import ROOT, checked, pin, put, read


def clip(polygon, field):
    kept = []
    for start, end in zip(polygon, polygon[1:] + polygon[:1]):
        a, b = float(start @ field), float(end @ field)
        if a >= 0.:
            kept.append(start)
        if (a >= 0.) != (b >= 0.):
            kept.append(start + a/(a-b)*(end-start))
    return kept


def fraction(polygon):
    if len(polygon) < 3:
        return 0.
    s, t = np.asarray(polygon)[:, 1:].T
    return float(abs((s*np.roll(t,-1) - t*np.roll(s,-1)).sum()))


def area_delta(before, after, area, tolerance):
    unit_triangle = list(np.eye(3))

    def excess_area(depth):
        return float(sum(a*fraction(clip(unit_triangle, d-tolerance)) for a,d in zip(area,depth)))

    def entering(old,new):
        return float(sum(a*fraction(clip(clip(unit_triangle,tolerance-o),n-tolerance))
                         for a,o,n in zip(area,old,new)))

    return {"outward_overrun_before_mm2": excess_area(before), "outward_overrun_after_mm2": excess_area(after),
            "new_outward_overrun_mm2": entering(before, after),
            "over_tolerance_before_mm2": excess_area(before) + excess_area(-before),
            "over_tolerance_after_mm2": excess_area(after) + excess_area(-after)}


def visibility(point, tree, row, camera_back):
    at, _normal, polygon, _distance = tree.ray_cast(Vector(point + 500.*camera_back), Vector(-camera_back))
    return polygon == row and (at-Vector(point)).length < .005


def sections(config, bind, faces, arrays):
    cameras = config["observation"]["cameras"]
    camera = np.asarray(cameras["front"]["world_camera"])[:3]
    angle = np.asarray(cameras["oblique"]["world_camera"])[:3, 2]
    forward = camera[:, 2]
    center = np.asarray(bind["anchor_world"])*bind["metres_per_blender_unit"]*1000.
    trees = {name: BVHTree.FromPolygons(points.tolist(), faces.tolist(), all_triangles=True)
             for name, points in arrays.items()}
    result = {}
    for axis_index, key in enumerate(("horizontal", "vertical")):
        for offset in (-1.25, 0., 1.25):
            name = key + f"_{offset:+.2f}"
            rows = []
            for step in range(-14,15):
                t = step/4.
                tangents = (camera[:, axis_index]*t + camera[:, 1-axis_index]*offset)
                origin = Vector(center+tangents + 500.*forward)
                report = {"t_mm": t, "profiles": {}}
                for label, tree in trees.items():
                    point, normal, polygon, _distance = tree.ray_cast(origin, Vector(-forward))
                    if (point is None or normal.dot(Vector(forward)) <= .20
                            or not visibility(np.asarray(point),tree,polygon,angle)):
                        report["profiles"][label] = {"status": "unknown"}
                        continue
                    report["profiles"][label] = {"status": "observed", "native_triangle": polygon,
                        "outward_mm_from_origin": float((np.asarray(point)-center)@forward)}
                values = report["profiles"]
                if all(row["status"] == "observed" for row in values.values()):
                    reference = values["historic"]["outward_mm_from_origin"]
                    report["current_minus_historic_mm"] = values["before"]["outward_mm_from_origin"]-reference
                    report["draft_minus_historic_mm"] = values["draft"]["outward_mm_from_origin"]-reference
                rows.append(report)
            verified = [r for r in rows if "draft_minus_historic_mm" in r]
            result[name] = {"valid": len(verified), "total": len(rows), "orthogonal_offset_mm": offset,
                "max_abs_before_mm": max((abs(r["current_minus_historic_mm"]) for r in verified),default=None),
                "max_abs_draft_mm": max((abs(r["draft_minus_historic_mm"]) for r in verified),default=None),
                "rows": rows}
    return result


def main(output):
    start = perf_counter_ns()
    frozen = read(ROOT/"artec_input"/"INPUT.json")
    config = frozen["expression_repair"]
    raw = ROOT/"p"/"c02"/"continuous"
    result = read(raw/"RESULT.json")
    bind = read(raw/"CURRENT_BIND.json")["value"]
    readback = checked(result["readback"]["native"]["native"])
    source = read(checked(frozen["input_details"]))["real_arrays"]
    history = checked({k: config["references"][0][k] for k in ("path","sha256","bytes")})
    with np.load(checked(source),allow_pickle=False) as n, np.load(history,allow_pickle=False) as h, np.load(readback,allow_pickle=False) as r:
        scale_mm = result["readback"]["native"]["units_m"]*1000.
        before, historic, draft = n["current_mesh_xyz"]*1000., h["world_mm"], r["world"]*scale_mm
        faces = h["faces"]
        assert np.array_equal(faces,n["current_faces"]) and np.array_equal(faces,r["faces"])
        assert np.array_equal(before,r["off_world"]*scale_mm)
    with np.load(checked(result["actual_native"]),allow_pickle=False) as live:
        assert np.array_equal(draft,live["world_mm"])
    moved = np.any(before != draft,axis=1)
    injured = np.any(before != historic,axis=1)
    allowed = np.zeros(len(before),dtype=bool)
    allowed[config["licensed"]] = True
    mask = injured[faces].any(axis=1) & allowed[faces].all(axis=1) & ~np.isin(faces,bind["source_vertices"]).any(axis=1)
    selected = faces[mask]
    points = historic[selected]
    measure = .5*np.linalg.norm(np.cross(points[:,1]-points[:,0],points[:,2]-points[:,0]),axis=1)
    axis = np.asarray(config["direction"])
    d0, d1 = ((x-historic)@axis for x in (before,draft))
    values = put(output, {"blender_python": sys.version, "case": "same_pose_known_synthetic_dent",
        "solver_inputs": pin(ROOT/"artec_input"/"INPUT.json"), "reopened_grid": pin(readback),
        "scope": {"unmarked_faces": int(mask.sum()), "area_mm2": float(measure.sum()),
                  "changed_outside_original_license": int((moved & ~allowed).sum()),
                  "unchanged_clean_allowed": int((~moved & allowed & ~injured).sum())},
        "errors": area_delta(d0[selected],d1[selected],measure,frozen["metric"]["repeat_mm"]),
        "sections": sections(config,bind,faces,{"before":before,"draft":draft,"historic":historic}),
        "wall_ns": perf_counter_ns()-start})
    print(values, flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[sys.argv.index("--")+1]))
