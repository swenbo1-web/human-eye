"""Independent exact checks for the centred square on three synthetic graphs.

All inputs are the existing numeric record and the generators already pinned
to the captured arrays. No connection, new mesh, ticket, or edit is created.
"""
from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path
from struct import pack
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from integer_surface import need
from neighbourhood import display_bound
import check_profile
import patch_limit
import visible_region as all_mesh


def source():
    raw = (HERE/"profile.json").read_bytes().replace(b"\r\n", b"\n")
    need(sha256(raw).hexdigest() == check_profile.PIN)
    data = json.loads(raw)
    check_profile.calculate(data)
    xyz = []
    for i, (case, pin) in enumerate(all_mesh.VERTEX_PINS.items()):
        points, faces = all_mesh.repeat(case)
        need(sha256(b"".join(pack("<3f", *v) for v in points)).hexdigest() == pin)
        need(sha256(b"".join(pack("<3I", *t) for t in faces)).hexdigest() == all_mesh.TOPOLOGY)
        xyz.append([tuple(map(F, v)) for v in points])
        need(all(a[:2] == b[:2] for a, b in zip(xyz[0], xyz[i], strict=True)))
    # This record encodes the full move on the listed vertices only.
    info = data["profile"]
    allowed = set(info["domain"])
    active = set(info["moving"])
    subset = {i: faces[i] for i in allowed}
    need({i for i, tri in enumerate(faces) if active.intersection(tri)} == allowed)
    need(all(tuple(t) == faces[i] for i, *t in data["triangles"]))
    material = {}
    for i, x, y, z, left, right, _ in data["vertices"]:
        need([F(v) for v in (x, y, z)] == [1000*j for j in xyz[0][i]])
        need(F(left) == xyz[1][i][2]*1000 and F(right) == xyz[2][i][2]*1000)
        u, v, _ = xyz[0][i]
        value = (F(left)-F(right)) if i in active else F(0)
        material[i] = (320+640*u/all_mesh.WIDTH, 320-640*v/all_mesh.WIDTH, value)
    hit = data["comparisons"]["different"]["witness"]
    center = tuple(map(F, hit["origin_xy_px"]))
    return material, subset, center, hit["face"], xyz, faces


