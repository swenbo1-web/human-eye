"""Recompute 088 section groups and verify ordinary geometry and provenance."""
from argparse import ArgumentParser
from io import BytesIO
from base64 import b64decode
from hashlib import sha256
from math import isclose
from pathlib import Path

import numpy as np
from PIL import Image

from intake088 import ROOT, frozen, pin, read, require, save, wire
from native087 import measured_gui_state
from ordinary084 import raw_engineering_calls, observed_sections, two_post_trial_bases
from score078 import draft_score
from section084 import PairedSection


def expected_runs(trace):
    result = []
    i = 0
    valid_offsets = [row[0] for row in trace]
    require(all(a < b for a,b in zip(valid_offsets, valid_offsets[1:])), "Section station offsets are not strictly ordered")
    while i < len(trace):
        valid = trace[i][1] is not None
        end = i + 1
        while end < len(trace) and (trace[end][1] is not None) == valid:
            end += 1
        data = trace[i:end]
        first, last = data[0], data[-1]
        run = {"measured": valid, "stations": len(data), "first_offset_mm": first[0], "last_offset_mm": last[0]}
        if valid:
            for field, choose in (("lowest_sample", min), ("highest_sample", max)):
                level = choose(height for _, height in data)
                on_level = [x for x, height in data if height == level]
                run[field] = {"first_offset_mm": min(on_level), "outward_mm": level, "ties": len(on_level)}
            if len(data) > 1:
                displacement = last[1] - first[1]
                run.update(outward_change_between_sampled_ends_mm=round(displacement,6),
                           secant_mm_per_mm=round(displacement/(last[0]-first[0]),6))
        result.append(run)
        i = end
    return result


def verify_intent(body):
    shape = body["shape_evidence"]
    splits = shape["sections_in_source_order"]
    intent = shape["shape_intent"]
    cross = shape["cross_draft_same_material"]
    observed = {}
    for role in ("target", "reference"):
        source = body[role]["source"]
        real, = [one for one in splits if one["source"] == source]
        section = real["section"]
        derived = intent["separate_sections"][role]
        trace = section.get("trace_mm", [])
        runs = expected_runs(trace)
        expected = {"source": source, "image_ref": real["image_ref"], "anchor_pixel": section.get("anchor_pixel"),
                    "anchor_triangle": section.get("anchor_triangle"), "axis": section.get("axis"),
                    "skin_material_registered": section.get("skin_material_registered", source=="current"),
                    "covered_stations": sum(one[1] is not None for one in trace), "requested_stations": section.get("stations"),
                    "missing_station_reasons": section.get("missing_station_reasons", {}), "section_status": section["status"],
                    "anchor_failure": section.get("reason"), "runs": runs}
        require(derived==expected, "Product summary drifted from its actual trace, source role or station provenance")
        observed[role] = (source, trace)
    role, source_trace = next((role, trace) for role, (source, trace) in observed.items() if source=="current")
    positive = [row for row in source_trace if row[0]>=0]
    until = next((i for i,row in enumerate(positive) if row[1] is None),len(positive))
    expected_start = positive[:until] if positive and positive[0][0]==0 else []
    resto, preference = intent["restoration"], intent["preference_comparison"]
    require(resto["status"]==cross["status"] and resto["material_pair_coverage"]==cross["coverage"] and
            all(resto[field] is None for field in ("restoration_direction", "target_surface", "displacement_mm")),
            "Shape prose converted own-source evidence into a restoration target or writable movement")
    require(preference["geometry_edit_authorized"] is False and preference["current_selection_role"]==role and
            preference["contiguous_from_current_anchor_mm"]==expected_start, "Preference comparison crossed a missing run or started in the donor")
    return {"own_sections": intent["separate_sections"], "cross_draft": cross,
            "actual_current_contiguous_start": expected_start, "restoration_without_target": resto}


def raw_media(leaf, call):
    path = leaf / "stdio/RX.jsonl"
    line, record, raw = next((line, row, raw) for line,row,raw in wire.lines(path) if row.get("id")==call["rpc_id"] and "result" in row)
    require(call["wire"]["rx_sha256"]==sha256(raw).hexdigest() and line==call["wire"]["rx_line"], "Image bytes from a different ordinary response")
    parts = []
    for item in record["result"]["content"]:
        if item.get("type")!="image":
            continue
        blob = b64decode(item["data"],validate=True)
        with Image.open(BytesIO(blob)) as image:
            image.load()
            require(image.format=="PNG", "Ordinary response did not carry a true PNG")
            size = list(image.size)
        parts.append({"sha256":sha256(blob).hexdigest(),"size":size,"bytes":len(blob)})
    return parts


def by_tag(leaf):
    final = read(leaf / "RESULT.json")
    require(final["status"]=="passed", f"Physical qualification not completed at {leaf}")
    return {row["tag"]:row for row in raw_engineering_calls(leaf)}


