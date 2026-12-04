"""Retrospective field experiment on the actual 073 stroke. No Blender or asset writes."""
import json
from pathlib import Path

import numpy as np


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EXPRESSION-GUIDED-SKIN-REPAIR-073")
LIVE = ROOT / "ordinary_geometry/live_001/smile/local_geometry"
GEOMETRY = ROOT / "geometry"
OUTPUT = Path(__file__).resolve().parent


def record(path):
    return json.loads(path.read_bytes())


def units(vectors):
    return vectors / np.maximum(1e-15, np.linalg.norm(vectors, axis=1, keepdims=True))


def face_normals(points, faces):
    p = points[faces]
    return units(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]))


def hinges(faces, licensed):
    incidence = {}
    for row in np.flatnonzero(licensed[faces].any(axis=1)):
        face = faces[row]
        for a, b in zip(face, np.roll(face, -1)):
            if licensed[a] or licensed[b]:
                incidence.setdefault(tuple(sorted((int(a), int(b)))), []).append(row)
    pairs = [(edge, rows) for edge, rows in sorted(incidence.items()) if len(rows) == 2]
    return np.array([edge for edge, _ in pairs]), np.array([rows for _, rows in pairs])


def angles(points, faces, pairs):
    first, second = face_normals(points, faces)[pairs].transpose(1, 0, 2)
    return np.rad2deg(np.arctan2(np.linalg.norm(np.cross(first, second), axis=1),
                                 np.einsum("ij,ij->i", first, second)))


def native_masks(points, faces, bound, trial):
    """All 34 positive-brush points passed the two-view test in the original native reply."""
    licensed = np.zeros(len(points), dtype=bool)
    licensed[bound["core_vertices"] + bound["transition_vertices"]] = True
    anchor = np.array(bound["anchor_world"]) * 1000
    edges = np.unique(np.sort(faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1), axis=0)
    boundary = edges[np.logical_xor(licensed[edges[:, 0]], licensed[edges[:, 1]])]
    interior = licensed.copy()
    interior[boundary.ravel()] = False
    # For this small patch verify each interior vertex is within the geodesic brush radius.
    costs = np.full(len(points), np.inf)
    starts = bound["source_vertices"]
    costs[starts] = np.linalg.norm(points[starts] - anchor, axis=1)
    a, b = edges[licensed[edges].all(axis=1)].T
    lengths = np.linalg.norm(points[a] - points[b], axis=1)
    for _ in range(int(licensed.sum())):
        old = costs.copy()
        np.minimum.at(costs, a, old[b] + lengths)
        np.minimum.at(costs, b, old[a] + lengths)
        if np.array_equal(costs, old):
            break
    interior &= costs < bound["radius_mm"]
    assert interior.sum() == trial["eligible_brush_vertices"] == trial["paired_and_eligible_vertices"]
    radius = np.linalg.norm((points - anchor)[:, :2], axis=1)
    movable = interior & (radius < trial["fit"]["radial_ranges_mm"][0])
    assert movable.sum() == trial["fit"]["licensed_aperture_points"]
    return licensed, movable, edges


def distribute(seeds, movable, edges):
    """One implicit diffusion step on displacement with a fixed exterior (unit graph weights)."""
    ids = np.flatnonzero(movable)
    slot = {int(v): i for i, v in enumerate(ids)}
    matrix = np.eye(len(ids))
    for a, b in edges[movable[edges].any(axis=1)]:
        for i, j in ((a, b), (b, a)):
            if i in slot:
                matrix[slot[i], slot[i]] += 1.
                if j in slot:
                    matrix[slot[i], slot[j]] -= 1.
    result = np.zeros_like(seeds)
    result[ids] = np.linalg.solve(matrix, seeds[ids])
    assert result.min() >= -1e-12 and np.array_equal(result[~movable], seeds[~movable])
    return result


def current_only_options(points, faces, axis, seeds, movable, edges, pairs, estimate):
    smooth = distribute(seeds, movable, edges)
    at_equal_dose = smooth * (seeds.sum() / smooth.sum())
    at_equal_peak = smooth * min(seeds.max() / smooth.max(), estimate["total_limit_mm"] / smooth.sum())
    base_angles = angles(points, faces, pairs)
    guarded = None
    tested = []
    for scale in (1., .5, .25, .125, 0.):
        proposed = at_equal_peak * scale
        diffs = angles(points + proposed[:, None] * axis, faces, pairs) - base_angles
        tested.append({"scale": scale, "max_angle_increase_deg": float(diffs.max())})
        if diffs.max() <= 8.:
            guarded = proposed
            break
    return {"original": seeds, "distributed_equal_total": at_equal_dose,
            "distributed_equal_peak": at_equal_peak, "distributed_guarded": guarded}, tested


