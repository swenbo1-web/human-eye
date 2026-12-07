"""Compare the two real saved 092 trials at frozen source and physical dose."""
from argparse import ArgumentParser
from pathlib import Path

import numpy as np

from actual_media092 import verify_slot
from freeze092 import PRIVATE, assert_that, exact, pin, read, save
from score092 import lee_certification, read_geometry


def real_slot(leaf, permit):
    ordinary = read(leaf/"RESULT.json")
    media = verify_slot(leaf)
    scored = lee_certification(exact(media["independent_active_off_sources"]), permit)
    return scored, media, ordinary


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("A", type=Path)
    cli.add_argument("B", type=Path)
    cli.add_argument("permit", type=Path)
    args = cli.parse_args()
    permit = read(args.permit)
    a, b = (real_slot(path, permit) for path in (args.A, args.B))
    da, db = a[2], b[2]
    assert_that(da["input"] == db["input"] and da["gallery"] == db["gallery"] and da["mode"] == db["mode"] == "save",
                "Two arms did not use the same independently frozen current/history and edit permit")
    va, vb = (read_geometry(exact(case[1]["independent_active_off_sources"])) for case in (a, b))
    equal = {key: np.array_equal(va[key], vb[key]) for key in ("faces", "world", "off_world", "normals", "authored")}
    links = {k: a[1]["actual_four_originals"][k]["sha256"] == b[1]["actual_four_originals"][k]["sha256"]
             for k in a[1]["actual_four_originals"]}
    wa, wb = (round(case[0]["dose_scene_mm"], 12) for case in (a, b))
    pa, pb = (round(case[0]["peak_motion_U"] * 60., 12) for case in (a, b))
    left, right = (case[0]["area_score"]["unmarked"]["axial_rms_gain_U"] for case in (a, b))
    body = {"A": {"numeric": a[0], "media": a[1]}, "B": {"numeric": b[0], "media": b[1]},
            "scope": "Independent actual cold files at the same fixed declared scope and chart.",
            "same_native_selected_geometry_and_normals": equal,
            "same_four_visible_original_bytes": links,
            "doses_in_scene_mm": [wa, wb], "peaks_in_scene_mm": [pa, pb],
            "exact_matched_doses": wa == wb and pa == pb,
            "independent_B_minus_A_unmarked_gain_U": right - left,
            "strict_second_role_unmarked_pass": b[0]["strict_unmarked_improvement_realized"],
            "comparable_only": wa == wb and pa == pb and da["input"] == db["input"],
            "fixed_original_permit": pin(args.permit)}
    dst = PRIVATE/"LEE_ACTUAL_ARMS_092.json"
    save(dst, body)
    print(pin(dst))


if __name__ == "__main__":
    main()
