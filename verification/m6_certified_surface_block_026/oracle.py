"""Independent rational distance, coverage and threshold oracle for 026.

No A/R/P implementation is imported. Traversal partitions its own exact integer
AABBs. Narrow phase independently enumerates closed convex-hull features.
"""
from __future__ import annotations

from collections import Counter
from fractions import Fraction as Q
import hashlib
import heapq
import itertools
import json
import math
from numbers import Integral
import time


MAIN_INDICES = (0, 7, 15, 31, 47, 63)


def q(x):
    if isinstance(x, Q): return x
    if isinstance(x, Integral): return Q(int(x))
    if isinstance(x, str): return Q(x)
    return Q(*x.as_integer_ratio())


def safe(value):
    if isinstance(value, Q): return str(value)
    if isinstance(value, bool): return value
    if isinstance(value, Integral): return int(value)
    if isinstance(value, dict): return {str(k): safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)): return [safe(v) for v in value]
    return value


def digest(value):
    return hashlib.sha256(json.dumps(safe(value), sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def sub(a, b): return tuple(x-y for x, y in zip(a, b))
def add(a, b): return tuple(x+y for x, y in zip(a, b))
def mul(a, t): return tuple(x*t for x in a)
def dot(a, b): return sum(x*y for x, y in zip(a, b))
def cross(a, b): return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
def square(a, b): return dot(sub(a, b), sub(a, b))


def hull(points):
    points = tuple(dict.fromkeys(points))
    if len(points) == 3 and any(cross(sub(points[1], points[0]), sub(points[2], points[0]))): return points
    return (min(points), max(points)) if min(points) != max(points) else (min(points),)


def hull_edges(points):
    return list(zip(points, points[1:]+points[:1])) if len(points) == 3 else [points] if len(points) == 2 else []


def point_segment(p, a, b):
    delta = sub(b, a)
    length = dot(delta, delta)
    t = max(Q(0), min(Q(1), dot(sub(p, a), delta)/length)) if length else Q(0)
    result = add(a, mul(delta, t))
    return square(p, result), result


def inside_triangle(p, triangle):
    a, b, c = triangle
    u, v, w = sub(b, a), sub(c, a), sub(p, a)
    uu, uv, vv = dot(u, u), dot(u, v), dot(v, v)
    determinant = uu*vv-uv*uv
    s = (vv*dot(w, u)-uv*dot(w, v))/determinant
    t = (uu*dot(w, v)-uv*dot(w, u))/determinant
    return s >= 0 and t >= 0 and s+t <= 1


def point_hull(p, triangle):
    answers = [(square(p, x), x) for x in triangle]
    answers += [point_segment(p, a, b) for a, b in hull_edges(triangle)]
    if len(triangle) == 3:
        normal = cross(sub(triangle[1], triangle[0]), sub(triangle[2], triangle[0]))
        projected = sub(p, mul(normal, dot(sub(p, triangle[0]), normal)/dot(normal, normal)))
        if inside_triangle(projected, triangle): answers.append((square(p, projected), projected))
    return min(answers)


def edge_edge(a, b, c, d):
    answers = []
    for p in (a, b):
        distance, point = point_segment(p, c, d)
        answers.append((distance, p, point))
    for point in (c, d):
        distance, p = point_segment(point, a, b)
        answers.append((distance, p, point))
    u, v, w = sub(b, a), sub(d, c), sub(a, c)
    uu, uv, vv = dot(u, u), dot(u, v), dot(v, v)
    determinant = uu*vv-uv*uv
    if determinant:
        s = (uv*dot(v, w)-vv*dot(u, w))/determinant
        t = (uu*dot(v, w)-uv*dot(u, w))/determinant
        if 0 <= s <= 1 and 0 <= t <= 1:
            p, point = add(a, mul(u, s)), add(c, mul(v, t))
            answers.append((square(p, point), p, point))
    return min(answers)


def pierce(a, b, triangle):
    normal = cross(sub(triangle[1], triangle[0]), sub(triangle[2], triangle[0]))
    denominator = dot(normal, sub(b, a))
    if denominator:
        t = -dot(normal, sub(a, triangle[0]))/denominator
        if 0 <= t <= 1:
            point = add(a, mul(sub(b, a), t))
            if inside_triangle(point, triangle): return point
    return None


def triangle_distance(first, second):
    a, b = hull(tuple(tuple(map(q, p)) for p in first)), hull(tuple(tuple(map(q, p)) for p in second))
    answers = []
    for p in a:
        distance, point = point_hull(p, b)
        answers.append((distance, p, point))
    for point in b:
        distance, p = point_hull(point, a)
        answers.append((distance, p, point))
    for x, y in hull_edges(a):
        if len(b) == 3:
            point = pierce(x, y, b)
            if point is not None: return Q(0), point, point
        for z, w in hull_edges(b): answers.append(edge_edge(x, y, z, w))
    if len(a) == 3:
        for x, y in hull_edges(b):
            point = pierce(x, y, a)
            if point is not None: return Q(0), point, point
    return min(answers)


def exhaustive_threshold(vertices_a, faces_a, vertices_b, faces_b, tau):
    threshold = q(tau)**2
    a, b = [tuple(map(q, p)) for p in vertices_a], [tuple(map(q, p)) for p in vertices_b]
    best, winning, witness = None, None, None
    tests = 0
    for i, fa in enumerate(faces_a):
        for j, fb in enumerate(faces_b):
            tests += 1
            distance, p, point = triangle_distance(tuple(a[k] for k in fa), tuple(b[k] for k in fb))
            if best is None or (distance, i, j) < (best, *winning):
                best, winning, witness = distance, (i, j), (p, point)
    return {"status": "BELOW" if best is not None and best < threshold else "PASS" if best is not None else "UNKNOWN",
            "minimum_distance_squared": best, "witness_rows": winning, "witness_points": witness,
            "threshold_squared": threshold, "all_pair_tests": tests, "full_pair_domain": len(faces_a)*len(faces_b)}


class IndependentSurface:
    """One source immutable exact dyadic frame and independently partitioned tree."""
    def __init__(self, vertices, faces, *, dyadics=(), source_key="independent", generation=0, native_rows=None):
        start = time.perf_counter()
        values = tuple(tuple(map(q, p)) for p in vertices)
        self.faces = tuple(tuple(map(int, face)) for face in faces)
        if not values or not self.faces or any(len(p) != 3 for p in values) or any(
                len(face) != 3 or min(face) < 0 or max(face) >= len(values) for face in self.faces):
            raise ValueError("complete ordered native triangle source required")
        denominators = [x.denominator for p in values for x in p]+[q(x).denominator for x in dyadics]
        if any(d & (d-1) for d in denominators): raise ValueError("independent integer frame requires exact dyadics")
        self.factor = max(denominators)
        self.vertices = tuple(tuple(int(x*self.factor) for x in p) for p in values)
        self.native_rows = tuple(range(len(faces))) if native_rows is None else tuple(map(int, native_rows))
        if len(self.native_rows) != len(faces) or len(set(self.native_rows)) != len(faces):
            raise ValueError("native rows must be unique and complete, including duplicate geometry")
        self.bounds = tuple((tuple(min(self.vertices[i][k] for i in face) for k in range(3)),
                             tuple(max(self.vertices[i][k] for i in face) for k in range(3))) for face in self.faces)
        self.source_key, self.generation = source_key, generation
        self.identity = digest([source_key, generation, values, self.faces, self.native_rows])
        self.root = self._tree(list(range(len(faces))))
        self.preparation_wall_s = time.perf_counter()-start

    def _tree(self, ids):
        lo = tuple(min(self.bounds[i][0][k] for i in ids) for k in range(3))
        hi = tuple(max(self.bounds[i][1][k] for i in ids) for k in range(3))
        if len(ids) <= 4: return (lo, hi, len(ids), tuple(ids), None, None)
        axis = max(range(3), key=lambda k: hi[k]-lo[k])
        ids.sort(key=lambda i: (self.bounds[i][0][axis]+self.bounds[i][1][axis], i))
        mid = len(ids)//2
        return (lo, hi, len(ids), None, self._tree(ids[:mid]), self._tree(ids[mid:]))


def independent_threshold(left, right, tau, *, translation=(0, 0, 0), deadline_s=None):
    """Independent threshold traversal, including every ordered two-surface pair.

    Equality is a PASS, and a BELOW result includes actual native surface points.
    A full PASS accounts for every pair by an exact AABB bound or complete feature
    test. Early BELOW records unvisited obligations without pretending completion.
    """
    start, cpu = time.perf_counter(), time.process_time()
    if left.factor != right.factor: raise ValueError("independent surfaces must use a common exact dyadic frame")
    factor = left.factor
    scaled = tuple(q(x)*factor for x in translation)
    if any(v.denominator != 1 for v in scaled): raise ValueError("query translation not on frozen exact grid")
    offset = tuple(int(v) for v in scaled)
    threshold = (q(tau)*factor)**2
    if threshold <= 0: raise ValueError("strictly positive threshold required")
    limit = None if deadline_s is None else start+deadline_s
    domain = len(left.faces)*len(right.faces)
    counts = Counter()
    def lower(a, b):
        return sum(max(a[0][k]-(b[1][k]+offset[k]), b[0][k]+offset[k]-a[1][k], 0)**2 for k in range(3))
    queue, serial = [], 0
    def push(a, b):
        nonlocal serial
        heapq.heappush(queue, (lower(a, b), serial, a, b)); serial += 1
    push(left.root, right.root)
    status, witness, reason = "PASS", None, None
    while queue:
        if limit is not None and time.perf_counter() > limit:
            status, reason = "UNKNOWN", "independent_oracle_deadline"; break
        bound, _, a, b = heapq.heappop(queue)
        counts["node_pairs"] += 1
        if bound >= threshold:
            counts["aabb_certified_pairs"] += a[2]*b[2]
            continue
        if a[3] is not None and b[3] is not None:
            for i in a[3]:
                for j in b[3]:
                    fa, fb = left.faces[i], right.faces[j]
                    aa = tuple(left.vertices[k] for k in fa)
                    bb = tuple(add(right.vertices[k], offset) for k in fb)
                    counts["complete_exact_triangle_pair_tests"] += 1
                    distance, p, point = triangle_distance(aa, bb)
                    if distance < threshold:
                        status = "BELOW"
                        witness = {"input_rows": [i, j], "native_rows": [left.native_rows[i], right.native_rows[j]],
                                   "distance_squared_world": distance/(factor*factor),
                                   "points_world": [tuple(x/factor for x in p), tuple(x/factor for x in point)]}
                        assert point_hull(p, hull(tuple(tuple(map(q, v)) for v in aa)))[0] == 0
                        assert point_hull(point, hull(tuple(tuple(map(q, v)) for v in bb)))[0] == 0
                        break
                if status == "BELOW": break
            if status == "BELOW": break
        elif b[3] is not None or a[3] is None and a[2] >= b[2]:
            push(a[4], b); push(a[5], b)
        else:
            push(a, b[4]); push(a, b[5])
    accounted = counts["aabb_certified_pairs"]+counts["complete_exact_triangle_pair_tests"]
    if status == "PASS": assert accounted == domain
    return safe({"status": status, "reason": reason, "native_witness": witness,
                 "threshold": q(tau), "translation": tuple(map(q, translation)), "full_pair_domain": domain,
                 "accounted_pair_obligations": accounted, "unvisited_pairs": domain-accounted,
                 "complete_domain_proved": status == "PASS", "counts": dict(counts),
                 "left_source": left.identity, "right_source": right.identity,
                 "scope": "unsigned triangle surface distance only; not containment or editing permission",
                 "wall_s": time.perf_counter()-start, "cpu_s": time.process_time()-cpu})


def verify_partition(face_count, blocks):
    rows = [int(x) for block in blocks for x in block]
    counts = Counter(rows)
    return {"qualified": set(counts) == set(range(face_count)) and all(n == 1 for n in counts.values()),
            "source_face_count": face_count, "block_count": len(blocks),
            "missing_rows": sorted(set(range(face_count))-set(counts)),
            "duplicate_rows": sorted(k for k, n in counts.items() if n != 1),
            "out_of_range_rows": sorted(set(counts)-set(range(face_count))),
            "duplicate_geometric_triangles_are_still_distinct_native_rows": True}


class CoverageSource:
    """Once-checked immutable global-row scope for cheap independent receipts.

    Optional raw world coordinates prove the shared exact frame itself. Source
    labels/generation are supplied by the frozen-input binder, never inferred
    from a certificate. All source conversion/hashing is preparation, once.
    """
    def __init__(self, vertices_integer, faces, *, source_key, generation, native_rows=None,
                 world_vertices=None, origin=(0,0,0), factor=1):
        start = time.perf_counter()
        if any(not isinstance(v, Integral) for p in vertices_integer for v in p):
            raise ValueError("coverage scope requires actual integer source coordinates")
        if any(not isinstance(v, Integral) for f in faces for v in f):
            raise ValueError("coverage scope requires original integer triangle rows")
        self.vertices = tuple(tuple(map(int,p)) for p in vertices_integer)
        self.faces = tuple(tuple(map(int,f)) for f in faces)
        if any(len(p)!=3 for p in self.vertices) or any(len(f)!=3 or min(f)<0 or max(f)>=len(self.vertices) for f in self.faces):
            raise ValueError("coverage scope native array shape/index mismatch")
        self.native_rows = tuple(range(len(self.faces))) if native_rows is None else tuple(map(int,native_rows))
        if len(self.native_rows)!=len(self.faces) or len(set(self.native_rows))!=len(self.faces):
            raise ValueError("coverage scope native row identities not unique and complete")
        self.source_key, self.generation = source_key, generation
        self.triangles = tuple(tuple(self.vertices[i] for i in f) for f in self.faces)
        self.digest = digest([self.faces,self.vertices,self.native_rows])
        self.world_frame_verified = None
        if world_vertices is not None:
            offset = tuple(map(q,origin)); scale=q(factor)
            if scale<=0 or len(world_vertices)!=len(self.vertices):
                raise ValueError("invalid exact coverage source frame")
            self.world_frame_verified = all(tuple(offset[k]+Q(p[k],1)/scale for k in range(3))==tuple(map(q,w))
                                            for p,w in zip(self.vertices,world_vertices))
            if not self.world_frame_verified:
                raise ValueError("integer coverage source differs from frozen actual world coordinates")
        self.preparation_wall_s = time.perf_counter()-start


def verify_coverage_block(source, certificate, *, expected_block_rows=None, expected_source_sha256=None):
    return verify_coverage(source, None, certificate, source_key=source.source_key,generation=source.generation,
                           expected_block_rows=expected_block_rows,expected_source_sha256=expected_source_sha256)


def verify_coverage(vertices_integer, faces, certificate, *, source_key, generation,
                    expected_block_rows=None, native_rows=None, expected_source_sha256=None):
    """Recheck every block vertex's map to the same true representative triangle."""
    source = vertices_integer if isinstance(vertices_integer,CoverageSource) else CoverageSource(
        vertices_integer,faces,source_key=source_key,generation=generation,native_rows=native_rows)
    vertices, f = source.vertices,source.faces
    cert = certificate.to_dict() if hasattr(certificate, "to_dict") else certificate
    checks = {"source_key": cert.get("source_key") == source_key == source.source_key,
              "generation": cert.get("generation") == generation == source.generation}
    rows = tuple(map(int, cert["block_rows"]))
    checks["unique_in_range_native_block_rows"] = len(set(rows)) == len(rows) and bool(rows) and min(rows) >= 0 and max(rows) < len(f)
    if expected_block_rows is not None: checks["block_membership_exact"] = rows == tuple(map(int, expected_block_rows))
    representative = int(cert["representative_row"])
    checks["representative_is_original_block_row"] = representative in rows
    if not all(checks.values()): return {"qualified": False, "checks": checks, "reason": "source_or_native_binding_mismatch"}
    triangle = tuple(vertices[i] for i in f[representative])
    block_triangles = [source.triangles[row] for row in rows]
    native_digest = hashlib.sha256(json.dumps(list(zip(rows, block_triangles, strict=True)), ensure_ascii=False,
                                             allow_nan=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    checks["full_ordered_native_block_triangle_digest"] = cert.get("native_triangles_sha256") == native_digest
    declared_triangle = cert.get("representative_triangle", cert.get("representative"))
    checks["representative_original_coordinates"] = declared_triangle is not None and tuple(tuple(map(int, p)) for p in declared_triangle) == triangle
    representative_degenerate = not any(cross(sub(triangle[1], triangle[0]), sub(triangle[2], triangle[0])))
    if expected_source_sha256 is not None:
        checks["source_ordered_triangle_digest"] = cert.get("source_sha256", cert.get("geometry_sha256")) == expected_source_sha256
    expected_points = {vertices[i] for row in rows for i in f[row]}
    mappings = {}
    max_error, facts, map_valid = Q(0), [], True
    for mapping in cert["mappings"]:
        if (any(not isinstance(x, Integral) for x in mapping["source_vertex"])
                or any(not isinstance(x, Integral) for x in mapping["barycentric"])
                or not isinstance(mapping["denominator"], Integral)
                or not isinstance(mapping["squared_error_numerator"], Integral)
                or not isinstance(mapping["squared_error_denominator"], Integral)
                or mapping["squared_error_denominator"] <= 0):
            map_valid = False; continue
        point = tuple(map(int, mapping["source_vertex"]))
        weights, denominator = tuple(map(int, mapping["barycentric"])), int(mapping["denominator"])
        if point in mappings or denominator <= 0 or len(weights) != 3 or min(weights) < 0 or sum(weights) != denominator:
            map_valid = False; continue
        paired = tuple(sum(weights[i]*triangle[i][k] for i in range(3))/Q(denominator) for k in range(3))
        error = square(tuple(map(q, point)), paired)
        declared = Q(int(mapping["squared_error_numerator"]), int(mapping["squared_error_denominator"]))
        map_valid &= error == declared
        mappings[point] = paired
        max_error = max(max_error, error)
        facts.append({"source_vertex": point, "paired_point": paired, "squared_error": error})
    checks["all_barycentric_maps_valid_and_errors_exact"] = bool(map_valid)
    checks["all_and_only_block_vertices_covered"] = set(mappings) == expected_points
    radius = cert["radius_units"]
    checks["radius_integer_nonnegative"] = isinstance(radius, Integral) and radius >= 0
    checks["radius_is_outward_upper_bound"] = checks["radius_integer_nonnegative"] and q(radius)**2 >= max_error
    return safe({"qualified": all(checks.values()), "checks": checks,
                 "maximum_vertex_squared_error": max_error, "radius_units": radius,
                 "per_vertex": facts, "block_source_rows": rows, "representative_row": representative,
                 "representative_degenerate_closed_convex_hull": representative_degenerate,
                 "independent_block_digest": digest([source_key, generation, rows, representative, triangle, sorted(expected_points)]),
                 "independent_full_ordered_triangles_digest": source.digest,
                 "once_checked_source_scope_reused": isinstance(vertices_integer,CoverageSource),
                 "source_world_frame_verified": source.world_frame_verified,
                 "continuous_coverage_proof": "same nonnegative barycentric representative per vertex; affine interpolation maps every source triangle into that single convex representative; convex norm <= max vertex error",
                 "finite_sampling_is_not_the_coverage_argument": True})


def validate_below_witness(vertices_a, faces_a, vertices_b, faces_b, tau, record, *, translation=(0,0,0),
                           native_rows_a=None,native_rows_b=None):
    """Validate engine BELOW evidence without needing its search implementation."""
    rows = record.get("input_rows") or (record["left_input_row"],record["right_input_row"])
    points = tuple(tuple(map(q, p)) for p in record["points_world"])
    offset = tuple(map(q,translation))
    triangles = [tuple(tuple(map(q,vertices_a[k])) for k in faces_a[rows[0]]),
                 tuple(add(tuple(map(q,vertices_b[k])),offset) for k in faces_b[rows[1]])]
    distance = square(*points)
    claimed = record.get("squared_distance_world",record.get("distance_squared_world"))
    native_checks = []
    for side,native,field in ((0,native_rows_a,"left_native_row"),(1,native_rows_b,"right_native_row")):
        if native is not None:
            claimed_row = record[field] if field in record else record["native_rows"][side]
            native_checks.append(int(claimed_row)==int(native[rows[side]]))
    return {"qualified": all(point_hull(points[i], hull(triangles[i]))[0] == 0 for i in (0,1))
                         and distance < q(tau)**2 and (claimed is None or q(claimed)==distance) and all(native_checks),
            "exact_distance_squared": str(distance), "threshold_squared": str(q(tau)**2),
            "claimed_exact_distance_checked": claimed is not None,
            "native_row_identity_checked": len(native_checks)==2,
            "actual_world_coordinate_count_read": 6}


def main_positions():
    return [(Q(13+i,128), Q(4+(3*i+r)%8,64), Q(0)) for r in range(8) for i in range(8)]


def self_test():
    tri = [(0,0,0),(1,0,0),(0,1,0)]
    face = [(0,1,2)]
    at = [(x,y,1.) for x,y,z in tri]
    below = [(x,y,math.nextafter(1.,0.)) for x,y,z in tri]
    above = [(x,y,math.nextafter(1.,math.inf)) for x,y,z in tri]
    assert exhaustive_threshold(tri,face,at,face,1)["status"] == "PASS"
    assert exhaustive_threshold(tri,face,below,face,1)["status"] == "BELOW"
    assert exhaustive_threshold(tri,face,above,face,1)["status"] == "PASS"
    # Whole-point/segment hulls and duplicate native rows remain in the domain.
    deg = [(0,0,0)]*3
    assert exhaustive_threshold(deg,face,deg,face,Q(1,10))["status"] == "BELOW"
    source = IndependentSurface(tri, [*face,*face], dyadics=[Q(1,512),Q(1,128)])
    query = independent_threshold(source,source,1,translation=(0,0,1))
    assert query["status"] == "PASS" and query["full_pair_domain"] == 4
    assert independent_threshold(source,source,1,translation=(0,0,Q(127,128)))["status"] == "BELOW"
    # Overlapping AABBs but disjoint diagonal thin triangles: sqrt(.5)>tau.
    slant_a = [(0,0,0),(8,8,0),(8,8,Q(1,16))]
    slant_b = [(0,1,0),(7,8,0),(7,8,Q(1,16))]
    assert exhaustive_threshold(slant_a,face,slant_b,face,Q(1,2))["status"] == "PASS"
    # A representative is far away; a real native protrusion reaches the query.
    protrusion = tri+[(0,0,4),(1,0,4),(0,1,4)]
    target = [(0,0,Q(17,4)),(1,0,Q(17,4)),(0,1,Q(17,4))]
    assert exhaustive_threshold(tri,face,target,face,1)["status"] == "PASS"
    assert exhaustive_threshold(protrusion,[(0,1,2),(3,4,5)],target,face,1)["status"] == "BELOW"
    mappings = [{"source_vertex": p, "barycentric": [1,0,0], "denominator":1,
                 "squared_error_numerator": int(square(p,tri[0])), "squared_error_denominator":1} for p in protrusion]
    cert = {"source_key":"s","generation":1,"block_rows":[0,1],"representative_row":0,
            "representative_triangle":tri,"radius_units":5,"mappings":mappings}
    cert["native_triangles_sha256"] = hashlib.sha256(json.dumps(list(zip([0,1],[protrusion[:3],protrusion[3:]], strict=True)),
        ensure_ascii=False,allow_nan=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    args = (protrusion,[(0,1,2),(3,4,5)],cert)
    assert verify_coverage(*args,source_key="s",generation=1)["qualified"]
    import copy
    bad=copy.deepcopy(cert);bad["radius_units"]=0
    assert not verify_coverage(protrusion,[(0,1,2),(3,4,5)],bad,source_key="s",generation=1)["qualified"]
    missing=copy.deepcopy(cert);missing["mappings"].pop()
    assert not verify_coverage(protrusion,[(0,1,2),(3,4,5)],missing,source_key="s",generation=1)["qualified"]
    assert not verify_coverage(*args,source_key="s",generation=2)["qualified"]
    assert verify_partition(2,[[0],[1]])["qualified"]
    assert not verify_partition(2,[[0],[0]])["qualified"]
    # A point representative is still a convex closed hull. Valid barycentric
    # coverage is mathematical even when the engine elects exact fallback.
    points=[(0,0,0),(0,0,0),(0,0,0),(0,1,0),(1,0,0)]
    df=[(0,1,2),(0,3,4)]
    dc={"source_key":"d","generation":0,"block_rows":[0,1],"representative_row":0,
        "representative_triangle":[points[i] for i in df[0]],"radius_units":1,
        "mappings":[{"source_vertex":p,"barycentric":[1,0,0],"denominator":1,
                     "squared_error_numerator":sum(x*x for x in p),"squared_error_denominator":1} for p in sorted(set(points))]}
    dc["native_triangles_sha256"]=hashlib.sha256(json.dumps(list(zip([0,1],[[points[i] for i in f] for f in df],strict=True)),
        ensure_ascii=False,allow_nan=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    scope=CoverageSource(points,df,source_key="d",generation=0,world_vertices=points)
    check=verify_coverage_block(scope,dc,expected_block_rows=[0,1])
    assert check["qualified"] and check["representative_degenerate_closed_convex_hull"] and check["source_world_frame_verified"]
    assert check["once_checked_source_scope_reused"]
    witness={"left_input_row":0,"right_input_row":0,"left_native_row":17,"right_native_row":19,
             "points_world":[(0,0,0),(0,0,Q(1,2))],"squared_distance_world":Q(1,4)}
    assert validate_below_witness(tri,face,tri,face,1,witness,translation=(0,0,Q(1,2)),native_rows_a=[17],native_rows_b=[19])["qualified"]
    assert len(set(main_positions())) == 64
    return {"status":"pass","synthetic_only":True,
            "checks":["equality passes","one ULP below/above","degenerate hull and duplicate native rows",
                      "AABB overlap but separated slanted thin faces","true native protrusion cannot use radius zero",
                      "full continuous barycentric coverage","missing vertex/generation/partition reject","64 fixed position identities",
                      "once-checked global source frame/scope","valid degenerate representative convex coverage","six-point native witness adapter"]}


if __name__ == "__main__":
    print(json.dumps(self_test(),ensure_ascii=False,allow_nan=False))
