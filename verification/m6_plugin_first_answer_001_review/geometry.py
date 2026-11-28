"""Verify the frozen answers against reopened native triangles, outside the service."""
from decimal import Decimal, localcontext
from fractions import Fraction
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import itertools
import json
import math
from pathlib import Path


def load(path):
    return json.loads(Path(path).read_bytes())


def bounds(points):
    return tuple((min(axis), max(axis)) for axis in zip(*points))


def gap_squared(left, right):
    return sum(max(0, lo - upper, lower - hi) ** 2
               for (lo, hi), (lower, upper) in zip(left, right))


def known_mm(squared):
    with localcontext() as ctx:
        ctx.prec = 90
        metres = (Decimal(squared.numerator) / Decimal(squared.denominator)).sqrt()
        return float(metres), format(metres * 1000, ".3f")


def triangle_oracle(repo):
    path = repo / "verification/m6_bvh_witness_projection_029/oracle.py"
    assert sha256(path.read_bytes()).hexdigest() == "eb64ddf535747c05c3c26589b84a62f689a13de668cbdccfa2fe86e3c1b8a04d"
    spec = spec_from_file_location("exact_review_029", path)
    mod = module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.triangle_distance


def certify_assembly(meshes, focal, claimed, distance):
    # Check the proposed squared minimum. Every competing triangle must either
    # have a strictly larger exact bound or undergo an exact distance test.
    # At zero, one intersection proves that object ties the global minimum.
    factor = math.lcm(*(p.denominator for tris in meshes.values() for tri in tris for v in tri for p in v))
    threshold = claimed * factor ** 2
    boxes = {name: [bounds([tuple(int(c * factor) for c in point) for point in tri])
                            for tri in triangles] for name, triangles in meshes.items()}
    winners, exact, strict, complete_on_zero = [], 0, 0, 0
    for name, triangles in meshes.items():
        if name == focal:
            continue
        hit = False
        for i, left in enumerate(meshes[focal]):
            for j, right in enumerate(triangles):
                if gap_squared(boxes[focal][i], boxes[name][j]) > threshold:
                    strict += 1
                    continue
                value, _, _ = distance(left, right)
                exact += 1
                assert value >= claimed, (focal, name, i, j, value, claimed)
                if value == claimed:
                    hit = True
                    if claimed == 0:
                        break
            if hit and claimed == 0:
                complete_on_zero += 1
                break
        if hit:
            winners.append(name)
    assert winners
    return sorted(winners), dict(exact_tests=exact, strict_bounds=strict, objects_finished_at_zero=complete_on_zero)


def cuboid_box(obj, vertices):
    box = bounds(vertices)
    assert len(vertices) == 8 and set(vertices) == set(itertools.product(*box))
    sides = {}
    for face in obj["triangles"]:
        tri = {vertices[i] for i in face}
        side, = [(axis, h) for axis, interval in enumerate(box) for h in interval
                 if all(p[axis] == h for p in tri)]
        sides.setdefault(side, []).append(tri)
    assert len(sides) == 6
    for (axis, _), (a, b) in sides.items():
        assert len(a | b) == 4
        v, w = a & b
        assert all(v[i] != w[i] for i in range(3) if i != axis)
    return box


def verify_cases(plan, raw, repo):
    exact = triangle_oracle(repo)
    truth_path = raw / "fixtures/recovery_001/TRUTH.json"
    assert sha256(truth_path.read_bytes()).hexdigest() == plan["private_score_fingerprint"]
    truth = {row["case_id"]: row for row in load(truth_path)["cases"]}
    result = {}
    for case in plan["cases"]:
        key = case["case_id"]
        for ref in (case["native"], case["asset"]):
            assert sha256(Path(ref["path"]).read_bytes()).hexdigest() == ref["sha256"]
        snap = load(case["native"]["path"])
        assert snap["frame"] == case["frame"] and snap["scale"] == case["scale"] == 1
        objects = snap["objects"]
        assert all(row["visible"] for row in objects.values())
        pts = {n: [tuple(Fraction(c) for c in v) for v in row["vertices_world"]] for n, row in objects.items()}
        focal = case["target"]
        pending, checks, gaps = [], {}, {}
        if case["family"] == "X":
            ref = {p[:2] for p in pts[focal]}
            a, b, c = ref
            assert (b[0]-a[0])*(c[1]-a[1]) != (b[1]-a[1])*(c[0]-a[0])
            for n, vs in pts.items():
                assert {p[:2] for p in vs} == ref and len({p[2] for p in vs}) == 1
                assert objects[n]["triangles"] == [[0, 1, 2]]
                if n != focal:
                    gaps[n] = (vs[0][2] - pts[focal][0][2]) ** 2
        elif case["family"] == "Y":
            meshes = {n: [tuple(pts[n][i] for i in face) for face in row["triangles"]]
                      for n, row in objects.items()}
            value = Fraction(truth[key]["distance_squared_m"])
            winners, checks = certify_assembly(meshes, focal, value, exact)
        elif key == "C1":
            boxes = {n: cuboid_box(objects[n], vs) for n, vs in pts.items()}
            ordered = sorted(boxes, key=lambda n: boxes[n][0][0])
            assert all(boxes[n][0][1] < boxes[m][0][0] and boxes[n][1:] == boxes[m][1:]
                       for n, m in zip(ordered, ordered[1:]))
            focal = ordered[-1]
            gaps = {n: gap_squared(boxes[focal], box) for n, box in boxes.items() if n != focal}
        else:
            assert key == "C2"
            levels = {}
            for n, vertices in pts.items():
                level, = {x+y for x, y, _ in vertices}
                levels[n] = level
                footprint = {(x-y, z) for x, y, z in pts[focal]}
                assert any({(vertices[i][0]-vertices[i][1], vertices[i][2]) for i in face} == footprint
                           for face in objects[n]["triangles"])
            for n, level in levels.items():
                if n != focal:
                    gaps[n] = (level - levels[focal]) ** 2 / 2
                    if len(objects[n]["triangles"]) + len(objects[focal]["triangles"]) > 4096:
                        pending.append(n)
            assert len(pending) == 1 and gaps[pending[0]] < min(v for n, v in gaps.items() if n not in pending)
        if gaps:
            value = min(v for n, v in gaps.items() if n not in pending)
            winners = sorted(n for n, v in gaps.items() if v == value and n not in pending)
        metres, display = known_mm(value)
        expected = truth[key]
        assert value == Fraction(expected["distance_squared_m"]) and display == expected["display_mm"]
        assert focal == expected["focal"] and winners == sorted(expected["best_known_all"])
        assert sorted(pending) == sorted(expected["unknown_names"])
        result[key] = dict(focal=focal, winners=winners, pending=pending, m=metres, mm=display,
                           objects=sorted(objects), exact_squared_m=str(value), checks=checks,
                           per_object_m={n: known_mm(v)[0] for n, v in gaps.items()})
    return result


if __name__ == "__main__":
    raw = Path("D:/HumanEye/runs/M6-PLUGIN-FIRST-ANSWER-001")
    repo = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe")
    prepared = verify_cases(load(raw / "TRIAL_PLAN_002.json"), raw, repo)
    Path(__file__).with_name("GEOMETRY.json").write_text(
        json.dumps(prepared, ensure_ascii=False, indent=2) + "\n", encoding="utf8", newline="\n")
