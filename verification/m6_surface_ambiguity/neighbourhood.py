"""How sensitive is a point explanation to the coordinate shown to a person?

Only affine depths on one material triangle in an orthographic camera. This
is a post-hoc geometric bound. It is not a first-hit, permissions or source
check. All numbers are exact for the supplied binary or rational quantities.
"""
from fractions import Fraction as F
from hashlib import sha256
import json
from math import floor
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_profile
from integer_surface import need


def scalar(value):
    need(type(value) in (F, int, float))
    return F(value)


def weights(tri, q):
    """Affine weights of a projected point. Triangles may have either winding."""
    (ax, ay), (bx, by), (cx, cy) = tri
    x, y = q
    den = (bx-ax)*(cy-ay)-(cx-ax)*(by-ay)
    need(den != 0)
    b = ((x-ax)*(cy-ay)-(cx-ax)*(y-ay))/den
    c = ((bx-ax)*(y-ay)-(x-ax)*(by-ay))/den
    return 1-b-c, b, c


def span(lo, hi):
    """Smallest absolute value in the closed interval, including a possible zero."""
    return max(F(0), lo, -hi)


def bounds(vertices_px, centre_px, a_mm, b_mm, radius_px):
    """A *closed* square. Touching an edge abstains from this single-face test."""
    need(len(vertices_px) == len(a_mm) == len(b_mm) == 3)
    xy = [tuple(map(scalar, p)) for p in vertices_px]
    x, y = map(scalar, centre_px)
    a, b = (list(map(scalar, side)) for side in (a_mm, b_mm))
    r = scalar(radius_px)
    need(r >= 0)
    corners = [weights(xy, (x+dx, y+dy)) for dx in (-r, r) for dy in (-r, r)]
    if min(map(min, corners)) <= 0:
        return None

    def eval_at(z, w):
        return sum(t*u for t, u in zip(z, w, strict=True))
    left = [eval_at(a, w) for w in corners]
    right = [eval_at(b, w) for w in corners]
    diff = [u-v for u, v in zip(left, right, strict=True)]
    # Same perturbation in both alternatives. A continuous affine interval
    # attains its extremes at corners. Independent perturbations form a box
    # in four dimensions and can only reduce the guaranteed separation.
    shared = span(min(diff), max(diff))
    separate = span(min(left)-max(right), max(left)-min(right))
    need(0 <= separate <= shared)
    return dict(shared=shared, independent=separate,
                min_barycentric=min(map(min, corners)))


def display_bound(exact):
    """Round only the public lower bound, towards zero."""
    return floor(exact*10**9)/10**9


def example(blob, radius_px=F(1, 2)):
    check_profile.calculate(blob)
    p = blob["comparisons"]["different"]["witness"]
    vertex = {i: list(map(F, a)) for i, *a in blob["vertices"]}
    tri = [vertex[i] for i in p["ordered_vertices"]]
    m = F(blob["mm_per_pixel"])
    xy = [(320+v[0]/m, 320-v[1]/m) for v in tri]
    moving = set(blob["profile"]["moving"])

    def field(k):
        return [v[2]-v[k] if i in moving else F(0)
                for i, v in zip(p["ordered_vertices"], tri, strict=True)]
    data = bounds(xy, p["origin_xy_px"], field(3), field(4), radius_px)
    note = dict(status="unknown", model="one_material_triangle_orthographic",
                radius_px_per_axis=float(radius_px), authorizes_nothing=True,
                visibility_requires_separate_check=True, preserves_point_identity=False)
    if data is not None:
        note.update(status="conditional_numeric_separation",
                    same_perturbation_min_mm=display_bound(data["shared"]),
                    independent_perturbations_min_mm=display_bound(data["independent"]),
                    min_barycentric=display_bound(data["min_barycentric"]))
    return note


def check():
    raw = (HERE/"profile.json").read_bytes().replace(b"\r\n", b"\n")
    need(sha256(raw).hexdigest() == check_profile.PIN)
    return example(json.loads(raw))


if __name__ == "__main__":
    print(json.dumps(check(), indent=2, allow_nan=False))
