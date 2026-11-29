"""Freeze independent pixel and native scoring truth and publish only neutral scene pins."""

from __future__ import annotations

import argparse
import importlib.util
from pathlib import Path
from time import perf_counter_ns

import numpy as np
from PIL import Image

from fixture_prepare import HERE, ROOT, owned, pin, read, save


def rgba(path):
    with Image.open(path) as image:
        if image.mode != "RGBA":
            raise ValueError("Expected saved RGBA PNG")
        return np.array(image)


def rows_for(alpha, box):
    x0,y0,x1,y1 = box
    mask = alpha[y0:y1,x0:x1]>=128
    present = np.any(mask, axis=1)
    left = np.argmax(mask, axis=1)+x0
    right = x1-1-np.argmax(mask[:,::-1],axis=1)
    return np.column_stack((left,right)), present


def overlap_check(before, after, changed, deadline=None):
    spec = importlib.util.spec_from_file_location("contour011_protected_exact", HERE.parent/"m6_refine_001/quality.py")
    core = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(core)
    result = core.self_intersection_delta(before["world"], after["world"], before["triangles"], after["triangles"],
        changed, before["polygon_ids"], after["polygon_ids"], deadline=deadline)
    return result


def freeze(generation):
    start = perf_counter_ns()
    root = ROOT/generation
    private, public = root/"private", root/"published"
    prepared = read(private/"PREPARED.json")
    plan = read(private/"DESIGN_FREEZE.json")
    assert prepared["status"]=="reopened" and prepared["source_unchanged"] and prepared["original_art_unchanged"]
    states = [private/f"r{i}" for i in range(1,6)]
    images = [rgba(state/"front.png") for state in states]
    reference = rgba(public/"reference.png")
    assert np.array_equal(images[0], reference)
    repeat = rgba(states[0]/"repeat.png")
    alpha, base_mask = reference[...,3], reference[...,3]>=128
    y0,x0 = np.nonzero(base_mask)
    y0,y1,x0,x1 = int(y0.min()),int(y0.max()+1),int(x0.min()),int(x0.max()+1)
    box = [x0,y0,x1,y1]
    padded = [x0-26,y0-3,x1+26,y1+3]
    mask_slice = (slice(padded[1],padded[3]),slice(padded[0],padded[2]))
    ref_edges, present = rows_for(alpha,padded)
    repeat_edges, repeat_valid = rows_for(repeat[...,3],padded)
    assert np.array_equal(present,repeat_valid)
    repeat_max = int(np.max(np.abs(repeat_edges[present]-ref_edges[present])))
    tolerance = max(1,repeat_max)
    alpha_repeat = int(np.count_nonzero(base_mask!=(repeat[...,3]>=128)))

    snapshots = [read(state/"native.json") for state in states]
    order = ("triangles","polygon_ids","edges","loops","polys")
    arrays = [dict(np.load(state/"native.npz")) for state in states]
    support = dict(np.load(private/"domain.npz"))
    assert all(all(np.array_equal(arrays[0][k],a[k]) for k in order) for a in arrays[1:])
    assert all(row["native_evaluated_exact"] and row["camera"]==snapshots[0]["camera"] for row in snapshots)
    assert all(np.array_equal(arrays[b]["local"],arrays[a]["local"]) for a,b in ((0,2),(1,3),(3,4)))
    actual_changed = (arrays[0]["local"]!=arrays[3]["local"]).any(axis=1)
    assert np.array_equal(actual_changed,support["changed"]) and np.all(support["permitted"][actual_changed])
    checks = []
    for a,b in ((0,2),(3,1)):
        first, second = images[a], images[b]
        assert np.array_equal(first[...,3][mask_slice],second[...,3][mask_slice])
        shape = second[...,3]>=128
        assert np.count_nonzero(shape)>np.count_nonzero(first[...,3]>=128)
        delta = np.abs(first[mask_slice].astype(np.int16)-second[mask_slice].astype(np.int16))
        checks.append(dict(native_same_body=True, full_alpha_within_body_box_bitwise=True,
                           rgb_max_channel_difference=int(np.max(delta[...,:3])),
                           rgb_pixels_changed_in_box=int(np.count_nonzero((delta[...,:3]!=0).any(axis=2))),
                           unrelated_visible_pixels=int(np.sum(shape)-np.sum(first[...,3]>=128))))
    column = int(plan["deformation"]["side"]>0)
    changed_edges, changed_valid = rows_for(images[3][...,3],padded)
    assert np.array_equal(present,changed_valid)
    pixel_deltas = changed_edges[:,column]-ref_edges[:,column]
    altered = np.abs(pixel_deltas)>tolerance
    assert np.all(np.abs((changed_edges[:,1-column]-ref_edges[:,1-column])[present])<=tolerance)
    active_rows = np.flatnonzero(altered)+padded[1]
    contour_points = np.column_stack((changed_edges[altered,column],active_rows)).tolist()
    assert len(contour_points)>=40
    body_area = (x1-x0)*(y1-y0)
    affected_width = int(changed_edges[altered,column].max()-changed_edges[altered,column].min()+1)
    affected_height = int(active_rows[-1]-active_rows[0]+1)
    assert affected_width*affected_height <= .2*body_area
    # Compare unchanged and artificially bumped real source shapes before implementation results.
    initial_contacts = overlap_check(arrays[0], arrays[3], np.flatnonzero(actual_changed))
    save(private/"FIXTURE_CONTACTS.json", initial_contacts)
    assert initial_contacts["no_new_extra_pairs"] is True, initial_contacts["reason"]

    blocker_plan = save(private/"RAY_SPEC.json", dict(points=contour_points))
    owned(private/"processes"/"occlusion", public/plan["slots"][4]["slot"]/"current.blend",
          "verify_occlusion", blocker_plan["path"], private/"OCCLUSION.json")
    blocker = read(private/"OCCLUSION.json")
    assert blocker["all_points_occluded"] and blocker["points"]==len(contour_points)
    scopes = {row["slot"]:{**row,"fixture_native":pin(states[i]/"native.npz"),
                 "fixture_facts":pin(states[i]/"native.json"), "fixture_png":pin(states[i]/"front.png")}
              for i,row in enumerate(plan["slots"])}
    frozen=save(private/"TRUTH.json",dict(status="sealed_before_scoring",
          design=pin(private/"DESIGN_FREEZE.json"), reference=pin(public/"reference.png"),
          character=snapshots[0]["body"], camera=snapshots[0]["camera"],
          repeat=pin(states[0]/"repeat.png"), duplicate_pixel_tolerance=tolerance,
          duplicate_max_contour_shift_px=repeat_max, duplicate_alpha_mask_difference=alpha_repeat,
          duplicate_RGBA_difference=int(np.count_nonzero(reference!=repeat)),
          normal_projection_bbox=box, evaluation_clip=padded, plotting_side_column=column,
          deviation_points_xy=contour_points, visible_deviation_rows=active_rows.tolist(),
          initial_error_l1_px=int(np.abs(pixel_deltas[altered]).sum()),
          initial_peak_error_px=int(np.max(np.abs(pixel_deltas))),
          min_coverage=plan["geometry_gate"]["min_deviation_coverage"],
          max_window_fraction=plan["geometry_gate"]["max_full_body_box_area_fraction"],
          min_reduction=plan["geometry_gate"]["relative_contour_reduction"],
          max_edit_m=plan["geometry_gate"]["max_edit_m"],
          domain=pin(private/"domain.npz"), protected_outside_domain_rows=int((~support["permitted"]).sum()),
          changed_vertices=int(actual_changed.sum()), permitted_vertices=int(support["permitted"].sum()),
          clutter=checks, valid_occlusion=pin(private/"OCCLUSION.json"), native_contact_proof=pin(private/"FIXTURE_CONTACTS.json"),
          slots=scopes, wall_ns=perf_counter_ns()-start))
    manifest=save(public/"PUBLIC.json",{"status":"ready","reference":pin(public/"reference.png"),
                    "camera":snapshots[0]["camera"],
                    "slots":[dict(id=row["slot"],blend=pin(public/row["slot"]/"current.blend")) for row in plan["slots"][:4]],
                    "visibility_case":dict(id=plan["slots"][4]["slot"],
                        blend=pin(public/plan["slots"][4]["slot"]/"current.blend"))})
    print("Published",manifest,"; independent truth pinned:",frozen)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("generation",choices=("gen_002",))
    freeze(parser.parse_args().generation)
