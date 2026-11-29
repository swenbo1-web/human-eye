"""Keep 012 observation and condition one actual native-coordinate proposal on exact contact."""
from __future__ import annotations

from fractions import Fraction
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
EDGE = HERE.parent/"m6_plugin_contour_edge_012"
OLD = HERE.parent/"m6_plugin_reference_contour_011"
for location in (HERE,EDGE,OLD):
    if str(location) not in sys.path:
        sys.path.insert(0,str(location))

from contact013 import choose_scale, complete, run_scan
from edge_candidate import analyze as observe_contour
from contour_blender import source_arrays
from fixture_native import native_arrays


TOPOLOGY = ("triangles","polygon_ids","edges","loops","polys")


def preview(obj,before,ids,values):
    """Snapshot exact Blender native rows from an unattached mesh, leaving the source unchanged."""
    mesh = obj.data.copy()
    try:
        coords = before["local"].copy()
        coords[ids] = values
        mesh.vertices.foreach_set("co",coords.ravel())
        mesh.update()
        mesh.calc_loop_triangles()
        read_local = np.array([v.co[:] for v in mesh.vertices],dtype=np.float32)
        world = np.array([obj.matrix_world @ v.co for v in mesh.vertices],dtype=np.float64)
        return {"local":read_local,"world":world,
            "triangles":np.array([t.vertices[:] for t in mesh.loop_triangles],dtype=np.int32),
            "polygon_ids":np.array([t.polygon_index for t in mesh.loop_triangles],dtype=np.int32),
            "loops":np.array([loop.vertex_index for loop in mesh.loops],dtype=np.int32),
            "polys":np.array([(p.loop_start,p.loop_total,p.material_index) for p in mesh.polygons],dtype=np.int32),
            "edges":np.array([e.vertices[:] for e in mesh.edges],dtype=np.int32)}
    finally:
        bpy.data.meshes.remove(mesh)


def geometry_gate(before,after,in_scope,physical_scale):
    topology = all(np.array_equal(before[k],after[k]) for k in TOPOLOGY)
    changed = np.flatnonzero(np.any(before["local"].view(np.uint32)!=after["local"].view(np.uint32),axis=1)
                            | np.any(before["world"]!=after["world"],axis=1))
    finite = bool(np.isfinite(after["local"]).all() and np.isfinite(after["world"]).all())
    stable = bool(np.isin(changed,in_scope).all())
    change_m = np.linalg.norm(after["world"]-before["world"],axis=1)*physical_scale
    maximum = float(np.max(change_m)) if finite else None
    active = np.isin(before["triangles"],changed).any(axis=1)
    flipped,collapsed = [],[]
    if topology and finite:
        x,y = before["world"][before["triangles"][active]],after["world"][after["triangles"][active]]
        a,b = (np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]) for t in (x,y))
        before_valid = np.linalg.norm(a,axis=1) > 1e-14
        now_bad = np.linalg.norm(b,axis=1) <= 1e-14
        active_rows = np.flatnonzero(active)
        flipped = active_rows[before_valid & ~now_bad & (np.einsum("ij,ij->i",a,b)<=0)].tolist()
        collapsed = active_rows[before_valid & now_bad].tolist()
    success = topology and finite and stable and 0 < len(changed) and maximum<=.03501 and not flipped and not collapsed
    return {"status":"pass" if success else "fail","topology":bool(topology),"finite":finite,
            "fixed_coordinates_unchanged":stable,"changed":changed.tolist(),"actual_maximum_m":maximum,
            "affected_triangle_count":int(active.sum()),"flips":flipped,"new_degenerates":collapsed}


def store_native(path,arrays):
    with Path(path).open("xb") as stream:
        np.savez_compressed(stream,**arrays)


def counts(proof):
    if proof is None:
        return {"status":"unknown","new_contacts":None}
    return {"status":proof["status"],"new_contacts":len(proof["new_pairs"]),
            "changed_relations":len(proof["changed_relations"]),
            "complete":bool(complete(proof)),"before_exact_pairs":(proof.get("before") or {}).get("examined_pairs"),
            "after_exact_pairs":(proof.get("after") or {}).get("examined_pairs")}