def wind(a, b):
    fixed, _ = frozen()
    summary = {}
    for leaf in (a,b):
        before, after = [measured_gui_state(leaf / (label+".json")) for label in ("SOURCE_BEFORE","SOURCE_AFTER")]
        require(before==after and not list((leaf/"delivery").glob("*.blend")), "A read-only fixture changed native mesh, keys or files")
    stock, candidate = by_tag(a), by_tag(b)
    new_count, matched, gaps = 0, 0, 0
    for tag, event in {"TRUE_087_TOWARD_CHEEK":"toward_cheek", "TRUE_087_SCREEN_RIGHT":"screen_right",
                       "FULL_HORIZONTAL_PROFILES_DISTINCT_TISSUE":"complete"}.items():
        ar, br = stock[tag], candidate[tag]
        require(ar["request"]==br["request"],"Changed inputs or readings between Wind stock and candidate")
        left, right = [row["body"] for row in (ar,br)]
        stable = {key:right[key] for key in ("target","reference","feature_comparison","geometry_edit_authorized","writes")}
        require(stable=={key:left[key] for key in stable}, "Existing regional reply fields changed")
        require({key:value for key,value in right["shape_evidence"].items() if key!="shape_intent"}==left["shape_evidence"],
                "Existing section or same-material evidence changed")
        payload = verify_intent(right)
        require(payload["cross_draft"]["repair_direction"] is None and not stable["geometry_edit_authorized"] and stable["writes"]==0,
                "Unmatched Wind sample gained write authority or restoration outcome")
        media = raw_media(b,br)
        require(media==raw_media(a,ar) and all(row["size"]==[1440,1440] for row in media), "Output original photos changed")
        old_bytes, new_bytes = [read(wire.checked(row["detailed_receipt"]))["text_utf8_bytes"] for row in (ar,br)]
        new_count += new_bytes-old_bytes
        if event!="complete":
            historic = fixed["baseline_wind"]["actual_087"][event]
            for row in left["shape_evidence"]["sections_in_source_order"]:
                source = historic["sources"][row["source"]]
                actual = row["section"]
                require(source["trace_mm"]==actual["trace_mm"] and source["anchor_face"]==actual["anchor_triangle"] and source["image_ref"]==row["image_ref"],
                        "Ordinary fixture does not reproduce the actual archived role/source/trace")
                matched += actual["covered"]
                gaps += actual["stations"]-actual["covered"]
        else:
            arct = fixed["baseline_wind"]["complete_independent_profiles_control"]
            require(all(row["covered_stations"]==15 and row["requested_stations"]==15 for row in payload["own_sections"].values()),
                    "Fully observed no-correspondence control is not complete in both local sections")
            require(right["feature_comparison"]["status"]=="local_sections_only" and isclose(
                    right["feature_comparison"]["target_minus_reference"],arct["descriptive_difference"],
                    abs_tol=fixed["baseline_wind"]["maximum_point_reidentification_error_allowed_mm"]),
                    "The descriptive difference no longer matches its independently frozen complete-profile geometry")
            require(right["shape_evidence"]["shape_intent"]["restoration"]["target_surface"] is None,
                    "Complete separate profiles incorrectly became a historical target")
        summary[event] = {"actual_A": ar["detailed_receipt"], "actual_B": br["detailed_receipt"], "ordinary_images":media,
                          "ordinary_text_utf8_bytes_A_B":[old_bytes,new_bytes], "ordinary_roundtrips_ns_A_B":[ar["packet_received_ns"],br["packet_received_ns"]],
                          "restoration_and_runs":payload, "true_feature":right["feature_comparison"]}
    require((matched,gaps)==(40,6),"Expected all 46 true stations, including six genuine missing sites")
    occlusion = verify_intent(candidate["TRUE_OCCLUSION_UNKNOWN_CURRENT_SECTION"]["body"])
    reversed_pair = verify_intent(candidate["REVERSED_REQUEST_ROLES_KEEP_TRUE_SOURCE"]["body"])
    require(occlusion["own_sections"]["target"]["anchor_failure"]=="no_two_view_selected_surface" and
            occlusion["own_sections"]["target"]["runs"]==[] and reversed_pair["own_sections"]["target"]["source"]=="historical" and
            reversed_pair["own_sections"]["reference"]["source"]=="current", "Real occlusion or reversal lost source-specific state")
    labels = ("FOREIGN_SESSION_REFUSED","OUTSIDE_ORIGINAL_REFUSED","READ_ONLY_SCENE_REFUSES_PREVIEW","UNKNOWN_ORIGINAL_CREDENTIAL_REFUSED")
    require(all(candidate[tag]["error"] for tag in labels), "A guarded readonly or out-of-source request was unexpectedly accepted")
    return {"real_wind_ordinary_cases": summary, "native_unchanged_A_B":True, "old_measured_stations":matched, "old_missing_stations":gaps,
            "total_extra_utf8_bytes_over_three_controls":new_count, "actual_occlusion":occlusion, "same_source_while_reversed":reversed_pair,
            "real_expected_guard_errors":[candidate[tag] for tag in labels]}


