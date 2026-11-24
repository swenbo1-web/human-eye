"""Tiny independent exact membership/canonical oracle sanity checks for 037.

These are mathematical examples, not candidate-kernel or budget tests.  The
separate budget owner covers bit limits, credit and accounting.
"""
from fractions import Fraction as Q
import importlib.util
import json
from pathlib import Path
import sys
import time
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("_037_controls_oracle", HERE / "oracle.py")
oracle = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = oracle
spec.loader.exec_module(oracle)


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def project_box(box, axis):
    lo, hi = box
    return (sum(n*(a if n >= 0 else b) for a, b, n in zip(lo, hi, axis)),
            sum(n*(b if n >= 0 else a) for a, b, n in zip(lo, hi, axis)))


def envelope(boxes, axis):
    projected = [project_box(b, axis) for b in boxes]
    return min(x[0] for x in projected), max(x[1] for x in projected)


def gap(left, right):
    return max(left[0]-right[1], right[0]-left[1], Q(0))


def run():
    start, cpu = time.perf_counter(), time.process_time()
    folder = oracle.OUT / "controls_01"
    folder.mkdir(parents=True, exist_ok=False)
    source_refs, solver, prism = oracle.sources()
    axis = (Q(1), Q(1), Q(0))
    left_vertices = [(-2, 2, 0), (-1, 2, 0), (-2, 2, Q(1, 4)),
                     (1, -2, 0), (2, -2, 0), (1, -2, Q(1, 4))]
    left_faces = [(0, 1, 2), (3, 4, 5)]
    right_vertices = [(3, 3, 0), (4, 3, 0), (3, 4, Q(1, 4))]
    right_faces = [(0, 1, 2)]
    children = [((-2, 2, 0), (-1, 2, Q(1, 4))), ((1, -2, 0), (2, -2, Q(1, 4)))]
    parent = ((-2, -2, 0), (2, 2, Q(1, 4)))
    leaf = ((3, 3, 0), (4, 4, Q(1, 4)))
    # Native rows remain distinct even when all three coordinates coincide.
    eq_left = SimpleNamespace(vertices=[(0, 0, 0)]*3, faces=[(0, 1, 2)])
    eq_right = SimpleNamespace(vertices=[(1, 1, 0)]*6, faces=[(0, 1, 2), (3, 4, 5)])
    inputs = {"axis": axis, "left_vertices": left_vertices, "left_faces": left_faces,
        "right_vertices": right_vertices, "right_faces": right_faces, "immediate_child_boxes": children,
        "parent_box": parent, "other_leaf_box": leaf,
        "equality_late_earliest_native_case": {"left_vertices": eq_left.vertices, "left_faces": eq_left.faces,
            "right_vertices": eq_right.vertices, "right_faces": eq_right.faces,
            "hypothetical_visit_order": [[0, 1], [0, 0]], "axis": axis}}
    input_ref = oracle.save(folder / "INPUTS.json", inputs)
    plan = oracle.save(folder / "PLAN.json", {"schema": "m6-037-independent-small-oracle-plan-v1",
        "inputs": input_ref, "source": oracle.artifact(__file__), "oracle_sources": source_refs,
        "candidate_imports": 0, "checks": ["immediate child envelope covers every original member",
            "child interval is a strict subset of parent interval", "exact projected gap never exceeds actual pair distance",
            "strict threshold only", "equality keeps later earliest native face"], "Blender": 0})
    children_interval = envelope(children, axis)
    parent_interval = project_box(parent, axis)
    other_interval = project_box(leaf, axis)
    assert children_interval == (-1, 1) and parent_interval == (-4, 4) and other_interval == (6, 8)
    assert parent_interval[0] < children_interval[0] < children_interval[1] < parent_interval[1]
    projections = [dot(p, axis) for p in left_vertices]
    assert all(children_interval[0] <= v <= children_interval[1] for v in projections)
    for index, face in enumerate(left_faces):
        lo, hi = children[index]
        assert all(all(a <= left_vertices[v][k] <= b for k, (a, b) in enumerate(zip(lo, hi))) for v in face)
    n2 = dot(axis, axis)
    child_gap, parent_gap = gap(children_interval, other_interval), gap(parent_interval, other_interval)
    reference = solver.exhaustive(SimpleNamespace(vertices=left_vertices, faces=left_faces),
                                  SimpleNamespace(vertices=right_vertices, faces=right_faces), use_bounds=False)
    assert child_gap == 5 and parent_gap == 2
    assert child_gap*child_gap/n2 == Q(25, 2) <= reference["distance_squared"] == 17
    incumbent = solver.triangle_distance(tuple(eq_left.vertices[v] for v in eq_left.faces[0]),
                                         tuple(eq_right.vertices[v] for v in eq_right.faces[1]))
    best = incumbent[0]
    assert best == 2 and child_gap*child_gap*best.denominator > n2*best.numerator
    exact_equal = solver.exhaustive(eq_left, eq_right, use_bounds=False)
    equality_gap = gap(project_box(((0, 0, 0), (0, 0, 0)), axis),
                       project_box(((1, 1, 0), (1, 1, 0)), axis))
    lhs = equality_gap*equality_gap*best.denominator
    rhs = n2*best.numerator
    assert lhs == rhs and not lhs > rhs
    assert exact_equal["input_pair"] == (0, 0)
    assert exact_equal["minimizing_input_pairs"] == [(0, 0), (0, 1)]
    assert exact_equal["one_independent_witness"] == ((Q(0), Q(0), Q(0)), (Q(1), Q(1), Q(0)))
    checks = [{"name": "actual_member_coverage", "status": "pass", "members": 6, "projections_exact": projections},
        {"name": "immediate_child_strict_improvement", "status": "pass", "child_interval": children_interval,
            "parent_interval": parent_interval, "other_interval": other_interval, "parent_gap": parent_gap,
            "child_gap": child_gap, "projected_squared_lower": child_gap*child_gap/n2,
            "independent_whole_triangle_minimum_sq": reference["distance_squared"]},
        {"name": "strict_exact_comparison", "status": "pass", "proven_incumbent_sq": best,
            "left": child_gap*child_gap*best.denominator, "right": n2*best.numerator, "may_exclude": True},
        {"name": "equality_cannot_hide_late_earliest_native_face", "status": "pass", "comparison": [lhs, rhs],
            "may_exclude": False, "visited_later_canonical_pair": exact_equal["input_pair"],
            "all_minimum_pairs": exact_equal["minimizing_input_pairs"], "all_original_pair_count": 2}]
    return oracle.save(folder / "RESULT.json", {"schema": "m6-037-independent-small-oracle-v1", "status": "pass",
        "plan": plan, "checks": checks, "wall_s": time.perf_counter()-start, "CPU_s": time.process_time()-cpu,
        "candidate_imports": 0, "Blender": 0, "scope": "mathematical member/bound/canonical sanity; no work-budget or credit qualification"})


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False))