def observe(reference_path, work_dir, *, contact=True):
    started = perf_counter_ns()
    work = Path(work_dir)
    observed,proposal = observe_contour(reference_path,work)
    summary = {"decision":"not_needed" if observed["status"]=="no_change" else "unknown",
               "selected_fraction":None,"full_new_contacts":None,"chosen_new_contacts":None,
               "proposed_m_max":None,"reason":observed["reason"]}
    observed["contact_summary"] = summary
    if not proposal or not contact:
        if proposal and not contact:
            summary["reason"] = "contact_selection_not_run"
        return observed,None

    scene = bpy.context.scene
    obj = scene.objects[proposal["mesh"]]
    if str(obj.session_uid)!=proposal["source_uid"] or source_arrays(obj,bpy.context.evaluated_depsgraph_get())[-1]!=proposal["source_sha256"]:
        summary["reason"] = "proposal_source_identity_changed"
        return observed,None
    before = native_arrays(obj)
    ids = np.asarray(proposal["ids"],dtype=np.int32)
    values = np.asarray(proposal["positions_local"],dtype=np.float32)
    step_world = observed["metrics"]["view"]["pixel_world_x"] * scene.unit_settings.scale_length
    full = preview(obj,before,ids,values)
    full_quality = geometry_gate(before,full,ids,scene.unit_settings.scale_length)
    observed["full_endpoint_geometry"] = full_quality
    store_native(work/"PREVIEW_INPUT.npz",before)
    store_native(work/"PREVIEW_FULL.npz",full)
    if full_quality["status"]!="pass":
        summary["reason"] = "full_native_preview_topology_or_geometry_failed"
        return observed,None
    full_proof, full_worker = run_scan(work/"contact_full",work/"PREVIEW_INPUT.npz",work/"PREVIEW_FULL.npz",
                                      full_quality["changed"])
    observed["full_contact_work"] = {**counts(full_proof),"worker":full_worker}
    summary["full_new_contacts"] = observed["full_contact_work"]["new_contacts"]
    if full_proof is None:
        summary["reason"] = "full_contact_scan_unresolved"
        return observed,None

    fraction,diagnosis = choose_scale(before,full,full_proof)
    observed["scale_selection"] = diagnosis
    if fraction is None:
        summary["reason"] = diagnosis["reason"]
        return observed,None
    if fraction < 1:
        original = before["local"][ids].astype(np.float64)
        change = values.astype(np.float64)-original
        values = np.asarray(original+float(fraction)*change,dtype=np.float32)
        chosen = preview(obj,before,ids,values)
        chosen_quality = geometry_gate(before,chosen,ids,scene.unit_settings.scale_length)
        observed["selected_endpoint_geometry"] = chosen_quality
        store_native(work/"PREVIEW_SELECTED.npz",chosen)
        non_axis = [k for k in range(3) if k!=diagnosis["axis"]]
        meaningful = chosen_quality["actual_maximum_m"] is not None and chosen_quality["actual_maximum_m"] >= step_world
        if (chosen_quality["status"]!="pass" or not meaningful
                or not np.array_equal(chosen["world"][:,non_axis],before["world"][:,non_axis])):
            summary["reason"] = "chosen_native_quantized_step_not_proven_or_meaningful"
            return observed,None
        final_proof, final_worker = run_scan(work/"contact_selected",work/"PREVIEW_INPUT.npz",
                                             work/"PREVIEW_SELECTED.npz",chosen_quality["changed"])
        observed["selected_contact_work"] = {**counts(final_proof),"worker":final_worker}
    else:
        chosen,chosen_quality,final_proof = full,full_quality,full_proof
    summary["chosen_new_contacts"] = counts(final_proof)["new_contacts"]
    if final_proof is None or not complete(final_proof) or final_proof["changed_relations"] or final_proof["no_new_extra_pairs"] is not True:
        summary["reason"] = "one_selected_native_step_still_has_new_contact_or_unknown"
        return observed,None
    current = np.empty(len(obj.data.vertices)*3,dtype=np.float32)
    obj.data.vertices.foreach_get("co",current)
    if current.tobytes()!=before["local"].tobytes():
        raise RuntimeError("temporary_native_preview_modified_live_source")
    actual = np.flatnonzero(np.any(before["local"].view(np.uint32)!=chosen["local"].view(np.uint32),axis=1))
    summary.update(decision="full" if fraction==1 else "scaled",selected_fraction=str(fraction),
                   proposed_m_max=chosen_quality["actual_maximum_m"],reason=diagnosis["reason"])
    observed["metrics"]["edge_contact_selection_ns"] = perf_counter_ns()-started
    return observed,{**proposal,"ids":actual.tolist(),"positions_local":chosen["local"][actual].tolist()}
