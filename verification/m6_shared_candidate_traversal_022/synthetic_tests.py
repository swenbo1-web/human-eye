"""Independent analytic classifications and failure controls; synthetic only."""
from __future__ import annotations

from fractions import Fraction
import importlib.util
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("_synthetic022_classification", HERE / "classification.py")
C = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(C)


def native(faces=None, polygons=None, *, source="synthetic-current-source", context=None, ids=None):
    faces = np.array([[0, 1, 2], [3, 4, 5]]) if faces is None else np.asarray(faces)
    ids = np.arange(int(faces.max()) + 1) + 10 if ids is None else np.asarray(ids)
    return C.NativeTriangles(faces, ids, np.array([7, 8]) if polygons is None else np.asarray(polygons),
                             source_identity=source,
                             predicate_context=context or {"pose": "analytic", "coordinate_frame": "source-local",
                                                         "unit": "analytic_source_unit", "unit_scale": 1})


def coordinates(second):
    return np.array([[0, 0, 0], [4, 0, 0], [0, 4, 0], *second], dtype=np.float64)


def classify(vertices, identity=None, cache=None):
    return C.PairClassifier(vertices, native() if identity is None else identity, cache=cache).classify(0, 1)


def compare(before, after, **kwargs):
    return C.compare_classifications(before, after, stable_pair_domain_size=kwargs.pop("stable", 1), **kwargs)


