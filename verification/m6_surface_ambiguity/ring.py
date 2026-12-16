"""Choose one *fixed* Steiner point per cut edge by dynamic programming.

Assumes a certified xy chart and a single registered target. Positive support is
editable, negative vertices are pinned. No zero-valued vertex is accepted. A
mixed triangle sees two cut edges, so the local compatibility graph has degree
at most two. Each open chain or cycle can be optimized exactly for its finite
additive costs before the independent motion fit. A failed gate has no fallback.
"""
from collections import defaultdict
import math
import numpy as np


class NoRoute(Exception):
    pass


def chain(weights, closed):
    """Max-sum on a path or cycle. Return source labels and the optimum value."""
    if not weights:
        raise NoRoute("no crossed face")
    n = weights[0].shape[0]
    states = np.full((n if closed else 1, n), -np.inf)
    if closed:
        np.fill_diagonal(states, 0.)
    else:
        states.fill(0.)
    paths = []
    for mat in weights:
        options = states[:, :, None]+mat[None, :, :]
        states = options.max(axis=1)
        paths.append(options.argmax(axis=1))
    if closed:
        end = start = int(np.diag(states).argmax())
    else:
        end, start = int(states[0].argmax()), 0
    optimum = states[start, end]
    if not np.isfinite(optimum):
        raise NoRoute("no discretized edge layout meets the angle floor")
    sequence = [end]
    for back in paths[::-1]:
        sequence.append(int(back[start, sequence[-1]]))
    sequence.reverse()
    if closed:
        if sequence[0] != sequence[-1]:
            raise ArithmeticError("inconsistent closure")
        sequence.pop()
    return sequence, float(optimum)


def _quality(corners, rows):
    """Smallest sine in each layout, in both rest and target states."""
    qual = np.inf
    for trial in (False, True):
        pts = corners[..., rows, :3].copy()
        if trial:
            pts[..., 2] += corners[..., rows, 3]
        along = np.roll(pts, -1, axis=-2)-pts
        lengths = np.linalg.norm(along, axis=-1)
        a = np.linalg.norm(np.cross(along[..., 0, :], along[..., 1, :]), axis=-1)
        vals = a[..., None]/(lengths*np.roll(lengths, 1, axis=-1))
        qual = np.minimum(qual, vals.min(axis=(-2, -1)))
    return qual


DIAG = np.array([[[0, 3, 4], [3, 1, 2], [3, 2, 4]],
                 [[0, 3, 4], [3, 1, 4], [1, 2, 4]]])


def layouts(order, first, second, x, ts, floor):
    """Try both diagonals. Maximize minimum angle before comparing support."""
    a, b, c = x[order]
    n = len(ts)
    points = np.empty((n, n, 5, 4))
    points[:, :, :3] = [a, b, c]
    for j, (i, k) in enumerate((first, second)):
        vertices = x[i, None, :]+ts[:, None]*(x[k]-x[i])
        points[:, :, 3+j] = vertices[:, None, :] if not j else vertices[None, :, :]
    A = _quality(points, DIAG[0])
    B = _quality(points, DIAG[1])
    diag = (A < B).astype(int)
    bad = np.maximum(A, B) < floor
    bad |= (points[:, :, 3:, 3] <= 1e-5).any(axis=2)
    # Area of the two triangles for which a lift is possible (or the lone
    # active triangle in the opposite sign pattern). All triangles share the
    # same parent plane, so projected and surface fractions coincide.
    u = ts[:, None]
    v = ts[None, :]
    retained = u*v if a[3] > 0 else 1.-(1.-u)*(1.-v)
    objective = retained*np.linalg.norm(np.cross((b-a)[:3], (c-a)[:3]))*.5
    objective[bad] = -np.inf
    return objective, diag


def refine(data, min_angle_deg=12., steps=32):
    """Preserve all original corners and the affine rest/target pair."""
    if not 0 < min_angle_deg < 60 or not 3 <= steps <= 64:
        raise ValueError("minimum angle or step budget")
    x, f, active, count = data
    if np.any(x[:, 3] == 0) or not np.array_equal(x[:, 3] > 0, active):
        raise NoRoute("requires a one-sided full mask")
    ts = np.arange(1, steps)/steps
    floor = math.sin(math.radians(min_angle_deg))
    graph = defaultdict(list)
    info = {}
    for j, face in enumerate(f):
        a = np.flatnonzero(active[face])
        if len(a) in (0, 3):
            continue
        single = int((a if len(a) == 1 else np.flatnonzero(~active[face]))[0])
        order = np.roll(face, -single)
        i, b, c = map(int, order)
        s, t = ((i, b), (i, c)) if active[i] else ((b, i), (c, i))
        weights, diag = layouts(order, s, t, x, ts, floor)
        info[j] = s, t, weights, diag, order.tolist()
        graph[s].append((j, t))
        graph[t].append((j, s))
    if not graph or any(len(v) > 2 for v in graph.values()):
        raise NoRoute("empty or non-manifold cut")
    labels, used = {}, set()
    value, cycles, paths = 0., 0, 0
    for start in sorted(graph, key=lambda i: (len(graph[i]), i)):
        if start in labels:
            continue
        nodes, costs = [start], []
        while True:
            incident = [(j, e) for j, e in graph[nodes[-1]] if j not in used]
            if not incident:
                break
            j, nb = min(incident)
            used.add(j)
            s, _, weights, _, _ = info[j]
            costs.append(weights if nodes[-1] == s else weights.T)
            nodes.append(nb)
        closed = nodes[-1] == start
        route, optimum = chain(costs, closed)
        value += optimum
        if closed:
            cycles += 1
            nodes.pop()
        else:
            paths += 1
        labels.update(zip(nodes, route, strict=True))
    if set(labels) != set(graph) or set(info) != used:
        raise ArithmeticError("missed incidence")
    xyz = x.tolist()
    cuts = {}
    for i, j in sorted(labels):
        t = float(ts[labels[i, j]])
        cuts[i, j] = len(xyz), t
        xyz.append(((1-t)*x[i]+t*x[j]).tolist())
    children, parents = [], []
    for j, face in enumerate(f):
        if j not in info:
            children.append(face.tolist())
            parents.append(j)
            continue
        s, t, _, diag, order = info[j]
        nodes = np.array(order+[cuts[s][0], cuts[t][0]])
        children.extend(nodes[DIAG[diag[labels[s], labels[t]]]].tolist())
        parents.extend([j]*3)
    mask = np.r_[active, np.zeros(len(cuts), dtype=bool)]
    out = np.array(xyz), np.array(children, int), mask, sum(i < count for i in parents)
    return out, cuts, parents, dict(cycles=cycles, paths=paths, retained_mm2=value,
                                   n_cuts=len(cuts), first=min(ts[list(labels.values())]),
                                   last=max(ts[list(labels.values())]))
