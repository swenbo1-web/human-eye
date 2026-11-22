"""Read frozen 021 arrays and measure affine candidate-family separation coverage."""

from collections import Counter
import hashlib
from itertools import product
import json
from pathlib import Path
import sys

import numpy as np


POSES = ("arms_up", "reach_forward")
CONDITIONS = ("original", "historical", "smooth")


def read(path):
    return json.loads(Path(path).read_bytes())


def checked(ref):
    path = Path(ref["path"])
    raw = path.read_bytes()
    assert len(raw) == ref["bytes"]
    assert hashlib.sha256(raw).hexdigest() == ref["sha256"], path
    return path


def arrays(ref):
    with np.load(checked(ref), allow_pickle=False) as a:
        return {key: a[key] for key in a.files}


def triangle_keys(data):
    return [(int(p), *sorted(map(int, tri))) for p, tri in
            zip(data["triangle_polygon_ids"], data["faces"], strict=True)]


def broad(lower, upper, changed):
    """All closed-box pairs with a changed endpoint, without a spatial tree."""
    pairs = []
    ids = np.arange(len(lower))
    for start in range(0, len(lower), 128):
        block = slice(start, start + 128)
        hits = ((lower[block, None, :] <= upper[None, :, :]).all(axis=2) &
                (lower[None, :, :] <= upper[block, None, :]).all(axis=2) &
                (ids[block, None] < ids[None, :]) &
                (changed[block, None] | changed[None, :]))
        selected = np.argwhere(hits)
        selected[:, 0] += start
        pairs.append(selected)
    return np.concatenate(pairs)


def projection(coords, directions):
    # Inputs are exact finite binary32 points and integer axes with |a| <= 16384.
    # The three products are exact binary64. Two rounded sums have error < 8uM.
    products = coords.astype(np.float64)[:, :, None, :, :] * directions[None, :, :, None, :]
    middle = (products[..., 0] + products[..., 1]) + products[..., 2]
    radius = np.ldexp(np.max(np.abs(products), axis=-1), -50)
    return (np.nextafter(middle - radius, -np.inf), np.nextafter(middle + radius, np.inf))


def directed_gaps(first, second, directions):
    lower_a, upper_a = projection(first, directions)
    lower_b, upper_b = projection(second, directions)
    ab = np.nextafter(lower_b.min(axis=3) - upper_a.max(axis=3), -np.inf)
    ba = np.nextafter(lower_a.min(axis=3) - upper_b.max(axis=3), -np.inf)
    return np.stack((ab, ba), axis=-1).reshape(*ab.shape[:2], -1)


def rest_axes(first, second):
    edge_a = (np.roll(first, -1, axis=1) - first).astype(np.float64)
    edge_b = (np.roll(second, -1, axis=1) - second).astype(np.float64)
    face_axes = np.stack((np.cross(edge_a[:, 0], edge_a[:, 1]),
                          np.cross(edge_b[:, 0], edge_b[:, 1])), axis=1)
    cross_axes = np.cross(edge_a[:, :, None, :], edge_b[:, None, :, :]).reshape(-1, 9, 3)
    axes = np.concatenate((face_axes, cross_axes), axis=1)
    scale = np.max(np.abs(axes), axis=2, keepdims=True)
    normalized = np.divide(axes, scale, out=np.zeros_like(axes), where=scale > 0)
    return np.rint(normalized * 16384).astype(np.int16)


def direction_bank():
    return np.array([v for v in product((-1, 0, 1), repeat=3)
                     if sum(bool(x) for x in v) >= 2 and next(x for x in v if x) > 0], dtype=np.int16)


def bank_triangle_projections(coords, faces, axes):
    _, rows, inverse = np.unique(faces.ravel(), return_index=True, return_inverse=True)
    unique = coords.reshape(len(coords), -1, 3)[:, rows, None, :]
    directions = np.broadcast_to(axes, (len(rows), *axes.shape))
    lower, upper = (p[..., 0] for p in projection(unique, directions))
    slots = inverse.reshape(faces.shape)
    return lower[:, slots].min(axis=2), upper[:, slots].max(axis=2), len(rows)


def bank_gaps(lower, upper, a, b):
    ab = np.nextafter(lower[:, b] - upper[:, a], -np.inf)
    ba = np.nextafter(lower[:, a] - upper[:, b], -np.inf)
    return np.stack((ab, ba), axis=-1).reshape(*ab.shape[:2], -1)


