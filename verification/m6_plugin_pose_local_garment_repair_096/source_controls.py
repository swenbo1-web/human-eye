"""Exercise the pure 096 geometry and time paths without an asset or Blender.

Run from the worktree: python -m verification.m6_plugin_pose_local_garment_repair_096.source_controls
"""

from math import floor
from types import SimpleNamespace as Record

import numpy as np

from human_eye_plugin.posed_garment_contact_relation import inspect_pose
from human_eye_plugin.posed_garment_repair_skin import world_maps
from human_eye_plugin.posed_garment_repair_solve import solve
from human_eye_plugin.posed_garment_repair_time import (
    TRANSITION_REFINEMENT_PASSES,
    bezier_points,
    support,
    transition_probes,
    weight_at,
)


UNITS_M = 1. / 1024.
OUTLINE = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]])
SIDE = ((0, 1), (1, 2), (2, 3), (3, 0))
SLEEVE_TRIANGLES = np.array([[0, 1 + i, 1 + j] for i, j in SIDE]
                            + [[1 + i, 5 + i, 5 + j] for i, j in SIDE]
                            + [[1 + i, 5 + j, 1 + j] for i, j in SIDE])
ARM_TRIANGLES = np.array([[0, 1, 2]])
ROW_SCOPE = {"sleeve": list(range(len(SLEEVE_TRIANGLES))), "arm": [0]}
SKIN_MAP = np.diag([1., 1., 2.])


def mesh(name, points, triangles, matrix):
    return {"object": name, "points": points, "matrix": matrix, "triangles": triangles,
            "polygons": np.arange(len(triangles)), "loops": np.arange(triangles.size).reshape(triangles.shape)}


def state(frame, depth, translated=True):
    matrix = np.eye(4)
    matrix[:3, 3] = (4. * frame, -2. * frame, frame) if translated else (0., 0., 0.)
    sleeve = np.array([[0., 0., depth],
                       *np.column_stack([2 * OUTLINE, np.full(4, .5)]),
                       *np.column_stack([4 * OUTLINE, np.full(4, .5)])])
    arm = np.array([[-50., -50., 0.], [50., -50., 0.], [0., 50., 0.]])
    meshes = {"sleeve": mesh("sleeve", sleeve, SLEEVE_TRIANGLES, matrix),
              "arm": mesh("arm", arm, ARM_TRIANGLES, matrix)}
    return {"frame": frame, "meshes": meshes, "evaluated_world_from_native": {0: SKIN_MAP},
            "inspection": inspect_pose(meshes, ROW_SCOPE, UNITS_M, lambda _stage: None)}


def geometry():
    before, crossed, after = state(0., .5), state(.5, -2.), state(1., .5)
    samples = [before, crossed, after]
    assert crossed["inspection"]["crossing_pairs"] == 4
    result = solve(samples, ROW_SCOPE["sleeve"], [0], UNITS_M)
    assert result["status"] == "ready", result
    assert list(result["displacements"]) == [0]
    movement = SKIN_MAP @ result["displacements"][0]
    repaired = state(.5, -2. + movement[2])
    assert repaired["inspection"]["crossing_pairs"] == 0
    assert repaired["inspection"]["clearance"]["status"] == "measured_positive_near_gap"
    np.testing.assert_allclose(movement[:2], 0., atol=1e-12)
    assert np.array_equal(crossed["meshes"]["sleeve"]["points"][1:], repaired["meshes"]["sleeve"]["points"][1:])
    assert solve(samples, ROW_SCOPE["sleeve"], [1], UNITS_M)["status"] == "unknown"
    assert solve(samples[:-1], ROW_SCOPE["sleeve"], [0], UNITS_M)["reason"] == "cloth_crossings_not_bracketed_by_verified_clear_poses"
    assert solve([before, after], ROW_SCOPE["sleeve"], [0], UNITS_M)["status"] == "unchanged"
    assert solve([before, state(.5, -5.), after], ROW_SCOPE["sleeve"], [0], UNITS_M)["reason"] == "cloth_relief_exceeds_vertex_allowance"
    assert solve([before, crossed, state(1., -0.5)], ROW_SCOPE["sleeve"], [0], UNITS_M)["reason"] == "cloth_crossings_not_bracketed_by_verified_clear_poses"