def artec(leaf):
    cases = by_tag(leaf)
    prepare, = [call for call in cases.values() if call["op"]=="prepare_reference_trial" and call["body"].get("status")=="prepared"]
    trial, = [call for call in cases.values() if call["op"]=="preview" and call["body"].get("status")=="previewed"]
    review, = [call for call in cases.values() if call["op"]=="view_preview" and call["body"].get("status")=="preview_view"]
    rolled, = [call for call in cases.values() if call["body"].get("status")=="reverted"]
    always = frozen()[0]["artec_operator_positive_and_normal"]
    matched_controls = {}
    for kind in ("changed", "unchanged"):
        control, = [value for value in cases.values() if value["request"]==always[kind]["request"]]
        observed = control["body"]["target"]
        must = always[kind]
        require((observed["coverage"]["paired_same_material_location"], observed["same_location_history"]["inward"],
                 observed["same_location_history"]["within_repeatability"])==(must["paired"],must["inward"],must["within_repeatability"]),
                f"Same-material control has drifted for {kind}")
        matched_controls[kind] = control
    align = prepare["body"]["selection"]
    expected = always["existing_trial"]
    require(align["target"]["triangle"]==expected["selected_face"] and align["target"]["pixel"]==expected["selected_pixel"] and
            trial["body"]["strength"]==expected["trial_strength"], "Actual new stroke does not use the same position and strength")
    pair = leaf/"ACTUAL_NATIVE_PAIR.npz"
    valid = draft_score(pair)
    chosen, = [candidate for candidate in matched_controls["changed"]["body"]["observation_to_trial"]["candidates"] if
               candidate["next_request"]["arguments"].get("observation_ref")==prepare["request"].get("observation_ref")]
    require(chosen["selection"]["target"]["pixel"]==align["target"]["pixel"] and
            chosen["selection"]["reference"]["pixel"]==align["reference"]["pixel"], "New trial did not come from the actual returned qualifying hotspot")
    saved = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-DECISION-ARGUMENT-RECOVERY-087/consumer/formal_001/artec_full_B")
    reference = read(saved/"independent_082_native/SCORE.json")["full_score"]["input_npz"]
    with np.load(pair,allow_pickle=False) as current, np.load(wire.checked(reference),allow_pickle=False) as old:
        equal = {name: bool(np.array_equal(current[name],old[name])) for name in ("faces","world_mm","zero_mm")}
        require(all(equal.values()), "Candidate actual preview differs from the same 087 editable reference")
        evaluator = PairedSection()
        measured = observed_sections({"feature":chosen["selection"]["feature"], **align}, evaluator)["independent_original_sections"]
        same = two_post_trial_bases(evaluator, measured, current["world_mm"], current["faces"])
    before, after = [measured_gui_state(leaf / (label+".json")) for label in ("SOURCE_BEFORE","SOURCE_AFTER")]
    require(rolled["body"]["base_evaluated_geometry_exact"] and before==after and not list((leaf/"delivery").glob("*.blend")) and
            rolled["body"]["current_state"]["trial_attempts_used"]==1 and rolled["body"]["current_state"]["preview_ref"] is None,
            "Actual engineering rollback changed the source or produced an unrequested copy")
    current = trial["body"]["preview_ref"]
    require(review["body"]["preview_ref"]==rolled["body"]["preview_ref"]==current,
            "Actual Artec image, rollback and tested trial are not the same native preview")
    actual_images = raw_media(leaf,review)
    sent_hashes = {row["sha256"] for row in actual_images}
    proper = {entry["role"]:entry["sha256"] for entry in review["body"]["reviewed_draft"]["pictures"]}
    require(set(proper)=={"closeup_before","closeup_preview","portrait_before","portrait_preview"} and set(proper.values())<=sent_hashes,
            "Four actual before/current same-draft pictures were not sent by ordinary reply")
    return {"same_trial_087_native_arrays":equal, "old_actual_saved_native_arrays":reference, "new_actual_trial_native_arrays":pin(pair),
            "measured_current_material_and_camera":same, "fixed_524_faces":valid,"same_draft_review_ordinary":review["detailed_receipt"],
            "actual_four_image_roles":proper,"actual_ordinary_image_blocks":actual_images,"ordinary_revert":rolled["detailed_receipt"],
            "native_exactly_restored":True,"one_stroke_used_and_not_refunded":True}


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--wind-a",type=Path)
    cli.add_argument("--wind-b",type=Path)
    cli.add_argument("--artec",type=Path)
    cli.add_argument("--out",type=Path,required=True)
    options=cli.parse_args()
    files=[path for path in (options.wind_a,options.wind_b,options.artec,options.out) if path]
    require(all(path.resolve().is_relative_to(ROOT.resolve()) for path in files), "Only current isolated artifact paths")
    checks={}
    if options.wind_a and options.wind_b:
        checks["wind"]=wind(options.wind_a,options.wind_b)
    if options.artec:
        checks["artec"]=artec(options.artec)
    save(options.out,checks)
