"""Independently score the frozen target forecast or an actual native readback."""

import argparse
import json
from pathlib import Path
from time import perf_counter_ns

import numpy as np

from public_scope066 import ROOT, RUNS, pin


TOL_MM = .105
ROUND_MM = .003


def normal_and_area(world, faces):
    p = world[faces]
    cross = np.cross(p[:,1]-p[:,0], p[:,2]-p[:,0])
    norms = np.linalg.norm(cross,axis=1)
    area = np.zeros(len(world),dtype=np.float64)
    for corner in faces.T:
        np.add.at(area,corner,norms/6*1e6)
    return cross/np.maximum(norms[:,None],1e-30), area


def scope_edges(faces, scope):
    rows = faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)
    faces_per_edge = np.arange(len(rows))//3
    rows = np.sort(rows,axis=1)
    order = np.lexsort(rows.T)
    _, first, counts = np.unique(rows[order],axis=0,return_index=True,return_counts=True)
    first = first[counts==2]
    actual_edges = rows[order[first]]
    sides = faces_per_edge[order[np.column_stack([first,first+1])]]
    active = scope[faces].any(axis=1)
    return sides[active[sides].sum(axis=1) == 1], actual_edges[active[sides].sum(axis=1) == 1]


def hinge(normals, pairs):
    left,right = pairs.T
    return np.degrees(np.arccos(np.clip(np.sum(normals[left]*normals[right],axis=1),-1.,1.)))


def continuity(reference, state, faces, inside):
    ref_norm, _ = normal_and_area(reference, faces)
    actual_norm, _ = normal_and_area(state, faces)
    pairs, edges = scope_edges(faces,inside)
    if not len(pairs):
        return {"seam_edge_count":0}
    old_angle, new_angle = hinge(ref_norm,pairs),hinge(actual_norm,pairs)
    changes = new_angle-old_angle
    normals_change = np.degrees(np.arccos(np.clip(
        np.sum(ref_norm*actual_norm,axis=1),-1.,1.)))
    changed_triangles = np.any(inside[faces],axis=1)
    return {"seam_edge_count":len(edges),"seam_hinge_before_median_deg":float(np.median(old_angle)),
            "seam_hinge_after_median_deg":float(np.median(new_angle)),
            "seam_hinge_max_change_deg":float(np.max(np.abs(changes))),
            "seam_hinge_largest_increase_deg":float(np.max(changes)),
            "changed_support_normal_max_change_deg":float(np.max(normals_change[changed_triangles])),
            "triangle_flip_count_at_moved_support":int(np.count_nonzero(normals_change[changed_triangles]>=90.))}


def measure_errors(healthy, state, mass, selection, direction):
    error = (state-healthy) @ direction*1000.
    z, w = error[selection],mass[selection]
    if not len(z):
        return {"count":0}
    absolute = np.abs(z)
    return {"count":len(z), "native_vertex_area_mass_mm2":float(w.sum()),
            "axial_rmse_mm":float(np.sqrt(np.average(z*z,weights=w))),
            "axial_max_error_mm":float(np.max(absolute)),
            "worst_vertex_id":int(np.flatnonzero(selection)[np.argmax(absolute)]),
            "above_tolerance_area_mm2":float(w[absolute>TOL_MM].sum()),
            "above_tolerance_area_readback_error_range_mm2":[float(w[absolute>TOL_MM+ROUND_MM].sum()),
                                                            float(w[absolute>TOL_MM-ROUND_MM].sum())],
            "outward_overshoot_area_mm2":float(w[z>TOL_MM].sum()),
            "axial_max_outward_overshoot_mm":float(max(0.,z.max()))}


def read_actual(path, case, mesh):
    if path is None:
        return mesh["world"]+mesh["delta"]
    with np.load(path,allow_pickle=False) as actual:
        if "world" in actual:
            world = actual["world"]
        else:
            world = actual["points"] @ actual["matrix"][:3,:3].T + actual["matrix"][:3,3]
        if world.shape != mesh["world"].shape:
            raise ValueError(f"{case}: reopened vertex identity lost")
        if "faces" in actual and not np.array_equal(actual["faces"],mesh["faces"]):
            raise ValueError(f"{case}: reopened native source faces no longer agree")
        if "triangles" in actual and not np.array_equal(actual["triangles"],mesh["faces"]):
            raise ValueError(f"{case}: reopened native triangles no longer agree")
    return world


def score(case, forecast, actual):
    with np.load(forecast,allow_pickle=False) as mesh:
        identity, faces, hard, eligible = (mesh[k] for k in ("world","faces","hard","eligible"))
        conservative = mesh["weights"] > 0
        current = read_actual(actual,case,mesh)
        moves = current-identity
        moved = np.any(moves != 0,axis=1)
        result = {"case":case,"stage":"forecast_no_mesh_write" if actual is None else "independent_reopen",
                  "forecast":pin(forecast), "actual":pin(actual) if actual else None,
                  "physical_affected_vertices":int(moved.sum()),
                  "outside_scope_moved_vertices":int((moved & ~eligible).sum()),
                  "outside_existing_brush_moved_vertices":int((moved & ~conservative).sum()),
                  "hard_protected_moved_vertices":int((moved & hard).sum()),
                  "total_displacement_mm":float(np.linalg.norm(moves,axis=1).sum()*1000.),
                  "maximum_displacement_mm":float(np.linalg.norm(moves,axis=1).max()*1000.),
                  "scope_boundary":continuity(identity,current,faces,eligible),
                  "interior_motion_boundary":continuity(identity,current,faces,moved)}
        if case == "wind":
            result["shape_truth"] = "unknown_no_healthy_same_eye_native_surface"
            return result
        source = RUNS/"M6-PLUGIN-DENT-REPAIR-022/fixture_face/private_scoring"
        native = source/"before_damaged/GEOMETRY.npz"
        target = source/"PRIVATE_NATIVE_TARGETS.npz"
        with np.load(native,allow_pickle=False) as original, np.load(target,allow_pickle=False) as ideal:
            match = original["points"] @ original["matrix"][:3,:3].T + original["matrix"][:3,3]
            if not np.array_equal(match,identity) or not np.array_equal(original["faces"],faces):
                raise ValueError("Controlled Face does not match withheld source native geometry")
            movement, damage = ideal["ideal_world_displacement"],ideal["native_damage_mask"]
        healthy = identity+movement
        _,area = normal_and_area(healthy,faces)
        score_domains = {"whole_authorized_patch":eligible,"actually_damage_affected":damage,
                         "damage_affected_in_writable_brush":damage & conservative,
                         "normal_in_authorized_patch":eligible & ~damage}
        direction = np.array([0.,0.,1.])
        result["face_private_truth"] = {"source":pin(native),"delta":pin(target),
            "shape_errors":{name:{stage:measure_errors(healthy,data,area,selection,direction)
                                   for stage,data in (("before",identity),("after",current))}
                            for name,selection in score_domains.items()}}
        return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("case",choices=["wind","face"])
    cli.add_argument("forecast", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--actual", type=Path)
    args = cli.parse_args()
    start = perf_counter_ns()
    data = score(args.case,args.forecast,args.actual)
    data["wall_ns"] = perf_counter_ns()-start
    if not args.output.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError("Score write outside the isolated evidence directory")
    with args.output.open("x",encoding="utf-8") as out:
        json.dump(data,out,indent=2,allow_nan=False)
