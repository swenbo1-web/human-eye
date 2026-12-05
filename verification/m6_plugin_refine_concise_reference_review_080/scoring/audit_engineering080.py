"""Check the actual concise ordinary wire against detached native geometry and image identity."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

import numpy as np

from wire080 import FIXED_WIRE_BUDGET, ROOT, framed_calls, gallery, path_from, pin, read, save
from audit_regions079 import code, recorded_cube, section
from score079 import Study


SIGNED_TOL_MM = .002
PIXEL_REPROJECT_TOL = .01


def declared_scope(endpoint):
    source, view = endpoint["source"], endpoint.get("view_role") or endpoint["view"]
    selection = endpoint["selection"]
    return source, view, selection


def points_for(selection):
    if "pixel" in selection:
        return [selection["pixel"]]
    box = selection["box"]
    expected_x = np.linspace(box["x1"], box["x2"], 9)
    expected_y = np.linspace(box["y1"], box["y2"], 9)
    return [[x,y] for y in expected_y for x in expected_x]


def profile(study, endpoint, feature):
    selected = endpoint["section"]
    source, view, _ = declared_scope(endpoint)
    if "anchor_pixel" not in selected:
        return {"state":selected.get("status"),"anchor_missing":True,"checked":selected.get("status") == "unknown"}
    actual, reason = study.source[source].screen(view).front_face(np.asarray(selected["anchor_pixel"]))
    if actual is None:
        return {"checked":False,"reason":reason}
    row, _, _ = actual
    aligned = {"anchor_triangle":row,**selected}
    # Compact text can omit the triangle row while retaining the actual anchor pixel.
    facts = section(study,source,{"view_role":view},aligned,feature)
    facts["advertised_triangle"] = selected.get("anchor_triangle")
    facts["independent_triangle"] = row
    facts["reply_trace"] = selected.get("trace_mm")
    if facts["reply_trace"] is not None:
        trace = facts["reply_trace"]
        independent = [(station["offset_mm"],station.get("outward_mm")) for station in facts["stations"]]
        trace_ok = len(trace) == len(independent) and all(
            position == other and (value is None and expected is None or value is not None and expected is not None
            and abs(value-expected) <= SIGNED_TOL_MM) for (position,value),(other,expected) in zip(trace,independent))
        facts["compact_trace_matches"] = trace_ok
        facts["compact_missing_reasons_add_up"] = sum(selected.get("missing_station_reasons",{}).values()) == sum(
            value is None for _,value in independent)
    return facts


def inspect_region(study, value, feature):
    source, view, selection = declared_scope(value)
    if study.refs[selection["image_ref"]] != (source,view):
        raise ValueError("Reply attributed one role to the wrong registered image")
    result = study.region({"image_ref":selection["image_ref"],"probes":points_for(selection)},9,"inclusive")
    actual = value["coverage"]
    native_version = study.source[source].data
    advertised_digest = value.get("geometry_sha256")
    codes = Counter(code(row,study.repeat) for row in result["rows"])
    wanted = {"attempted":result["sampled"],"selected_first_surface_in_two_views":result["visible_same_version"],
              "selected_registered_skin":result["visible_registered_skin"],"paired_same_material_location":result["comparable"],
              "cross_version_unknown":result["unknown"]}
    history = value["same_location_history"]
    signed = [row["current_minus_history_mm"] for row in result["rows"] if "current_minus_history_mm" in row]
    interval = [min(signed),max(signed)] if signed else None
    expected_range = history.get("signed_outward_mm_range")
    range_matches = (interval is None and expected_range is None or interval is not None and expected_range is not None
                     and np.allclose(interval,expected_range,rtol=0,atol=SIGNED_TOL_MM))
    grid = value.get("sample_grid")
    expected_status = "measured_at_paired_samples" if signed else "unknown"
    direction_fields = ("inward","outward","within_repeatability","mostly_tangential_or_small_axial_component")
    claimed_directions = [history.get(key) for key in direction_fields]
    direction_counts_match = ([codes["-"],codes["+"],codes["="],codes["~"]] == claimed_directions if signed else
                              all(count is None or count == 0 for count in claimed_directions))
    witnesses = {"reported_grounded_count":value.get("witnesses") is not None}
    if grid:
        observed_codes = list("".join(grid["rows_top_to_bottom"]))
        expected_codes = [code(row,study.repeat) for row in result["rows"]]
        witnesses["full_grid_matches"] = observed_codes == expected_codes
        witnesses["paired_detail_max_error_mm"] = max((max(abs(axis-result["rows"][index]["current_minus_history_mm"]),
               abs(distance-result["rows"][index]["distance_mm"])) for index,axis,distance in value.get("paired_points",())),default=None)
    return {"role_reply":value,"coverage_matches":all(actual.get(key) == expected for key,expected in wanted.items()),
            "advertised_native_geometry_matches":None if advertised_digest is None else advertised_digest == native_version["geometry_sha256"],
            "native_frame_matches":value.get("pose_frame") == native_version["frame"],
            "native_image_geometry_and_frame_match":(advertised_digest is None or advertised_digest == native_version["geometry_sha256"])
                and value.get("pose_frame") == native_version["frame"],
            "unknown_reasons_add_up":sum(actual.get("unverified_reasons",{}).values()) == result["unknown"],
            "history_status_matches":history.get("status") == expected_status,
            "motion_counts_match":direction_counts_match,
            "unknown_rule_preserved":bool(signed) or history.get("repeatability_mm") is None
                and history.get("signed_outward_mm_range") is None and bool(history.get("correspondence_missing_reason")),
            "signed_interval_matches":bool(range_matches),"independent_signed_interval_mm":interval,
            "native_grid":result,"profile":profile(study,value,feature),"details":witnesses}


def point_actions(value):
    if isinstance(value,dict):
        params = value.get("arguments")
        if isinstance(params,dict) and params.get("op") == "compare_reference" and all(
                isinstance(params.get(role),dict) and "pixel" in params[role] for role in ("target","reference")):
            yield params
        for child in value.values():
            yield from point_actions(child)
    elif isinstance(value,list):
        for child in value:
            yield from point_actions(child)


def inspect_point_action(study, params):
    probe, mate = params["target"], params["reference"]
    target_alias, target_view = study.refs[probe["image_ref"]]
    reference_alias, reference_view = study.refs[mate["image_ref"]]
    row = study.sample(target_alias,target_view,probe["pixel"])
    assigned = row.get("paired",{}).get(reference_alias,{}).get("pixels",{}).get(reference_view)
    error_px = float(np.linalg.norm(np.asarray(assigned)-mate["pixel"])) if assigned is not None else None
    changed = bool(study.repeat is not None and row.get("distance_mm",0.) > study.repeat)
    return {"request":params,"native_triangle":row.get("native_triangle"), "paired_actual_pixel":assigned,
            "pixel_error":error_px,"source_identifies_own_history":target_alias == "current" and reference_alias == "historical",
            "has_real_change":changed,"verified":error_px is not None and error_px < PIXEL_REPROJECT_TOL
               and target_alias == "current" and reference_alias == "historical" and changed}


def images_for_region(value, pictures, assets):
    manifest = value.get("originals",())
    originals = []
    for row in manifest:
        source = assets[row["image_ref"]]
        if row["sha256"] != source["sha256"] or row["source"] != source["source"] or row["role"] != source["role"]:
            raise ValueError("A concise original was attributed to the wrong version or view")
        if row["size"] != source["size"] or "original_link" not in row:
            raise ValueError("Original descriptor lacks size or link")
        if row.get("source_file_sha256") != source["source_file_sha256"]:
            raise ValueError("Original descriptor points to a different Blender source file")
        actual_link = path_from(row["original_link"]).resolve(strict=True)
        canonical = actual_link == Path(source["path"]).resolve(strict=True)
        if not canonical:
            identity = pin(actual_link)
            if not actual_link.is_relative_to(ROOT.resolve()) or identity["sha256"] != source["sha256"] or identity["bytes"] != source["bytes"]:
                raise ValueError("A published link does not name the frozen original or an exact private copy")
        index = row["content_index"]
        png = next((png for png in pictures if png["content_index"] == index),None)
        landed = png is not None and png["sha256"] == source["sha256"] and row["image_ref"] in png["registered_image_refs"]
        if index is not None and not landed:
            raise ValueError("Original described as attached is missing its exact image block")
        originals.append({"registered":source,"metadata":row,"attached_original_verified":landed,
                          "original_link_matches_frozen_path":canonical})
    expected = {value[role]["selection"]["image_ref"] for role in ("target","reference")}
    if manifest:
        for role in ("target","reference"):
            source, view, _ = declared_scope(value[role])
            other = "historical" if source == "current" else "current"
            expected.update(key for key,item in assets.items() if item["role"] == view and item["source"] == other)
    if manifest and (len({row["image_ref"] for row in manifest}) != len(manifest) or set(row["image_ref"] for row in manifest) != expected):
        raise ValueError("Concise image set missed, repeated or changed a selected view and its historical mate")
    return originals


def inspect(regional_call, case, assets, study):
    value = regional_call["returned"]
    key = "repair_direction" if "repair_direction" in value else "region_restoration_direction"
    points = list(point_actions(value.get("next_actions",{}))) + list(point_actions(value.get("point_comparison_if_selected",[])))
    work = value.get("regional_work",{})
    image_limit_ok = all(png["bytes"] <= 5 * 1024**2 for png in regional_call["images"])
    packet_image_limit_ok = sum(png["bytes"] for png in regional_call["images"]) <= 12 * 1024**2
    return {"images":images_for_region(value,regional_call["images"],assets),
            "registered_image_limits_preserved":image_limit_ok and packet_image_limit_ok,
            "region_restoration_direction":value.get(key),
            "whole_region_remains_unknown":value.get(key,{}).get("status") == "unknown",
            "non_mutating":value.get("writes") == 0 and value.get("geometry_edit_authorized") is False
                and work.get("geometry_solver_calls") == work.get("preview_attempts_used") == 0,
            "case":case,"roles":{role:inspect_region(study,value[role],value["feature"]) for role in ("target","reference")},
            "next_point_actions": [inspect_point_action(study,params) for i,params in enumerate(points) if params not in points[:i]]}


def run(root, path):
    rows = []
    for outcome in sorted(root.glob("*/*/RESULT.json")):
        leaf = outcome.parent
        detail = read(outcome)
        case = detail.get("case")
        if case not in FIXED_WIRE_BUDGET or not (leaf/"stdio/RX.jsonl").is_file():
            continue
        labels = {raw["rpc_id"]:rec for rec in sorted(leaf.glob("*.json")) if isinstance((raw:=read(rec)),dict) and "rpc_id" in raw}
        assets = gallery(case)
        study = Study(case)
        attempts = []
        attached_by_session = {}
        for call in framed_calls(leaf,case):
            label_path = labels.get(call["rpc_id"])
            label = label_path.stem if label_path else None
            body = call["returned"]
            params = call["request"].get("arguments",{})
            session = params.get("session_id","service_default_session")
            seen = attached_by_session.setdefault(session,set())
            copy = {key:value for key,value in call.items() if key not in {"text","returned"}}
            copy.update(label=label, status=body.get("status"), receipt=pin(label_path) if label_path else None)
            if call["is_error"]:
                copy["error_reply"] = body or call["text"]
            if call["returned"].get("status") == "regional_reference_compared":
                if label and "OCCLUSION" in label and (leaf/"REAL_NARROW_FOREGROUND_PLACEMENT.json").is_file():
                    maths = Study(case,current_foregrounds=(recorded_cube(label_path),))
                else:
                    maths = study
                copy["comparison"] = inspect(call,case,assets,maths)
                copy["text_limit_bytes"] = FIXED_WIRE_BUDGET[case]
                copy["under_short_budget"] = call["text_utf8_bytes"] <= FIXED_WIRE_BUDGET[case]
                originals = copy["comparison"]["images"]
                expected_unseen = {row["metadata"]["image_ref"] for row in originals
                                   if row["metadata"]["image_ref"] not in seen}
                received = {row["metadata"]["image_ref"] for row in originals if row["attached_original_verified"]}
                include = params.get("include_originals")
                expected = (set() if include is False else
                            {row["metadata"]["image_ref"] for row in originals} if include is True else expected_unseen)
                copy["comparison"]["original_issue_actual_wire"] = {"already_received_in_same_session":sorted(seen),
                        "expected_attachments":sorted(expected),"received":sorted(received),"matches":expected == received}
            if not call["is_error"]:
                seen.update(ref for png in call["images"] for ref in png["registered_image_refs"])
            attempts.append(copy)
        rows.append({"slot":leaf.relative_to(root).as_posix(),"case":case,"result":pin(outcome),
                     "status":detail["status"],"wire_rx":pin(leaf/"stdio/RX.jsonl"),"calls":attempts})
    save(path,{"run_root":str(root),"attempts":rows})
    print({"slots":len(rows),"calls":sum(len(row["calls"]) for row in rows),
           "successful_regional_replies":sum("comparison" in call for row in rows for call in row["calls"])})


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=ROOT/"engineering")
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    run(args.root,args.out)
