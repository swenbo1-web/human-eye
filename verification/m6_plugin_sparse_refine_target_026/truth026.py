"""Independent post-reopen native scoring. Keep private correspondences out of the service."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_dent_measure_and_view_023"))
from measure_fixture import MATRIX_FIELDS, details, pin, read, run, write


ERROR_MM = .003
TOLERANCE_MM = .105
AXIAL_LATERAL_LIMIT_MM = .150


def mask(rows, count):
    selected = np.zeros(count, dtype=bool)
    selected[rows] = True
    return selected


def vertex_area(points_mm, faces):
    first, second, third = (points_mm[faces[:, i]] for i in range(3))
    area = np.linalg.norm(np.cross(second-first, third-first), axis=1) / 2
    result = np.zeros(len(points_mm))
    for i in range(3):
        np.add.at(result, faces[:, i], area / 3)
    return result


def statistics(rows, signed, lateral, movement, areas):
    signed_mm = signed[rows]
    absolute = np.abs(signed_mm)
    excess, dent = signed_mm < -TOLERANCE_MM, signed_mm > TOLERANCE_MM
    rms = float(np.sqrt(np.mean(absolute**2))) if rows.any() else None
    native_area = areas[rows]
    return dict(vertices=int(rows.sum()), area_mm2=float(native_area.sum()),
                maximum_dent_mm=float(signed_mm.max(initial=0)),
                maximum_excess_mm=float((-signed_mm).max(initial=0)),
                maximum_transverse_mm=float(lateral[rows].max(initial=0)),
                maximum_movement_mm=float(movement[rows].max(initial=0)),
                mean_absolute_mm=float(np.mean(absolute)) if rows.any() else None,
                conservative_mean_absolute_interval_mm=([max(0.,float(np.mean(absolute))-ERROR_MM),
                    float(np.mean(absolute))+ERROR_MM] if rows.any() else None),
                rms_axial_mm=rms,
                still_dented_vertices=int(dent.sum()), overfilled_vertices=int(excess.sum()),
                still_dented_area_mm2=float(native_area[dent].sum()),
                overfilled_area_mm2=float(native_area[excess].sum()),
                moved_3um_vertices=int(np.sum(movement[rows] > ERROR_MM)))


def set_of_marks(source, after, healthy, guides, axis, mm):
    output = []
    for guide in guides:
        triangle = guide["triangle"]
        vertices = guide["native_vertices"]
        weights = np.asarray(guide["barycentric"])
        start = weights @ source[vertices]
        proposal = weights @ after[vertices]
        normal = weights @ healthy[vertices]
        shift = (proposal-start) * mm
        axial = float(shift @ axis)
        transverse = float(np.linalg.norm(shift-axial*axis))
        desired = guide["desired_operator_step_mm"]
        healthy_residual = float(((normal-proposal)*mm) @ axis)
        goal_residual = float(desired-axial)
        output.append(dict(triangle=triangle, vertices=vertices, desired_operator_step_mm=desired,
                           actual_step_mm=axial, actual_transverse_mm=transverse,
                           healthy_residual_mm=healthy_residual,
                           operator_intent_residual_mm=goal_residual,
                           conservative_operator_residual_interval_mm=[goal_residual-ERROR_MM,goal_residual+ERROR_MM],
                           all_mark_image_coordinates=guide["views"],
                           reachable_healthy_with_moderate=(guide["healthy_axial_deficiency_mm"] <= 1.02+ERROR_MM),
                           minimum_healthy_residual_given_native_moderate_cap_mm=max(
                               0.,guide["healthy_axial_deficiency_mm"]-1.02)))
    return output


def compare(private_file, saved, output):
    private = read(private_file)
    cid = private["id"]
    observed_before = details(private["native_before"])
    if isinstance(saved, Path) and saved.suffix.lower() == ".json":
        receipt = read(saved)
        assert receipt["saved"] and receipt["verified"]
        recorded = receipt["save_receipt"]
        source = pin(recorded["path"])
        assert source["sha256"] == recorded["saved_sha256"] and source["bytes"] == recorded["bytes"]
        previous_pid = recorded["saved_host_pid"]
        independent_earlier = receipt["verification"]["readback"]["pid"]
    else:
        source = pin(saved)
        previous_pid = independent_earlier = None
    output.mkdir()
    fresh = run(output/"new_readback", source, observed_before["same_source_identity"])
    actual = details(fresh)
    assert actual["pid"] not in (previous_pid, independent_earlier, observed_before["pid"])
    for key in MATRIX_FIELDS:
        assert observed_before[key] == actual[key], f"Independent native identity mismatch {key}"
    oldread = private["native_before"]["arrays"]
    truth = private["score_truth"]
    for origin in (oldread, truth):
        assert origin == pin(origin["path"])
    proof = observed_before["registration"]
    mm = proof["units_m"] * 1000
    axis = np.asarray(proof["view_direction_outward"], dtype=np.float64)
    axis /= np.linalg.norm(axis)
    targets = private["valid_target_intent"]
    if targets is None:
        targets = {"points":[], "target_vertex_ids":[], "brush_vertex_ids":[]}
    with np.load(oldread["path"], allow_pickle=False) as old, np.load(truth["path"], allow_pickle=False) as ref, \
            np.load(fresh["arrays"]["path"], allow_pickle=False) as new:
        for k in ("matrix", "triangles", "loops", "polygons"):
            assert np.array_equal(old[k], new[k]) and np.array_equal(old[k], ref[k]), k
        p0, p1, normal = old["world"], new["world"], ref["world"]
        shift = (p1 - p0) * mm
        prior = (normal - p0) * mm
        residual = (normal - p1) * mm
        shift_size = np.linalg.norm(shift, axis=1)
        prior_size = np.linalg.norm(prior, axis=1)
        original_axial, after_axial = prior @ axis, residual @ axis
        original_transverse = np.linalg.norm(prior-original_axial[:,None]*axis, axis=1)
        after_transverse = np.linalg.norm(residual-after_axial[:,None]*axis, axis=1)
        axial_step = shift @ axis
        lateral_step = np.linalg.norm(shift-axial_step[:,None]*axis, axis=1)
        measured_region = mask(proof["transition_vertices"], len(p0))
        allowed = mask(targets["brush_vertex_ids"], len(p0))
        marked = mask(targets["target_vertex_ids"], len(p0))
        clean = prior_size <= ERROR_MM
        comparable = original_transverse < AXIAL_LATERAL_LIMIT_MM - ERROR_MM
        damage = (original_axial > TOLERANCE_MM) & comparable
        protected = {name:mask(ids,len(p0)) for name,ids in proof["hard_regions"].items()}
        positive = np.linalg.norm(prior,axis=1)>0
        areas = vertex_area(normal*mm, old["triangles"])
        groups = {
            "marked_native_vertices":marked,
            "unmarked_comparable_brush_vertices": allowed & ~marked & comparable,
            "unmarked_measurably_damaged_brush_vertices": allowed & ~marked & damage,
            "originally_damaged_writable": measured_region & damage,
            "originally_damaged_written_brush": allowed & damage,
            "originally_displaced_exact_writable": measured_region & positive,
            "entire_registered_writable": measured_region,
            "entire_known_normal": clean,
            "known_normal_within_brush": allowed & clean,
            "outside_native_brush": ~allowed,
            **protected}
        start, end = {}, {}
        for label, rows in groups.items():
            start[label] = statistics(rows, original_axial, original_transverse, np.zeros(len(p0)), areas)
            end[label] = statistics(rows, after_axial, after_transverse, shift_size, areas)
        point_rows = set_of_marks(p0,p1,normal,targets["points"],axis,mm)
        anchor = np.asarray(proof["barycentric"])
        anchor_vertices = np.asarray(proof["source_vertices"])
        anchor_before = float(anchor @ original_axial[anchor_vertices])
        anchor_after = float(anchor @ after_axial[anchor_vertices])
        protected_or_outside_changed = any(np.any(shift_size[domain] != 0) for domain in protected.values()) or np.any(shift_size[~allowed] != 0)
        endpoints = old["edges"]
        distances_mm = old["edge_lengths_m"] * 1000
        edge_slope = np.linalg.norm(shift[endpoints[:,0]]-shift[endpoints[:,1]],axis=1)/np.maximum(distances_mm,1e-9)
        scope_summary = end["originally_damaged_writable"]
        result = dict(id=cid, source=source, independent_reopen=fresh, previous_native_reopen_pid=independent_earlier,
                      product_writer_pid=previous_pid, before_input=pin(private_file), healthy_truth=truth,
                      ground_truth="Independent identical topology and posed main-skin per-vertex world coordinates.",
                      score_bands={"healthy_axial_mm":TOLERANCE_MM,"metrology_error_mm":ERROR_MM,
                                   "lateral_correspondence_mm":AXIAL_LATERAL_LIMIT_MM},
                      start=start, end=end, sparse_points=point_rows, geometry_sha256_already_verified=previous_pid is not None,
                      principal=dict(before_mm=anchor_before, after_mm=anchor_after,
                                     improvement_mm=anchor_before-anchor_after,
                                     conservative_healthy_residual_interval_mm=[anchor_after-ERROR_MM,anchor_after+ERROR_MM]),
                      movement=dict(active_vertices=int(np.count_nonzero(shift_size)),
                                    maximum_mm=float(shift_size.max(initial=0)),
                                    total_mm=float(shift_size.sum()), total_axial_mm=float(axial_step.sum()),
                                    maximum_tangential_mm=float(lateral_step.max(initial=0)),
                                    native_maximum_edge_slope=float(edge_slope.max(initial=0)),
                                    protected_or_outside_changed=bool(protected_or_outside_changed)),
                      separate_fully_attainable_dent_outcome=(
                          cid=="holdout" and scope_summary["vertices"]>0 and
                          scope_summary["still_dented_vertices"]==scope_summary["overfilled_vertices"]==0 and
                          abs(anchor_after)<=TOLERANCE_MM and not protected_or_outside_changed))
        np.savez_compressed(output/"SCORE_ROWS.npz", before_axial_mm=original_axial,
                            after_axial_mm=after_axial, before_lateral_mm=original_transverse,
                            after_lateral_mm=after_transverse, movement_mm=shift_size, area_mm2=areas,
                            **groups)
        result["pointwise_arrays"] = pin(output/"SCORE_ROWS.npz")
    saved_pin = write(output/"INDEPENDENT_SCORE.json",result)
    print(json.dumps({"result":saved_pin, "fully_attainable":result["separate_fully_attainable_dent_outcome"],
                      "principal":result["principal"], "maximum_writable_residual":scope_summary["maximum_dent_mm"],
                      "denominator":scope_summary["vertices"]}))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(__doc__)
    cli.add_argument("--private", required=True, type=Path)
    cli.add_argument("--saved", required=True, type=Path)
    cli.add_argument("--output", required=True, type=Path)
    inputs = cli.parse_args()
    compare(inputs.private, inputs.saved, inputs.output)
