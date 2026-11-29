"""Separate real App equivalence from whether each case supports the frozen decision."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from setup018 import EYE_TOOL, check, need, pin, read, save


def case_roles(spec):
    y = read(check(spec["private_truth"]["yanyite"]))["role_identities"]
    f = read(check(spec["private_truth"]["face"]))["results"]
    alias = {"normal_only": "normals", "light_only": "light", "occlusion": "hidden"}
    return {**{value: key for key, value in y.items() if key != "reference"},
            **{row["id"]: alias.get(row["cause"], row["cause"]) for row in f}}


def index(spec, captures_path, out):
    cap = read(captures_path)
    need(cap["status"] == "captured", "Actual two-arm App capture incomplete")
    groups = {}
    configs = {row["case"]: row["public"] for row in spec["slots"]}
    for row in cap["slots"]:
        groups.setdefault(row["case"], {})[row["arm"]] = row["receipt"]
    rows = []
    for case_id, arms in groups.items():
        registration = configs[case_id]
        rows.append({"id": case_id, **arms, "registration": {k: v for k,v in registration.items()
                                                            if k not in ("current_blend", "reference_blend")}})
    save(out, {"cases": rows, "captures": pin(captures_path)})


def private_summary(slot):
    receipt = read(check(slot))
    for receipt_pin in receipt["calls"]:
        call = read(check(receipt_pin))
        if call["tool"] != EYE_TOOL or "intent" not in call["arguments"]:
            continue
        result = json.loads(next(content["text"] for content in call["reply"]["content"] if content["type"] == "text"))
        need(result["status"] == "organized_observation", "Wrong actual B intent reply")
        return {row["evidence"]: row["facts"] for row in result["sections"]}
    raise ValueError("Actual B intent reply missing")


def sufficient(role, atoms):
    surface, normals = atoms["surface"], atoms["normals"]
    paired = surface["paired_visible_main_surface_pixels"]
    total = surface["sampled_registered_pixels"]
    authored = normals["pixels_with_different_authored_corner_values"]
    extrema = surface["min_max_current_minus_reference_view_depth_m"]
    median = surface["median_current_minus_reference_view_depth_m"]
    images = {(frame["surface"], frame["lighting"]): frame["median_display_luma_0_to_1"]
              for kind in ("appearance", "lighting") for frame in atoms[kind]["frames"]}
    exact_scope = {"registered": total, "paired": paired, "independent_paired_normal_changes": authored,
                   "depth_range_m": extrema, "registered_luma": [{"role": role, "value": v} for role,v in sorted(images.items())]}
    if role == "hidden":
        proof = (paired == 0 and surface["unknown_counts_by_reason"].get(
                 "foreground_surface_blocks_or_replaces_registered_subject_view")==total
                 and set(k for k,_ in images) <= {"current"}
                 and all(atoms[k]["approved_reference_withheld"] for k in ("appearance","lighting")))
        return proof, exact_scope
    if paired < 3 or not all(value is not None for value in images.values()):
        return False, exact_scope
    if not {("current","current"),("current","reference")} <= images.keys():
        return False, exact_scope
    before = images[("current","current")]
    after = images[("current","reference")]
    physical_shift = median > 1e-7 and extrema[-1] > 1e-6
    position_stable = max(map(abs, extrema)) <= 1e-7
    # The geometry/mixed questions ask about the visible skin. Other-layer
    # pixels may prevent a safe approved crop even though those same rays are
    # excluded from already bound skin and authored-corner comparisons.
    if role in ("geometry","mixed") and len(images) < 4:
        separated = authored == 0 if role == "geometry" else authored > 0
        return physical_shift and separated and abs(before-after) <= 1e-4, exact_scope
    if len(images) != 4:
        return False, exact_scope
    reference = images[("reference","reference")]
    contrast = abs(before - reference)
    gate = {
        "geometry": physical_shift and authored == 0 and contrast > 1e-4,
        "normals": position_stable and authored > 0 and contrast > 1e-4,
        "light": position_stable and authored == 0 and contrast > 1e-4 and abs(after-reference) <= 1e-4,
        "normal": position_stable and authored == 0 and contrast <= 1e-4,
        "mixed": physical_shift and authored > 0 and contrast > 1e-4,
    }
    return gate[role], exact_scope


def admit(spec, captures_path, audit_path, out):
    audit = read(audit_path)
    cap = read(captures_path)
    roles = case_roles(spec)
    expected = {row["case"] for row in spec["slots"]}
    audited = {row["id"]: row for row in audit["cases"]}
    need(set(audited) == expected and set(roles) == expected, "Audit, locked truth and attempted cases differ")
    by_case = {row["case"]:row["receipt"] for row in cap["slots"] if row["arm"] == "B"}
    result = []
    for case, row in audited.items():
        valid = False
        data = None
        if row["status"] == "pass":
            valid,data = sufficient(roles[case],private_summary(by_case[case]))
        result.append({"id":case,"status":"pass" if valid else "fail",
                       "equivalence_status":row["status"],"condition":roles[case],"scope":data})
    gates = [row["id"] for row in result if row["status"]=="pass"]
    cohort = {"status":"pass" if len(gates)==len(expected) else ("partial" if gates else "fail"),
              "captures":pin(captures_path),"independent_equivalence":pin(audit_path),"cases":result,"qualifying_pairs":gates}
    save(out,cohort)
    print(cohort["status"],len(gates), flush=True)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs",type=Path,required=True)
    parser.add_argument("--captures",type=Path,required=True)
    parser.add_argument("--audit",type=Path)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    spec=read(args.inputs)
    if args.audit:
        admit(spec,args.captures,args.audit,args.out)
    else:
        index(spec,args.captures,args.out)
