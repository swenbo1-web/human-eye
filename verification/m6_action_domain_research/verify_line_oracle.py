"""Independently enumerate original half-plane boundary lines for the small optima."""

from fractions import Fraction as Q
import importlib.util
from itertools import combinations
import json
from math import isqrt
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("action_domain_probe", HERE / "probe.py")
module = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = module
SPEC.loader.exec_module(module)


def line_oracle(rect, target, obstacles, feasible_answer):
    if feasible_answer is not None:
        upper = sum((a - b) ** 2 for a, b in zip(feasible_answer, target, strict=True))
        radius = isqrt(upper.numerator // upper.denominator)
        radius += int(radius ** 2 < upper)
        rect = (max(rect[0], target[0] - radius), max(rect[1], target[1] - radius),
                min(rect[2], target[0] + radius), min(rect[3], target[1] + radius))
    else:
        upper = None
    # This construction uses original full lines, without producing polygons or their segments.
    lines = [(1, 0, rect[0]), (1, 0, rect[2]), (0, 1, rect[1]), (0, 1, rect[3])]
    for obstacle in obstacles:
        if all(min(a * x + b * y for x in (rect[0], rect[2]) for y in (rect[1], rect[3])) < c
               for a, b, c in obstacle):
            lines.extend((a, b, c) for a, b, c in obstacle if a or b)
    lines = sorted({tuple(Q(number) / (a or b) for number in (a, b, c)) for a, b, c in lines})
    near = [line for line in lines if upper is None or
            (line[0] * target[0] + line[1] * target[1] - line[2]) ** 2 <= upper * (line[0] ** 2 + line[1] ** 2)]
    points = {target}
    for a, b, c in near:
        offset = (c - a * target[0] - b * target[1]) / (a * a + b * b)
        points.add((target[0] + a * offset, target[1] + b * offset))
    for (a, b, c), (d, e, f) in combinations(near, 2):
        det = a * e - b * d
        if det:
            points.add(((c * e - b * f) / det, (a * f - c * d) / det))
    scores = []
    for x, y in points:
        if rect[0] <= x <= rect[2] and rect[1] <= y <= rect[3] and all(
            any(a * x + b * y >= c for a, b, c in rows) for rows in obstacles
        ):
            scores.append(((x - target[0]) ** 2 + (y - target[1]) ** 2, (x, y)))
    return min(scores)[1] if scores else None, len(near), len(points)


def main():
    results = json.loads((HERE / "RESULTS.json").read_bytes())
    checked = {}
    for name, moving, rect, target, boxes, _, _ in module.scenes():
        if name in {"dense_ring_with_central_blocker", "overlapping_blockers"}:
            continue
        record = results["scenes"][name]["answer"]
        reported = tuple(map(Q, record)) if record is not None else None
        answer, lines, points = line_oracle(rect, target, [module.obstacle(moving, b) for b in boxes], reported)
        assert reported == answer, (name, reported, answer)
        checked[name] = {"answer": answer, "boundary_lines": lines, "trial_points": points}
    print(json.dumps(checked, default=str, indent=2))


if __name__ == "__main__":
    main()
