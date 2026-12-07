"""Evaluate actual source-bound 092 native geometry in the frozen scoring domains."""
from argparse import ArgumentParser
from pathlib import Path
from time import perf_counter_ns

import numpy as np

from freeze092 import LOCK, exact, pin, read, save, assert_that
from rays090 import RaySet
from trial_score089 import above_fraction, artec_data, boundary_angles, integrated_fields


def mask(ids, count):
    selected = np.zeros(count, bool)
    selected[np.asarray(ids, dtype=int)] = True
    return selected


def read_geometry(path):
    with np.load(path, allow_pickle=False) as src:
        return {k: src[k] for k in src.files}


def face_area(rows):
    return np.linalg.norm(np.cross(rows[:, 1] - rows[:, 0], rows[:, 2] - rows[:, 0]), axis=1) / 2.


def clip_polygon(points, coefficients):
    """Clip a barycentric 2-D polygon by one linear nonnegative half plane."""
    if not len(points):
        return points
    signed = points @ coefficients[:2] + coefficients[2]
    kept = []
    for previous, current, a, b in zip(np.roll(points, 1, axis=0), points, np.roll(signed, 1), signed):
        if (a < 0.) != (b < 0.):
            kept.append(previous + (current - previous) * (a / (a - b)))
        if b >= 0.:
            kept.append(current)
    return np.array(kept).reshape(-1, 2)


def linear(corners):
    a, b, c = corners
    return np.array((b - a, c - a, a))


def area_improvement(before, after, repeat):
    area = 0.
    simplex = np.array(((0., 0.), (1., 0.), (0., 1.)))
    for sign_a in (1., -1.):
        if np.any(before) or sign_a == 1.:
            a = linear(sign_a * before)
        else:
            continue
        for sign_b in (1., -1.):
            if not np.any(after) and sign_b == -1.:
                continue
            b = linear(sign_b * after)
            order = a - b
            order[2] -= repeat
            polygon = clip_polygon(clip_polygon(clip_polygon(simplex, a), b), order)
            if len(polygon) >= 3:
                q = np.roll(polygon, -1, axis=0)
                area += float(abs(np.sum(polygon[:, 0] * q[:, 1] - polygon[:, 1] * q[:, 0])))
    return min(1., area)


def metrics(before, after, healthy, faces, face_ids, axis, repeat, unit):
    loc = np.asarray(face_ids, dtype=int)
    rows = faces[loc]
    scores = integrated_fields(before, after, healthy, faces, mask(loc, len(faces)), axis, repeat)
    scores = [{name.replace("_mm", "_" + unit): value for name, value in one.items()} for one in scores]
    distances = face_area(healthy[rows])
    d0, d1 = ((world - healthy) @ axis for world in (before, after))
    relative = [(d0[corners], d1[corners]) for corners in rows]
    if np.array_equal(before, after):
        better, worse = 0., 0.
    else:
        better = float(sum(a * area_improvement(x, y, repeat) for a, (x, y) in zip(distances, relative, strict=True)))
        worse = float(sum(a * area_improvement(y, x, repeat) for a, (x, y) in zip(distances, relative, strict=True)))
    return {"fixed_faces": len(rows), f"domain_area_{unit}2": float(distances.sum()),
            "before": scores[0], "after": scores[1],
            f"axial_rms_gain_{unit}": scores[0]["axial_rms_" + unit] - scores[1]["axial_rms_" + unit],
            f"visible_improved_area_over_repeat_{unit}2": better, f"visible_worsened_area_over_repeat_{unit}2": worse,
            f"peak_outward_error_{unit}": float(max(0., d1[rows].max())),
            f"peak_inward_error_{unit}": float(max(0., -d1[rows].min()))}


def signed_point(before, after, healthy, faces, where, axis):
    triangle = faces[where["triangle"]]
    coefficients = np.asarray(where["barycentric"])
    x, y = (coefficients @ (world[triangle] - healthy[triangle]) for world in (before, after))
    return {"triangle": where["triangle"], "signed_before": float(x @ axis), "signed_after": float(y @ axis),
            "axial_absolute_improvement": float(abs(x @ axis) - abs(y @ axis)),
            "transverse_after": float(np.linalg.norm(y - y.dot(axis) * axis))}


