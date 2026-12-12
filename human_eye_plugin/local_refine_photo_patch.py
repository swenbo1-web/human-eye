"""Bounded local propagation inside already visible, writable Linear supports."""
from collections import Counter, defaultdict
from fractions import Fraction
from time import perf_counter_ns

import numpy as np


def neighbours(xy):
    x, y = xy
    return (x-1, y), (x+1, y), (x, y-1), (x, y+1)


def envelope(keys, delta):
    """A search bound only. No authority or colour propagates here."""
    index = {tuple(map(int, p)): i for i, p in enumerate(keys)}
    seeds = {p: i for p, i in index.items() if delta[i].any()}
    pool = set(seeds)
    for _ in range(2):
        pool |= {q for p in pool for q in neighbours(p) if q in index}
    return sorted(index[p] for p in pool)


def sample(rgb, points):
    # Image coordinates are measured from pixel boundaries.
    base = np.floor(points-.5).astype(np.int64)
    x, y = base.T
    u, v = (points - .5 - base).T
    if not ((base >= 0).all() and (base+1 < rgb.shape[:2][::-1]).all()):
        raise ValueError("local_refine_colour_incomplete_bilinear_support")
    return sum(rgb[y+j, x+i] * ((u if i else 1-u) * (v if j else 1-v))[:, None]
               for i in (0, 1) for j in (0, 1))


def paired_signals(points, cameras, images):
    views = []
    for role in ("front", "oblique"):
        camera = cameras[role]
        basis = np.asarray(camera["world_camera"], dtype=float)
        size = np.asarray(camera["full_resolution"])
        local = (points - basis[:3, 3]) @ basis[:3, :3]
        xy = size*.5 + local[:, :2] * [1, -1] * (size[0] / camera["scale"])
        current, history = images[role]
        views.append(sample(history, xy) - sample(current, xy))
    return np.stack(views, axis=1)


def _cross(a, b, p):
    return (b[0]-a[0])*(p[1]-a[1]) - (b[1]-a[1])*(p[0]-a[0])


def _interval(triangle, a, b):
    """Exact intersection of the centre-to-centre line with one UV triangle."""
    orient = _cross(*triangle)
    if not orient:
        return None
    low, high = 0, 1
    for left, right in zip(triangle, triangle[1:]+triangle[:1]):
        s = _cross(left, right, a)*orient
        t = _cross(left, right, b)*orient
        if max(s, t) < 0:
            return None
        if s < 0:
            low = max(low, s/(s-t))
        if t < 0:
            high = min(high, s/(s-t))
    return (low, high) if low < high else None


def _island(root, remaining, graph):
    found = {root}
    stack = [root]
    while stack:
        for other in graph[stack.pop()]:
            if other in remaining and other not in found:
                found.add(other)
                stack.append(other)
    return found


def links(current, wh, cells, owners, guard):
    """Require one chart per tap and continuous UV and native edges on every step."""
    triangles, sides = {}, defaultdict(list)
    chart, graph = defaultdict(set), defaultdict(set)
    for f in sorted({f for rows in cells.values() for f in rows}):
        guard()
        tri = [tuple(Fraction(float(u))*int(scale) for u, scale in zip(row, wh))
               for row in current["uv"][current["loops"][f]]]
        triangles[f] = tri
        ids = list(map(int, current["faces"][f]))
        for i in range(3):
            p, q = ids[i-1], ids[i]
            sides[min(p, q), max(p, q)].append((f, p, q, tri[i-1], tri[i], tri[(i+1) % 3]))
    for rows in sides.values():
        if len(rows) != 2:
            continue
        (f, i, j, u, v, w), (g, k, m, x, y, z) = rows
        if (i, j, u, v) == (m, k, y, x) and _cross(u, v, w)*_cross(u, v, z) < 0:
            chart[f].add(g)
            chart[g].add(f)
    usable = {p for p, faces in cells.items() if owners[p] in faces
              and len(_island(owners[p], faces, chart)) == len(faces)}
    centres = {p: tuple(Fraction(2*x+1, 2) for x in p) for p in usable}
    for p in sorted(usable):
        guard()
        for q in neighbours(p):
            if q < p or q not in usable:
                continue
            # Each point of the segment is in at least one tap's full support.
            spans = []
            for f in set(cells[p]) | set(cells[q]):
                span = _interval(triangles[f], centres[p], centres[q])
                if span:
                    spans.append((*span, f))
            spans.sort()
            if not spans or spans[0][0] != 0 or spans[-1][1] != 1:
                continue
            if spans[0][2] != owners[p] or spans[-1][2] != owners[q]:
                continue
            if all(a[1] == b[0] and b[2] in chart[a[2]] for a, b in zip(spans, spans[1:])):
                graph[p].add(q)
                graph[q].add(p)
    return usable, graph


