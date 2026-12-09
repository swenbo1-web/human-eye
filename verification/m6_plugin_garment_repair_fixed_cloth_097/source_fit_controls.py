"""Standalone exact-predicate controls for the fixed-cloth fit, with no asset input."""

import numpy as np

from human_eye_plugin.posed_garment_contact_relation import inspect_pose
from human_eye_plugin.posed_garment_repair_solve import solve


METRES_PER_UNIT = 1. / 1024.
REGISTERED = np.array([[0, 1, 2], [0, 2, 3], [0, 3, 4], [0, 4, 1], [1, 5, 6], [1, 6, 2]])
SLEEVE = np.array([[0., 0., .5], [-2., -2., .5], [2., -2., .5], [2., 2., .5], [-2., 2., .5],
                   [-4., -4., .5], [4., -4., .5], [-6., -5., 3.], [-4., -7., 3.]])
ARM = np.array([[-40., -40., 0.], [40., -40., 0.], [0., 40., 0.]])


def mesh(name, points, matrix, triangles, materials):
    return {"object": name, "points": points, "matrix": matrix, "triangles": triangles,
            "polygons": np.arange(len(triangles)), "loops": np.arange(triangles.size).reshape(triangles.shape),
            "materials": np.array(materials, dtype=np.int32)}


def pose(frame, depth, *, bend=False, attachment=None):
    points = SLEEVE.copy()
    points[0, 2] = depth
    if bend:
        points[3, 2] += .5
    rows = REGISTERED
    materials = [3] * len(REGISTERED)
    if attachment == "same_material_at_corner":
        rows = np.vstack([rows, [1, 7, 8]])
        materials.append(3)
    elif attachment == "other_material_at_edge":
        rows = np.vstack([rows, [5, 6, 8]])
        materials.append(7)
    if attachment and depth < 0.:
        points[[7, 8], 2] += 2.
    matrix = np.eye(4)
    matrix[:3, 3] = (frame * 4., -frame * 2., frame)
    meshes = {"sleeve": mesh("sleeve", points, matrix, rows, materials),
              "arm": mesh("arm", ARM, matrix, np.array([[0, 1, 2]]), [1])}
    roles = {"sleeve": list(range(len(rows))), "arm": [0]}
    return {"frame": frame, "meshes": meshes, "evaluated_world_from_native": {0: np.eye(3)},
            "inspection": inspect_pose(meshes, roles, METRES_PER_UNIT, lambda _stage: None)}


def run(samples, *, candidate=True, writable=(0,)):
    rows = range(len(samples[0]["meshes"]["sleeve"]["triangles"]))
    return solve(samples, rows, writable, METRES_PER_UNIT, fixed_cloth_anchors=candidate)


def main():
    cases = [pose(0., .5), pose(.25, -1.), pose(.5, -2.), pose(1., .5)]
    assert cases[1]["inspection"]["crossing_pairs"] == cases[2]["inspection"]["crossing_pairs"] == 4
    assert run(cases, candidate=False)["reason"] == "no_licensed_vertex_with_supported_outward_cloth_relief"
    fitted = run(cases)
    assert fitted["status"] == "ready", fitted
    assert set(fitted["displacements"]) == {0}
    anchors = fitted["evidence"][0]
    assert anchors["fixed_crossing_corners_read_only"] == [1, 2, 3, 4]
    assert all(len(side) == 4 for record in anchors["support"] for side in record["fixed_neighbor_validation"])
    weights = fitted["frame_weight_bounds"]
    assert weights[0.] == weights[1.] == [0., 0.]
    assert 0.5 < weights[.25][0] < weights[.5][0] == weights[.5][1] == 1.
    for frame, depth in ((.25, -1.), (.5, -2.)):
        changed = depth + fitted["displacements"][0][2] * weights[frame][0]
        inspection = pose(frame, changed)["inspection"]
        assert inspection["crossing_pairs"] == inspection["boundary_touch_pairs"] == 0
        assert inspection["clearance"]["status"] == "measured_positive_near_gap"

    conflict = run([cases[0], pose(.5, -2., bend=True), cases[-1]])
    assert conflict["reason"] == "cloth_fixed_neighbor_holdout_disagrees", conflict
    assert not conflict["displacements"]
    assert conflict["fixed_cloth_evidence"]["held_out_error_mm"] > conflict["fixed_cloth_evidence"]["holdout_limit_mm"]
    assert run(cases, writable=())["status"] == "unknown"

    changed_material = pose(1., .5)
    changed_material["meshes"]["sleeve"]["materials"][0] = 12
    assert run([cases[0], cases[2], changed_material])["reason"] == "cloth_source_faces_or_material_changed"
    for link in ("same_material_at_corner", "other_material_at_edge"):
        probes = [pose(0., .5, attachment=link), pose(.5, -2., attachment=link), pose(1., .5, attachment=link)]
        result = run(probes)
        assert result["status"] == "ready", result
        assert max(result["evidence"][0]["boundary_vertices"]) == 6
        np.testing.assert_allclose(result["displacements"][0], fitted["displacements"][0], rtol=1e-14, atol=1e-14)
    print("097 fixed-cloth source controls passed")


if __name__ == "__main__":
    main()