def scored_artec(arrays):
    begin = perf_counter_ns()
    lock = read(LOCK)["artec"]
    archive = read_geometry(exact(lock["native_arrays_prior"]))
    fixed, setup, _, healthy, canon, allowed, damage, hard, patch = artec_data()
    actual = read_geometry(arrays)
    assert_that(np.array_equal(actual["faces"], canon) and np.array_equal(archive["faces"], canon), "Wrong Artec topology")
    source = actual.get("before_mm", actual.get("zero_mm"))
    draft = actual.get("preview_mm", actual.get("world_mm"))
    assert_that(source is not None and draft is not None and np.array_equal(source, archive["zero_mm"]),
                "Artec actual trial did not start at the 091 calibrated input")
    again = np.array_equal(draft, archive["world_mm"])
    axis, tolerance = np.asarray(setup["direction"]), fixed["metric"]["repeat_mm"]
    result = {name: metrics(source, draft, healthy, canon, ids, axis, tolerance, "mm")
              for name, ids in {"all": np.flatnonzero(patch), **lock["components"]}.items()}
    moved = (draft != source).any(axis=1)
    norm = np.linalg.norm(draft - source, axis=1)
    result.update(same_091_archived_native_trial=bool(again), draft=pin(arrays),
                  no_far_vertex_moved=not bool(moved[canon[np.asarray(lock["components"]["far"])]].any()),
                  moved_vertices=int(moved.sum()), total_motion_mm=float(norm.sum()), peak_motion_mm=float(norm.max()),
                  axial_point=signed_point(source, draft, healthy, canon, lock["material_pair"]["current"]["address"], axis),
                  protections={k: int(np.sum(moved & v)) for k, v in
                               {**hard, "outside": ~allowed, "known_normal_inside": allowed & ~damage}.items()},
                  fold=boundary_angles(source, draft, canon, moved, lock["fold_ceiling_deg"]),
                  independent_wall_ns=perf_counter_ns() - begin)
    return result


def rays_at(world, faces, pixels, optics, angle):
    enumerator = RaySet(world, faces, np.zeros(len(faces), dtype=np.int32))
    frame = np.array(optics["world_camera"])
    w, h = optics["full_resolution"]
    image = (pixels[:, 0] / w - .5)[:, None] * frame[:3, 0] + (.5 - pixels[:, 1] / h)[:, None] * frame[:3, 1]
    bases = frame[:3, 3] + image * optics["scale"] - frame[:3, 2] * .3
    measured, source = np.full(len(pixels), np.nan), np.full(len(pixels), -1, dtype=int)
    for pos, base in enumerate(bases):
        hits = enumerator.first_layers(base, optics)
        if not hits:
            continue
        first = hits[0]
        native = first["triangle"]
        if len(hits) > 1 and abs(first["offset_from_material_point_mm"] - hits[1]["offset_from_material_point_mm"]) < 1.e-6:
            continue
        p = np.array(first["barycentric"]) @ world[faces[native]]
        if enumerator.verify(p, [native], [0], angle)["status"] != "verified_first_linked_surface":
            continue
        measured[pos], source[pos] = p[2] / .06, native
    return measured, source


def check_lines(before, after, health, faces, native, domain):
    reg = read(exact(domain["source"]["registration"]))
    optical = reg["observation"]["cameras"]
    chart = reg["chart"]["target"]
    axis_to_pixels = np.asarray((chart["u_px"], chart["v_px"]))
    origin = np.asarray(chart["origin_px"])
    out = {}
    for name, selection in domain["lines"].items():
        rows = np.array(selection["indices"])
        variants = []
        for shift in domain["nominal_registration_perturbations_U"]:
            uv = native["uv"][rows] + shift
            xy = origin + uv @ axis_to_pixels
            measured = [rays_at(x, faces, xy, optical["front"], optical["oblique"]) for x in (before, after, health)]
            layers = np.stack([one[1] for one in measured])
            same = (layers[0] >= 0) & (layers == layers[0]).all(axis=0)
            if shift == [0., 0.]:
                same &= layers[0] == native["source_ids"][rows]
            good = (same[:-1] & same[1:])
            z0, z1, true = (item[0] for item in measured)
            axis = selection["axis_uv"]
            distances = np.diff(uv[:, axis])
            e0 = np.diff(z0 - true)[good] / distances[good]
            e1 = np.diff(z1 - true)[good] / distances[good]
            variants.append({"shift_uv_U": shift, "known_sites": int(same.sum()), "known_pairs": int(good.sum()),
                             "unknown_site_count": int(len(same) - same.sum()),
                             "rms_slope_before": float(np.sqrt(np.mean(e0 ** 2))) if e0.size else None,
                             "rms_slope_after": float(np.sqrt(np.mean(e1 ** 2))) if e1.size else None})
        differences = [item["rms_slope_before"] - item["rms_slope_after"] for item in variants
                       if item["rms_slope_before"] is not None]
        repeat_slope = domain["repeat_U"] * 2 / .0125
        out[name] = {**selection, "repeat_slope_two_stations": repeat_slope, "variants": variants,
                     "resolved_sites_at_every_shift": all(row["known_sites"] == len(rows) for row in variants),
                     "benefit_every_shift_over_repeat": len(differences) == len(variants) and min(differences) > repeat_slope,
                     "worsening_beyond_repeat_any_shift": any(delta < -repeat_slope for delta in differences)}
    return out


