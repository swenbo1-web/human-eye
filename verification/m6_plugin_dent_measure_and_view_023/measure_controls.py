"""Small independent signed-displacement and trusted-reference controls for 023."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from human_eye_plugin.local_refine_measure import _digest, measure, settings


class ReferenceMeasurementControls(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        workspace = Path(temporary.name).resolve()
        self.reference_blend = workspace / "reference.blend"
        self.reference_blend.write_bytes(b"synthetic file pin")
        self.reference_path = workspace / "reference.json"
        self.reference = np.array([
            [-.001, -.001, 0.], [.001, -.001, 0.], [0., .001, 0.],
            [-.0018, -.0002, 0.], [.0018, -.0002, 0.],
            [-.001, -.001, .002], [.001, -.001, .002], [0., .001, .002],
        ])
        self.faces = np.array([[0, 1, 2], [0, 2, 3], [2, 1, 4], [5, 6, 7]], dtype=np.int32)
        self.loops = np.arange(12, dtype=np.int32).reshape(4, 3)
        self.polygons = np.arange(4, dtype=np.int32)
        self.matrix = np.eye(4)
        self.proof = {
            "frame": [7, .25], "units_m": 1., "source_triangle": 0, "source_vertices": [0, 1, 2],
            "view_direction_outward": [0., 0., 1.], "barycentric": [.25, .25, .5],
            "hard_regions": {"lower_lid": [3], "contralateral_eye": [4]},
            "transition_vertices": [0, 1, 2], "max_radius_m": .0025,
        }
        self.reference_document = {
            "schema": "human-eye-dent-reference-v1", "correspondence": "same_source_native_vertex",
            "layer": "evaluated_main_skin", "frame": self.proof["frame"], "units_m": 1.,
            "object_name": "Grid", "mesh_name": "Sheet", "same_source_identity": "synthetic same indexing",
            "pose_keys": [], "topology_sha256": _digest(self.faces, self.loops, self.polygons),
            "matrix_world": self.matrix.tolist(), "positions_world": self.reference.tolist(),
            "source_blend_sha256": sha256(self.reference_blend.read_bytes()).hexdigest(),
        }
        raw = json.dumps(self.reference_document).encode()
        self.reference_path.write_bytes(raw)
        self.config = settings({
            "reference": {"path": str(self.reference_path.resolve()), "sha256": sha256(raw).hexdigest(),
                          "source_blend": str(self.reference_blend)},
            "tolerance_mm": .1, "lateral_limit_mm": .15, "evidence_error_mm": .003, "read_radius_mm": 4.,
        }, workspace, workspace / "input.blend", workspace / "out")

    def read(self, changed=None, *, proof=None, config=None, pose=(), matrix=None):
        points = self.reference + changed if changed is not None else self.reference.copy()
        mesh = SimpleNamespace(points=points.astype(np.float32), world=points, faces=self.faces,
                               loops=self.loops, polygons=self.polygons, matrix=self.matrix if matrix is None else matrix)
        return measure(config if config is not None else self.config, proof if proof is not None else self.proof,
                       mesh, "Grid", "Sheet", pose, "f" * 64, detail=True)

    def test_positive_dent_negative_overshoot_and_frozen_correspondence(self):
        neutral = self.read()
        for depth in [.25, -.25, 0.]:
            delta = np.zeros_like(self.reference)
            delta[:3, 2] = -depth / 1000
            result = self.read(delta)
            self.assertEqual(result["status"], "measured")
            self.assertEqual(result["writes"], 0)
            self.assertAlmostEqual(result["target_depth_mm"], depth)
            self.assertEqual(result["coverage_known"], 5)
            self.assertEqual(result["coverage_unknown"], 3)
            self.assertEqual(result["reference"], neutral["reference"])
            for row in result["points"][:3]:
                expected = "remaining_dent" if depth > 0 else "overshoot" if depth < 0 else "within_tolerance"
                self.assertEqual(row["classification"], expected)
            self.assertEqual(result["statistics"]["lower_lid"]["within_tolerance"], 1)
            self.assertGreater(result["statistics"]["other_read_only_skin"]["unknown_reference_vertex_area_mm2"], 0.)

    def test_lateral_and_disconnected_are_unknown(self):
        delta = np.zeros_like(self.reference)
        delta[0] = [.0003, 0., -.0006]
        result = self.read(delta)
        row = result["points"][0]
        self.assertAlmostEqual(row["signed_target_mm"], .6)
        self.assertAlmostEqual(row["lateral_mm"], .3)
        self.assertEqual(row["classification"], "unmatched")
        self.assertEqual(result["coverage_unknown"], 4)
        self.assertIsNone(result["points"][5]["signed_target_mm"])

    def test_missing_reference_never_becomes_a_depth_measurement(self):
        result = self.read(config={**self.config, "reference": None})
        self.assertEqual(result["status"], "target_depth_unknown")
        self.assertIsNone(result["target_depth_mm"])

    def test_pose_matrix_and_digest_checks(self):
        mismatched_frame = {**self.proof, "frame": [7, 0.]}
        shifted = self.matrix.copy()
        shifted[0, 3] = .001
        for result in (self.read(proof=mismatched_frame), self.read(matrix=shifted)):
            self.assertEqual(result["reason"], "local_refine_measurement_reference_native_pose_or_topology_mismatch")
        self.reference_blend.write_bytes(b"changed")
        self.assertEqual(self.read()["reason"], "local_refine_measurement_pinned_blender_source_changed")

    def test_owned_lift_and_sole_basis_do_not_change_registered_pose(self):
        keys = [
            ["Basis", 0., False, "", "Basis", 0., 1., "a" * 64],
            ["Human Eye \u00b7 Local Lift", 1., False, "", "Basis", 0., 1., "b" * 64],
        ]
        self.assertEqual(self.read(pose=keys)["status"], "measured")
        keys[0][1] = 1.0  # Blender saved this inert relative basis at 1 in the recovered Face fixture.
        self.assertEqual(self.read(pose=keys)["status"], "measured")
        self.assertEqual(self.read(pose=keys[:1])["status"], "measured")
        keys[1][0] = "Other pose"
        self.assertEqual(self.read(pose=keys)["status"], "target_depth_unknown")
        self.assertEqual(self.read(pose=[row[:7] for row in keys])["reason"],
                         "local_refine_measurement_active_pose_key_coordinates_unproven")


if __name__ == "__main__":
    unittest.main()