def run():
    checks = []
    clear = coordinates([[1, 1, 2], [1, 2, 2], [2, 1, 2]])
    cross = coordinates([[1, 1, -1], [1, 2, 1], [2, 1, 1]])
    empty, crossing = classify(clear), classify(cross)
    assert empty["classification"] == "empty"
    assert crossing["classification"] == "transverse_crossing"
    expected = {("1", "3/2", "0"), ("3/2", "1", "0")}
    assert set(crossing["witness_exact_source_units"]) == expected
    # The hand segment is inside both faces and interior to the z=0 triangle:
    # endpoints (1,3/2,0),(3/2,1,0), midpoint (5/4,5/4,0), x+y=5/2<4.
    checks.append("analytic transverse segment, exact rational witness")

    born = compare({}, {(0, 1): crossing})
    gone = compare({(0, 1): crossing}, {})
    retained = compare({(0, 1): crossing}, {(0, 1): crossing})
    assert born["verdict"] == "fail" and born["counts"]["new_transverse"] == 1
    assert gone["verdict"] == "pass" and gone["counts"]["resolved_transverse"] == 1
    assert retained["verdict"] == "pass" and retained["counts"]["retained_transverse"] == 1
    assert retained["counts"]["new_extra"] == 0
    checks.append("new/resolved/retained, original crossing preserved")

    touching = coordinates([[0, 0, 0], [0, 0, 1], [-1, 0, 1]])
    boundary = classify(touching)
    assert boundary["classification"] == "boundary_contact" and boundary["dimension"] == "point"
    assert boundary["witness_exact_source_units"] == (("0", "0", "0"),)
    assert not boundary["shared_source_vertex_ids"]
    # Two different domains can touch at a coordinate without any shared source ID.
    assert boundary["pair_native_keys"][0][0] != boundary["pair_native_keys"][1][0]
    promoted = compare({(0, 1): boundary}, {(0, 1): crossing})
    assert promoted["counts"]["new_transverse"] == 1 and promoted["counts"]["retained_extra"] == 1
    assert promoted["counts"]["new_extra"] == 0
    coplanar = classify(coordinates([[.25, .25, 0], [1, .25, 0], [.25, 1, 0]]))
    assert coplanar["classification"] == "coplanar_overlap" and coplanar["dimension"] == "area"
    checks.append("cross-domain nonadjacent boundary, coplanar, boundary-to-crossing")

    quad = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], dtype=np.float64)
    qnative = native([[0, 1, 2], [0, 2, 3]], [70, 70])
    adjacent = classify(quad, qnative)
    assert adjacent["classification"] == "legal_shared_simplex"
    assert adjacent["shared_source_vertex_ids"] == (10, 12)
    assert not adjacent["extra_intersection"]
    # Same shared edge, but both interiors lie on the same side: area overlap is extra.
    overlapped = quad.copy()
    overlapped[3] = [.75, .25, 0]
    assert classify(overlapped, qnative)["classification"] == "coplanar_overlap"
    checks.append("homologous shared edge legal, adjacent extra area retained")

    # Candidate P: A(z=0), B(z=2). Candidate Q changes both endpoints to
    # A(z=2), B(z in [-1,1]). Each candidate is empty. Mixing P.A with Q.B
    # creates the explicit crossing above. This fixture detects mixed versions.
    other = cross.copy()
    other[:3, 2] = 2
    assert classify(other)["classification"] == "empty"
    mixed = other.copy()
    mixed[:3] = clear[:3]
    assert classify(mixed)["classification"] == "transverse_crossing"
    assert compare({}, {})["verdict"] == "pass"
    checks.append("both endpoints changed, unrelated candidates must not mix")

    # The second face has identical min/max bounds in both versions. The first
    # version cuts x+y=2.5 inside the small first triangle. The second cuts
    # y=x+.5, which is outside x+y<=2.625 when x>=1.125.
    narrow = cross.copy()
    narrow[:3] = [[1.125, 1.125, 0], [1.5, 1.125, 0], [1.125, 1.5, 0]]
    narrow2 = narrow.copy()
    narrow2[3:] = [[1, 2, -1], [1, 1, 1], [2, 2, 1]]
    assert np.array_equal(narrow[3:].min(0), narrow2[3:].min(0))
    assert np.array_equal(narrow[3:].max(0), narrow2[3:].max(0))
    cache = C.SharedExactCache()
    assert classify(narrow, cache=cache)["classification"] == "transverse_crossing"
    assert classify(narrow2, cache=cache)["classification"] == "empty"
    assert cache.snapshot()["misses"] == 2
    checks.append("same AABB does not imply same actual geometry or cache hit")

    cache = C.SharedExactCache()
    original = classify(cross, cache=cache)
    reordered = native([[5, 4, 3], [2, 0, 1]], [8, 7])
    again = C.PairClassifier(cross, reordered, cache=cache).classify(1, 0)
    assert original == again and cache.snapshot()["hits"] == 1
    permutation = np.array([3, 5, 1, 4, 0, 2])
    inverse = np.argsort(permutation)
    reordered_vertices = native(inverse[np.array([[0, 1, 2], [3, 4, 5]])], [7, 8], ids=np.arange(6)[permutation] + 10)
    assert C.PairClassifier(cross[permutation], reordered_vertices, cache=cache).classify(0, 1) == original
    assert cache.snapshot()["hits"] == 2
    classify(cross, native(source="different-current-source"), cache)
    classify(cross, native(context={"pose": "different", "unit_scale": 2, "coordinate_frame": "other"}), cache)
    classify(cross, native(polygons=[7, 9]), cache)
    assert cache.snapshot()["entries"] == 4 and cache.snapshot()["exact_predicate_calls"] == 4
    again["classification"] = "empty"
    assert classify(cross, cache=cache)["classification"] == "transverse_crossing"
    checks.append("native/geometry/context cache binding, row/winding invariance, no caller mutation")

    alternate = native([[0, 1, 3], [1, 2, 3]], [70, 70])
    alt = classify(quad, alternate)
    assert not (set(qnative.keys) & set(alternate.keys))
    try:
        compare({(0, 1): adjacent}, {(0, 1): alt})
    except ValueError:
        pass
    else:
        raise AssertionError("row equality accepted across native diagonal change")
    unknown = compare({}, {}, stable=0, total_pair_domain_size=1, outside_unknown_count=1)
    assert unknown["verdict"] == "unknown" and unknown["no_new_transverse"] is None
    failed_unknown = compare({}, {(0, 1): crossing}, total_pair_domain_size=2, outside_unknown_count=1)
    assert failed_unknown["verdict"] == "fail" and not failed_unknown["complete_whole_task_scope"]
    checks.append("diagonal-change identity rejected, zero stable scope unknown, positive failure wins")

    degenerate = clear.copy()
    degenerate[3:] = [[1, 1, 1], [2, 2, 2], [3, 3, 3]]
    bad = classify(degenerate)
    assert bad["classification"] == "unknown" and bad["unknown_reason"] == "exact_degenerate_triangle"
    assert compare({(0, 1): crossing}, {(0, 1): bad})["verdict"] == "unknown"
    nonfinite = clear.copy()
    nonfinite[3, 0] = np.nan
    assert classify(nonfinite)["unknown_reason"] == "nonfinite_triangle_geometry"
    duplicate = native([[0, 1, 2], [0, 1, 2]], [7, 7], ids=np.arange(6))
    assert classify(clear, duplicate)["classification"] == "unknown"
    checks.append("degenerate/nonfinite/ambiguous identity cannot certify empty")

    gap = coordinates([[1, 1, 2 ** -40], [1, 2, 2 ** -40], [2, 1, 2 ** -40]])
    assert classify(gap)["classification"] == "empty"
    scaled = classify(cross * 8)
    scaled_witness = {tuple(Fraction(x) for x in point) for point in scaled["witness_exact_source_units"]}
    assert scaled_witness == {tuple(Fraction(x) * 8 for x in point) for point in expected}
    checks.append("strict positive gap empty, scale and exact witness normalization")
    return {"status": "pass", "synthetic_only": True, "fixture_groups": len(checks), "checks": checks}


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, allow_nan=False))
