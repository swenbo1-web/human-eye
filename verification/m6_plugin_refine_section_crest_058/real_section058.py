"""Recompute 058 ordinary A and B section witnesses from actual App/service bytes."""
from math import isclose
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_paired_point_detail_057"))
from real_geometry057 import evidence
from geometry057 import ROOT as PREVIOUS_POINT, check_reply
from geometry058 import ROOT, assets, pin, put, read, require
from archived_consumers058 import BOUNDED, Wire


def numeric(a, b):
    return isclose(a, b, rel_tol=0., abs_tol=1e-8)


def native_source(public, exact, arrays):
    face = public["source_triangle"]
    require(face in exact["front_faces"], "ordinary locus is not the known foremost native face or exact tie")
    triangles = arrays["triangles"]
    require(public["source_vertices"] == triangles[face].tolist()
            and public["source_polygon"] == arrays["polygons"][face]
            and public["material_slot"] == arrays["material_slots"][face], "ordinary face identity differs")
    weights = np.array(public["barycentric"])
    require(weights.shape == (3,) and np.isfinite(weights).all() and weights.min() >= -1e-8
            and numeric(float(weights.sum()), 1.), "material witness lies outside native source")
    delta = 1000. * np.linalg.norm(weights @ arrays["world"][triangles[face]] - exact["source"]["world"])
    require(delta < 1e-8, "ordinary barycentric point differs from independent exact ray")
    return {"ordinary_source_triangle": face, "independent_foremost_faces": exact["front_faces"],
            "independent_ray_face": exact["source"]["source_triangle"],
            "angle_native_face": exact["source"]["angled_triangle"], "native_world_error_mm": float(delta)}


def at(report, expected, arrays):
    require(numeric(report["offset_from_center_mm"], expected["offset_mm"])
            and numeric(report["outward_above_own_chord_mm"], expected["height_mm"]),
            "ordinary location or height differs from independent physical witness")
    return native_source(report["source"], expected, arrays)


def measured_slot(leaf, stage, fixed, truth, recovered=None, legacy=False):
    args, body, raw = evidence(leaf, 1, recovered)
    require(args["profile_detail"] == "opposite_eye" and args["preview_ref"] == "current"
            and body["read_only"] and body["writes"] == 0, "ordinary section is not the frozen read-only route")
    packet = body["opposite_eye_comparison"]
    require(packet["status"] == "measured" and packet["binding"]["stage"] == stage
            and packet["binding"]["file_sha256"] == fixed[stage][2]["source"]["sha256"]
            and packet["binding"]["frame"] == fixed[stage][2]["frame"], "ordinary saved section has wrong source pose")
    arrays = fixed[stage][1]
    sides = {}
    for side in ("target", "reference"):
        real = packet["section"][side]
        reference = truth[stage][side]
        require(numeric(real["center_sag_mm"], reference["center_sag_mm"]), "ordinary seven-mm chord changed")
        sides[side] = {"center_sag_mm": real["center_sag_mm"]}
        crest = real["nasal_crest"]
        if legacy:
            require("nasal_half_maximum" not in real and crest["status"] == "measured", "old method already reported correct domain")
            old = reference["old_strict_negative_node"]
            sides[side]["legacy_node"] = {**at(crest, old, arrays), "height_mm": crest["outward_above_own_chord_mm"],
                                           "offset_mm": crest["offset_from_center_mm"]}
            continue
        winner = reference["nasal_half_maximum"]["positions"][0]["locations"][0]
        maximum = real["nasal_half_maximum"]
        require(maximum["status"] == "measured" and maximum["unique"]
                and reference["nasal_half_maximum"]["location"] == [maximum["location"]],
                "ordinary maximum is wrongly labeled interior, boundary or nonunique")
        sides[side]["maximum"] = {**at(maximum, winner, arrays), "height_mm": maximum["outward_above_own_chord_mm"],
                                  "offset_mm": maximum["offset_from_center_mm"], "location": maximum["location"]}
        if side == "reference":
            require(crest == {"status":"unknown", "reason":"maximum_at_center_boundary"},
                    "ordinary reference center was presented as an internal crest")
            sides[side]["interior_peak"] = "unverified_at_boundary_maximum"
            continue
        require(crest["status"] == "measured" and crest["source"] == maximum["source"]
                and reference["interior_peak"]["status"] == "verified_at_maximum", "ordinary real crest absent")
        axes = reference["interior_peak"]["two_sided_relief"][0]
        flanks = {}
        for key, named in (("toward_nose", "nasal_side"), ("toward_center", "center_side")):
            probe = crest["flanks"][key]
            require(probe["drop_mm"] > .008
                    and numeric(probe["drop_mm"], winner["height_mm"] - axes[named]["height_mm"]),
                    "ordinary flank has no measured slope separation")
            flanks[key] = {**at(probe, axes[named], arrays), "height_mm":probe["outward_above_own_chord_mm"],
                           "offset_mm":probe["offset_from_center_mm"], "drop_mm":probe["drop_mm"]}
        sides[side]["flanks"] = flanks
    return {"actual": raw, "native": sides, "ordinary_compute_wall_ns": packet["wall_ns"],
            "work":packet["work"]}, packet


