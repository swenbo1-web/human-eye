"""Compare exact eager and witness-driven endpoint synthesis in a 3D box scene."""

from dataclasses import dataclass
from fractions import Fraction as Q
import heapq
from itertools import combinations, product
import json
from math import isqrt
from statistics import median
import sys
from time import perf_counter


WORLD = ((1, 0, 0), (0, 1, 0), (0, 0, 1))
MARGIN = Q(1, 64)


def dot(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b, strict=True))


def add_scaled(a, b, t):
    return tuple(x + t * v for x, v in zip(a, b, strict=True))


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def cross2(a, b):
    return a[0] * b[1] - a[1] * b[0]


def norm2(a, b):
    return dot(sub(a, b), sub(a, b))


def frame(yaw, tilted=False):
    c, s = (Q(3, 5), Q(4, 5) * yaw) if yaw else (Q(1), Q(0))
    u, v, w = (c, s, Q(0)), (-s, c, Q(0)), (Q(0), Q(0), Q(1))
    return (add_scaled(tuple(Q(5, 13) * x for x in u), w, Q(12, 13)), v,
            add_scaled(tuple(Q(-12, 13) * x for x in u), w, Q(5, 13))) if tilted else (u, v, w)


@dataclass(frozen=True)
class Box:
    center: tuple
    extent: tuple
    axes: tuple = WORLD


def directions(a, b):
    axes = a.axes + b.axes + tuple(cross(u, v) for u in a.axes for v in b.axes)
    return tuple(dict.fromkeys(tuple(Q(x, first) for x in axis)
                               for axis in axes if (first := next((v for v in axis if v), None)) is not None))


def obstacle(a, b):
    planes = []
    for axis in directions(a, b):
        r = sum(h * abs(dot(u, axis)) for box in (a, b) for h, u in zip(box.extent, box.axes, strict=True))
        r += MARGIN * sum(map(abs, axis))
        c = dot(sub(b.center, a.center), axis)
        x, y, _ = axis
        planes.extend(((x, y, r + c), (-x, -y, r - c)))
    return tuple(planes)


def forbidden(planes, point):
    return all(x * point[0] + y * point[1] < bound for x, y, bound in planes)


def possible(planes, rect):
    low_x, low_y, high_x, high_y = rect
    return all(x * (low_x if x >= 0 else high_x) + y * (low_y if y >= 0 else high_y) < bound
               for x, y, bound in planes)


def ring(rect):
    lo_x, lo_y, hi_x, hi_y = rect
    return [(lo_x, lo_y), (hi_x, lo_y), (hi_x, hi_y), (lo_x, hi_y)]


def edges(vertices):
    return [(a, b) for a, b in zip(vertices, vertices[1:] + vertices[:1], strict=True) if a != b]


def clip(planes, rect):
    poly = ring(rect)
    for x, y, bound in planes:
        out = []
        for a, b in edges(poly):
            va, vb = x * a[0] + y * a[1] - bound, x * b[0] + y * b[1] - bound
            if va <= 0:
                out.append(a)
            if va * vb < 0:
                out.append(add_scaled(a, sub(b, a), va / (va - vb)))
        poly = list(dict.fromkeys(out))
        if len(poly) < 3:
            return []
    return poly


def nearest_on_segment(target, a, b):
    direction = sub(b, a)
    t = dot(sub(target, a), direction) / dot(direction, direction)
    return add_scaled(a, direction, min(1, max(0, t)))


def intersection(a, b, c, d):
    u, v = sub(b, a), sub(d, c)
    den = cross2(u, v)
    if den == 0:
        return None  # Collinear-overlap endpoints already occur in the vertex set.
    w = sub(c, a)
    t, s = cross2(w, v) / den, cross2(w, u) / den
    return add_scaled(a, u, t) if 0 <= t <= 1 and 0 <= s <= 1 else None


def clamp(rect, target):
    return tuple(min(rect[i + 2], max(rect[i], target[i])) for i in range(2))


def closest(rect, target, active, stats):
    line_groups = [edges(ring(rect)), *(edges(poly) for _, poly in active)]
    candidates = {clamp(rect, target)}
    for group in line_groups:
        for a, b in group:
            candidates.update((a, nearest_on_segment(target, a, b)))
    for lhs, rhs in combinations(line_groups, 2):
        for (a, b), (c, d) in product(lhs, rhs):
            stats["edge_pair_checks"] += 1
            point = intersection(a, b, c, d)
            if point is not None:
                candidates.add(point)
    for point in sorted(candidates, key=lambda p: (norm2(p, target), p)):
        stats["tested_arrangement_points"] += 1
        if not any(forbidden(planes, point) for planes, _ in active):
            return point
    return None


