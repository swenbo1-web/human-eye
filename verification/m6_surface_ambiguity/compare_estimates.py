"""Read-only comparison on the declared material footprint after owner verification.

Research only. Inputs come from fresh, trusted host_audit.inspect_slot values,
not a client, tool argument or archived short ticket. No graph is registered
or edited. Distinct references remain distinct even for equal local effects.
"""
from dataclasses import asdict
from fractions import Fraction as F
from math import ceil, fsum
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]
from human_eye_plugin.reference_footprint import pair_delta
from human_eye_plugin.reference_snapshot import Surface
from precision_advice import review, _negative_fraction as negative


def require(value):
    if not value:
        raise ValueError("incompatible material evidence")


def metadata(scope):
    return {k: v for k, v in asdict(scope).items()
            if k not in {"historical_sha256", "pair_sha256"}}


def frozen(row):
    require(review(row)["status"] == "ideal_fraction_only")
    current, old, _, scope, study = row
    fraction = study["candidate"]["fraction"]
    report = study["report"]
    require(len(report["stations"]) == 5 and report["stations"][2]["primary"] is True)
    v = report["vertices"]
    require(scope.extent == "inside_box" and not set(v).intersection(scope.held))
    predicted = current.world.copy()
    predicted[v] += fraction*(old.world[v]-current.world[v])
    probe = Surface(dict(current.mesh, world=predicted), current.source, current.cameras)
    field = pair_delta(current, old)
    ideal = {i: -F(float(field[i]))*F(fraction) for i in v}
    return ideal, probe


def exposure(xs, threshold):
    """Fraction with |x|>threshold for an affine scalar on one triangle."""
    return sum(negative([threshold-s*v for v in xs]) for s in (-1, 1))


def location(front, history, predicted, face, weights):
    """Independently reproject each surface; never reuse an oblique pixel."""
    points = {}
    for k, mesh in (("current", front), ("history", history), ("estimate", predicted)):
        sub = points[k] = {}
        for title, view in (("front", mesh.front), ("oblique", mesh.side)):
            q = weights @ view.xy[mesh.faces[face]]
            triangle, w, depth = view.first(q)
            require(triangle == face and max(abs(w-weights)) < 1e-8)
            sub[title] = dict(pixel=q.tolist(), depth_mm=depth*1000.)
    change = points["estimate"]["front"]["depth_mm"]-points["current"]["front"]["depth_mm"]
    return dict(depth_change_mm=change, reprojections=points)


def sample(face, ids, j, left, right, a, b):
    w = np.full(3, .125)
    w[j] = .75
    l = location(left[0], left[1], a, face, w)
    r = location(right[0], right[1], b, face, w)
    pixel = l["reprojections"]["current"]["front"]["pixel"]
    x0, y0, x1, y1 = left[3].region
    require(x0 <= pixel[0] < x1 and y0 <= pixel[1] < y1)
    return dict(face=int(face), ordered_vertices=list(map(int, ids)),
                barycentric=w.tolist(), origin_xy_px=pixel,
                separate_analytical_checks=12, left=l, right=r,
                role="explanation_only_not_a_station_or_ticket")


def compare(left, right):
    """Local geometry only. No equality of identity, appearance or user goals."""
    base = dict(read_only=True, writes=0, trial_authorized=False, geometry_edit_authorized=False,
                health="unknown", preferred_reference=None, target_authorized=False,
                comparison="estimated_axial_displacement_on_shared_material",
                axis="registered_front_depth_positive_away", unit="mm")
    if left is None or right is None:
        return dict(base, status="unknown", reason="missing_estimate", effect=None)
    try:
        cur, _, anchor, sc, study = left
        other, _, pt, scope, other_study = right
        require(cur.source == other.source and cur.cameras == other.cameras and anchor == pt)
        require(metadata(sc) == metadata(scope))
        require(set(cur.mesh) == set(other.mesh) and
                all(np.array_equal(v, other.mesh[k]) for k, v in cur.mesh.items()))
        l, r = study["report"], other_study["report"]
        require(l["affected_faces"] == r["affected_faces"])
        f, a = frozen(left)
        g, b = frozen(right)
        ids = sorted(set(f) | set(g))
        changes = {i: f.get(i, F(0))-g.get(i, F(0)) for i in ids}
        maximum = max(map(abs, changes.values()))
        tol = F(sc.repeat_mm)
        faces = l["affected_faces"]
        active, affected, above = [], [], []
        witness = None
        for face in faces:
            indices = cur.faces[face]
            ds = [changes.get(int(i), F(0)) for i in indices]
            u, v, w = cur.world[indices]
            area = float(np.linalg.norm(np.cross(v-u, w-u))*5e5)
            require(area > 0)
            active.append(area)
            if not any(ds):
                continue
            affected.append(area)
            above.append(float(exposure(ds, tol))*area)
            for j in range(3):
                delta = abs((sum(ds)+5*ds[j])/8)
                if witness is None or witness[0] < delta:
                    witness = (delta, face, indices, j)
        marker = None
        if maximum:
            value, face, indices, j = witness
            marker = sample(face, indices, j, left, right, a, b)
            actual = abs(marker["left"]["depth_change_mm"]-marker["right"]["depth_change_mm"])
            require(abs(actual-float(value)) < 1e-8)
        effect = dict(identical_stations=l["stations"] == r["stations"],
                      identical_station_projections=l["sample_projection"] == r["sample_projection"],
                      same_target_source=sc.historical_sha256 == scope.historical_sha256,
                      count_different_vertices=sum(x != 0 for x in changes.values()),
                      faces=len(active), different_faces=len(affected),
                      reference_area_current_mm2=fsum(active), changed_area_mm2=fsum(affected),
                      peak_difference_upper_mm=ceil(maximum*10**10)/10**10,
                      comparison_scale_mm=float(tol), above_scale_mm2=fsum(above), witness=marker)
        return dict(base, status="different_estimates" if maximum else "same_local_estimate",
                    reason=None, effect=effect)
    except (KeyError, TypeError, AttributeError, IndexError, ArithmeticError, ValueError):
        return dict(base, status="unknown", reason="not_comparable", effect=None)
