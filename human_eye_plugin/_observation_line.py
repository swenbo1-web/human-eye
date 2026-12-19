"""Test the *same* front material trace in the registered oblique camera.

Orthographic, opaque, bound current meshes only. The answer concerns four
closed line intervals, never the area around them or a historical surface.
"""
from ._focus_geometry import PROFILE_FACES, _profile, _proof
from ._strip_geometry import (Projection, Unproved, Work, area2, bary, blend,
                              cut, intersect, mix, require, xy_to_uv)


def _piece(side, face, weights, witness=None):
    """Check a projected material segment against every depth competitor.

    On each clipped overlap both depths are affine. A negative difference
    anywhere has a negative endpoint. For ties, test shared indexed support
    including the interior of a coincident interval. Single-point contacts
    also matter. An unrelated coincident surface never proves visibility.
    """
    own, z = side.tri(face)
    segment = [mix(w, own) for w in weights]
    if not area2(own) or segment[0] == segment[1]:
        return "degenerate_projection"
    if not all(side.in_frame(p, blend(w, z)) for p, w in zip(segment, weights)):
        return "outside_view"
    candidates = side.candidates(segment)
    require(len(candidates) <= PROFILE_FACES, "profile_complexity")
    unresolved = None
    for j in candidates:
        if j == face:
            continue
        tri, depth = side.tri(j)
        if max(depth) < side.near or min(depth) > side.far:
            continue
        if not area2(tri):
            unresolved = "degenerate_projection"
            continue
        overlap = intersect(segment, tri)
        if not overlap:
            continue
        if min(depth) < side.near:
            overlap = cut(overlap, lambda p: blend(bary(tri, p), depth) - side.near)
        if max(depth) > side.far:
            overlap = cut(overlap, lambda p: side.far - blend(bary(tri, p), depth))
        if len(overlap) > 1:
            overlap.append(tuple(sum(axis) / len(overlap) for axis in zip(*overlap)))
        for p in overlap:
            side.work.use("depth_tests", 1, 65536)
            a, b = bary(own, p), bary(tri, p)
            difference = blend(b, depth) - blend(a, z)
            if difference < 0:
                if witness is not None:
                    # Take a point strictly inside the demonstrated depth lead,
                    # even if the competing surface changes sides mid-overlap.
                    nearer = cut(overlap, lambda q: blend(bary(own, q), z)
                                 - blend(bary(tri, q), depth))
                    left, right = min(nearer), max(nearer)
                    centre = tuple((x+y)/2 for x,y in zip(left,right))
                    witness.update(face=face, competitor=j, weights=bary(own, centre),
                                   limits=[bary(own, q) for q in (left, right)])
                return "occluded"
            if difference == 0 and not side._same_support(face, a, j, b):
                unresolved = "ambiguous_first_layer"
    return unresolved or "visible"


def _confirm_blocker(front, side, entry, gap):
    """Private diagnostic only. The nearer hit is a different material point.

    The interval is one demonstrated overlap within this gap, not necessarily
    the entire occlusion. The first layer can be in front of this competitor.
    Never publish an ambiguous or unrepeatable point as an identified surface.
    """
    face, weights = entry["face"], entry["weights"]
    mark = dict(gap=gap, trace_face=face, competing_face=entry["competitor"])
    a, b = [mix(w, front.tri(face)[0]) for w in entry["limits"]]
    mark["overlap_px"] = float(front.n * max(abs(x-y) for x,y in zip(a,b)) / front.scale)
    try:
        trace = _proof(front, None, face, weights)
        view, depths = side.tri(face)
        index, hit = side.first(mix(weights, view))
        obstacle = _proof(side, None, index, hit)
        lead = blend(weights, depths) - blend(hit, side.tri(index)[1])
        require(lead > 0 and index != face, "different_oblique_order")
        mark.update(status="two_distinct_hits", trace_front=trace,
                    obstacle_oblique=obstacle, oblique_depth_lead_m=float(lead))
    except Unproved as exc:
        if str(exc) in ("budget_exceeded", "different_oblique_order"):
            raise
        mark.update(status="unconfirmed_witness", reason=str(exc))
    return mark


def _material(front, mesh, observation):
    """Exact front trace. Alternate projections must retain the very same pieces."""
    line = observation["profile"]
    probes = line["stations"]
    require(len(probes) == 5 and line["image_axis"] in ("x", "y"), "different_line")
    uv = [xy_to_uv(p["pixel"], front.scale, front.n) for p in probes]
    axis = int(line["image_axis"] == "y")
    require(len({p[1-axis] for p in uv}) == 1 and uv[0][axis] != uv[-1][axis], "different_line")
    # Use the exact published binary coordinates, not idealised quarter steps.
    positions = [(p[axis]-uv[0][axis])/(uv[-1][axis]-uv[0][axis]) for p in uv]
    require(all(a < b for a, b in zip(positions, positions[1:])), "different_line")
    for p, station in zip(uv, probes):
        i, w = front.first(p)
        require(i == station["triangle"] and
                float(blend(w, front.tri(i)[1])) == station["depth_m"], "different_front_hit")
    ends = [uv[0], uv[-1]]
    spans = []
    path = _profile(front, ends, mesh["material_slots"], observation["point"]["material_slot"],
                    spans_out=spans)
    require(path == line["front_path"], "different_front_path")
    return ends, positions, spans


def _intervals(front, side, material, *, diagnose=True):
    ends, positions, spans = material
    results, witnesses = [], []
    for start, stop in zip(positions, positions[1:]):
        covered, result, witness = start, "visible", {}
        for a, b, face in spans:
            lo, hi = max(start, a), min(stop, b)
            if hi <= lo:
                continue
            require(covered == lo, "profile_gap")
            covered = hi
            if result == "occluded":
                continue
            tri = front.tri(face)[0]
            weights = [bary(tri, mix((1-t, t), ends)) for t in (lo, hi)]
            require(all(min(w) >= 0 for w in weights), "different_front_path")
            state = _piece(side, face, weights, witness if diagnose else None)
            if state == "occluded" or result == "visible":
                result = state
        require(covered == stop, "profile_gap")
        if witness:
            witnesses.append(_confirm_blocker(front, side, witness, len(results)))
        results.append(result)
    return results, witnesses


def _trace(surface, observation, work):
    mesh = surface.mesh
    front, side = (Projection(mesh["world"], mesh["triangles"], surface.source["views"][k],
                              surface.cameras[k]["clip"], work) for k in ("front", "oblique"))
    return _intervals(front, side, _material(front, mesh, observation))


def verify_trace(surface, observation, *, deadline):
    """For a previously verified current snapshot. Work limits fail closed."""
    work = Work(deadline)
    try:
        reasons, witnesses = _trace(surface, observation, work)
        work.use("depth_tests", 0, 65536)
    except Unproved as exc:
        if str(exc) not in ("budget_exceeded", "profile_complexity"):
            raise
        reasons, witnesses = [str(exc)] * 4, []
    intervals = [r if r in ("visible", "occluded") else "unknown" for r in reasons]
    status = ("visible" if all(i == "visible" for i in intervals) else
              "occluded" if "occluded" in intervals else "unknown")
    return dict(status=status, intervals=intervals, reasons=reasons, work=work.counts,
                witnesses=witnesses)