class Arrangement:
    """Maintain the shortest still-feasible boundary candidate as obstacles are added."""

    def __init__(self, rect, target, stats):
        self.target = target
        self.stats = stats
        self.groups = []
        self.active = []
        self.seen = set()
        self.heap = []
        self.insert(clamp(rect, target))
        self.add((), ring(rect))

    def insert(self, point):
        if point not in self.seen:
            self.seen.add(point)
            heapq.heappush(self.heap, (norm2(point, self.target), point))

    def add(self, planes, polygon):
        group = edges(polygon)
        if not group:
            return
        columns = tuple(zip(*polygon, strict=True))
        bounds = tuple((min(c), max(c)) for c in columns)
        for a, b in group:
            self.insert(a)
            self.insert(nearest_on_segment(self.target, a, b))
        for old, previous in self.groups:
            if any(a_max < b_min or b_max < a_min
                   for (a_min, a_max), (b_min, b_max) in zip(bounds, previous, strict=True)):
                self.stats["disjoint_polygon_pairs"] += 1
                continue
            for (a, b), (c, d) in product(group, old):
                self.stats["edge_pair_checks"] += 1
                point = intersection(a, b, c, d)
                if point is not None:
                    self.insert(point)
        self.groups.append((group, bounds))
        if planes:
            self.active.append(planes)

    def closest(self):
        while self.heap:
            point = self.heap[0][1]
            self.stats["tested_arrangement_points"] += 1
            if not any(forbidden(planes, point) for planes in self.active):
                return point
            heapq.heappop(self.heap)
        return None


def feasible_on_ray(rect, origin, direction, obstacles):
    limit = min((rect[i + 2] - origin[i]) / step if step > 0 else (rect[i] - origin[i]) / step
                for i, step in enumerate(direction) if step)
    intervals = []
    for rows in obstacles:
        low, high = Q(-1), limit + 1
        for a, b, c in rows:
            margin = c - a * origin[0] - b * origin[1]
            slope = a * direction[0] + b * direction[1]
            if slope > 0:
                high = min(high, margin / slope)
            elif slope < 0:
                low = max(low, margin / slope)
            elif margin <= 0:
                break
            if low >= high:
                break
        else:
            intervals.append((low, high))
    t = Q(0)
    for low, high in sorted(intervals):
        if low >= t:
            break
        t = max(t, high)
    return add_scaled(origin, direction, t) if t <= limit else None


