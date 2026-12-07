"""Unit tests for Phase 5 SpatialHash, Adaptive Basin Critic & Multiscale Zebra Critic."""
from __future__ import annotations

from pathlib import Path
import sys
import unittest

import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from m6_variational_lab.adaptive_basin_critic import (  # noqa: E402
    compute_multiscale_zebra_fracture,
    solve_adaptive_basin_hybrid,
)
from m6_variational_lab.cross_topology_transfer import (  # noqa: E402
    closest_points_on_triangles,
    transfer_differential_detail_cross_topology,
)
from m6_variational_lab.spatial_accel import fast_closest_points_on_triangles  # noqa: E402
from m6_variational_lab.test_phase4 import _cheek_shape, _make_grid_mesh  # noqa: E402


class TestPhase5AdaptiveBasin(unittest.TestCase):
    def test_spatial_hash_exact_equivalence_with_bruteforce(self) -> None:
        verts, faces = _make_grid_mesh(31, 31, width=2.4, height_fn=_cheek_shape)
        rng = np.random.default_rng(101)
        pts = np.column_stack(
            [
                rng.uniform(-1.35, 1.35, size=220),
                rng.uniform(-1.35, 1.35, size=220),
                rng.uniform(-0.35, 0.55, size=220),
            ]
        )

        pt_exact, nrm_exact, d_exact = closest_points_on_triangles(pts, verts, faces)
        pt_fast, nrm_fast, d_fast = fast_closest_points_on_triangles(pts, verts, faces, backend="numpy")

        self.assertLess(float(np.max(np.linalg.norm(pt_fast - pt_exact, axis=1))), 1e-10)
        self.assertLess(float(np.max(np.abs(d_fast - d_exact))), 1e-10)
        # Normals are strictly unit and match brute-force except at exact 0-distance edge/vertex ties
        nrm_diff = np.linalg.norm(nrm_fast - nrm_exact, axis=1)
        self.assertGreater(float(np.mean(nrm_diff < 1e-10)), 0.70)
        self.assertLess(float(np.max(np.abs(np.linalg.norm(nrm_fast, axis=1) - 1.0))), 1e-10)

    def test_healthy_non_interference_with_trusted_donor(self) -> None:
        verts, faces = _make_grid_mesh(25, 25, width=2.0, height_fn=_cheek_shape)
        # Trusted smooth donor with mild bilateral/expression warp (not a localized lesion)
        ref_v, ref_f = _make_grid_mesh(
            21,
            21,
            width=2.0,
            height_fn=lambda x, y: _cheek_shape(x - 0.06, y) + 0.025 * (x ** 2 - y ** 2),
        )
        r = np.linalg.norm(verts[:, :2], axis=1)
        licensed = r <= 0.45
        hard = (verts[:, 0] > 0.55) | (verts[:, 1] < -0.55)
        licensed &= ~hard

        uncond = transfer_differential_detail_cross_topology(
            verts, faces, ref_v, ref_f, licensed, hard, fold_increase_max_deg=15.0, run_icp=False
        )
        adap = solve_adaptive_basin_hybrid(
            verts, faces, licensed, hard, ref_vertices=ref_v, ref_faces=ref_f, fold_increase_max_deg=15.0, run_icp=False
        )

        uncond_drift = float(np.sqrt(np.mean(np.sum((uncond["world"][licensed] - verts[licensed]) ** 2, axis=1))))
        adap_drift = float(np.sqrt(np.mean(np.sum((adap["world"][licensed] - verts[licensed]) ** 2, axis=1))))
        hard_drift = float(np.max(np.linalg.norm(adap["world"][hard] - verts[hard], axis=1)))

        self.assertLess(adap_drift, 0.35 * uncond_drift)
        self.assertEqual(hard_drift, 0.0)

    def test_prior_verified_narrow_dent_and_corrupted_donor_rejection(self) -> None:
        healthy_v, faces = _make_grid_mesh(29, 29, width=2.0, height_fn=_cheek_shape)
        r = np.linalg.norm(healthy_v[:, :2], axis=1)
        licensed = r <= 0.48
        hard = np.zeros(len(healthy_v), dtype=bool)

        # Localized subtle narrow dent relative to intrinsic cheekbone ridge
        dented_v = healthy_v.copy()
        dented_v[:, 2] -= np.where(r <= 0.40, 0.055 * np.exp(-(r ** 2) / (2.0 * 0.09 ** 2)), 0.0)
        rms_before = float(np.sqrt(np.mean(np.sum((dented_v[licensed] - healthy_v[licensed]) ** 2, axis=1))))

        # Clean heterogeneous donor recovers with prior_verified_used=True
        clean_ref_v, clean_ref_f = _make_grid_mesh(23, 23, width=2.0, height_fn=_cheek_shape)
        res_clean = solve_adaptive_basin_hybrid(
            dented_v,
            faces,
            licensed,
            hard,
            ref_vertices=clean_ref_v,
            ref_faces=clean_ref_f,
            fold_increase_max_deg=20.0,
            run_icp=False,
        )
        rms_clean = float(np.sqrt(np.mean(np.sum((res_clean["world"][licensed] - healthy_v[licensed]) ** 2, axis=1))))
        gain_clean_pct = 100.0 * (rms_before - rms_clean) / rms_before

        # Severely noisy corrupted donor is rejected cleanly
        rng = np.random.default_rng(77)
        bad_ref_v, bad_ref_f = _make_grid_mesh(17, 17, width=2.0, height_fn=_cheek_shape)
        bad_ref_v[:, 2] += rng.normal(0.0, 0.05, size=len(bad_ref_v))

        uncond_bad = transfer_differential_detail_cross_topology(
            dented_v, faces, bad_ref_v, bad_ref_f, licensed, hard, fold_increase_max_deg=25.0, run_icp=False
        )
        adap_bad = solve_adaptive_basin_hybrid(
            dented_v, faces, licensed, hard, ref_vertices=bad_ref_v, ref_faces=bad_ref_f, fold_increase_max_deg=25.0, run_icp=False
        )
        rms_uncond_bad = float(np.sqrt(np.mean(np.sum((uncond_bad["world"][licensed] - healthy_v[licensed]) ** 2, axis=1))))
        rms_adap_bad = float(np.sqrt(np.mean(np.sum((adap_bad["world"][licensed] - healthy_v[licensed]) ** 2, axis=1))))

        self.assertTrue(res_clean["anomaly_critic"]["prior_verified_used"])
        self.assertGreater(gain_clean_pct, 15.0)
        self.assertLess(adap_bad["trust_critic"]["g_global"], 0.25)
        self.assertFalse(adap_bad["anomaly_critic"]["prior_verified_used"])
        self.assertLess(rms_adap_bad, 0.70 * rms_uncond_bad)

    def test_basin_dilation_release_beats_unreleased_on_dent_while_locking_halo(self) -> None:
        healthy_v, faces = _make_grid_mesh(31, 31, width=2.4, height_fn=_cheek_shape)
        r = np.linalg.norm(healthy_v[:, :2], axis=1)
        licensed = r <= 0.75
        clean_halo = (r >= 0.50) & licensed
        dent_zone = (r <= 0.42) & licensed
        hard = np.zeros(len(healthy_v), dtype=bool)

        dented_v = healthy_v.copy()
        dented_v[:, 2] -= np.where(r <= 0.50, 0.12 * np.exp(-(r ** 2) / (2.0 * 0.18 ** 2)), 0.0)

        # Non-biharmonic smooth asymmetric donor (shifted cheekbone geometry outside dent!)
        ref_v, ref_f = _make_grid_mesh(
            25,
            25,
            width=2.4,
            height_fn=lambda x, y: _cheek_shape(x - 0.14, y + 0.08) + 0.03 * np.exp(-((x + 0.35) ** 2 + y ** 2) / 0.12),
        )

        uncond = transfer_differential_detail_cross_topology(
            dented_v, faces, ref_v, ref_f, licensed, hard, fold_increase_max_deg=25.0, run_icp=False
        )
        no_dil = solve_adaptive_basin_hybrid(
            dented_v,
            faces,
            licensed,
            hard,
            ref_vertices=ref_v,
            ref_faces=ref_f,
            dilation_rings=0,
            fold_increase_max_deg=25.0,
            run_icp=False,
        )
        dil2 = solve_adaptive_basin_hybrid(
            dented_v,
            faces,
            licensed,
            hard,
            ref_vertices=ref_v,
            ref_faces=ref_f,
            dilation_rings=2,
            fold_increase_max_deg=25.0,
            run_icp=False,
        )

        rms_no_dil = float(np.sqrt(np.mean(np.sum((no_dil["world"][dent_zone] - healthy_v[dent_zone]) ** 2, axis=1))))
        rms_dil2 = float(np.sqrt(np.mean(np.sum((dil2["world"][dent_zone] - healthy_v[dent_zone]) ** 2, axis=1))))

        halo_uncond = float(np.sqrt(np.mean(np.sum((uncond["world"][clean_halo] - healthy_v[clean_halo]) ** 2, axis=1))))
        halo_dil2 = float(np.sqrt(np.mean(np.sum((dil2["world"][clean_halo] - healthy_v[clean_halo]) ** 2, axis=1))))

        self.assertLess(rms_dil2, 0.92 * rms_no_dil)
        self.assertLess(halo_dil2, 0.65 * halo_uncond)

    def test_multiscale_zebra_fracture_penalizes_faceted_vs_smooth_curved(self) -> None:
        yy, xx = np.mgrid[0:128, 0:128].astype(np.float64)
        mask = np.ones((128, 128), dtype=bool)

        # Smooth curved C1 stripes (eyelid curvature produces continuous smooth arcs)
        smooth_phase = 0.24 * xx + 0.12 * yy + 2.2 * np.sin(0.03 * xx) * np.cos(0.03 * yy)
        zebra_smooth = np.repeat((0.5 + 0.5 * np.sin(smooth_phase))[:, :, None], 3, axis=2)

        # Piecewise-flat faceted polygonal stripes with sharp normal breaks at triangle seams
        # Each 16x16 triangle block is strictly planar/linear inside, snapping orientation cleanly across edges
        bx = (xx // 16).astype(np.int64)
        by = (yy // 16).astype(np.int64)
        tri_id = bx * 17 + by * 31 + ((xx % 16) > (yy % 16)).astype(np.int64) * 7
        angle = 0.7 * np.sin(tri_id * 1.9)
        phase_facet = 0.28 * (xx * np.cos(angle) + yy * np.sin(angle)) + 0.8 * tri_id
        zebra_faceted = np.repeat((0.5 + 0.5 * np.sin(phase_facet))[:, :, None], 3, axis=2)

        sc_smooth = compute_multiscale_zebra_fracture(zebra_smooth, mask_2d=mask)
        sc_facet = compute_multiscale_zebra_fracture(zebra_faceted, mask_2d=mask)

        self.assertGreater(sc_facet["fracture_mean"], 2.0 * sc_smooth["fracture_mean"])
        self.assertGreater(sc_facet["break_ratio_gt20deg"], sc_smooth["break_ratio_gt20deg"] + 0.05)


if __name__ == "__main__":
    unittest.main()
