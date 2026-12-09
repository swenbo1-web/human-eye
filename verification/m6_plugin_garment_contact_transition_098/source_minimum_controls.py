"""Exact finite-face and float32 ambiguity controls without a Blender asset."""

from fractions import Fraction as Q

import numpy as np

from human_eye_plugin import _surface_geometry_032 as exact
from human_eye_plugin import local_refine_contact as contact
from human_eye_plugin.posed_garment_contact_relation import inspect_pose
from human_eye_plugin.posed_garment_repair_minimum import classify, minimum_pose, verify_pose_separation


def mesh(name, points, triangles):
    faces = np.asarray(triangles)
    return {"object": name, "points": np.asarray(points, dtype=np.float32).astype(np.float64), "matrix": np.eye(4),
            "triangles": faces, "polygons": np.arange(len(faces)), "loops": np.arange(faces.size).reshape(faces.shape)}


def picture(garment, arm, extra_arm=()):
    meshes = {"sleeve": mesh("sleeve", garment, [[0, 1, 2]]),
              "arm": mesh("arm", [*arm, *extra_arm], [[0, 1, 2], [3, 4, 5]] if extra_arm else [[0, 1, 2]])}
    roles = {"sleeve": [0], "arm": list(range(len(meshes["arm"]["triangles"])))}
    return {"meshes": meshes, "inspection": inspect_pose(meshes, roles, 1. / 1024., lambda _s: None)}, roles


def exact_intersects(a, b):
    scene = [[tuple(Q(x) for x in point) for point in face] for face in (a, b)]
    scale = max(x.denominator for face in scene for point in face for x in point)
    one, two = [tuple(tuple(int(x * scale) for x in point) for point in face) for face in scene]
    return bool(exact.intersection(one, two, contact._Budget()))


def minimum_control():
    arm = [[-2, -2, 1], [2, -2, 1], [0, 2, 1]]
    garment = [[0, .125, 0], [-1, 0, 2], [1, 0, 2]]
    source, roles = picture(garment, arm)
    relation = classify(source, 1. / 1024.)
    assert relation["state"] == "certified_crossing", relation
    assert relation["certified_pairs"][0]["opposite_side_interval_signs"] in ([1, -1], [-1, 1])
    result = minimum_pose(source, roles, 0, [0, 0, 2], 1. / 1024.)
    assert result["status"] == "estimated", result
    assert result["ideal_weight_bracket"][0] == .5
    assert 0.5 < result["weight"] < 0.50001
    replay, _ = picture([[0, .125, 2. * result["weight"]], *garment[1:]], arm)
    assert verify_pose_separation(replay, roles, 0, 1. / 1024.)["status"] == "certified_separation"
    peak_too_short = minimum_pose(source, roles, 0, [0, 0, .5], 1. / 1024.)
    assert peak_too_short["reason"] == "cloth_peak_does_not_certify_separation", peak_too_short

    later = [[-2, -2, 1.75], [2, -2, 1.75], [0, 2, 1.75]]
    source, roles = picture(garment, arm, later)
    blocked_peak = minimum_pose(source, roles, 0, [0, 0, 1.5], 1. / 1024.)
    assert blocked_peak["reason"] == "cloth_peak_does_not_certify_separation", blocked_peak


def finite_exit_control():
    # Lateral movement clears the finite arm while the vertex stays below its plane.
    arm = [[-.25, -.25, 1], [.25, -.25, 1], [0, .25, 1]]
    garment = [[0, 0, 0], [-.125, 0, 2], [.125, 0, 2]]
    source, roles = picture(garment, arm)
    result = minimum_pose(source, roles, 0, [2, 0, 0], 1. / 1024., moved_error=[0, 0, 0])
    assert result["status"] == "certified", result
    assert 0 < result["ideal_weight_bracket"][0] <= result["weight"] < .25


def rounding_controls():
    arm = [[-2, -2, 1], [2, -2, 1], [0, 2, 1]]
    point = [[0, 0, 1], [-1, 0, 2], [1, 0, 2]]
    epsilon = Q(1, 1 << 26)
    near_inside = [[0, 0, 1 - epsilon], *point[1:]]
    near_outside = [[0, 0, 1 + epsilon], *point[1:]]
    assert np.array_equal(np.asarray(near_inside, dtype=np.float32), np.asarray(near_outside, dtype=np.float32))
    assert exact_intersects(near_inside, arm) and not exact_intersects(near_outside, arm)
    source, roles = picture(point, arm)
    assert classify(source, 1. / 1024.)["state"] == "boundary_contact"
    assert minimum_pose(source, roles, 0, [0, 0, 1], 1. / 1024.)["weight"] == 0

    # A genuinely transverse encoded line can still lack strict side signs
    # when the nearby finite plane and vertex have overlapping rounding cells.
    low = float(np.nextafter(np.float32(1.), np.float32(0.)))
    slight = [[0, 0, low], [-1, 0, 2], [1, 0, 2]]
    tilted = [*arm[:2], [0, 2, low]]
    source, roles = picture(slight, tilted)
    assert source["inspection"]["marginal_intersection_pairs"] == 1
    relation = classify(source, 1. / 1024.)
    assert relation["state"] == "encoded_contact_uncertain", relation
    assert minimum_pose(source, roles, 0, [0, 0, 1], 1. / 1024.)["weight"] == 0.

    positive = [[0, -.5, 1], *slight[1:]]
    displacement = Q(7, 1 << 28)
    unrounded_below = [[0, -.5, 1 - displacement], *positive[1:]]
    assert np.array_equal(np.asarray(positive, dtype=np.float32), np.asarray(unrounded_below, dtype=np.float32))
    assert not exact_intersects(positive, tilted) and exact_intersects(unrounded_below, tilted)
    source, roles = picture(positive, tilted)
    assert classify(source, 1. / 1024.)["state"] == "clear"
    readback = verify_pose_separation(source, roles, 0, 1. / 1024.)
    assert readback["status"] == "encoded_clear_rounding_unresolved", readback


if __name__ == "__main__":
    minimum_control()
    finite_exit_control()
    rounding_controls()
    print("098 finite-face and minimum-dose source controls passed")
