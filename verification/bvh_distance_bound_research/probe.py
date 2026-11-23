"""Offline comparison using Human Eye's actual exact surface-distance narrow phase."""

from fractions import Fraction
from hashlib import sha256
import heapq
import itertools
import json
from pathlib import Path
import random
from statistics import median
import subprocess
import sys
from time import perf_counter
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from human_eye_plugin import surface_proximity as engine


ROUTES = ("A", "R", "F", "D", "G", "T", "TG")
FRAME_AXES = (((1, 1, 0), (1, -1, 0), 2),
              ((1, 0, 1), (1, 0, -1), 1),
              ((0, 1, 1), (0, 1, -1), 0))


def interval_gap(a, b):
    return max(a[0] - b[1], b[0] - a[1], 0)


def project(point, direction):
    return sum(p * d for p, d in zip(point, direction, strict=True))


def choose_frame(prepared, force):
    rows = []
    for mesh in prepared:
        indices = [i * (len(mesh) - 1) // 15 for i in range(16)]
        rows.extend((mesh[i] for i in indices))
    points = [point for row in rows for point in row[0]]
    world = min(max(p[k] for p in points) - min(p[k] for p in points) for k in range(3))

    def thickness(frame):
        ranges = [tuple(project(p, d) for p in points) for d in frame[:2]]
        return min(max(values) - min(values) for values in ranges)

    frame = min(FRAME_AXES, key=thickness)
    return frame if force or thickness(frame) ** 2 * 2 < world ** 2 else None


def extra_bounds(prepared, roots, frame, budget):
    tables = []
    for triangles, root in zip(prepared, roots, strict=True):
        values = {}

        def walk(node):
            budget.tick("diagonal_bounds_built")
            if node[3] is None:
                a, b = walk(node[4]), walk(node[5])
                bounds = tuple((min(x[0], y[0]), max(x[1], y[1])) for x, y in zip(a, b, strict=True))
            else:
                points = [v for i in node[3] for v in triangles[i][0]]
                axes = [tuple(project(v, d) for v in points) for d in frame[:2]]
                budget.tick("diagonal_vertex_projections", len(points) * 2)
                bounds = tuple((min(values), max(values)) for values in axes)
            values[id(node)] = bounds
            return bounds

        walk(root)
        tables.append(values)
    return tables


def search(prepared, roots, budget, route):
    """Keep engine leaf work/order; vary only bound reuse and node scheduling."""
    frame = choose_frame(prepared, force=route == "D") if route in ("D", "G", "TG", "OG") else None
    span = max(max(a, b) - min(c, d) for a, b, c, d in
               zip(roots[0][1], roots[1][1], roots[0][0], roots[1][0], strict=True))
    shift = max(0, span.bit_length() - (engine.MAX_BITS - 1))
    tables = extra_bounds(prepared, roots, frame, budget) if frame else None
    frontier = route != "R"
    tie_order = route in ("O", "OG", "T", "TG")
    tie_pruning = route in ("T", "TG")
    native_min = {}
    if tie_order:
        def first_face(node):
            budget.tick("native_min_nodes")
            value = (min(node[3]) if node[3] is not None else min(first_face(node[4]), first_face(node[5])))
            native_min[id(node)] = value
            return value

        for root in roots:
            first_face(root)
    queue = []
    serial = mass = 0
    best = best_pair = None
    limit = diagonal_limit = None

    def oblique_numerator(left, right):
        budget.tick("diagonal_node_tests")
        a, b = tables[0][id(left)], tables[1][id(right)]
        g0, g1 = (interval_gap(x, y) for x, y in zip(a, b, strict=True))
        k = frame[2]
        g2 = interval_gap((left[0][k], left[1][k]), (right[0][k], right[1][k]))
        return g0*g0 + g1*g1 + 2*g2*g2

    def tie_cannot_win(key, pair):
        return tie_pruning and pair > best_pair and ((key << (2*shift))*best[1] == best[0])

    def push(left, right):
        nonlocal serial, mass
        key = engine._queue_distance(left, right, shift, budget)
        first_pair = (native_min[id(left)], native_min[id(right)]) if tie_order else (0, 0)
        pairs = left[2] * right[2] if frontier else 0
        if frontier and limit is not None and (key > limit or tie_cannot_win(key, first_pair)):
            budget.tick("enqueue_bound_prunes" if key > limit else "tie_node_prunes")
            budget.counts["subtree_pruned_pairs"] += pairs
            return
        budget.tick("queue_pushes")
        heapq.heappush(queue, (key, first_pair, serial, left, right))
        serial += 1
        mass += pairs

    push(*roots)
    while queue:
        if frontier and limit is not None and (queue[0][0] > limit or tie_cannot_win(*queue[0][:2])):
            budget.tick("frontier_tail_closed")
            budget.counts["subtree_pruned_pairs"] += mass
            break
        budget.tick("node_pair_visits")
        key, first_pair, _, left, right = heapq.heappop(queue)
        if frontier:
            mass -= left[2] * right[2]
        if best is not None:
            pruned = key > limit
            if not pruned and shift:
                budget.tick("aabb_bound_tests")
                pruned = engine._aabb_exceeds_best(zip(left[0], left[1]), zip(right[0], right[1]), best)
            if pruned:
                budget.counts["subtree_pruned_pairs"] += left[2] * right[2]
                continue
            if tables is not None:
                numerator = oblique_numerator(left, right)
                if numerator > diagonal_limit or (tie_pruning and first_pair > best_pair and
                                                  numerator*best[1] == 2*best[0]):
                    budget.tick("diagonal_node_prunes" if numerator > diagonal_limit else "tie_diagonal_prunes")
                    budget.counts["subtree_pruned_pairs"] += left[2] * right[2]
                    continue
        if left[3] is not None and right[3] is not None:
            for i, j in itertools.product(left[3], right[3]):
                budget.tick("leaf_pair_visits")
                budget.counts["triangle_pairs"] += 1
                a, b = prepared[0][i], prepared[1][j]
                planes = None
                if best is not None:
                    budget.tick("aabb_bound_tests")
                    if engine._aabb_exceeds_best(a[4], b[4], best):
                        budget.counts["aabb_pruned_pairs"] += 1
                        continue
                    pruned, planes = engine._triangle_plane_bounds(a, b, best, budget)
                    if pruned:
                        budget.counts["plane_pruned_pairs"] += 1
                        continue
                pair = (i, j)
                candidate = engine._nearest_pair(a, b, None if best_pair is None or pair < best_pair else best,
                                                 budget, planes)
                delta = -1 if best is None else candidate[0]*best[1] - best[0]*candidate[1]
                if delta < 0 or delta == 0 and pair < best_pair:
                    best, best_pair = candidate, pair
                    limit = (best[0] // best[1]) >> (2 * shift)
                    diagonal_limit = (2 * best[0]) // best[1] if tables is not None else None
        elif right[3] is not None or left[3] is None and left[2] >= right[2]:
            push(left[4], right)
            push(left[5], right)
        else:
            push(left, right[4])
            push(left, right[5])
    return best, frame, best_pair


def sheet(size, normal_offset, profile, rotated=True, shift=0):
    vertices = []
    for i, j in itertools.product(range(size + 1), repeat=2):
        w = normal_offset + profile(i, j)
        x, y = (4*i + w, 4*i - w) if rotated else (4*i, w)
        vertices.append((x + shift, y + shift, 4*j + shift))
    faces = []
    for i, j in itertools.product(range(size), repeat=2):
        p = i * (size + 1) + j
        q = p + size + 1
        faces.extend(((p, q, q+1), (p, q+1, p+1)))
    return SimpleNamespace(vertices=vertices, faces=faces)


def verify_file(item):
    path = Path(item["path"])
    contents = path.read_bytes()
    assert len(contents) == item["bytes"] and sha256(contents).hexdigest() == item["sha256"]
    return path


def read(path):
    return json.loads(path.read_bytes())


def archive_meshes(directory):
    private = directory / "private"
    plan = read(private / "PLAN.json")
    execution = read(private / "EXECUTED.json")
    receipt = read(verify_file(execution["conditions"]["original"]["independent_evaluation"]))
    reg = read(verify_file(plan["evaluation_registration"]))
    with np.load(verify_file(plan["baseline_snapshot"]), allow_pickle=False) as rest:
        native = [(int(p), *sorted(map(int, f))) for p, f in
                  zip(rest["triangle_polygon_ids"], rest["faces"], strict=True)]
    pose = next(p for p in receipt["poses"] if p["pose"] == "arms_up")
    with np.load(verify_file(pose["arrays"]), allow_pickle=False) as packet:
        vertices, poses = packet["vertices"], packet["faces"]
        actual = {(int(p), *sorted(map(int, f))): tuple(map(int, f))
                  for p, f in zip(packet["triangle_polygon_ids"], poses, strict=True)}
        meshes = []
        for label in ("outer_sleeve", "inner_sleeve"):
            kept = [actual[native[i]] for i in reg["intersection_groups"][label] if native[i] in actual]
            indices = range(0, len(kept), max(1, len(kept) // 144))
            meshes.append(SimpleNamespace(vertices=vertices, faces=[kept[i] for i in indices][:144]))
    return meshes


def workloads(archive):
    zero = lambda i, j: 0
    wave = lambda i, j: (abs(i - 5) + abs(j - 5)) // 2
    yield "oblique_variable_gap", sheet(10, 0, zero), sheet(10, 1, wave), Fraction(2)
    yield "axis_aligned_gap_control", sheet(10, 0, zero, False), sheet(10, 1, wave, False), Fraction(1)
    yield "equal_distance_many_ties", sheet(6, 0, zero), sheet(6, 1, zero), Fraction(2)
    yield "large_origin_equal_ties", sheet(6, 0, zero, shift=2**45), sheet(6, 1, zero, shift=2**45), Fraction(2)
    yield "zero_contact_control", sheet(5, 0, zero), sheet(5, 0, zero), Fraction(0)
    a, b = archive_meshes(archive)
    yield "real_finch_sleeve_sample", a, b, None
    root = Path(__file__).resolve().parents[2]
    name = "verification/m3_pair_scalability_001/entry/run_01/ACTUAL_SNAPSHOT.json"
    raw = subprocess.check_output(["git", "-C", str(root), "cat-file", "blob", "743a484f:" + name])
    assert sha256(raw).hexdigest() == "29dfdccd839170b70ec03339925323d433b5e4221d1caac6649b2060fefa453c"
    by_name = {row["name"]: SimpleNamespace(vertices=row["vertices_world"], faces=row["triangles"])
               for row in json.loads(raw)["objects"]}
    yield "captured_target_peer", by_name["Target"], by_name["Peer_000"], None
    yield "captured_target_competing", by_name["Target"], by_name["Competing_001"], None


def canonical_pair(prepared, squared_local):
    """Separate native-ID oracle. Visit lexicographic pairs until proven equality."""
    budget = engine._Work(lambda _: None, None)
    expected = squared_local.numerator, squared_local.denominator
    for i, left in enumerate(prepared[0]):
        for j, right in enumerate(prepared[1]):
            if engine._aabb_exceeds_best(left[4], right[4], expected):
                continue
            result = engine._nearest_pair(left, right, None, budget)
            assert Fraction(result[0], result[1]) >= squared_local
            if Fraction(result[0], result[1]) == squared_local:
                return i, j
    raise AssertionError("Winning native pair missing")


def verify_shifted_keys():
    # Compare the queue-only reduction with exact rational thresholds, including ties.
    count = 0
    for shift, gap, denominator in itertools.product(range(0, 8), range(0, 259, 3), (1, 2, 7)):
        key = (gap >> shift) ** 2 + ((gap + 1) >> shift) ** 2
        exact = gap**2 + (gap + 1)**2
        for numerator in (0, exact * denominator, max(0, exact * denominator - 1), exact * denominator + 1):
            if key > (numerator // denominator) >> (2 * shift):
                assert Fraction(numerator, denominator) < exact
            count += 1
    return count


def verify_small_oracle():
    rng = random.Random(20261123)
    zero_distance = 0
    multi_pair_ties = 0
    counts = {"all_routes": 0}
    for case in range(96):
        meshes = []
        for side, size in ((0, 5), (1, 6)):
            shift = 2**46 if case % 3 == 0 else 0
            separation = side * (8 if case % 2 else 0)
            points = [tuple(rng.randrange(-3, 4) + shift + (separation if k == 0 else 0) for k in range(3))
                      for _ in range(size * 3)]
            faces = [tuple(range(i*3, i*3+3)) for i in range(size)]
            if case % 4 == 0:
                faces[1] = faces[0]
            if case % 5 == 0:
                faces[2] = (faces[2][0], faces[2][0], faces[2][0])
            rng.shuffle(faces)
            meshes.append(SimpleNamespace(vertices=points, faces=faces))
        work = engine._Work(lambda _: None, None)
        records, _ = engine._admit(meshes, work)
        _, _, prepared = engine._integer_frame(records, work)
        roots = engine._distance_roots(prepared, work)
        pairs = []
        for (i, a), (j, b) in itertools.product(enumerate(prepared[0]), enumerate(prepared[1])):
            squared_n, squared_d, descriptor = engine._nearest_pair(a, b, None, work)
            pairs.append((Fraction(squared_n, squared_d), (i, j), engine._witness(descriptor)))
        expected = min(pairs, key=lambda x: x[:2])
        zero_distance += int(expected[0] == 0)
        multi_pair_ties += int(sum(row[0] == expected[0] for row in pairs) > 1)
        for route in ("F", "O", "T", "G", "OG", "TG"):
            result, _, pair = search(prepared, roots, engine._Work(lambda _: None, None), route)
            assert (Fraction(result[0], result[1]), pair, engine._witness(result[2])) == expected
            counts["all_routes"] += 1
    return dict(cases=96, exhaustive_triangle_pairs=96*5*6, zero_distance_cases=zero_distance,
                multi_pair_tie_cases=multi_pair_ties, optimization_route_matches=counts["all_routes"])


def main(archive, tie_ablation=False):
    output = {}
    choices = ("A", "F", "G", "O", "T", "OG", "TG") if tie_ablation else ROUTES
    for name, left, right, known in workloads(archive):
        if tie_ablation and name in ("captured_target_peer", "large_origin_equal_ties"):
            continue
        base = engine._Work(lambda _: None, None)
        start = perf_counter()
        records, _ = engine._admit((left, right), base)
        _, factor, prepared = engine._integer_frame(records, base)
        roots = engine._distance_roots(prepared, base)
        preparation = perf_counter() - start
        routes = {}
        reference = None
        winning_pair = None
        for rotation in range(len(choices)):
            groups = choices[rotation:] + choices[:rotation]
            for route in groups:
                budget = engine._Work(lambda _: None, None)
                start = perf_counter()
                result, frame, pair = ((engine._nearest_tree(prepared, roots, budget), None, None) if route == "A"
                                       else search(prepared, roots, budget, route))
                elapsed = perf_counter() - start
                witness = tuple(tuple(map(Fraction, point)) for point in engine._witness(result[2]))
                squared = Fraction(result[0], result[1] * factor * factor)
                identity = squared, witness
                if reference is None:
                    reference = identity
                    winning_pair = canonical_pair(prepared, Fraction(result[0], result[1]))
                assert identity == reference, (name, route)
                assert pair is None or pair == winning_pair, (name, route, pair, winning_pair)
                if known is not None:
                    assert squared == known, (name, route, squared, known)
                counts = budget.counts
                assert counts["leaf_pair_visits"] + counts["subtree_pruned_pairs"] == len(left.faces) * len(right.faces)
                old = routes.setdefault(route, {"query_wall_s": [], "frame": frame, "work": counts})
                assert old["frame"] == frame and old["work"] == counts
                old["query_wall_s"].append(elapsed)
        for route in routes.values():
            route["query_median_ms"] = median(route["query_wall_s"]) * 1000
        output[name] = {"triangles": [len(left.faces), len(right.faces)], "squared_distance": reference[0],
                        "canonical_triangle_pair": winning_pair,
                        "first_witness": reference[1], "common_preparation_ms": preparation * 1000, "routes": routes}
    print(json.dumps({"engine_source_sha256": sha256(Path(engine.__file__).read_bytes()).hexdigest(),
                      "experiment": "ordering vs equal-bound pruning" if tie_ablation else "main",
                      "queue_order_rational_check_cases": verify_shifted_keys(), "results": output}, default=str, indent=2))


if __name__ == "__main__":
    if sys.argv[1] == "--oracle":
        print(json.dumps(verify_small_oracle(), indent=2))
    else:
        main(Path(sys.argv[1]), "--tie-ablation" in sys.argv[2:])
