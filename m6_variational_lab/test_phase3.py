"""Unit tests for Phase 3 Cross-Topology Differential Transfer."""
from __future__ import annotations

import sys
from pathlib import Path
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from m6_variational_lab.cross_topology_transfer import (
    align_reference_collar_icp,
    transfer_differential_detail_cross_topology,
)
from m6_variational_lab.test_manifold_solver import make_grid_mesh


class TestPhase3CrossTopology(unittest.TestCase):
    def test_different_resolution_and_rigid_offset_recovery(self):
        # Target: 21x21 fine mesh with curved base + intrinsic bump + local dent
        t_clean, t_faces = make_grid_mesh(21, 21, 20.0)
        r_t = np.linalg.norm(t_clean[:, :2], axis=1)
        # Curved cheek + realistic 0.16 anatomy bump
        t_clean[:, 2] = 0.015 * (t_clean[:, 0] ** 2 + 0.5 * t_clean[:, 1] ** 2) + 0.16 * np.exp(-(r_t ** 2) / 6.0)
        licensed = r_t <= 6.2
        hard = t_clean[:, 1] > 5.0

        t_dented = t_clean.copy()
        t_dented[:, 2] -= np.where(licensed & ~hard & (r_t < 4.5), 0.32 * np.exp(-(r_t ** 2) / 4.0), 0.0)

        # Reference: coarser 15x15 mesh (different vertex count & triangulation!) rotated & shifted +3.0 units
        ref_v, ref_f = make_grid_mesh(15, 15, 20.0)
        r_r = np.linalg.norm(ref_v[:, :2], axis=1)
        ref_v[:, 2] = 0.015 * (ref_v[:, 0] ** 2 + 0.5 * ref_v[:, 1] ** 2) + 0.16 * np.exp(-(r_r ** 2) / 6.0)
        # Apply 8-deg rotation around X + large shift in Z (4.0 units!)
        theta = np.radians(8.0)
        R_off = np.array(
            [[1.0, 0.0, 0.0], [0.0, np.cos(theta), -np.sin(theta)], [0.0, np.sin(theta), np.cos(theta)]]
        )
        ref_shifted = (ref_v @ R_off.T) + np.array([0.3, -0.2, 4.0])

        res = transfer_differential_detail_cross_topology(
            t_dented,
            t_faces,
            ref_shifted,
            ref_f,
            licensed,
            hard,
            fold_increase_max_deg=8.0,
            run_icp=True,
            crop_pad_factor=1.5,
        )
        self.assertTrue(res["safety"]["passed"])
        self.assertTrue(np.array_equal(res["world"][hard], t_dented[hard]))
        self.assertTrue(np.array_equal(res["world"][~licensed], t_dented[~licensed]))
        self.assertLess(res["collar_rms"], 0.15)

        eval_mask = licensed & ~hard
        err_before = float(np.sqrt(np.mean(np.sum((t_dented[eval_mask] - t_clean[eval_mask]) ** 2, axis=1))))
        err_after = float(np.sqrt(np.mean(np.sum((res["world"][eval_mask] - t_clean[eval_mask]) ** 2, axis=1))))
        self.assertLess(err_after, 0.25 * err_before)

    def test_mirrored_contralateral_transfer(self):
        # Asymmetric cheek centered at x = +4.0 (target) and x = -4.0 (healthy contralateral ref)
        target_clean, t_faces = make_grid_mesh(21, 21, 20.0)
        d_right = np.linalg.norm(target_clean[:, :2] - np.array([4.0, 0.0]), axis=1)
        d_left = np.linalg.norm(target_clean[:, :2] - np.array([-4.0, 0.0]), axis=1)
        target_clean[:, 2] = 0.18 * np.exp(-(d_right ** 2) / 4.5) + 0.18 * np.exp(-(d_left ** 2) / 4.5)

        licensed = d_right <= 4.5
        hard = target_clean[:, 1] > 4.0
        target_dented = target_clean.copy()
        target_dented[:, 2] -= np.where(licensed & ~hard, 0.30 * np.exp(-(d_right ** 2) / 3.5), 0.0)

        # Mirror left side across x=0 using same damaged mesh!
        res = transfer_differential_detail_cross_topology(
            target_dented,
            t_faces,
            target_dented,
            t_faces,
            licensed,
            hard,
            mirror_axis=0,
            mirror_plane_coord=0.0,
            fold_increase_max_deg=8.0,
            run_icp=True,
        )
        self.assertTrue(res["safety"]["passed"])
        eval_mask = licensed & ~hard
        err_before = float(np.sqrt(np.mean(np.sum((target_dented[eval_mask] - target_clean[eval_mask]) ** 2, axis=1))))
        err_after = float(np.sqrt(np.mean(np.sum((res["world"][eval_mask] - target_clean[eval_mask]) ** 2, axis=1))))
        self.assertLess(err_after, 0.25 * err_before)

    def test_incompatible_reference_reports_high_collar_rms(self):
        target, t_faces = make_grid_mesh(15, 15, 14.0)
        licensed = np.linalg.norm(target[:, :2], axis=1) <= 4.5
        # Incompatible saddle shape
        ref, r_faces = make_grid_mesh(15, 15, 14.0)
        ref[:, 2] = 0.25 * (ref[:, 0] ** 2 - ref[:, 1] ** 2)
        align = align_reference_collar_icp(target[~licensed], ref, r_faces, crop_pad_factor=1.5)
        self.assertGreater(align["collar_rms"], 0.8)


if __name__ == "__main__":
    unittest.main(verbosity=2)