def exact_integer_coordinates(coords):
    # Pick a common dyadic denominator, then prove the int64 dot sum cannot overflow.
    exponent = max(float(x).as_integer_ratio()[1].bit_length() - 1 for x in np.unique(coords))
    scaled = np.ldexp(coords.astype(np.float64), exponent)
    assert np.max(np.abs(scaled)) < (1 << 46)
    assert np.array_equal(scaled, np.trunc(scaled))
    return scaled.astype(np.int64)


def exact_direction_signs(first, second, directions):
    dots_a = (first[:, :, None, :, :] * directions[None, :, :, None, :]).sum(axis=-1)
    dots_b = (second[:, :, None, :, :] * directions[None, :, :, None, :]).sum(axis=-1)
    ab = dots_a.max(axis=3) < dots_b.min(axis=3)
    ba = dots_b.max(axis=3) < dots_a.min(axis=3)
    return np.stack((ab, ba), axis=-1).reshape(*ab.shape[:2], -1)


def crossing_control():
    tri = np.array([[0, 0, 0], [0, 1, 0], [0, 0, 1]], dtype=np.float32)
    offset = np.array([2, 0, 0], dtype=np.float32)
    a = np.stack((tri, tri + offset))[:, None]
    b = a[::-1].copy()
    gaps = directed_gaps(a, b, np.array([[[1, 0, 0]]], dtype=np.int16))
    assert (gaps.max(axis=2) > 0).all()
    assert not (gaps.min(axis=0) > 0).any()
    assert np.array_equal(a.mean(axis=0), b.mean(axis=0))
    separated = directed_gaps(a[:1], b[:1], np.array([[[1, 0, 0]]], dtype=np.int16))
    assert separated.max() > 0
    touching = directed_gaps(a[:1], a[:1], np.array([[[1, 0, 0]]], dtype=np.int16))
    assert touching.max() <= 0


def contact_exclusions(coords, pairs, faces, rows, archived_intersections):
    """Count certificates and cross-check every reported nonempty endpoint pair."""
    lower, upper = coords.min(axis=2), coords.max(axis=2)
    axes_bank = direction_bank()
    bank_lower, bank_upper, vertices = bank_triangle_projections(coords, faces, axes_bank)
    integer = exact_integer_coordinates(coords)
    measured = Counter()
    measured["fixed_directions"] = len(axes_bank)
    measured["unique_vertices_for_projection_table"] = vertices
    measured["fixed_direction_vertex_projections_per_pair"] = len(coords) * len(pairs) * 6 * len(axes_bank)
    measured["fixed_direction_vertex_projections_reused"] = len(coords) * vertices * len(axes_bank)
    for offset in range(0, len(pairs), 1024):
        a, b = pairs[offset:offset + 1024].T
        current_overlap = ((lower[:, a] <= upper[:, b]).all(axis=2) &
                           (lower[:, b] <= upper[:, a]).all(axis=2))
        shared = (faces[a, :, None] == faces[b, None, :]).any(axis=(1, 2))
        measured["pairs_sharing_vertex"] += int(shared.sum())
        axes = rest_axes(coords[0, a], coords[0, b])
        bank_axes = np.broadcast_to(axes_bank, (len(a), *axes_bank.shape))
        gaps = directed_gaps(coords[:, a], coords[:, b], axes)
        bank = bank_gaps(bank_lower, bank_upper, a, b)
        direct_bank = directed_gaps(coords[:, a], coords[:, b], bank_axes)
        assert np.array_equal(bank, direct_bank)
        assert not ((gaps > 0) & ~exact_direction_signs(integer[:, a], integer[:, b], axes)).any()
        assert not ((bank > 0) & ~exact_direction_signs(integer[:, a], integer[:, b], bank_axes)).any()
        measured["exact_projection_direction_checks"] += gaps.size + bank.size
        chosen = gaps[0].argmax(axis=1)
        cached = np.take_along_axis(gaps, np.broadcast_to(chosen[None, :, None], gaps.shape[:2] + (1,)), axis=2)[..., 0]
        family = (gaps.min(axis=0) > 0).any(axis=1)
        family_cached = (cached > 0).all(axis=0)
        family_bank = (bank.min(axis=0) > 0).any(axis=1)
        measured["family_swept_aabb_pairs"] += len(a)
        measured["family_certified_baseline_axis"] += int(family_cached.sum())
        measured["family_certified_any_baseline_axis"] += int(family.sum())
        measured["family_certified_fixed_directions"] += int(family_bank.sum())
        measured["family_certified_union"] += int((family | family_bank).sum())
        for i, name in enumerate(CONDITIONS):
            actual = np.array([tuple(sorted((int(rows[x]), int(rows[y])))) in archived_intersections[i]
                               for x, y in zip(a, b, strict=True)])
            single = cached[i] > 0
            any_axis = (gaps[i] > 0).any(axis=1)
            assert not np.any((any_axis | single | family_bank | family) & actual), name
            measured[f"{name}_cross_checked_archived_intersections"] += int(actual.sum())
            measured[f"{name}_endpoint_aabb_pairs"] += int(current_overlap[i].sum())
            measured[f"{name}_endpoint_certified_cached_axis"] += int((current_overlap[i] & single).sum())
            measured[f"{name}_endpoint_certified_with_family_proof"] += int((current_overlap[i] & (family | family_bank)).sum())
    return dict(measured)


