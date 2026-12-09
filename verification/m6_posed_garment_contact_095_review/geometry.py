"""Distance and strict crossing checks on evaluated, registered triangle arrays in world metres."""
import numpy as np


def dot(a, b):
    return np.einsum("ij,ij->i", a, b)


def ratio(a, b):
    return np.divide(a, b, out=np.zeros_like(a), where=b != 0)


def point_edge(p, a, edge):
    delta = p - a
    t = np.clip(ratio(dot(delta, edge), dot(edge, edge)), 0, 1)
    return np.linalg.norm(delta - edge*t[:, None], axis=1)


def face_distance(a, b):
    count = len(a)
    best = np.full(count, np.inf)
    for face, vertices in ((a, b), (b, a)):
        e, f = face[:, 1] - face[:, 0], face[:, 2] - face[:, 0]
        n = np.cross(e, f)
        nn = dot(n, n)
        assert np.all(nn > 0)
        for p in vertices.transpose(1, 0, 2):
            v = p - face[:, 0]
            u = dot(np.cross(v, f), n) / nn
            w = dot(np.cross(e, v), n) / nn
            inside = (u >= 0) & (w >= 0) & (u+w <= 1)
            best = np.minimum(best, np.where(inside, np.abs(dot(v, n)) / np.sqrt(nn), np.inf))
    for i in range(3):
        p = a[:, i]
        u = a[:, (i+1) % 3] - p
        for j in range(3):
            q = b[:, j]
            v = b[:, (j+1) % 3] - q
            for distance in (point_edge(p, q, v), point_edge(p+u, q, v),
                             point_edge(q, p, u), point_edge(q+v, p, u)):
                best = np.minimum(best, distance)
            d = q - p
            n = np.cross(u, v)
            nn = dot(n, n)
            s = ratio(dot(np.cross(d, v), n), nn)
            t = ratio(dot(np.cross(d, u), n), nn)
            interior = (nn > 0) & (s >= 0) & (s <= 1) & (t >= 0) & (t <= 1)
            best = np.minimum(best, np.where(interior, np.linalg.norm(-d+s[:,None]*u-t[:,None]*v, axis=1), np.inf))
    return best


def strict_cross(a, b):
    for plane, edges in ((a, b), (b, a)):
        e, f = plane[1]-plane[0], plane[2]-plane[0]
        n = np.cross(e, f)
        nn = n @ n
        signed = (edges-plane[0]) @ (n/np.sqrt(nn))
        for i in range(3):
            j = (i+1) % 3
            if min(signed[i], signed[j]) >= -1e-9 or max(signed[i], signed[j]) <= 1e-9:
                continue
            v = edges[i] + signed[i]/(signed[i]-signed[j])*(edges[j]-edges[i]) - plane[0]
            u, w = np.cross(v, f) @ n / nn, np.cross(e, v) @ n / nn
            if min(u, w, 1-u-w) > 1e-8:
                return True
    return False


def contacts(points, triangles, sleeve, arm):
    a, b = points[triangles[sleeve]], points[triangles[arm]]
    lo_a, hi_a = a.min(1), a.max(1)
    lo_b, hi_b = b.min(1), b.max(1)

    def boxes(radius):
        mask = np.ones((len(a), len(b)), dtype=bool)
        for axis in range(3):
            mask &= hi_a[:, axis, None] + radius >= lo_b[:, axis]
            mask &= lo_a[:, axis, None] - radius <= hi_b[:, axis]
        return np.nonzero(mask)

    ai, bi = boxes(1e-12)
    crossing = sorted((int(sleeve[i]), int(arm[j])) for i, j in zip(ai, bi) if strict_cross(a[i], b[j]))
    if crossing:
        return crossing, 0.0
    radius = .001
    while radius <= 1:
        ai, bi = boxes(radius)
        if len(ai):
            minimum = face_distance(a[ai], b[bi]).min()
            # Every omitted pair is separated by more than this radius on at least one axis.
            if minimum <= radius:
                return [], float(minimum*1000)
        radius *= 2
    raise ArithmeticError("No minimum certified within the search radius")
