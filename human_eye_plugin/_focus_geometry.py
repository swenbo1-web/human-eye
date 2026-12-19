"""One local, current-only observation on two registered orthographic views.

A box expresses attention, not a diagnosis. Rank departures from two local
chords, or measure the owner-selected horizontal centerline. Check the
front profile continuously and the selected point in both
views. Never turn a grid sample into a claim about another material point.
"""
from collections import Counter
from fractions import Fraction as Q
import math

from ._strip_geometry import (
    Projection, Unproved, Work, area2, bary, blend, mix, require, xy_to_uv,
)

SIDE = 13
MAX_PROFILES = 12
PROFILE_FACES = 128


def _interval(tri, ends):
    # Each barycentric component is affine in t along the whole chord.
    a, b = (bary(tri, uv) for uv in ends)
    lo, hi = Q(0), Q(1)
    for x, y in zip(a, b):
        if x < 0 and y < 0:
            return None
        if x < 0:
            lo = max(lo, x / (x - y))
        elif y < 0:
            hi = min(hi, x / (x - y))
    return (lo, hi, a, b) if lo <= hi else None


def _profile(front, ends, slots, slot, *, spans_out=None):
    """Cover an entire front chord by one connected visible material sheet.

    On an interval of constant competitors, a midpoint winner must also win
    at both endpoints. This proves depth order by linearity, including tiny
    blockers between the samples used to propose the profile.
    """
    cuts = {Q(0), Q(1)}
    parts = {}
    ids = front.candidates(ends)
    require(len(ids) <= PROFILE_FACES, "profile_complexity")
    for i in ids:
        tri, z = front.tri(i)
        if max(z) < front.near or min(z) > front.far:
            continue
        require(area2(tri), "degenerate_projection")
        piece = _interval(tri, ends)
        if piece is None:
            continue
        lo, hi, a, b = piece
        near, far = (blend(w, z) for w in (a, b))
        za, zb = ((1-t)*near + t*far for t in (lo, hi))
        if max(za, zb) < front.near or min(za, zb) > front.far:
            continue
        require(front.near < min(za, zb) and max(za, zb) < front.far, "profile_clipped")
        parts[i] = lo, hi, a, b, near, far
        cuts.update((lo, hi))

    def hits(t):
        rows = []
        for i, (lo, hi, a, b, z0, z1) in parts.items():
            if lo <= t <= hi:
                rows.append(((1-t)*z0 + t*z1, i, mix((1-t, t), (a, b))))
        front.work.use("depth_tests", len(rows), 65536)
        return sorted(rows)

    breaks = sorted(cuts)
    path = []
    for l, r in zip(breaks, breaks[1:]):
        mid = hits((l+r)/2)
        require(mid, "profile_gap")
        require(len(mid) == 1 or mid[0][0] < mid[1][0], "ambiguous_profile")
        i = mid[0][1]
        require(slots[i] == slot, "material_boundary")
        for t in (l, r):
            rows = hits(t)
            z, _, w = next(row for row in rows if row[1] == i)
            require(z == rows[0][0], "profile_occlusion")
            for depth, j, v in rows:
                if j != i and z == depth:
                    require(front._same_support(i, w, j, v), "profile_crossing")
        if not path or path[-1] != i:
            if path:
                prev = front.faces[path[-1]].tolist()
                curr = front.faces[i].tolist()
                edges = set(zip(prev, prev[1:] + prev[:1]))
                reverse = set(zip(curr[1:] + curr[:1], curr))
                require(len(edges & reverse) == 1, "profile_disconnected")
            path.append(i)
        if spans_out is not None:
            if spans_out and spans_out[-1][2] == i:
                spans_out[-1] = (spans_out[-1][0], r, i)
            else:
                spans_out.append((l, r, i))
    return path


def _sample(front, xy, slots, allowed):
    uv = xy_to_uv(xy, front.scale, front.n)
    i, w = front.first(uv)
    require(int(slots[i]) in allowed, "other_material")
    return dict(uv=uv, pixel=xy, face=i, slot=int(slots[i]), weights=w,
                depth=blend(w, front.tri(i)[1]))


def _field(front, box, mesh, allowed, rejected, *, anchor=None):
    # Keep the exact continuous double passed to another consumer. Never
    # round to an integer or add a half-pixel offset on reinspection.
    result = {}
    rows = (anchor[1],) if anchor is not None else range(SIDE)
    columns = range(anchor[0]-2, anchor[0]+3) if anchor is not None else range(SIDE)
    for row in rows:
        for col in columns:
            xy = [float(Q(box[k]) + Q(2*j+1, 2*SIDE) * (Q(box[k+2])-Q(box[k])))
                  for k, j in enumerate((col, row))]
            try:
                result[col, row] = _sample(front, xy, mesh["material_slots"], allowed)
            except Unproved as exc:
                if str(exc) == "budget_exceeded":
                    raise
                rejected[str(exc)] += 1
    return result