def restrict_with_incumbent(rect, target, obstacles, use_rays):
    # The eager and lazy paths both get an identical conservative objective bound.
    corners = ring(rect)
    sample = [clamp(rect, target), *corners,
              *(nearest_on_segment(target, a, b) for a, b in edges(corners))]
    if use_rays:
        sample.extend(feasible_on_ray(rect, sample[0], direction, obstacles)
                      for direction in product((-1, 0, 1), repeat=2) if any(direction))
    acceptable = [p for p in sample if p is not None and not any(forbidden(rows, p) for rows in obstacles)]
    if not acceptable:
        return rect
    best = min(norm2(p, target) for p in acceptable)
    radius = isqrt(best.numerator // best.denominator)
    radius += int(radius * radius < best)
    if radius == 0:
        return rect
    return (max(rect[0], target[0] - radius), max(rect[1], target[1] - radius),
            min(rect[2], target[0] + radius), min(rect[3], target[1] + radius))


def solve(rect, target, obstacles, strategy, *, rebuild=False, use_rays=False):
    started = perf_counter()
    rect = restrict_with_incumbent(rect, target, obstacles, use_rays)
    in_range = [(i, rows) for i, rows in enumerate(obstacles) if possible(rows, rect)]
    stats = {"obstacles_in_objective_box": len(in_range), "polygons_compiled": 0, "passes": 0,
             "obstacle_point_checks": 0, "edge_pair_checks": 0, "tested_arrangement_points": 0,
             "disjoint_polygon_pairs": 0}
    goal = clamp(rect, target)
    for _, rows in in_range:
        stats["obstacle_point_checks"] += 1
        if forbidden(rows, goal):
            break
    else:
        return goal, dict(**stats, witness_chain=[], wall_s=perf_counter() - started)
    active = {}
    arrangement = None if rebuild else Arrangement(rect, target, stats)

    def compile_row(i, rows):
        stats["polygons_compiled"] += 1
        polygon = clip(rows, rect)
        active[i] = (rows, polygon)
        if arrangement is not None:
            arrangement.add(rows, polygon)

    if strategy == "eager":
        for i, rows in in_range:
            compile_row(i, rows)
    witness_chain = []
    while True:
        stats["passes"] += 1
        point = (closest(rect, target, list(active.values()), stats) if rebuild else arrangement.closest())
        violations = []
        if point is not None:
            for i, rows in in_range:
                stats["obstacle_point_checks"] += 1
                if forbidden(rows, point):
                    assert i not in active
                    violations.append((i, rows))
                    if strategy == "one":
                        break
        if not violations:
            return point, dict(**stats, witness_chain=witness_chain, wall_s=perf_counter() - started)
        witness_chain.append([i for i, _ in violations])
        for i, rows in violations:
            compile_row(i, rows)


def vertex_cloud(box):
    return [tuple(box.center[i] + sum(k * h * u[i] for k, h, u in zip(sign, box.extent, box.axes, strict=True))
                  for i in range(3)) for sign in product((-1, 1), repeat=3)]


def independently_allowed(moving, blocks, point):
    # Separate oracle: enumerate all corners and project them instead of using center/radius.
    for block in blocks:
        cloud_a = [add_scaled(a, (*point, 0), 1) for a in vertex_cloud(moving)]
        cloud_b = vertex_cloud(block)
        for axis in directions(moving, block):
            aa, bb = [dot(v, axis) for v in cloud_a], [dot(v, axis) for v in cloud_b]
            pad = MARGIN * sum(map(abs, axis))
            if max(aa) + pad <= min(bb) or max(bb) + pad <= min(aa):
                break
        else:
            return False
    return True


def enters_open_obstacle(planes, start, end):
    low, high = Q(0), Q(1)
    for x, y, bound in planes:
        a = x * start[0] + y * start[1]
        change = x * (end[0] - start[0]) + y * (end[1] - start[1])
        if change == 0:
            if a >= bound:
                return False
            continue
        cut = (bound - a) / change
        if change > 0:
            high = min(high, cut)
        else:
            low = max(low, cut)
    return low < high


def blocked_endpoints(planes, start):
    """Eliminate the reciprocal travel fraction over [1, infinity)."""
    lower, upper, result = [], [], []
    for x, y, bound in planes:
        axis = (x, y)
        slack = bound - dot(axis, start)
        if slack > 0:
            lower.append((axis, slack))
        elif slack < 0:
            upper.append((axis, slack))
            result.append((x, y, bound))
        else:
            result.append((x, y, bound))
    for (a, c_a), (b, c_b) in product(lower, upper):
        axis = tuple(c_a * y - c_b * x for x, y in zip(a, b, strict=True))
        result.append((*axis, dot(axis, start)))
    return tuple(dict.fromkeys(result))


def check_direct_path():
    unit = Box((0, 0, 0), (Q(1, 4),) * 3)
    start = (Q(-2), Q(0))
    target = (Q(2), Q(0))
    rect = tuple(map(Q, (-4, -4, 4, 4)))
    wall = Box((0, 0, 0), (Q(1, 4), Q(9), Q(3)))
    tilted = Box((Q(1), Q(0), Q(1, 7)), (Q(1, 4), Q(1, 5), Q(1, 2)), frame(-1, True))
    samples = [(Q(x, 8), Q(y, 8)) for x, y in product(range(-32, 33, 2), repeat=2)]
    samples.append((-Q(1, 2) - MARGIN, Q(0)))
    checks = 0
    for box in (wall, tilted):
        planes = obstacle(unit, box)
        for origin in (start, (Q(0), Q(0)), (-Q(1, 2) - MARGIN, Q(0))):
            projected = blocked_endpoints(planes, origin)
            for end in samples:
                assert forbidden(projected, end) == enters_open_obstacle(planes, origin, end)
                checks += 1
    original = obstacle(unit, wall)
    assert enters_open_obstacle(original, start, target)
    answer, stats = solve(rect, target, [blocked_endpoints(original, start)], "one")
    assert answer == (-Q(1, 2) - MARGIN, Q(0))
    assert not enters_open_obstacle(original, start, answer)
    return {"independent_segment_queries": checks, "preferred_endpoint": target, "start": start,
            "closest_straight_reachable_endpoint": answer, "routes": stats}


def scenes():
    rotated = Box((0, 0, 0), (Q(1, 4), Q(1, 5), Q(1, 3)), frame(1, True))
    unit = Box((0, 0, 0), (Q(1, 4),) * 3)
    rect = tuple(map(Q, (-4, -4, 4, 4)))
    dense = [Box((Q(i, 2), Q(j, 2), Q(i % 3, 7)), (Q(1, 5), Q(1, 6), Q(1, 4)), frame(1 if j % 2 else -1, j % 2 == 0))
             for i, j in product(range(-5, 6), repeat=2) if (i * i + j * j) >= 5]
    blocker = Box((0, 0, 0), (Q(3, 7), Q(1, 2), Q(1, 2)), frame(-1, True))
    stack = [Box((Q(i, 5), Q(j, 5), Q((i + j) % 2, 5)), (Q(2, 5), Q(1, 2), Q(1, 2)), frame(1 if i % 2 else -1))
             for i, j in product(range(-1, 2), repeat=2)]
    wall = (Q(2), Q(8), Q(4))
    reach = wall[0] + unit.extent[0] + MARGIN
    l, r = Q(13, 128), Q(14, 128)
    narrow = [Box((l - reach, 0, 0), wall), Box((r + reach, 0, 0), wall)]
    covered = [narrow[0], Box((Q(12, 128) + reach, 0, 0), wall)]
    zero_width = [narrow[0], Box((l + reach, 0, 0), wall)]
    h = unit.extent[0] + MARGIN
    crossed = [Box((0, 0, 0), (1 - h, 3 - h, 8)), Box((0, 0, 0), (3 - h, 1 - h, 8))]
    return (
        ("dense_ring_with_central_blocker", rotated, rect, (Q(0), Q(0)), dense + [blocker], None, None),
        ("overlapping_blockers", rotated, rect, (Q(0), Q(0)), stack + dense, None, None),
        ("few_blockers_with_distractors", rotated, tuple(map(Q, (-6, -6, 6, 6))), (Q(0), Q(0)),
         [Box(tuple(2 * x for x in b.center), b.extent, b.axes) for b in dense] + [blocker], None, None),
        ("narrow_positive_margin_slot", unit, rect, (Q(0), Q(0)), narrow, (l, Q(0)), None),
        ("zero_width_at_declared_margin", unit, rect, (Q(0), Q(0)), zero_width, (l, Q(0)), None),
        ("two_blockers_force_diagonal", unit, tuple(map(Q, (-2, -2, 2, 2))), (Q(1, 9), Q(0)),
         crossed, (Q(1), Q(-1)), None),
        ("fully_covered_domain", unit, tuple(map(Q, (-1, -1, 1, 1))), (Q(0), Q(0)), covered, "infeasible", None),
        ("endpoint_valid_path_blocked", unit, rect, (Q(2), Q(0)), [Box((0, 0, 0), (Q(1, 4), Q(9), Q(3)))],
         (Q(2), Q(0)), (Q(-2), Q(0))),
    )


def main(rebuild, use_rays):
    results = {}
    modes = ("eager", "one", "all")
    for name, moving, rect, target, blocks, expected, start in scenes():
        before = perf_counter()
        planes = [obstacle(moving, b) for b in blocks]
        common_prep = perf_counter() - before
        rounds = 1 if rebuild else 3
        findings = {mode: [] for mode in modes}
        order = [modes[i:] + modes[:i] for i in range(rounds)]
        for cycle in order:
            for mode in cycle:
                findings[mode].append(solve(rect, target, planes, mode, rebuild=rebuild, use_rays=use_rays))
        answer = findings["eager"][0][0]
        assert all(point == answer for entries in findings.values() for point, _ in entries), name
        if answer is not None:
            assert independently_allowed(moving, blocks, answer), name
        if expected is not None:
            assert answer == (None if expected == "infeasible" else expected), name
        if start is not None:
            assert independently_allowed(moving, blocks, start) and any(
                enters_open_obstacle(rows, start, answer) for rows in planes)
        routes = {}
        for mode, entries in findings.items():
            walls = [s["wall_s"] for _, s in entries]
            summary = {k: v for k, v in entries[0][1].items() if k != "wall_s"}
            assert all(summary == {k: v for k, v in stats.items() if k != "wall_s"} for _, stats in entries)
            routes[mode] = dict(**summary, trial_wall_s=walls, median_wall_s=median(walls))
        results[name] = {"obstacle_count": len(blocks), "answer": answer,
                         "min_squared_target_error": None if answer is None else norm2(answer, target),
                         "common_slab_preparation_s": common_prep,
                         "analytic_expected_checked": expected is not None,
                         "direct_segment_blocked": True if start is not None else None,
                         "execution_order": order, "routes": routes}
    print(json.dumps({"scope": "Synthetic exact rational 3D fixed-orientation boxes with 2D translations.",
                      "arrangement": "rebuild per pass" if rebuild else "incremental",
                      "shared_ray_incumbent": use_rays,
                      "projection_margin": MARGIN, "scenes": results,
                      "straight_line_extension": check_direct_path()}, default=str, indent=2))


if __name__ == "__main__":
    main("--rebuild" in sys.argv[1:], "--corner-incumbent" not in sys.argv[1:])