def lee_certification(arrays=None, permit=None):
    begin = perf_counter_ns()
    domain = read(LOCK)["lee"]
    native = read_geometry(exact(domain["source"]["arrays"]))
    truth = read_geometry(exact(domain["private_truth_envelope_checked_but_not_loaded"]["truth"]))
    baseline, faces = native["current_mesh_xyz"], native["current_faces"]
    health = truth["healthy_mesh_xyz"]
    public = read_geometry(exact(domain["known_history"]["arrays"]))
    assert_that(np.array_equal(faces, truth["source_faces"]) and np.array_equal(faces, public["current_faces"]) and
                np.array_equal(health, public["current_mesh_xyz"]), "Hidden source no longer matches exact independent frozen topology/geometry")
    scene = .06
    allowed, protected = None, {}
    if arrays is None:
        after = baseline
    else:
        actual = read_geometry(arrays)
        cold = actual["world"]
        assert_that(np.array_equal(actual["faces"], faces) and np.array_equal(actual["off_world"], baseline),
                    "Cold .blend native zero state differs from frozen source")
        after = cold
        assert_that(permit is not None, "An actual score requires its frozen operator permission")
        where_real, fit = permit["points"]["a"], permit["public_permit"]
        assert_that(permit["eligible_for_configured_write_trial"] and where_real["face"] == domain["center"]["triangle"] and
                    where_real["two_view"] and np.max(np.abs(np.asarray(where_real["barycentric"]) -
                    np.asarray(domain["center"]["barycentric"]))) <= .0001, "Public permit moved the independently locked point")
        allowed = mask(fit["licensed"], len(baseline))
        optics = fit["observation"]["cameras"]["front"]
        frame = np.asarray(optics["world_camera"])
        radial_px = (baseline - frame[:3, 3]) @ frame[:3, :2] / optics["scale"]
        actual_px = (.5 + radial_px * (1., -1.)) * np.asarray(optics["full_resolution"])
        split_px = np.mean([point[0][0] for point in fit["observation"]["eyes"].values()])
        protected = {"lower_lid_and_above": actual_px[:, 1] < fit["upper_lid_y"],
                     "contralateral_side": actual_px[:, 0] < split_px}
    axis = np.asarray(domain["axes"]["axial_world"])
    repeat = domain["repeat_U"]
    where = domain["center"]
    all_rows = domain["native_domain_face_ids"]
    focus = [t for t in all_rows if t != where["triangle"]]
    reports = {name: metrics(baseline/scene, after/scene, health/scene, faces, ids, axis, repeat, "U")
               for name, ids in (("all", all_rows), ("unmarked", focus))}
    lines = check_lines(baseline, after, health, faces, native, domain)
    delta = after - baseline
    moved = np.any(delta != 0., axis=1)
    motion = np.linalg.norm(delta, axis=1) / scene
    known_normal = np.abs((baseline - health) @ axis) / scene <= repeat
    preserve = {k: int(np.count_nonzero(v & moved)) for k, v in protected.items()}
    preserve["old_known_normal_moved"] = int(np.count_nonzero(known_normal & moved))
    preserve["outside"] = int(np.count_nonzero(~allowed & moved)) if allowed is not None else None
    fold = boundary_angles(baseline, after, faces, moved, 8.) if moved.any() else None
    point = signed_point(baseline/scene, after/scene, health/scene, faces, where, axis)
    result = {"status": "actual_cold_qualified_for_independent_score" if arrays else "frozen_source_baseline_only",
              "arrays": pin(arrays) if arrays else None, "locked_measurement": pin(LOCK),
              "native_faces_and_calibration": {"scene_units_per_U": scene, "scene_mm_per_U": 60.,
                 "strict_gain_U": domain["strict_gain_U"], "strict_gain_scene_mm": 60. * domain["strict_gain_U"]},
              "area_score": reports, "frozen_center": point, "lines": lines,
              "strict_unmarked_improvement_realized": reports["unmarked"]["axial_rms_gain_U"] > domain["strict_gain_U"],
              "held_transition_improvement_visible_at_all_shifts": lines["line_p"]["benefit_every_shift_over_repeat"],
              "nonparallel_lines_not_beyond_worsening_error": not any(lines[n]["worsening_beyond_repeat_any_shift"] for n in ("line_h", "line_v")),
              "moved_vertices": int(moved.sum()), "dose_U": float(motion.sum()), "peak_motion_U": float(motion.max()),
              "dose_scene_mm": float(motion.sum()) * 60., "protection": preserve, "independent_folds": fold,
              "same_pose_native_truth": pin(exact(domain["known_history"]["arrays"])),
              "independent_wall_ns": perf_counter_ns() - begin}
    if arrays:
        result["mass_respects_reviewed_permit"] = bool(
            motion.sum()*60. <= fit["total_mm"] and motion.max()*60. <= fit["peak_mm"])
    return result


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("artec", "lee"))
    cli.add_argument("output", type=Path)
    cli.add_argument("--arrays", type=Path)
    cli.add_argument("--permit", type=Path)
    args = cli.parse_args()
    data = (scored_artec(args.arrays) if args.mode == "artec" else
            lee_certification(args.arrays, read(args.permit) if args.permit else None))
    save(args.output, data)
    print(pin(args.output))


if __name__ == "__main__":
    main()