def scoring(points, faces, axis, mask, edge, pairs, options):
    with np.load(GEOMETRY / "fixture_001/private_score/SCORE_ONLY.npz") as truth:
        target = truth["healthy_world"] * 1000
        bad = truth["nominal_inward_mm"] > 0
        assert np.array_equal(mask, truth["permitted"]) and np.array_equal(faces, truth["faces"])
        chosen = bad[faces].any(axis=1) & truth["unmarked"][faces].all(axis=1)
        core = np.argsort(np.linalg.norm(target - truth["center_world_m"] * 1000, axis=1), kind="stable")[:4]
    tri = faces[chosen]
    p = target[tri]
    area = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1) / 2
    start = (points - target) @ axis
    base_angle = angles(points, faces, pairs)
    gold_angle = angles(target, faces, pairs)

    def rms(values):
        v = values[tri]
        return float(np.sqrt(np.average((v.sum(axis=1)**2 + (v*v).sum(axis=1))/12, weights=area)))

    def area_above(values, threshold):
        # Fraction of each triangle above a threshold for a linear scalar.
        first, middle, last = np.sort(values[tri], axis=1).T
        fraction = np.zeros(len(tri))
        fraction[first >= threshold] = 1
        rising = (first < threshold) & (threshold <= middle)
        fraction[rising] = 1 - (threshold-first[rising])**2 / ((middle-first)[rising]*(last-first)[rising])
        tip = (middle < threshold) & (threshold < last)
        fraction[tip] = (last[tip]-threshold)**2 / ((last-first)[tip]*(last-middle)[tip])
        return float(fraction @ area)

    summary = {"unmarked_faces": int(chosen.sum()), "unmarked_area_mm2": float(area.sum()),
               "base_rms_mm": rms(start), "base_excess_area_mm2": area_above(-start, .15) + area_above(start, .15)}
    for name, field in options.items():
        end = points + field[:, None] * axis
        after = start + field
        final_angle = angles(end, faces, pairs)
        folds = (final_angle > base_angle + 8) & (final_angle > gold_angle + 8)
        fold_rows = []
        for i in np.flatnonzero(folds):
            fold_rows.append({"edge":edge[i].tolist(), "before_deg":float(base_angle[i]), "candidate_deg":float(final_angle[i]),
                              "healthy_deg":float(gold_angle[i]), "endpoints_shift_mm":field[edge[i]].tolist()})
        summary[name] = {"sum_mm":float(field.sum()), "peak_mm":float(field.max()), "points_over_.003":int((field>.003).sum()),
                         "center_mean_inward_mm":float(-after[core].mean()), "rms_mm":rms(after),
                         "rms_gain_mm":rms(start)-rms(after), "excess_area_mm2":area_above(-after,.15)+area_above(after,.15),
                         "new_fold_edges":fold_rows, "max_increase_vs_current_deg":float((final_angle-base_angle).max()),
                         "outside_moved":int(np.count_nonzero(field[~mask])),
                         "previously_healthy_points_over_.003":int(np.count_nonzero((field>.003) & ~bad)),
                         "healthy_max_mm":float(field[mask & ~bad].max(initial=0)),
                         "new_overshoots_over_.15":int(((after>.15) & (start<=.15)).sum()),
                         "inversions":int(((face_normals(end,faces)*face_normals(points,faces)).sum(1)<=0).sum())}
    return summary


def run():
    with np.load(GEOMETRY / "current_native_001/NATIVE.npz") as before, np.load(LIVE / "ACTUAL_NATIVE_PREVIEW.npz") as trial:
        points, faces = before["world_mm"], before["faces"]
        assert np.array_equal(faces, trial["faces"])
        raw = trial["world_mm"] - points
    bound = record(LIVE / "BIND.json")["value"]
    estimate = record(LIVE / "ACTUAL_TRIAL.json")["value"]["surface_estimate"]
    axis = np.array(bound["outward_world"])
    seeds = raw @ axis
    assert np.allclose(raw, seeds[:, None]*axis, rtol=0, atol=1e-10) and seeds.min() >= 0
    permit, movable, edges = native_masks(points, faces, bound, estimate)
    edge, pairs = hinges(faces, permit)
    options, checks = current_only_options(points, faces, axis, seeds, movable, edges, pairs, estimate)
    assert np.all(distribute(np.zeros_like(seeds), movable, edges) == 0)
    result = {"context":"Historical successful numerical inputs and rejected real preview. Candidate fields are computed in memory only.",
              "licensed":int(permit.sum()), "movable_in_aperture":int(movable.sum()), "old_nonzero":int(np.count_nonzero(seeds)),
              "policy":"One graph diffusion step; equal-sum and equal-peak comparisons on the original support. Guard halves until the current-only 8 degree hinge test passes.",
              "degree_guard_trials":checks, "scoring":scoring(points, faces, axis, permit, edge, pairs, options)}
    (OUTPUT / "SURFACE_PROBE.json").write_text(json.dumps(result, indent=2)+"\n", encoding="utf8", newline="\n")
    return result


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False))
