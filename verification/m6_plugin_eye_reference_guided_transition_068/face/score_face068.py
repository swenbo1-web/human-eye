"""Score a closed Face outcome on frozen, withheld native triangle domains."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

import numpy as np

from face_guides068 import RAW, OLD, checked, need, pin, put, read
from fixture066 import worker
from surface_score066 import open_arrays, residual_stats, seams as score_seams


FLOOR_MM = .003
HEALTHY_MM = .001
DAMAGE_MM = .006
TOLERANCE_MM = .15
PLAN = RAW / "frozen_001"
PRIVATE = RAW / "private_score_001"
LANES = ("face_tight", "face_normal")


def array_pin(lane):
    kind = "private_healthy" if lane == "face_normal" else "before_face_tight"
    metadata = read(OLD / f"independent/score_all_002/{kind}/NATIVE.json")
    need(metadata["source"] == read(PLAN/"FROZEN_DESIGN.json")["statuses"][lane]["asset"],
         "A source reopened for scoring differs from the admitted input")
    return metadata["native"]


def get_bounds(reg, face, first, normal, vertex_star):
    require_scope = np.isin(np.arange(len(first["world"])), reg["transition_vertices"])
    diff = (first["world"]-normal["world"]) * (reg["units_m"]*1000.)
    magnitudes = np.linalg.norm(diff, axis=1)
    true_damage = magnitudes > DAMAGE_MM
    true_healthy = magnitudes <= HEALTHY_MM
    layer = first["material"] == first["material"][reg["source_triangle"]]
    no_guides_touch = ~vertex_star[face].any(axis=1)
    current = first["world"]
    anchor = np.asarray(reg["point_world"])
    within = np.linalg.norm((current-anchor)[:, :2], axis=1) * (reg["units_m"]*1000.) <= reg["max_radius_m"]*1000.
    scope = layer & no_guides_touch & require_scope[face].all(axis=1) & within[face].all(axis=1)
    domains = {"permission_unmarked": scope,
               "damage_unmarked": scope & true_damage[face].any(axis=1),
               "local_healthy_unmarked": scope & true_healthy[face].all(axis=1)}
    return require_scope, true_damage, true_healthy, domains


def common(*sources):
    original = sources[0]
    for source in sources[1:]:
        need(all(np.array_equal(original[name], source[name]) for name in ("faces","loops","polygons","matrix","material","authored")),
             "Independent material, native corner, topology, matrix, or authored normal identity changed")
    return original["faces"]


def triangle_areas(world, indices, units):
    plate = world[indices]
    return .5 * units**2 * np.linalg.norm(np.cross(plate[:,1]-plate[:,0], plate[:,2]-plate[:,0]), axis=1)


def freeze():
    t0 = perf_counter_ns()
    receipt = read(PLAN/"PUBLIC_RECEIPT.json")
    PRIVATE.mkdir(parents=True, exist_ok=False)
    book = {}
    truth_stamp, fixture_stamp = (array_pin(case) for case in ("face_normal","face_tight"))
    neutral = open_arrays(truth_stamp)
    restored = open_arrays(fixture_stamp)
    indices = common(neutral, restored)
    reference_rows = [row["triangle"] for row in read(checked(receipt["guide"]))["guide_points"]]
    marks = np.unique(indices[reference_rows])
    vertex_star = np.isin(np.arange(len(neutral["world"])), marks)
    for name, before in (("face_tight", restored), ("face_normal", neutral)):
        reg = read(checked(receipt["allowed_two_current_inputs"][name]["registration"]))
        apply, damaged, normal, domains = get_bounds(reg, indices, before, neutral, vertex_star)
        table = {}
        for label, select in domains.items():
            faces = indices[select]
            area = triangle_areas(neutral["world"], faces, reg["units_m"]*1000.)
            local = np.unique(faces.ravel())
            depth = (before["world"][faces]-neutral["world"][faces])[...,2] * reg["units_m"]*1000.
            table[label] = {"before": residual_stats(area, depth, TOLERANCE_MM),
                "incident_damaged_vertices": int(np.count_nonzero(damaged[local])),
                "incident_healthy_vertices": int(np.count_nonzero(normal[local]))}
        named = PRIVATE / f"MASKS_{name.upper()}.npz"
        with named.open("xb") as buffer:
            np.savez_compressed(buffer, **domains, true_damaged=damaged, true_healthy=normal, can_apply=apply)
        book[name] = {"mask": pin(named), "domains": table}
    design = put(PRIVATE / "FROZEN_PRIVATE.json",
         {"guide_public": pin(PLAN/"PUBLIC_RECEIPT.json"), "before_tight": fixture_stamp, "healthy_answer": truth_stamp,
          "sealed_before_any_candidate_measured": True, "causal_role": "private withheld geometry scoring",
          "guide_source_face_count": len(reference_rows), "all_guide_corners_excluded": len(marks),
          "incident_exclusion_faces": int(np.count_nonzero(vertex_star[indices].any(axis=1))),
          "damaged_vertex_mm": DAMAGE_MM, "healthy_vertex_mm": HEALTHY_MM,
          "repeat_resolution_mm": FLOOR_MM, "area_excess_mm": TOLERANCE_MM, "lanes": book,
          "wall_ns": perf_counter_ns()-t0})
    need(book["face_tight"]["domains"]["damage_unmarked"]["before"]["surface_area_mm2"] > 0.,
         "Nothing actually damaged was left independent of the guide")
    return design, book


def score_arrays(before, now, neutral, reg, mask):
    triangles = common(before, now, neutral)
    units = reg["units_m"] * 1000.
    world = before["world"]
    motion = now["world"]-world
    changed = np.any(before["points"] != now["points"], axis=1)
    moved_mm = np.linalg.norm(motion, axis=1) * units
    dz = (now["world"]-neutral["world"])[...,2] * units
    old_dz = (world-neutral["world"])[...,2] * units
    answer = {}
    for k in ("permission_unmarked","damage_unmarked","local_healthy_unmarked"):
        faces = triangles[mask[k]]
        areas = triangle_areas(neutral["world"], faces, units)
        metrics = {"before": residual_stats(areas, old_dz[faces], TOLERANCE_MM),
                   "after": residual_stats(areas, dz[faces], TOLERANCE_MM)}
        if len(faces):
            weights = np.abs(dz[faces])
            location = int(faces[np.unravel_index(np.argmax(weights), weights.shape)])
            metrics["worst_vertex"] = location
            metrics["worst_signed_mm"] = float(dz[location])
        answer[k] = metrics
    healthy = mask["true_healthy"]
    eligible = mask["can_apply"]
    good = mask["true_damaged"]
    error_gain = np.abs(old_dz)-np.abs(dz)
    return {"areas": answer, "moved_vertices": int(np.count_nonzero(changed)),
            "total_dose_mm": float(moved_mm.sum()), "peak_dose_mm": float(moved_mm.max()),
            "healthy_motion": {"moved_exact": int(np.count_nonzero(changed & healthy)),
                               "max_mm": float(moved_mm[healthy].max(initial=0.)),
                               "beyond_repeat_mm": int(np.count_nonzero((moved_mm > FLOOR_MM) & healthy)),
                               "beyond_area_tolerance_mm": int(np.count_nonzero((moved_mm > TOLERANCE_MM) & healthy))},
            "protection": {key: int(np.count_nonzero(changed[rows])) for key, rows in reg["hard_regions"].items()},
            "outside_scope_moved": int(np.count_nonzero(changed & ~eligible)),
            "damaged_vertices_improved_above_repeat": int(np.count_nonzero(good & (error_gain > FLOOR_MM))),
            "damaged_vertices_worse_above_repeat": int(np.count_nonzero(good & (error_gain < -FLOOR_MM))),
            "seam": score_seams(world, now["world"], triangles, eligible, changed,
                                np.asarray(reg["view_direction_outward"]), neutral["world"])}


def inputs(lane):
    refs = read(PRIVATE/"FROZEN_PRIVATE.json")
    neutral = open_arrays(refs["healthy_answer"])
    base = open_arrays(refs["before_tight"]) if lane == "face_tight" else neutral
    mask = open_arrays(refs["lanes"][lane]["mask"])
    reg = read(checked(read(PLAN/"PUBLIC_RECEIPT.json")["allowed_two_current_inputs"][lane]["registration"]))
    return base, neutral, reg, mask


def baseline():
    base, neutral, reg, mask = inputs("face_tight")
    old = OLD / "ordinary/physical_002/face_tight/geometry/RESULT.json"
    result = read(old)
    previous = result["reopen"]["native"]["native"]
    actual = open_arrays(previous)
    need(np.array_equal(actual["off_points"],base["points"]), "Archived baseline does not switch off to the same area")
    score = score_arrays(base, actual, neutral, reg, mask)
    return put(PRIVATE/"BASELINE_066_TIGHT.json", {"older_slot": pin(old), "native": previous, "score":score})


def actual(lane, name, blend=None, refused=None, key="Human Eye · Local Lift"):
    t0 = perf_counter_ns()
    base, neutral, reg, mask = inputs(lane)
    generation = PRIVATE / name
    generation.mkdir(parents=True, exist_ok=False)
    if refused is not None:
        envelope = read(refused)
        receipt = envelope.get("value", envelope)
        status = receipt.get("status")
        need(status in {"no_repair","unchanged"} and receipt.get("wrote_shape_key") is False,
             "A no-write score requires an actual explicit ordinary refusal")
        before_probe = refused.parent/"NATIVE_BEFORE.json"
        later_probe = refused.parent/"NO_WRITE_AFTER_PREVIEW_REFUSAL.json"
        def host_probe(path):
            response = read(path)["response"]
            need(response["status"] == "success", "Readback of refused transaction failed")
            return json.loads(next(line[6:] for line in response["result"]["result"].splitlines()
                                   if line.startswith("QA021=")))
        original, retained = host_probe(before_probe), host_probe(later_probe)
        need(original == retained and sha256(np.ascontiguousarray(base["points"]).tobytes()).hexdigest() == retained["evaluated"],
             "A native zero-write receipt did not hold the same original coordinates and keys")
        now = base
        reopen = {"no_edit": True, "ordinary_no_write_receipt": pin(refused), "native_readbacks": [pin(before_probe),pin(later_probe)]}
    else:
        result, process = worker(generation/"independent_reopen", blend, "capture",
                                 object_name=reg["object_name"], editable_key=key)
        now = open_arrays(result["native"])
        need(np.array_equal(now["off_points"],base["points"]) and result["keys"]["toggle_restored_exact"],
             "Actual editable layer cannot stop and restore exactly")
        reopen = {"native":result, "process":process}
    metrics = score_arrays(base, now, neutral, reg, mask)
    return put(generation/"SCORED.json", {"case":lane,"receipt":reopen,"score":metrics,"wall_ns":perf_counter_ns()-t0})


def images(lane, generation, scored, renderer, ordinary=None):
    from present066 import pixels, render

    began = perf_counter_ns()
    out = PRIVATE / generation
    out.mkdir(parents=True, exist_ok=False)
    lane_sources = read(PLAN/"PUBLIC_RECEIPT.json")["allowed_two_current_inputs"][lane]
    reg = read(checked(lane_sources["registration"]))
    optics = read(checked(lane_sources["visual"]))
    saved = read(scored)["receipt"]["native"]
    renderer_stamp = pin(renderer)
    before = render(out/"before", checked(lane_sources["asset"]), renderer_stamp, reg, optics)
    after = render(out/"after", checked(saved["source"]), renderer_stamp, reg, optics, saved["native_point_sha"])
    names = ("front","target_angle","portrait","closeup")
    raw_before = before["output"]["images"]
    raw_after = after["output"]["images"]
    for name in names:
        need(raw_before[name]["camera"] == raw_after[name]["camera"],
             "Independent appearance comparison lacks common projection")
    differences = {name:pixels(raw_before[name]["path"], raw_after[name]["path"]) for name in names}
    match = None
    if ordinary is not None:
        match = {phase:{name: pixels(record[name]["path"], ordinary/f"{name}_{phase}.png") for name in names}
                 for phase, record in (("before", raw_before), ("preview", raw_after))}
    return put(out/"RENDER_REPORT.json", {"scored":pin(scored),"shared_optics":pin(lane_sources["visual"]["path"]),
              "before":before,"after":after,"actual_image_change":differences,
              "pixels_matching_ordinary":match,"wall_ns":perf_counter_ns()-began})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="op", required=True)
    sub.add_parser("freeze")
    sub.add_parser("baseline")
    a = sub.add_parser("actual")
    a.add_argument("lane",choices=LANES)
    a.add_argument("name")
    exact = a.add_mutually_exclusive_group(required=True)
    exact.add_argument("--blend",type=Path)
    exact.add_argument("--refused",type=Path)
    a.add_argument("--key",default="Human Eye · Local Lift")
    img = sub.add_parser("images")
    img.add_argument("lane", choices=LANES)
    img.add_argument("generation")
    img.add_argument("scored", type=Path)
    img.add_argument("renderer", type=Path)
    img.add_argument("--ordinary", type=Path)
    opt = cli.parse_args()
    if opt.op == "freeze":
        print(freeze(),flush=True)
    elif opt.op == "baseline":
        print(baseline(),flush=True)
    elif opt.op == "actual":
        print(actual(opt.lane,opt.name,opt.blend,opt.refused,opt.key),flush=True)
    else:
        print(images(opt.lane,opt.generation,opt.scored,opt.renderer,opt.ordinary),flush=True)