def _grow(seeds, graph, valid, colours, rgb_step, excluded):
    path = {p: (0, None) for p in seeds if p in valid and p not in excluded}
    for hop in (1, 2):
        additions = {}
        for p in sorted(k for k, row in path.items() if row[0] == hop-1):
            for q in sorted(graph[p]):
                if q in excluded or q in path or q not in valid:
                    continue
                change = colours[q] - colours[p]
                if abs(change @ rgb_step) <= rgb_step @ rgb_step:
                    additions.setdefault(q, (hop, p))
        path.update(additions)
    return path


def proposals(step, evidence, chart_cells, graph, colours, guard):
    """Estimate a signed median independently in each proven four-connected core."""
    pending = set(step) & chart_cells
    groups, claims = [], Counter()
    cores = set(pending)
    while pending:
        guard()
        seed = _island(min(pending), pending, graph)
        pending -= seed
        initial = np.array([step[p] for p in sorted(seed)], dtype=np.int64)
        vector = np.trunc(np.median(initial, axis=0)).astype(np.int64)
        rec = dict(component=len(groups), seed_count=len(seed), step_rgb=vector.tolist())
        groups.append((rec, seed, vector, set()))
        if not vector.any() or ((initial.max(0) > 0) & (initial.min(0) < 0)).any():
            rec["reason"] = "inconsistent_or_zero_core"
            continue
        scale = np.median([evidence[p] @ vector for p in sorted(seed)], axis=0)
        rec["median_projection"] = scale.tolist()
        if not (scale > 0).all():
            rec["reason"] = "unverified_core_contrast"
            continue
        valid = groups[-1][3]
        neighbourhood = seed.copy()
        for _ in range(2):
            neighbourhood |= {q for p in neighbourhood for q in graph[p] if q not in cores}
        for p in neighbourhood:
            rgb = evidence[p]
            signal = rgb @ vector
            if (not ((rgb[:, vector != 0] * vector[vector != 0]) > 0).all()
                    or not (signal*4 >= scale).all()):
                continue
            shifted = colours[p] + vector
            if (shifted >= 0).all() and (shifted <= 255).all():
                valid.add(p)
        if not seed.issubset(valid):
            # Do not link a component through a seed whose final direction is ambiguous.
            rec["reason"] = "ambiguous_projected_seed_direction_or_gamut"
            valid.clear()
            continue
        claims.update(_grow(seed, graph, valid, colours, vector, set()).keys())
    overlaps = {p for p, count in claims.items() if count != 1}
    rows = {}
    for rec, seed, vector, valid in groups:
        guard()
        path = _grow(seed, graph, valid, colours, vector, overlaps)
        rec["steps"] = [sum(distance == n for distance, _ in path.values()) for n in (0, 1, 2)]
        for p, (hop, predecessor) in path.items():
            rows[p] = (rec["component"], vector, hop, predecessor)
    return rows, [g[0] for g in groups], len(overlaps)


def apply(current, before, data, footprint, guard):
    """Build one draft using only the eligible subset of the checked search envelope."""
    t0 = perf_counter_ns()
    step, owners, evidence = data
    h, w = before.shape[:2]

    def key(row):
        x, y = row["texel_top_left"]
        return x, h-1-y

    cells = {key(r): r["native_faces"] for r in footprint["proposed"]}
    usable, graph = links(current, (w, h), cells, owners, guard)
    footprint["unknown_texels"] += len(set(cells) - usable)
    colours = {p: before[p[1], p[0], :3].astype(np.int64) for p in usable}
    assignments, groups, overlaps = proposals(step, evidence, usable, graph, colours, guard)
    applied, faces = [], set()
    after = before.copy()
    mask = np.zeros((h, w), dtype=bool)
    for item in footprint["proposed"]:
        xy = key(item)
        if xy not in assignments:
            reason = "unverified_uv_island" if xy not in usable else "no_coherent_two_view_path"
            footprint["retained"].append({**item, "reason": reason})
            footprint["reasons"][reason] = footprint["reasons"].get(reason, 0) + 1
            continue
        x, y = xy
        group, vector, distance, source = assignments[xy]
        mask[y, x] = True
        faces.update(item["native_faces"])
        after[y, x, :3] = colours[xy] + vector
        applied.append({**item, "delta_rgb": vector.tolist(), "hops": distance, "component": group,
                        "from_top_left": [source[0], h-1-source[1]] if source else None})
    footprint.update(proposed=applied, proposed_texels=len(applied),
                     unchanged_atlas_difference_texels=footprint["atlas_differing_texels"]-len(applied))
    footprint["coherent_support"] = {
        "seed_footprints": len(set(cells) & step.keys()), "verified_seed_charts": len(usable & step.keys()),
        "eligible_envelope": len(cells), "graph_edges": sum(map(len, graph.values()))//2,
        "ambiguous_claims": overlaps, "components": groups, "propagation_ns": perf_counter_ns()-t0,
        "domain": "Envelope tested before growth. Unreached cells are unchanged, not established damage."}
    return after, mask, sorted(faces)