def temporal():
    def sample(frame):
        depth = -1. if .40 < frame < .60 else .5
        return state(frame, depth)

    samples = [sample(frame / 16) for frame in range(17)]
    for _ in range(TRANSITION_REFINEMENT_PASSES):
        probes = transition_probes(samples)
        assert all(floor(frame * 256) % 2 for frame in probes)
        samples = sorted([*samples, *(sample(frame) for frame in probes)], key=lambda row: row["frame"])
    result = support(samples)
    assert result["status"] == "ready", result
    (window,) = result["windows"]
    assert window["first_crossing"] - window["start_clear"] <= 2. / 256
    assert window["end_clear"] - window["last_crossing"] <= 2. / 256
    knots = result["knots"]
    for row in samples:
        assert weight_at(knots, row["frame"]) == bool(row["inspection"]["crossing_pairs"])
    assert weight_at(knots, -1.) == weight_at(knots, 2.) == 0.
    assert weight_at(knots, (window["start_clear"] + window["first_crossing"]) / 2.) == .5
    for left, right in zip(bezier_points(knots), bezier_points(knots)[1:]):
        dt = right["co"][0] - left["co"][0]
        assert left["handle_right"] == (left["co"][0] + dt / 3., left["co"][1])
        assert right["handle_left"] == (right["co"][0] - dt / 3., right["co"][1])
    assert support([sample(0.), sample(1.)])["status"] == "unchanged"
    assert support([sample(0.), sample(.5)])["reason"] == "cloth_crossing_reaches_observation_boundary"
    missing = sample(1.)
    missing["inspection"]["pair_coverage"]["complete"] = False
    assert support([sample(0.), sample(.5), missing])["reason"] == "cloth_temporal_contact_coverage_incomplete"
    interrupted = [state(i, z) for i, z in enumerate((.5, -1., .5, -1., .5))]
    result = support(interrupted)
    assert len(result["windows"]) == 2
    assert weight_at(result["knots"], 2.) == 0.


def skin():
    native_to_world = np.diag([4., 3., 2., 1.])
    armature_to_world = np.diag([1., 2., 3., 1.])
    second_bone = np.array([[0., -1., 0., 5.], [1., 0., 0., -1.], [0., 0., 1., 3.], [0., 0., 0., 1.]])
    bone = Record(use_deform=True, bbone_segments=1, use_envelope_multiply=False)
    bones = {"first": Record(bone=bone, matrix_channel=np.eye(4)),
             "second": Record(bone=bone, matrix_channel=second_bone),
             "non_deform": Record(bone=Record(use_deform=False))}
    rig_original = object()
    rig_eval = Record(data=Record(pose_position="POSE"), matrix_world=armature_to_world, pose=Record(bones=bones))
    rig = Record(original=rig_original, evaluated_get=lambda _: rig_eval)
    modifier = Record(type="ARMATURE", object=Record(original=rig_original), show_viewport=True,
                      use_vertex_groups=True, use_bone_envelopes=False, use_deform_preserve_volume=False,
                      use_multi_modifier=False, vertex_group="")
    evaluated = Record(modifiers=[modifier], matrix_world=native_to_world)
    rows = [Record(groups=[Record(group=0, weight=.25), Record(group=1, weight=.50), Record(group=2, weight=.25)]),
            Record(groups=[])]
    groups = [Record(index=index, name=name) for index, name in enumerate(bones)]
    subject = Record(vertex_groups=groups, data=Record(vertices=rows), evaluated_get=lambda _: evaluated)
    maps = world_maps(subject, rig, [0, 1], depsgraph=object())
    blend = (np.eye(4) + 2 * second_bone) / 3.
    expected = armature_to_world @ blend @ np.linalg.inv(armature_to_world) @ native_to_world
    np.testing.assert_allclose(maps[0], expected[:3, :3], rtol=1e-14, atol=1e-14)
    np.testing.assert_allclose(maps[1], native_to_world[:3, :3], rtol=1e-14, atol=1e-14)
    bone.use_envelope_multiply = True
    try:
        world_maps(subject, rig, [0], depsgraph=object())
    except ValueError as exc:
        assert str(exc) == "cloth_skin_position_dependent_bone"
    else:
        raise AssertionError("envelope weighting must not use a constant derivative")


if __name__ == "__main__":
    geometry()
    temporal()
    skin()
    print("096 source controls passed")
