"""Check signed depth at the marked positions without fitting a plane or editing v22."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np


def read(path):
    return json.loads(path.read_bytes())


class SurfaceView:
    def __init__(self, camera, vertices, faces):
        self.projection = np.array(camera["world_to_image_affine_2_by_3"])
        self.offset = np.array(camera["world_to_image_offset"])
        self.depth_axis = np.array(camera["camera_matrix_world"])[:3, 2]
        corners = (vertices @ self.projection.T + self.offset)[faces]
        edges = (corners[:, 1:] - corners[:, :1]).transpose(0, 2, 1)
        usable = np.abs(np.linalg.det(edges)) > 1e-10
        self.origins = corners[usable, 0]
        self.inverse_edges = np.linalg.inv(edges[usable])
        self.world_corners = vertices[faces[usable]]

    def project(self, position):
        return self.projection @ position + self.offset

    def visible_position(self, pixel):
        uv = np.einsum("ijk,ik->ij", self.inverse_edges, pixel - self.origins)
        weights = np.column_stack((1 - uv.sum(axis=1), uv))
        covered = (weights >= -1e-9).all(axis=1)
        if not covered.any():
            return None
        positions = np.einsum("ij,ijk->ik", weights[covered], self.world_corners[covered])
        return positions[np.argmax(positions @ self.depth_axis)]


def sample_mark(mark, front, angled):
    pixel = np.array(mark["front_pixel"])
    radius = mark["uncertainty_px"]
    steps = range(-int(radius), int(radius)+1)
    accepted = []
    for x in steps:
        for y in steps:
            if x*x + y*y > radius*radius:
                continue
            point = front.visible_position(pixel + [x, y])
            if point is None:
                continue
            angled_pixel = angled.project(point)
            if np.linalg.norm(angled_pixel - mark["oblique_pixel"]) > mark["oblique_uncertainty_px"]:
                continue
            other = angled.visible_position(angled_pixel)
            if other is not None and np.linalg.norm(other - point) <= 1e-8:
                accepted.append(point)
    return front.visible_position(pixel), np.array(accepted)


def evaluate(root):
    private = root / "private"
    index = read(root / "INDEX.json")
    for filename, key in [("SEALED.json", "sealed_sha256"), ("INVENTORY.json", "inventory_sha256")]:
        assert hashlib.sha256((private / filename).read_bytes()).hexdigest() == index[key]
    seal = read(private / "SEALED.json")
    bound = read(private / "BOUND.json")
    layers = read(private / "WITNESS_AUDIT.json")
    marks = read(private / "FROZEN_MARKERS.json")
    verify_input = Path(bound["current_numeric_packet"]["path"])
    assert hashlib.sha256(verify_input.read_bytes()).hexdigest() == bound["current_numeric_packet"]["sha256"]
    for key, file in (("frozen_marker_pixels", "FROZEN_MARKERS.json"), ("native_rays", "WITNESS_AUDIT.json")):
        assert hashlib.sha256((private / file).read_bytes()).hexdigest() == seal[key]["sha256"]
    triangles = next(group["native_triangle_rows"] for group in layers["components"]
                     if group["component_min_source_id"] == 4598)
    with np.load(verify_input, allow_pickle=False) as data:
        vertices, faces = data["vertices_world"], data["faces"][triangles]
    views = {role: SurfaceView(camera, vertices, faces) for role, camera in layers["cameras"].items()}
    collected, samples = {}, {}
    original_marks = {(row["marker"]["name"], row["marker"]["side"]): row for row in layers["markers"]}
    for mark in marks["markers"]:
        key = mark["name"], mark["side"]
        center, accepted = sample_mark(mark, views["front"], views["angled"])
        recorded = original_marks[key]["front"]["layers"]["main"]["frontmost_representative"]["world"]
        np.testing.assert_allclose(center, recorded, rtol=0, atol=1e-10)
        assert len(accepted)
        collected[key] = center, accepted
        samples[" ".join(key)] = len(accepted)

    frames_path = root.parent / "m6_orbit_signed_geometry_019/private/CALIBRATION.json"
    prior_index = read(frames_path.parent.parent / "INDEX.json")
    expected = next(item["sha256"] for item in prior_index["diagnostics"] if item["path"] == "private/CALIBRATION.json")
    assert hashlib.sha256(frames_path.read_bytes()).hexdigest() == expected
    calibration = read(frames_path)
    assert calibration["frame_selected"] is None
    results = {}
    for name, frame in calibration["frames"].items():
        plane = frame["plane"]
        origin = np.array(plane["origin"])
        normal = np.array(plane["normal"])
        front = np.array(plane["front"])

        def reflected_depth(points):
            return (points - 2*((points-origin) @ normal)[..., None]*normal) @ front

        results[name] = {}
        for site in ("A", "B"):
            (left, left_neighbors), (right, right_neighbors) = (collected[(site, side)] for side in ("left", "right"))
            ref = reflected_depth(left_neighbors)
            target = right_neighbors @ front
            results[name][site] = dict(center=float(reflected_depth(left) - right @ front),
                                       sampled_range=[float(ref.min()-target.max()), float(ref.max()-target.min())])
    return dict(sampling="1-pixel lattice in the frozen frontal marks, filtered by isolated main-layer visibility and the "
                         "frozen oblique marks; left-right extrema are independent and do not bound the full continuous domain",
                confirmed_plane=None, samples=samples, testing_frames=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("experiment", type=Path)
    print(json.dumps(evaluate(parser.parse_args().experiment), indent=2, allow_nan=False))