def halving_evidence(measured):
    """Only a real, measured worsening can justify a second read-only render."""
    if (measured.get("status") != "measured" or not measured.get("photo_estimate")
            or "uniform_half" in measured or set(measured.get("views", {})) != {"front", "oblique"}):
        return None
    if not any(v["regions"]["whole"]["max_error_increase_dn"] for v in measured["views"].values()):
        return None
    return {"initial_views": measured["views"], "initial_render_process": measured["render_process"],
            "initial_renders": measured["renders_completed"],
            "rule": "One uniform halving toward zero across each component with the same verified support."}


def response_choice(views, groups):
    """Use complete RGB counts in both original-light views, never sample coordinates."""
    if set(views) != {"front", "oblique"}:
        raise ValueError("local_refine_colour_incomplete_view_pair")
    worse = set()
    for view in views.values():
        counts = view.get("regression_counts_rgb")
        whole = view["regions"]["whole"]
        n = whole["mixed_channels"] + whole["farther_only"]
        if (not isinstance(counts, list) or len(counts) != 3
                or any(type(k) is not int or not 0 <= k <= n for k in counts)
                or n != view.get("regression_pixels") or sum(counts) < n
                or bool(n) != bool(whole["max_error_increase_dn"])):
            raise ValueError("local_refine_colour_channel_evidence_inconsistent")
        worse.update(c for c, value in enumerate(counts) if value)
    if len(worse) != 1 or len(groups) != 1:
        return None
    channel, = worse
    step = groups[0]["step_rgb"]
    if abs(step[channel]) >= 2 and any(abs(s) >= 2 for i, s in enumerate(step) if i != channel):
        return channel
    return None


def recheck_direction(token, data, vector):
    """Certify the same seeds, observations and exact predecessor edges. Never grow again."""
    before = token["before"]
    height = before.shape[0]
    steps, _, evidence = data
    rows = token["footprint"]["proposed"]
    keys = {tuple(r["texel_top_left"]): r["hops"] for r in rows}
    points = [(x, height-1-y) for x, y in keys]
    if not points or len(keys) != len(rows) or any(p not in evidence for p in points):
        return None
    seeds = [i for i, p in enumerate(points) if p in steps]
    if not seeds or seeds != [i for i, r in enumerate(rows) if r["hops"] == 0]:
        return None
    signals = np.stack([evidence[p] for p in points])
    if signals.shape != (len(points), 2, 3) or not np.isfinite(signals).all():
        return None
    if not (signals[:, :, vector != 0] * vector[vector != 0] > 0).all():
        return None
    projection = signals @ vector
    median = np.median(projection[seeds], axis=0)
    if not (median > 0).all() or not (projection*4 >= median).all():
        return None
    limit = int(vector @ vector)
    peak = 0
    for row in rows:
        x, y = row["texel_top_left"]
        old = before[-1-y, x, :3].astype(np.int64)
        if np.any(old + vector < 0) or np.any(old + vector > 255):
            return None
        if row["hops"]:
            u, v = row["from_top_left"]
            if keys.get((u, v)) != row["hops"]-1 or abs(x-u)+abs(y-v) != 1:
                return None
            peak = max(peak, abs(int((before[-1-v, u, :3] - old) @ vector)))
            if peak > limit:
                return None
    return {"points": len(points), "seeds": len(seeds), "step_rgb": vector.tolist(),
            "seed_median_projection": median.tolist(),
            "minimum_projection_ratio": (projection.min(axis=0)/median).tolist(),
            "maximum_edge_ratio": peak/limit}


def halve(token, initial=None, data=None):
    """Change the dose only. Never resample, cross a boundary, or drop individual cells."""
    support = token["footprint"]["coherent_support"]
    if support.get("uniform_half_applied"):
        raise ValueError("local_refine_colour_uniform_halving_already_applied")
    groups = support["components"]
    reduced = [np.trunc(np.asarray(g["step_rgb"])/2).astype(np.int64) for g in groups]
    proposed = token["footprint"]["proposed"]
    if not proposed or any(not reduced[row["component"]].any() for row in proposed):
        return False
    if initial is not None:
        channel = response_choice(initial["initial_views"], groups)
        initial["kept_channel"] = None
        if channel is not None:
            reduced[0][channel] = 0
            initial["kept_channel"] = "RGB"[channel]
            initial["rule"] = "Hold the sole worsening channel unchanged. Recheck the same paths at the remaining half dose."
            initial["direction_check"] = recheck_direction(token, data, reduced[0])
            if initial["direction_check"] is None:
                initial["stop"] = "photo_adjusted_direction_unverified"
                return False
    for row in proposed:
        x, y = row["texel_top_left"]
        old = token["before"][-1-y, x, :3].astype(np.int64)
        now = token["after"][-1-y, x, :3]
        group = row["component"]
        if row["delta_rgb"] != groups[group]["step_rgb"] or not np.array_equal(now-old, row["delta_rgb"]):
            raise ValueError("local_refine_colour_group_step_mismatch")
        row["full_delta_rgb"] = row["delta_rgb"]
        row["delta_rgb"] = reduced[group].tolist()
        now[:] = old + reduced[group]
    for group, vector in zip(groups, reduced, strict=True):
        group["effective_step_rgb"] = vector.tolist()
    support["uniform_half_applied"] = True
    return True
