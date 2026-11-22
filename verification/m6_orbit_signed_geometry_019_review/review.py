"""Recompute 019 holdout and two-layer evidence from the frozen v22 packet."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np


def read(path):
    return json.loads(path.read_bytes())


def verify_file(path, expected):
    data = path.read_bytes()
    assert len(data) == expected["bytes"], path
    assert hashlib.sha256(data).hexdigest() == expected["sha256"], path


def reflect(point, plane):
    normal = np.array(plane["normal"])
    return point - 2*((point-plane["origin"]) @ normal)*normal


def project(camera, point):
    return np.array(camera["world_to_image_affine_2_by_3"]) @ point + camera["world_to_image_offset"]


def point_for(vertices, triangles, hit):
    point = np.array(hit["barycentric"]) @ vertices[triangles[hit["face"]]]
    np.testing.assert_allclose(point, hit["world"], atol=1e-12, rtol=0)
    return point


def rms(values):
    return float(np.sqrt(np.mean(np.square(values))))


def closest_layers(vertices, triangles, camera, pixel):
    screen = vertices @ np.array(camera["world_to_image_affine_2_by_3"]).T + camera["world_to_image_offset"]
    corners = screen[triangles]
    a, b, c = corners.transpose(1, 0, 2)
    basis = np.stack((b-a, c-a), axis=2)
    valid = np.flatnonzero(np.abs(np.linalg.det(basis)) > 1e-10)
    uv = np.linalg.solve(basis[valid], (pixel-a[valid])[..., None])[..., 0]
    weights = np.column_stack((1-uv.sum(axis=1), uv))
    covered = (weights >= -1e-9).all(axis=1)
    hits = valid[covered]
    points = np.einsum("ij,ijk->ik", weights[covered], vertices[triangles[hits]])
    camera_forward = np.array(camera["camera_matrix_world"])[:3, 2]
    nearest = np.argsort(-(points @ camera_forward), kind="stable")[:2]
    return hits[nearest], points[nearest]


def review(root):
    private = root / "private"
    index = read(root / "INDEX.json")
    for name, checksum in (("SEALED", "sealed_sha256"), ("INVENTORY", "inventory_sha256")):
        assert hashlib.sha256((private / f"{name}.json").read_bytes()).hexdigest() == index[checksum]
    members = read(private / "INVENTORY.json")["members"]
    for member in members:
        verify_file(Path(member["path"]), member)
    seal = read(private / "SEALED.json")
    bound = read(private / "BOUND.json")
    verify_file(Path(bound["source"]["path"]), bound["source"])
    verify_file(Path(bound["packet"]["path"]), bound["packet"])
    cameras = {view["role"]: view["camera"] for view in bound["before"]}
    calibration = read(private / "CALIBRATION.json")
    observations = calibration["annotation_resolutions"]["holdout"]
    audit = read(private / "LAYER_AUDIT.json")
    vision = read(private / "VISUAL_WITNESS_REGISTRATION_independent_01.json")
    assert calibration["accepted_core_witnesses"] == vision["accepted_core_pair_count"] == seal["reliable_core_witnesses"] == 0
    assert calibration["frame_selected"] is None and seal["accepted_plane"] is None
    counters = ("real_v22_signed_solver_calls", "halo_trials", "new_blender_processes", "model_sessions", "paid_network_calls")
    assert all(seal[key] == 0 for key in counters)

    frames = {}
    with np.load(Path(bound["packet"]["path"]), allow_pickle=False) as data:
        vertices, triangles = data["vertices_world"], data["faces"]
        for name, record in calibration["frames"].items():
            world_errors, per_view = [], {role: [] for role in cameras}
            near_eye = []
            for obs in observations:
                left, right = (point_for(vertices, triangles, obs[side]["selected"]["hit"]) for side in ("left", "right"))
                prediction = reflect(left, record["plane"])
                error = float(np.linalg.norm(prediction-right))
                world_errors.append(error)
                if obs["spec"]["near_eye"]:
                    near_eye.append(error)
                for role, camera in cameras.items():
                    mark = np.array(obs["spec"]["right"][role][:2])
                    per_view[role].append(float(np.linalg.norm(project(camera, prediction)-mark)))
            check = record["reserved_landmarks"]
            world = rms(world_errors)
            image = {role: rms(values) for role, values in per_view.items()}
            np.testing.assert_allclose(world, check["world_rms"], atol=1e-12, rtol=0)
            for role, value in image.items():
                np.testing.assert_allclose(value, check["pixels_rms"][role], atol=1e-10, rtol=0)
            frames[name] = dict(world_RMS=world, eye_only_world_RMS=rms(near_eye), pixel_RMS=image)

        points = {}
        for label, mark in audit["points"].items():
            hits, positions = closest_layers(vertices, triangles, cameras["front"], mark["front_pixel"])
            old_hits = mark["front_hits_nearest_two"]
            np.testing.assert_array_equal(hits, [row["triangle_index_zero_based"] for row in old_hits])
            np.testing.assert_allclose(positions, [row["world"] for row in old_hits], atol=1e-11, rtol=0)
            points[label] = positions
        original = calibration["frames"]["registered_018"]["plane"]
        front = np.array(original["front"])
        signs = [float((reflect(h, original)-t) @ front) for t, h in zip(points["T1"], points["H1"], strict=True)]
        assert signs[0] > 0 > signs[1]

    registered = calibration["registered_control_variants"]
    core_trials = {row["name"]: row["plane_stress_test"]["variants_with_unambiguous_geometric_depth"]
                   for row in calibration["frames"]["stable_landmarks"]["core_diagnostic"]}
    assert len(registered) == 23 and all(value == 0 for value in core_trials.values())
    return dict(verified_members=len(members), world_and_pixel_holdout=frames, common_holdout_pairs=len(observations),
                central_depth_thin_layers=signs[0], central_depth_main_skins=signs[1],
                tested_landmark_perturbations=len(registered), unambiguous_core_variants=core_trials,
                validated_core_witnesses=0, accepted_plane=None, new_v22_solver_runs=0)


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("experiment", type=Path)
    print(json.dumps(review(args.parse_args().experiment), indent=2, allow_nan=False))