def potential_edit_range(rest, poses, regions, metrics):
    """Bound each existing edge statistic if only the declared vertices may move."""
    edges = rest["edges"]
    result = {}
    support = regions["allowed_weights"]
    for name in ("historical_armpit", "shoulder_top", "collar"):
        rows = np.array(metrics[name]["scored_edge_rows"])
        region_edges = edges[rows]
        free = support[region_edges].any(axis=1)
        lengths = np.linalg.norm(np.diff(rest["vertices"][region_edges], axis=1)[:, 0], axis=1)
        ratios = np.linalg.norm(np.diff(poses[0]["vertices"][region_edges], axis=1)[:, 0], axis=1) / lengths
        assert np.allclose(ratios, metrics[name]["length_ratios_same_row_order"], rtol=0, atol=1e-10)
        assert np.array_equal(poses[0]["vertices"][~support], poses[2]["vertices"][~support])
        lower = np.where(free, 0, ratios)
        result[name] = {"total_edges": len(rows), "potentially_changed_edges": int(free.sum()),
                        "original_p95": np.percentile(ratios, 95), "support_only_p95_floor": np.percentile(lower, 95),
                        "original_max": ratios.max(), "support_only_max_floor": lower.max()}
    return result


def main(archive):
    crossing_control()
    private = archive / "private"
    plan = read(private / "PLAN.json")
    rest = arrays(plan["baseline_snapshot"])
    region = arrays(plan["regions"])
    guards = read(checked(plan["evaluation_registration"]))
    rows = np.array(guards["intersection_groups"]["outer_sleeve"])
    execution = read(private / "EXECUTED.json")
    evaluation = read(private / "EVALUATION.json")["conditions"]
    refs = [read(checked(execution["conditions"][name]["independent_evaluation"])) for name in CONDITIONS]
    result = {}
    base_keys = triangle_keys(rest)
    for pose in POSES:
        states = [arrays(next(p["arrays"] for p in receipt["poses"] if p["pose"] == pose)) for receipt in refs]
        live_keys = [Counter(triangle_keys(state)) for state in states]
        stable = np.array([i for i in rows if all(counts[base_keys[i]] == 1 for counts in live_keys)])
        faces = rest["faces"][stable]
        assert all(np.array_equal(state["source_ids"], rest["source_ids"]) for state in states)
        coords = np.stack([state["vertices_local"][faces] for state in states])
        assert coords.dtype == np.float32 and np.isfinite(coords).all()
        changed = (coords[1:] != coords[0]).any(axis=(0, 2, 3))
        pairs = broad(coords.min(axis=(0, 2)), coords.max(axis=(0, 2)), changed)
        intersections = [set(tuple(p["triangle_rows"]) for p in evaluation[name][pose]["intersection_domains"]
                             ["outer_sleeve__outer_sleeve"]["intersections"]) for name in CONDITIONS]
        result[pose] = {"archived_triangles_in_domain": len(rows), "stable_triangles": len(stable),
                        "triangles_moving_in_either_candidate": int(changed.sum()),
                        "separation": contact_exclusions(coords, pairs, faces, stable, intersections),
                        "edit_range": potential_edit_range(rest, states, region, evaluation["original"][pose]["edge_regions"])}
    print(json.dumps({"archive": "M6-FINCH-SKIN-ATTRIBUTION-021 at f8197111",
                      "scope": "Outer sleeve stable triangle domain; analytical affine interpolation of archived endpoints only.",
                      "opposite_side_swap_and_touching_controls_passed": True,
                      "poses": result}, indent=2, allow_nan=False))


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(strict=True))