def prove():
    frozen = ROOT / "geometry/SECTION_TRUTH_001.json"
    truth = read(frozen)["sections"]
    fixed = assets()
    base, run = (ROOT / "preflight" / generation for generation in ("base_001", "candidate_001"))
    old, original = measured_slot(base / "light", "light", fixed, truth, legacy=True)
    normal = {}
    old_balanced, old_balanced_wire = Wire(BOUNDED/"ordinary/candidate_001").match("BALANCED_OPPOSITE_EYE")
    prior_balanced_source = old_balanced["body"]["opposite_eye_comparison"]["section"]["target"]["nasal_crest"]["source"]
    for stage in ("light", "balanced", "subtle"):
        checked = None
        if stage == "balanced":
            checked = run.parent / "recovery_001/BALANCED_REASSESSMENT.json"
            require(read(run / stage / "RESULT.json")["status"] == "not_run", "original driver rejection missing")
        normal[stage], packet = measured_slot(run / stage, stage, fixed, truth, checked)
        if stage == "balanced":
            require(packet["section"]["target"]["nasal_crest"]["source"] == prior_balanced_source,
                    "balanced exact seam source differs from the historically published ordinary face")
        if stage == "light":
            before = original["section"]["target"]["nasal_crest"]
            after = packet["section"]["target"]["nasal_crest"]
            require(all(value == after[key] for key, value in before.items()), "legacy light target crest fields changed")
    prior_points = read(PREVIOUS_POINT / "geometry/POINT_TRUTH_001.json")
    points = {}
    for slot, key in (("selected_point", "base_to_light"), ("same", "same_light")):
        _, body, raw = evidence(run / slot, 1)
        points[slot] = {**raw, **check_reply(body, prior_points["cases"][key])}
    negative = {}
    for slot in ("foreign", "foreground"):
        _, body, raw = evidence(run / slot, 1)
        reply = body["opposite_eye_comparison"]
        require(reply["status"] == "unknown" and reply["section"]["status"] == "unknown",
                "an unknown source yielded a qualified crest")
        uncovered = reply["section"].get("reference", {})
        reason = uncovered.get("reason") or reply.get("reason")
        require(reason == {"foreign": "opposite_eye_reference_mismatch_or_expired",
                           "foreground": "foreign_first_layer"}[slot]
                and "nasal_half_maximum" not in uncovered, "unknown reference exposure was not retained")
        negative[slot] = {**raw, "reason": reason}
    return {"status":"pass", "truth":pin(frozen), "actual_A_light":old, "actual_B":normal,
            "balanced_ordinary_prior":old_balanced_wire, "paired_regressions":points,
            "negative_controls":negative, "new_app_blender_or_model_invocations":0}


if __name__ == "__main__":
    put(ROOT / "geometry/ORDINARY_GEOMETRY_001.json", prove())