def cross(a, b, c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def crop(poly, centre, half):
    """Sutherland-Hodgman against a *closed* square, carrying field values."""
    for axis, value in enumerate(centre):
        for sense in (-1, 1):
            out = []
            for i, v in enumerate(poly):
                a = poly[i-1]
                va = sense*(a[axis]-value)-half
                vb = sense*(v[axis]-value)-half
                if (va > 0) != (vb > 0):
                    out.append(tuple((u*vb-w*va)/(vb-va) for u, w in zip(a, v, strict=True)))
                if vb <= 0:
                    out.append(v)
            poly = out
    return poly


def clip_record(chart, faces, center, half, sign):
    area = F(0)
    values = []
    touched = set()
    partial = 0
    for face, tri in faces.items():
        poly = crop([chart[i] for i in tri], center, half)
        if not poly:
            continue
        touched.add(face)
        size = abs(sum(cross(poly[0], poly[j-1], poly[j]) for j in range(2, len(poly))))/F(2)
        area += size
        partial += int(size > 0)
        values.extend(sign*p[2] for p in poly)
    need(half > 0 and area == 4*half*half)
    return min(values), touched, partial


def occupies(origin, x, y, p):
    # Membership in the closed convex sector of the triangle origin,x,y.
    s = cross(origin, x, y)
    need(s)
    return cross(origin, x, p)*s >= 0 and cross(origin, p, y)*s >= 0


def compatible(points, first, second):
    """Projected intersections may contain their shared edge or vertex only."""
    common = set(first) & set(second)
    if not common:
        return all_mesh.separated([points[i] for i in first], [points[i] for i in second])
    if len(common) == 2:
        u, v = (points[i] for i in sorted(common))
        a, = set(first)-common
        b, = set(second)-common
        return cross(u, v, points[a])*cross(u, v, points[b]) < 0
    if len(common) == 1:
        # Nonempty overlap of two closed sectors of angle < pi necessarily
        # contains a boundary ray of at least one sector.
        origin = points[next(iter(common))]
        left, right = ([points[i] for i in ids if i not in common] for ids in (first, second))
        return (not any(occupies(origin, *left, p) for p in right) and
                not any(occupies(origin, *right, p) for p in left))
    return False


def projection(points, triangles, tested):
    """Check complete incident triangles, not just isolated station rays."""
    boxes = []
    for t in triangles:
        p, q, r = (points[i] for i in t)
        x, y = zip(p, q, r)
        boxes.append((min(x), min(y), max(x), max(y)))
    narrow = 0
    for f in tested:
        need(cross(*(points[j] for j in triangles[f])))
        x0, y0, x1, y1 = boxes[f]
        for j, (a, b, c, d) in enumerate(boxes):
            if f == j or x1 < a or c < x0 or y1 < b or d < y0:
                continue
            need(cross(*(points[k] for k in triangles[j])))
            need(compatible(points, triangles[f], triangles[j]))
            narrow += 1
    return narrow


def visible(vertices, faces, tested):
    looked = 0
    for mesh in vertices:
        for c, s in all_mesh.AXES.values():
            points = [(x*c-z*s, y) for x, y, z in mesh]
            scale = c*c+s*s
            for n in tested:
                for i in faces[n]:
                    x, y, z = mesh[i]
                    need(s*x+c*z < scale/4)
                    need(2*abs(points[i][0]) < all_mesh.WIDTH*scale)
                    need(2*abs(y) < all_mesh.WIDTH)
            looked += projection(points, faces, tested)
    return dict(views=len(vertices)*2, complete_source_faces=len(faces),
                full_local_triangles=sorted(tested),
                pair_checks=len(vertices)*2*len(tested)*(len(faces)-1),
                exact_narrow_tests=looked)


def analyse(chart, faces, centre, index, threshold):
    baseline = patch_limit.limit(chart, {index: faces[index]}, centre, threshold)
    result = patch_limit.limit(chart, faces, centre, threshold)
    split = patch_limit.limit(*patch_limit.split(chart, faces), centre, threshold)
    need(result and baseline and split)
    need(all(result[k] == split[k] for k in ("radius", "centre_field", "sign", "reason", "boundary")))
    need(result["reason"] == "gap" and result["radius"] >= baseline["radius"])
    r, sign = result["radius"], result["sign"]
    value, tested, _ = clip_record(chart, faces, centre, r, sign)
    need(value == threshold)
    u, v = result["boundary"]
    need(max(abs(x-y) for x, y in zip(centre, (u, v))) == r)
    # Independent determinant check on the published obstruction itself.
    a, b, c = (chart[i] for i in faces[result["boundary_face"]])
    w = [cross(o, p, (u, v))/cross(a, b, c) for o, p in ((b, c), (c, a), (a, b))]
    need(min(w) >= 0 and sum(w) == 1)
    need(sign*sum(weight*row[2] for weight, row in zip(w, (a, b, c))) == threshold)
    # The reported usable square is *closed*, strictly inside the bound.
    half = F(-((-2*r)//1)-1, 2)
    need(0 < half < r <= half+F(1, 2))
    smallest, inside, n = clip_record(chart, faces, centre, half, sign)
    need(smallest > threshold and inside <= tested)
    return dict(threshold_mm=float(threshold),
                one_face_radius_px=float(baseline["radius"]),
                open_supremum_px=float(r), exact_radius=str(r),
                boundary_px=[float(u), float(v)], boundary_face=result["boundary_face"],
                midpoint_subdivision_same=True, half_width_px=float(half),
                closed_side_px=float(half*2), side_in_front_plane_mm=float(half*2000*all_mesh.WIDTH/640),
                strict_gap_lower_mm=display_bound(smallest),
                covered_faces=n, independent_area_px2=float(4*half*half)), tested


def check():
    chart, faces, centre, index, meshes, triangles = source()
    studies, union = [], set()
    for threshold in (F(21, 1000), F(42, 1000)):
        report, tested = analyse(chart, faces, centre, index, threshold)
        studies.append(report)
        union |= tested
    return dict(centre_px=list(map(float, centre)), radius_scope="same front coordinate, square",
                tests=studies, geometry=visible(meshes, triangles, union),
                interpretation="conditional numerical separation, no perceptual threshold",
                trial_authorized=False, writes=0)


def compare_note(note, proof, profile):
    """Recheck the numerical part, independently of the host numerical adapter."""
    need(note["read_only"] is True and not note["trial_authorized"] and
         not note["edit_authorized"] and note["target"] is None and not note["writes"])
    need(note["status"] == "supported_difference" and note["unit"] == "mm" and
         note["axis"] == "registered_front_depth_positive_away" and
         note["scope"] == "shared_axial_estimate_only" and
         note["health"] == "unknown" and note["perceived_difference"] is None)
    case = proof["tests"][0]
    need(note["square_side_px"] == case["closed_side_px"] and
         note["minimum_separation_mm"] == case["strict_gap_lower_mm"] and
         note["covered_faces"] == case["covered_faces"] and
         note["comparison_scale_mm"] == case["threshold_mm"])
    delta = profile["comparisons"]["different"]
    need(note["faces"] == delta["faces"] and note["changed_faces"] == delta["different_faces"]
         and note["absolute_peak_upper_mm"] == delta["peak_difference_upper_mm"])
    need(note["reference_identity_equal"] is delta["same_target_source"] and
         note["stations_and_projections_equal"] is
         (delta["identical_stations"] and delta["identical_station_projections"]))
    step = profile["mm_per_pixel"]
    x, y = proof["centre_px"]
    need(note["offset_right_up_mm"] == [round((x-320)*step, 6), round((320-y)*step, 6)])
    depths = [s["reads"][1]["front"]["depth_m"]*1000 for s in profile["native"]]
    need(note["estimated_changes_mm"] == [round(z-depths[0], 9) for z in depths[1:]])


def replay():
    proof = check()
    raw = (HERE/"EFFECT.json").read_bytes().replace(b"\r\n", b"\n")
    need(sha256(raw).hexdigest() == "2ba3fa8c0336cfd954ec1ebef521bb9bd7f4330190434e57880bedd3d7d4145a")
    data = json.loads(raw)
    pairs = data["pairs"]
    need(data["independent"] == proof and len(pairs) == 10)
    for name, row in pairs.items():
        note = row["note"]
        need(row["length_bytes"] == len(json.dumps(note, separators=(",",":"))))
        if name in ("interior", "reverse"):
            continue
        expected = "equal_local_axial_effect" if name in ("distant", "self") else "unknown"
        need(note["status"] == expected and "estimated_changes_mm" not in note)
        need(not note["writes"] and note["target"] is None and not note["trial_authorized"]
             and not note["edit_authorized"] and note["read_only"] is True)
    forward, reverse = (pairs[k]["note"] for k in ("interior", "reverse"))
    need(forward == dict(reverse, estimated_changes_mm=reverse["estimated_changes_mm"][::-1]))
    compare_note(forward, proof, json.loads((HERE/"profile.json").read_bytes()))
    return proof


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2, allow_nan=False))
