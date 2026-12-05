"""Check successful ordinary regional replies against independent original-raster rays."""
from argparse import ArgumentParser
from ast import literal_eval
from collections import Counter
import json
from pathlib import Path

import numpy as np

from score079 import Study, pin, read, save


FIELD_TOLERANCE_MM = .002


def code(row, repeat):
    if not row.get("selected_surface_same_version_two_views"):
        return "?"
    if "current_minus_history_mm" not in row:
        return "u"
    signed = row["current_minus_history_mm"]
    if row["distance_mm"] <= repeat:
        return "="
    if signed > repeat:
        return "+"
    if signed < -repeat:
        return "-"
    return "~"


def section(study, source, position, verdict, feature):
    if not verdict or "anchor_pixel" not in verdict:
        return {"guessed_no_anchor": False, "reported": verdict, "checked": False}
    origin = study.source[source]
    primary = origin.screen(position["view_role"])
    anchor, reason = primary.front_face(np.asarray(verdict["anchor_pixel"]))
    if not anchor:
        return {"reported": verdict, "checked": False, "unverified_anchor": reason}
    row, _, world = anchor
    assert row == verdict["anchor_triangle"], "Reported profile source triangle differs"
    front = origin.screen("front")
    vector = front.camera.world[:3, 0] if feature == "horizontal_relief" else -front.camera.world[:3, 1]
    offsets = np.linspace(-3.5, 3.5, 15) if feature == "horizontal_relief" else np.linspace(0.,3.5,8)
    stations = []
    for offset in offsets:
        target = world + vector*(offset/origin.unit_mm)
        pixel = front.camera.project(target)
        hit, problem = front.front_face(pixel)
        if hit and origin.allowed is not None and int(origin.slots[hit[0]]) not in origin.allowed:
            hit, problem = None, "first_front_surface_layer_differs"
        if hit:
            mate, problem = origin.witness(hit[0], hit[2], "oblique", study.tolerance, same_polygon=True)
        if not hit or problem:
            stations.append({"offset_mm": float(offset), "unknown": problem})
            continue
        height = float((hit[2]-world) @ front.front * origin.unit_mm)
        stations.append({"offset_mm": float(offset), "triangle": hit[0], "outward_mm": height})
    covered = sum("outward_mm" in station for station in stations)
    value = None
    if covered == len(stations):
        a, b = stations[0]["outward_mm"], stations[-1]["outward_mm"]
        value = (.5 * (a+b) - stations[len(stations)//2]["outward_mm"] if feature == "horizontal_relief" else (b-a)/3.5)
    reported = verdict.get("value")
    if value is None or reported is None:
        nominal_match = value is None and reported is None
    else:
        nominal_match = abs(value-reported) <= FIELD_TOLERANCE_MM
    return {"checked": True, "covered":covered, "stations":stations,
            "independent_value":value, "plugin_value":reported, "matches":nominal_match and covered == verdict["covered"]}


def inspect(study, role, result, feature, foreground=False):
    selection = result["selection"]
    x, y = result["sample_grid"]["x_px"], result["sample_grid"]["y_px"]
    if "box" in selection:
        box = selection["box"]
        expected_x, expected_y = (np.linspace(box["x1"], box["x2"], 9), np.linspace(box["y1"], box["y2"], 9))
    else:
        a, b = selection["pixel"]
        expected_x, expected_y = ([a], [b])
    points = [[a,b] for b in y for a in x]
    if not np.array_equal(x,expected_x) or not np.array_equal(y,expected_y):
        raise ValueError("Runtime changed the original-box sampling locations")
    computed = study.region({"image_ref": selection["image_ref"], "probes": points},9,"inclusive")
    known = computed["rows"]
    expected = [code(row, study.repeat) for row in known]
    actual = list("".join(result["sample_grid"]["rows_top_to_bottom"]))
    counts = Counter(actual)
    paired = len(actual) - counts["u"] - counts["?"]
    coverage = result["coverage"]
    same = result["same_location_history"]
    denominator_agrees = (len(points) == len(actual) == coverage["attempted"]
                          and paired == coverage["paired_same_material_location"]
                          and len(actual) - paired == coverage["cross_version_unknown"]
                          and len(actual) - counts["?"] == coverage["selected_first_surface_in_two_views"]
                          and (counts["+"],counts["-"],counts["="],counts["~"]) == (same["outward"],same["inward"],
                            same["within_repeatability"],same["mostly_tangential_or_small_axial_component"]))
    deltas = [{"pixel":points[index], "archived_expected":wanted, "actual":returned}
              for index,(wanted,returned) in enumerate(zip(expected,actual)) if wanted != returned]
    detail = []
    for index, signed, length in result.get("paired_points",[]):
        row = known[index]
        if "distance_mm" not in row:
            detail.append({"index":index,"independently_unpaired":True})
            continue
        detail.append({"index":index,"signed_error_mm":signed-row["current_minus_history_mm"],
                       "distance_error_mm":length-row["distance_mm"]})
    witness_checks = []
    for observed in result["witnesses"]:
        index = points.index(observed["pixel"])
        frozen = known[index]
        matched = observed["triangle"] == frozen.get("native_triangle") and observed["polygon"] == frozen.get("polygon")
        world_error = float(np.linalg.norm(np.asarray(observed["world"])-frozen["selected_world"]) *
                            study.source[result["source"]].unit_mm) if frozen.get("selected_world") else None
        witness_checks.append({"pixel": points[index],"native_id_verified":matched,"world_error_mm":world_error,
                               "independent_source": frozen.get("selected_witness")})
    return {"role":role,"source":result["source"],"view":result["view_role"],"foreground_scene_variant":foreground,
            "denominator_agrees":denominator_agrees,"expected_codes": "".join(expected), "runtime_codes": "".join(actual),
            "different_codes":deltas,"paired_point_value_errors":detail,
            "witnesses":witness_checks,"section":section(study,result["source"],result,result.get("section"),feature),
            "known_runtime_witnesses":len(witness_checks),"independent_probes":computed}


def recorded_cube(receipt):
    geometry = receipt.parent / "REAL_NARROW_FOREGROUND_PLACEMENT.json"
    facts = read(geometry)
    if facts.get("origin") != "actual_unmodified_addon_TCP_queue" or facts["response"]["status"] != "success":
        raise ValueError("The current foreground lacks an ordinary host placement receipt")
    name, center, side = literal_eval(facts["response"]["result"]["result"])
    if name != "M6 079 Owned Foreground" or any(length <= 0. for length in side):
        raise ValueError("The independent box control requires the owned unrotated cube")
    center, half = np.asarray(center),np.asarray(side)/2.
    return center-half,center+half


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("root",type=Path)
    cli.add_argument("--out",type=Path,required=True)
    args = cli.parse_args()
    reports = []
    cases = {}
    for receipt in sorted(args.root.rglob("*.json")):
        if receipt.parent.name[:2] != "B_" or receipt.name == "RESULT.json":
            continue
        row = read(receipt)
        if not isinstance(row,dict) or row.get("tool") != "human_eye_local_refine":
            continue
        args_row, value = row.get("request") or {}, row.get("value") or {}
        if args_row.get("op") != "compare_reference" or value.get("status") != "regional_reference_compared":
            continue
        case = receipt.parent.name.split("_",1)[1]
        foreground = "OCCLUSION" in receipt.name
        key = (case,receipt.parent if foreground else None)
        if key not in cases:
            cases[key] = Study(case,current_foregrounds=(recorded_cube(receipt),) if foreground else ())
        regions = [inspect(cases[key],role,value[role],value["feature"],foreground) for role in ("target","reference")]
        work = value["regional_work"]
        direct_control = not foreground
        counts_ok = all(item["denominator_agrees"] for item in regions)
        exact_classification = all(not item["different_codes"] for item in regions)
        value_errors = [abs(row[field]) for item in regions for row in item["paired_point_value_errors"]
                        for field in ("signed_error_mm","distance_error_mm") if "signed_error_mm" in row]
        reports.append({"receipt":pin(receipt),"case":case,"wall_ns":row["wall_ns"],"read_work":work,
                        "direct_archived_original_control":direct_control,"body_bytes":row["text_utf8_bytes"],
                        "non_mutating":value["writes"] == 0 and work["geometry_solver_calls"] == work["preview_attempts_used"] == 0,
                        "counts_consistent":counts_ok,"classification_exact":exact_classification,
                        "maximum_detail_value_error_mm":max(value_errors,default=None),"regions":regions})
    if not reports:
        raise ValueError("No genuine successful ordinary regional receipts were found")
    save(args.out,{"root":str(args.root),"reports":reports})
    print(json.dumps({"receipts":len(reports),"exact_archived_controls":sum(row["classification_exact"] is True for row in reports),
                      "grounded_calls":[{"name":Path(row["receipt"]["path"]).name,
                        "counts_consistent":row["counts_consistent"],"exact":row["classification_exact"],
                        "maximum_value_error_mm":row["maximum_detail_value_error_mm"]} for row in reports]}))


if __name__ == "__main__":
    main()
