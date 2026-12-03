"""Recompute signed shape change from the original Wind native material points."""

import json
from time import perf_counter_ns

import numpy as np

from public_scope066 import ROOT, RUNS, pin, read
from review_geometry066 import continuity
from saved_face066 import rasters


def subject_positions(registration, points):
    positions = np.full((13,29,3),np.nan)
    for y,row in enumerate(registration):
        for x,mark in enumerate(row):
            if mark["status"] != "measured" or mark["front"]["owner"] != "subject":
                continue
            witness = mark["front"]
            positions[y,x] = np.array(witness["barycentric"]) @ points[witness["row"]]
    return positions


def normalized_shape(positions):
    height = positions[:,:,0]*1000.
    fraction = np.linspace(0.,1.,height.shape[1])
    chord = height[:,[0]] * (1-fraction) + height[:,[-1]]*fraction
    return height - chord


def comparison(reference, target):
    matching = np.isfinite(reference)&np.isfinite(target)
    both = np.abs(target-reference)[matching]
    center = (6,14)
    center_row = target[6]
    return {"source_positions_on_rows_having_two_measured_ends":len(both),"whole_row_sites":reference.size,
            "entire_patch_80pct_gate":len(both)/reference.size >= .8,
            "local_fixed_alignment_axial_rms_mm":None if not len(both) else float(np.sqrt(np.mean(both**2))),
            "center_signed_axial_deviation_relative_own_chord_mm":float(target[center]),
            "reference_center_signed_axial_relative_own_chord_mm":float(reference[center]),
            "center_target_minus_reference_mm":float(target[center]-reference[center]),
            "sampled_nasal_half_section_maximum_above_chord_mm":float(np.nanmax(center_row[:15])),
            "unknown_source_positions":int(reference.size-len(both))}


if __name__ == "__main__":
    start = perf_counter_ns()
    prev = RUNS/"M6-PLUGIN-REFINE-OPPOSITE-EYE-048"
    old_saved = RUNS/"M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052/ordinary/candidate_001/COLD_BALANCED/NATIVE.npz"
    first_point_file = prev/"registration/BASE_POINTS.json"
    source_native = prev/"native/base/NATIVE.npz"
    spec = prev/"INPUTS.json"
    sources = read(first_point_file)
    reg = read(spec)["registration"]
    with np.load(source_native,allow_pickle=False) as source:
        faces,world = source["triangles"],source["world"]
    frozen_target = subject_positions(sources["target"],world[faces])
    frozen_reference = subject_positions(sources["reference"],world[faces])
    for eye,positions in (("target",frozen_target),("reference",frozen_reference)):
        original = np.array([[item["front"]["world"] if item["status"]=="measured" else [np.nan]*3
                              for item in row] for row in sources[eye]])
        if np.nanmax(np.abs(original-positions))*1000. > .0004:
            raise ValueError("Archived source barycentric witness did not rejoin actual native geometry")
    reference = normalized_shape(frozen_reference)
    previous_native = np.load(old_saved,allow_pickle=False)
    if not np.array_equal(previous_native["triangles"],faces):
        raise ValueError("Old archived 052 source face correspondence differs")
    results = {"original":comparison(reference,normalized_shape(frozen_target)),
               "archived_052":comparison(reference,normalized_shape(
                   subject_positions(sources["target"],previous_native["world"][faces])))}
    previous_native.close()
    for approach in ("geometry","learned"):
        live = ROOT.parent/"ordinary/physical_003/wind"/approach
        proof = read(live/"RESULT.json")
        native = live/"native_evaluation/NATIVE.npz"
        if proof["status"] != "saved_verified":
            raise ValueError("Wind reading is not from an actual ordinary verified draft")
        with np.load(native,allow_pickle=False) as candidate:
            actual = candidate["world"]
            if not (np.array_equal(candidate["off_world"],world) and np.array_equal(candidate["faces"],faces)):
                raise ValueError("Ordinary Wind reopen did not preserve exact before coordinates or native face binding")
        delta = (actual-world)*1000
        touch = np.any(delta != 0,axis=1)
        eligible = np.isin(np.arange(len(world)),reg["transition_vertices"])
        hard = np.isin(np.arange(len(world)),sum(reg["hard_regions"].values(),[]))
        points = subject_positions(sources["target"],actual[faces])
        same_plane = np.nanmax(np.abs(points[:,:,1:]-frozen_target[:,:,1:]))*1000.
        if same_plane > .003:
            raise ValueError("Probe cannot assert same frontal axis if reading moves the ray-plane position")
        focal = np.array(reg["barycentric"]) @ delta[reg["source_vertices"]]
        distances = np.linalg.norm(delta,axis=1)
        results[approach] = {**comparison(reference,normalized_shape(points)),
                             "ordinary_reopen":pin(native),"ordinary_result":pin(live/"RESULT.json"),
                             "maximum_yz_motion_mm":float(same_plane),"draft_points_affected":int(touch.sum()),
                             "outward_center_mm":float(focal[0]),"total_displacement_mm":float(distances.sum()),
                             "peak_displacement_mm":float(np.max(distances)),
                             "hard_changed":int((touch & hard).sum()),"outside_changed":int((touch & ~eligible).sum()),
                             "scope_seam":continuity(world,actual,faces,eligible),
                             "inside_draft_seam":continuity(world,actual,faces,touch),"raw_picture_comparison":rasters(live)}
    report = {"source_pins":[pin(path) for path in (source_native,first_point_file,spec,old_saved)],
              "measure":"Frozen registered material samples, same x-axis and paired row-end chords. Independent coordinates, no new whole-region visibility claim. Nose number is a sampled maximum, not a continuous internal crest.",
              "shape_caution":"Counterpart natural asymmetry and absent same-eye healthy truth remain unknown",
              "by_stage":results,"wall_ns":perf_counter_ns()-start}
    with (ROOT/"private_scoring/ACTUAL_WIND_SCORE_001.json").open("x",encoding="utf8") as out:
        json.dump(report,out,indent=2,allow_nan=False)
