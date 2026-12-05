"""Reopen native engineering evidence and independently bind it to production wire receipts."""
import numpy as np

from check079 import ROOT, ensure, pin, put, read
from candidate079 import audit_pictures


def box_value(leaf, label):
    body = read(leaf / (label + ".json"))["value"]
    ensure(body["status"] == "regional_reference_compared", body)
    ensure(body["regional_work"]["geometry_solver_calls"] == body["regional_work"]["preview_attempts_used"] == 0,
           "A regional read used a trial or solver")
    return body


def same_region(first, second):
    return all(first[key] == second[key] for key in ("coverage", "same_location_history", "sample_grid", "pose_frame",
        "geometry_sha256", "image_size", "original_link", "section", "witnesses"))


def calls(leaf):
    rows = []
    for path in leaf.glob("*.json"):
        row = read(path)
        if not isinstance(row, dict) or not {"request", "wall_ns", "text_utf8_bytes"}.issubset(row):
            continue
        value = row["value"]
        rows.append({"tag": path.stem, "call": row["rpc_id"], "wall_ns": row["wall_ns"], "error": row["is_error"],
                     "text_utf8_bytes": row["text_utf8_bytes"], "native": value.get("regional_work"),
                     "image_count": row["image_count"], "png_bytes": sum(png["bytes"] for png in row["images"])})
    return sorted(rows, key=lambda row: row["call"])


def audit():
    directory = ROOT / "engineering"
    clean = directory / "p04/B_artec"
    full = directory / "p03/B_artec"
    wind = directory / "p03/B_wind"
    outcomes = {}
    for case in sorted(directory.glob("p*/*/RESULT.json")):
        row = read(case)
        owned = row["closed"]
        ensure(owned["status"] == "pass" and row["source_unchanged"], row)
        duration = {k: row[k] for k in ("wall_ns", "host_ready_ns", "stdio_ready_ns") if k in row}
        outcomes[case.parent.relative_to(directory).as_posix()] = {"record": pin(case), "status": row["status"],
            "calls": calls(case.parent), **duration, "stdio_closed": pin(case.parent / "stdio/CLOSED.json"),
            "Blender_closed": owned["status"]}

    original = box_value(full, "REPLAY_B_TWO_BOXES")
    repeated = box_value(full, "ARTEC_POINTS_DETAIL")
    swapped = box_value(full, "ARTEC_REVERSED")
    own = box_value(full, "ARTEC_SAME_CURRENT_BOX")
    blocked = box_value(full, "REAL_NARROW_OCCLUSION_BOX")
    changed_wind = box_value(wind, "REPLAY_B_TWO_BOXES")
    ensure(all(same_region(original[a], swapped[b]) for a, b in (("target", "reference"), ("reference", "target"))),
           "Swapping read roles changed the evidence or the sampled points")
    ensure(same_region(own["target"], own["reference"]), "Two designations of the same actual area differ")
    for side in ("target", "reference"):
        ensure(all(original[side][k] == repeated[side][k] for k in ("source_sha256", "geometry_sha256", "witnesses",
                   "same_location_history", "sample_grid")), "Detailed reread silently changed the source or evidence")
        ensure(blocked[side]["coverage"]["unverified_reasons"].get("other_object_is_first_in_view") == 1 and
               blocked[side]["coverage"]["paired_same_material_location"] == 80, blocked)
        ensure(changed_wind[side]["coverage"]["paired_same_material_location"] == 0 and
               changed_wind[side]["same_location_history"]["status"] == "unknown", changed_wind)
    ensure(original["target"]["coverage"]["paired_same_material_location"] == 56 and
           original["target"]["same_location_history"]["within_repeatability"] == 56 and
           original["reference"]["coverage"]["paired_same_material_location"] == 81 and
           original["reference"]["same_location_history"]["inward"] == 3, original)

    proofs = {}
    same_geometry = True
    for state in ("BEFORE", "PREVIEW", "RESTORED"):
        fp, cp = [p / f"ACTUAL_NATIVE_{state}.npz" for p in (full, clean)]
        with np.load(fp, allow_pickle=False) as first, np.load(cp, allow_pickle=False) as second:
            equal = all(np.array_equal(first[k], second[k]) for k in ("world_mm", "faces"))
        proofs[state] = {"p03": pin(fp), "p04": pin(cp), "array_equal": equal}
        same_geometry &= equal
    ensure(same_geometry, "Focused photo recovery used a different material change")

    picture_receipt = clean / "INDEPENDENT_NATIVE_AREA_AND_PNG_REPORT.json"
    if not picture_receipt.exists():
        audit_pictures(clean)
    geo = read(clean / "UNALTERED_524_FACES_SCORE.json")
    review = read(clean / "ACTUAL_PROTECTION_AND_REVIEW.json")["value"]["checks"]
    contact = review["contact_and_face_orientation"]
    ensure(contact["status"] == "pass" and all(geo[key] == 0 for key in
           ("unlicensed_vertices_moved", "original_normal_vertices_moved")) and
           all(n == 0 for group in geo["hard_protected_moves"].values() for n in group.values()) and
           geo["adjacent_edge_evidence"]["status"] == "passed" and
           geo["actual"]["excess_outward_area_mm2"] == 0 and
           geo["scored_faces"] == 524 and geo["rms_gain_mm"] > 0, geo)

    put(ROOT / "ENGINEERING.json", {"status": "passed", "runs": outcomes,
        "baseline": ["p02/A_artec", "p02/A_wind"], "regional_controls_and_wind": ["p03/B_artec", "p03/B_wind"],
        "complete_artec_trial": "p04/B_artec", "reread_original_roles_and_detail_unchanged": True,
        "real_occluder_unknowns": {r: blocked[r]["coverage"]["unverified_reasons"] for r in ("target", "reference")},
        "p03_and_p04_native_snapshots": proofs, "original_524_face_score": geo,
        "same_draft_raw_png_reopened": pin(picture_receipt), "review": review})


if __name__ == "__main__":
    audit()
