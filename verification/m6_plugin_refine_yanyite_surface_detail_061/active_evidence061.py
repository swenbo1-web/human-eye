"""Check the active trial's read-back support, dose, line and actual surface gradients."""
from fractions import Fraction
from pathlib import Path
import argparse
import json

import numpy as np

from zero_evidence061 import read, pin


def line_may_move(piece, ring):
    lo, hi = Fraction(0), Fraction(1)
    start, stop = (tuple(map(Fraction,piece[key])) for key in ("start_barycentric", "end_barycentric"))
    for a,b in zip(ring, ring[1:]+ring[:1]):
        def side(p):
            return (b[1]-a[1])*(p[2]-a[2])-(b[2]-a[2])*(p[1]-a[1])
        initial, final = side(start), side(stop)
        diff = final-initial
        if not diff:
            if initial <= 0:
                return False
            continue
        cross = -initial/diff
        if diff > 0:
            lo = max(lo,cross)
        else:
            hi = min(hi,cross)
    return lo < hi


def triangle_geometry(world, triangles):
    vertices=world[triangles]
    edges=vertices[:,1:]-vertices[:,:1]
    normal=np.cross(edges[:,0],edges[:,1])
    length=np.linalg.norm(normal,axis=1)
    return edges, normal / np.where(length[:,None] > 0,length[:,None],1), length/2


def inspect(work, method, lineage):
    plan=read(method)
    zpath, apath=work/"states/zero/NATIVE.npz",work/"states/detail/NATIVE.npz"
    with (np.load(zpath,allow_pickle=False) as zero, np.load(apath,allow_pickle=False) as active,
          np.load(lineage,allow_pickle=False) as links):
        fixed_topology=all(np.array_equal(zero[key],active[key]) for key in (
            "base_local","triangles","triangle_loops","polygons","matrix","loop_uvs","material_slots","authored_normals"))
        delta=(active["world"]-zero["world"])*1000.
        actual=np.linalg.norm(delta,axis=1)
        expected=links["lift_mm"][:,None]*np.asarray(plan["outward_world"])
        error=float(np.linalg.norm(delta-expected,axis=1).max())
        intended=np.flatnonzero(links["lift_mm"]>0.)
        moved=np.flatnonzero(actual>0.)
        tris=zero["triangles"]
        changed=np.flatnonzero(np.isin(tris,moved).any(axis=1))
        edges, normal0, areas=triangle_geometry(zero["world"]*1000.,tris)
        _,normal1,_=triangle_geometry(active["world"]*1000.,tris)
        deformation=delta[tris[changed,1:]]-delta[tris[changed,:1]]
        tangential_gradient=np.linalg.svd(np.linalg.pinv(edges[changed]) @ deformation,compute_uv=False)[:,0]
        edge_grade=np.linalg.norm(deformation,axis=2)/np.linalg.norm(edges[changed],axis=2)
        opposite_edge=(tris[changed,1],tris[changed,2])
        third_grade=np.linalg.norm(delta[opposite_edge[0]]-delta[opposite_edge[1]],axis=1)/np.linalg.norm(
            zero["world"][opposite_edge[0]]*1000.-zero["world"][opposite_edge[1]]*1000.,axis=1)
        changed_edges={tuple(sorted((int(a),int(b)))) for t in tris[changed] for a,b in zip(t,np.roll(t,-1))}
        adjacency={key:[] for key in changed_edges}
        for i, t in enumerate(tris):
            for a,b in zip(t,np.roll(t,-1)):
                key=tuple(sorted((int(a),int(b))))
                if key in adjacency:
                    adjacency[key].append(i)
        def angle(unit_arrays, left, right):
            return float(np.degrees(np.arctan2(np.linalg.norm(np.cross(unit_arrays[left],unit_arrays[right])),
                                              unit_arrays[left]@unit_arrays[right])))
        dihedral=[{"edge":edge,"rows":both,"zero_degrees":angle(normal0,*both),
                   "active_degrees":angle(normal1,*both)} for edge,both in adjacency.items() if len(both)==2]
        dihedral.sort(key=lambda d:abs(d["active_degrees"]-d["zero_degrees"]),reverse=True)
        points=[]
        for vertex in intended:
            ix=int(np.flatnonzero(links["new_vertex"]==vertex)[0])
            parent=int(links["new_vertex_parent_triangle"][ix])
            axial=float(delta[vertex] @ np.asarray(plan["outward_world"]))
            mark=next((entry for entry in plan["dose"]["marks"] if entry["source_triangle"]==parent),None)
            points.append({"index":int(vertex),"source_triangle":parent,"actual_outward_mm":axial,
                           "actual_vector_mm":delta[vertex].tolist(),
                           "remaining_mark_mm_interval":[float(x)-axial for x in mark["target_mm_interval"]] if mark else None})
        rule=plan["dose"]
        ring={sub["source_triangle"]:[tuple(map(Fraction,q["barycentric_exact"])) for q in sub["interior"][:3]]
              for sub in plan["subdivisions"]}
        conflicts=[piece["native_triangle"] for piece in plan["guide_pieces"]
                   if piece["native_triangle"] in ring and line_may_move(piece,ring[piece["native_triangle"]])]
        unchanged=int(np.count_nonzero(actual[links["original_vertices"]] == 0.))
        max_grade=float(tangential_gradient.max())
        actual_total, peak=float(actual.sum()),float(actual.max())
        good=(fixed_topology and unchanged==len(links["original_vertices"]) and np.array_equal(moved,intended)
              and error<=rule["coordinate_tolerance_mm"] and actual_total<=rule["original_total_mm"]
              and peak<=rule["original_per_node_mm"] and max_grade<=rule["original_slope_cap"] and not conflicts)
        return {"status":"pass_active_scope_and_dose" if good else "active_scope_or_dose_failed",
                "method":pin(method),"lineage":pin(lineage),"actual_zero":pin(zpath),"actual_active":pin(apath),
                "same_topology_pose_uv_and_authored_normal_codes":fixed_topology,
                "original_vertices_exactly_unchanged":unchanged, "actual_changed_face_rows":changed.tolist(),
                "actual_changed_control_rows":moved.tolist(),"frozen_expected_control_rows":intended.tolist(),
                "max_delta_forecast_error_mm":error,"actual_total_mm":actual_total,"actual_per_node_max_mm":peak,
                "max_tangent_gradient":max_grade,"max_new_edge_slope":float(max(edge_grade.max(),third_grade.max())),
                "changed_area_mm2":float(areas[changed].sum()),
                "area_integrated_displacement_mm3":float((areas[changed]*actual[tris[changed]].mean(axis=1)).sum()),
                "draft_controls":points,"guide_piece_count":len(plan["guide_pieces"]),"guide_support_overlap":conflicts,
                "all_guide_coordinates_fixed":not conflicts and np.array_equal(moved,intended),
                "worst_geometric_dihedral_change_degrees":abs(dihedral[0]["active_degrees"]-dihedral[0]["zero_degrees"]),
                "geometric_dihedral_top":dihedral[:12]}


if __name__ == "__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    for name in ("work","method","lineage","output"):
        cli.add_argument(name,type=Path)
    args=cli.parse_args()
    evidence=inspect(args.work,args.method,args.lineage)
    with args.output.open("x",encoding="utf-8") as out:
        json.dump(evidence,out,ensure_ascii=False,indent=2)
    raise SystemExit(0 if evidence["status"]=="pass_active_scope_and_dose" else 1)