def _rank(samples, *, anchor=None):
    choices = []
    for (x, y), p in samples.items():
        for axis in (0, 1):
            if anchor is not None and (x, y, axis) != (*anchor, 0):
                continue
            dx, dy = 1-axis, axis
            probes = [samples.get((x+j*dx, y+j*dy)) for j in range(-2, 3)]
            if not all(q and q["slot"] == p["slot"] for q in probes):
                continue
            # Signed perpendicular departure in the section plane. A linear
            # depth ramp cancels even at grazing incidence.
            departures = []
            for span in (1, 2):
                a, b = probes[2-span], probes[2+span]
                u = a["uv"][axis] - p["uv"][axis]
                v = b["uv"][axis] - p["uv"][axis]
                za, zb = a["depth"] - p["depth"], b["depth"] - p["depth"]
                # Projection uses camera-up V, whereas box rows increase downwards.
                numerator = v*za-u*zb if v > u else u*zb-v*za
                departures.append(float(numerator) / math.hypot(float(v-u), float(zb-za)))
            # A requested measurement is well-defined on a flat surface.
            if anchor is None and (min(map(abs, departures)) <= 1e-12 or departures[0]*departures[1] <= 0):
                continue
            score = min(map(abs, departures))
            # Equal evidence prefers points further from the box boundary.
            offset = (2*x+1-SIDE)**2 + (2*y+1-SIDE)**2
            choices.append(((-score, offset, y, x, axis), probes, departures))
    return sorted(choices, key=lambda row: row[0])


def _proof(view, xy, face, weights):
    uv = mix(weights, view.tri(face)[0])
    i, exact = view.first(uv)
    require(i == face and exact == weights, "oblique_first_layer_changed")
    if xy is None:
        xy = [float(view.n * (Q(1, 2) + uv[0]/view.scale)),
              float(view.n * (Q(1, 2) - uv[1]/view.scale))]
    j, actual = view.first(xy_to_uv(xy, view.scale, view.n))
    require(j == face, "published_pixel_changed_face")
    tri = view.world_triangle(face)
    err = math.dist(mix(weights, tri), mix(actual, tri))
    require(err <= 1e-9, "published_pixel_changed_point")
    return dict(pixel=xy, triangle=i, barycentric=list(map(float, actual)),
                depth_m=float(blend(actual, view.tri(j)[1])),
                projection_error_m=err, first_layer=True)


def _certify(view, mesh, row):
    key, probes, departures = row
    p = probes[2]
    face, w = p["face"], p["weights"]
    front = view["front"]
    oblique = _proof(view["oblique"], None, face, w)
    direct = _proof(front, p["pixel"], face, w)
    path = _profile(front, (probes[0]["uv"], probes[-1]["uv"]),
                    mesh["material_slots"], p["slot"])
    require(all(q["face"] in path for q in probes), "profile_disconnected")
    point = dict(role="primary", pixel=p["pixel"], triangle=face,
                 polygon=int(mesh["polygons"][face]),
                 ordered_vertices=mesh["triangles"][face].tolist(),
                 loop_indices=mesh["triangle_loops"][face].tolist(),
                 material_slot=p["slot"], barycentric=list(map(float, w)),
                 world_m=list(map(float, mix(w, front.world_triangle(face)))),
                 front=direct, oblique=oblique)
    profile = dict(image_axis="xy"[key[-1]], front_path=path,
                   chord_departures_mm=[1000*d for d in departures],
                   sign="positive if the centre is nearer than its chord",
                   stations=[dict(pixel=q["pixel"], triangle=q["face"],
                                  depth_m=float(q["depth"])) for q in probes])
    return point, profile


def focus_in_region(mesh, source, cameras, box, *, deadline=None, policy="chord", anchor=None):
    """Return at most one *location to review*, with no historical claim."""
    from . import assisted_focus
    if policy in assisted_focus.MENUS:
        require(type(anchor) is tuple and len(anchor) == 2 and
                all(type(k) is int and k in assisted_focus.indices(policy) for k in anchor),
                "invalid_assisted_anchor")
    else:
        require(policy in ("chord", "horizontal_center") and anchor is None, "unknown_focus_policy")
        if policy == "horizontal_center":
            anchor = (SIDE//2, SIDE//2)
    work = Work(deadline)
    rejected = Counter()
    views = {k: Projection(mesh["world"], mesh["triangles"], source["views"][k],
                           cameras[k]["clip"], work) for k in ("front", "oblique")}
    samples = _field(views["front"], box, mesh, set(source["skin_material_slots"]), rejected, anchor=anchor)
    ranked = _rank(samples, anchor=anchor)
    counts = dict(front_probes=len(samples)+sum(rejected.values()), eligible_front=len(samples),
                  ranked_profiles=len(ranked), checked_profiles=0,
                  sample_rejections=dict(rejected), profile_rejections={},
                  geometry=work.counts)
    if anchor is not None:
        counts["policy"] = policy
    for row in ranked[:MAX_PROFILES]:
        counts["checked_profiles"] += 1
        try:
            point, profile = _certify(views, mesh, row)
            return dict(status="observed", point=point, profile=profile, work=counts)
        except Unproved as exc:
            reason = str(exc)
            if reason == "budget_exceeded":
                raise
            errors = counts["profile_rejections"]
            errors[reason] = errors.get(reason, 0) + 1
    reason = ("no_eligible_front" if not samples else
              "no_supported_profile" if not ranked else "no_verified_two_view_profile")
    return dict(status="unknown", point=None, profile=None, reason=reason, work=counts)
