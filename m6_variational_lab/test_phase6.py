"""Unit tests for Phase 6 (M6-VARIATIONAL-MANIFOLD-006): Harmonic Disk UV & Bayesian Preference Cell."""

from __future__ import annotations

import json
import math
import sys
import unittest
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from m6_variational_lab.harmonic_disk_transfer import (  # noqa: E402
    count_uv_inversions,
    extract_disk_components,
    map_boundary_loop_to_circle,
    sample_donor_via_harmonic_disk,
    solve_mean_value_harmonic_uv,
    transfer_harmonic_disk_hybrid,
)
from m6_variational_lab.manifold_solver import expand_rings  # noqa: E402
from m6_variational_lab.preference_memory import (  # noqa: E402
    BayesianPreferenceMemoryCell,
    extract_patch_context_features,
    prepare_manifold_synthesis_basis,
    synthesize_preference_candidate,
)
from m6_variational_lab.spatial_accel import fast_closest_points_on_triangles  # noqa: E402


def _make_grid_mesh(nx: int = 13, ny: int = 13, width: float = 2.0, height: float = 2.0, shear: float = 0.0):
    xs = np.linspace(-0.5 * width, 0.5 * width, nx)
    ys = np.linspace(-0.5 * height, 0.5 * height, ny)
    gx, gy = np.meshgrid(xs, ys, indexing="ij")
    verts = np.stack((gx + shear * gy, gy, np.zeros_like(gx)), axis=-1).reshape(-1, 3).astype(np.float64)
    faces = []
    for i in range(nx - 1):
        for j in range(ny - 1):
            a = i * ny + j
            b = (i + 1) * ny + j
            c = (i + 1) * ny + (j + 1)
            d = i * ny + (j + 1)
            faces.append([a, b, c])
            faces.append([a, c, d])
    return verts, np.asarray(faces, dtype=np.int64)


class TestPhase6HarmonicAndPreference(unittest.TestCase):
    def test_harmonic_uv_bijectivity_obtuse_and_disjoint_disks(self):
        """MVC guarantees 0 inversions even on heavily sheared obtuse grids & disjoint disks."""
        v1, f1 = _make_grid_mesh(11, 11, width=6.0, height=0.8, shear=2.4)
        v1[:, 2] = 0.25 * np.sin(v1[:, 0]) * np.cos(2.0 * v1[:, 1])

        v2, f2 = _make_grid_mesh(9, 9, width=2.0, height=2.0, shear=0.3)
        v2[:, 0] += 10.0

        all_verts = np.vstack((v1, v2))
        all_faces = np.vstack((f1, f2 + len(v1)))

        comps = extract_disk_components(all_faces, len(all_verts))
        self.assertEqual(len(comps), 2)
        for comp in comps:
            self.assertTrue(comp["is_disk"])
            self.assertEqual(comp["chi"], 1)
            self.assertEqual(len(comp["loops"]), 1)
            c_pts = all_verts[comp["verts"]]
            c_faces = comp["faces"]
            lp = comp["loops"][0]
            b_uv = map_boundary_loop_to_circle(c_pts, lp)
            uv = solve_mean_value_harmonic_uv(c_pts, c_faces, lp, b_uv)
            inv = count_uv_inversions(uv, c_faces)
            self.assertEqual(inv, 0, f"Expected 0 UV inversions on obtuse disk, got {inv}")

    def test_harmonic_disk_deep_fold_tangential_tracking(self):
        """Harmonic UV tracks tangential interior fold correspondence without crossing fold wall."""
        # Donor smooth U-fold mesh (different tessellation density 19x19)
        vd_uv, fd = _make_grid_mesh(19, 19, width=2.4, height=2.4)
        u_d, v_d = vd_uv[:, 0], vd_uv[:, 1]
        vd = np.stack((u_d, v_d, 0.55 * np.exp(-(u_d / 0.35) ** 2) - 0.12 * (u_d ** 2 + v_d ** 2)), axis=1)

        # Target mesh 13x13 with matching outer rim but tangentially shifted & pinched inner fold wall
        vt_uv, ft = _make_grid_mesh(13, 13, width=2.0, height=2.0)
        u_t, v_t = vt_uv[:, 0], vt_uv[:, 1]
        r2 = np.clip(1.0 - np.maximum(np.abs(u_t), np.abs(v_t)), 0.0, 1.0)
        # Tangential shift inside interior (0 at rim) so closest 3D point jumps across fold wall
        u_eval = u_t + 0.36 * r2 * np.exp(-2.0 * v_t * v_t)
        vt = np.stack((u_t, v_t, 0.55 * np.exp(-(u_eval / 0.35) ** 2) - 0.12 * (u_eval ** 2 + v_t ** 2)), axis=1)
        vt[:, 0] = u_t - 0.32 * r2

        # Ground-truth donor positions at intrinsic UV (u_t, v_t) ignoring the defect shift
        truth_pts = np.stack((u_t, v_t, 0.55 * np.exp(-(u_t / 0.35) ** 2) - 0.12 * (u_t ** 2 + v_t ** 2)), axis=1)

        res = sample_donor_via_harmonic_disk(vt, ft, vd, fd)
        self.assertGreaterEqual(res["uv_hit_ratio"], 0.90)
        self.assertEqual(res["target_uv_inversions"], 0)
        self.assertEqual(res["donor_uv_inversions"], 0)

        q_euc, _, _ = fast_closest_points_on_triangles(vt, vd, fd)
        err_har = float(np.sqrt(np.mean(np.sum((res["q_sub"] - truth_pts) ** 2, axis=1))))
        err_euc = float(np.sqrt(np.mean(np.sum((q_euc - truth_pts) ** 2, axis=1))))
        self.assertLess(err_har, err_euc * 0.6, f"HarUV {err_har:.4f} did not clearly beat Euc {err_euc:.4f}")

    def test_feature_scale_and_topology_invariance(self):
        """6D context descriptor phi(X) is strictly invariant under global metric scaling (e.g. m -> mm)."""
        v, f = _make_grid_mesh(15, 15, width=2.0, height=2.0)
        v[:, 2] = 0.18 * np.exp(-3.0 * (v[:, 0] ** 2 + v[:, 1] ** 2))
        r = np.linalg.norm(v[:, :2], axis=1)
        licensed = r < 0.72
        hard = (r >= 0.72) & (r < 0.90)

        phi_m = extract_patch_context_features(v, f, licensed, hard, g_global=0.75)
        phi_mm = extract_patch_context_features(v * 1000.0, f, licensed, hard, g_global=0.75)
        self.assertEqual(phi_m.shape, (6,))
        self.assertTrue(np.all(np.isfinite(phi_m)))
        max_diff = float(np.max(np.abs(phi_m - phi_mm)))
        self.assertLess(max_diff, 1e-4, f"Feature vector drifted under x1000 scale: max_diff={max_diff}")

    def test_bayesian_memory_cell_direct_and_pairwise_convergence(self):
        """Online Bayesian Preference Memory learns linear persona policy from direct and pairwise feedback."""
        W_true = np.array(
            [
                [0.40, 0.10, -0.05, 0.80],
                [0.50, 0.00, 0.00, 0.40],
                [0.70, 0.15, 0.00, -1.20],
                [-0.20, 0.00, 0.10, 0.60],
                [0.35, -0.10, 0.00, -0.50],
                [0.10, 0.05, -0.05, -0.30],
            ],
            dtype=np.float64,
        )
        rng = np.random.default_rng(42)

        def _sample_phi(n: int) -> np.ndarray:
            feats = np.zeros((n, 6), dtype=np.float64)
            feats[:, 0] = 1.0
            feats[:, 1] = rng.uniform(0.05, 1.2, size=n)
            feats[:, 2] = rng.uniform(0.0, 0.95, size=n)
            feats[:, 3] = rng.uniform(0.2, 0.95, size=n)
            feats[:, 4] = rng.uniform(0.05, 1.4, size=n)
            feats[:, 5] = rng.uniform(0.05, 1.2, size=n)
            return feats

        train_phis = _sample_phi(18)
        test_phis = _sample_phi(12)

        # 1) Direct feedback convergence & monotonic uncertainty drop
        cell_dir = BayesianPreferenceMemoryCell()
        _, std_init = cell_dir.predict(test_phis[0])
        err_init = float(np.mean([np.linalg.norm(cell_dir.predict(p)[0] - (p @ W_true)) for p in test_phis]))

        for p in train_phis:
            cell_dir.update_direct(p, p @ W_true)
        _, std_after = cell_dir.predict(test_phis[0])
        err_after_dir = float(np.mean([np.linalg.norm(cell_dir.predict(p)[0] - (p @ W_true)) for p in test_phis]))
        self.assertTrue(np.all(std_after < std_init))
        self.assertLess(err_after_dir, 0.25 * err_init)

        # 2) Pairwise gallery preference convergence
        cell_pair = BayesianPreferenceMemoryCell()
        err_pair_before = float(np.mean([np.linalg.norm(cell_pair.predict(p)[0] - (p @ W_true)) for p in test_phis]))
        for round_idx in range(3):
            for idx, p in enumerate(train_phis):
                gallery = cell_pair.propose_gallery(p, seed=100 + 31 * round_idx + idx)
                self.assertEqual(len(gallery), 4)
                th_gt = p @ W_true
                dists = [float(np.linalg.norm(cand["theta"] - th_gt)) for cand in gallery]
                best_i = int(np.argmin(dists))
                worst_i = int(np.argmax(dists))
                cell_pair.update_pairwise(p, gallery[best_i]["theta"], gallery[worst_i]["theta"])
        err_pair_after = float(np.mean([np.linalg.norm(cell_pair.predict(p)[0] - (p @ W_true)) for p in test_phis]))
        self.assertLess(err_pair_after, err_pair_before * 0.65)

    def test_bayesian_memory_cell_json_roundtrip(self):
        """JSON serialization roundtrip preserves posterior mean, std, and update counters identically."""
        cell = BayesianPreferenceMemoryCell()
        phi_a = np.array([1.0, 0.3, 0.6, 0.8, 0.4, 0.2])
        phi_b = np.array([1.0, 0.8, 0.1, 0.9, 0.1, 0.5])
        cell.update_direct(phi_a, np.array([1.1, 0.2, -0.1, 0.4]))
        cell.update_pairwise(phi_b, np.array([0.4, -0.2, 0.0, 2.2]), np.array([1.2, 0.3, 0.1, 0.1]))

        blob = json.dumps(cell.to_dict())
        restored = BayesianPreferenceMemoryCell.from_dict(json.loads(blob))
        m1, s1 = cell.predict(phi_b)
        m2, s2 = restored.predict(phi_b)
        np.testing.assert_allclose(m1, m2, atol=1e-12)
        np.testing.assert_allclose(s1, s2, atol=1e-12)
        self.assertEqual(restored.direct_updates, 1)
        self.assertEqual(restored.pairwise_updates, 1)

    def test_synthesize_preference_candidate_hard_protection_and_safety(self):
        """Candidate synthesizer preserves zero drift outside licensed region and obeys k_keep knob."""
        v, f = _make_grid_mesh(15, 15, width=2.0, height=2.0)
        # Add realistic high-frequency pore ripple on mesh
        v[:, 2] = 0.03 * np.sin(9.0 * v[:, 0]) * np.cos(9.0 * v[:, 1])
        r = np.linalg.norm(v[:, :2], axis=1)
        licensed = r < 0.72
        ring1, _ = expand_rings(licensed, f, rings=1)
        hard = ring1 & ~licensed
        frozen = ~licensed

        prep = prepare_manifold_synthesis_basis(v, f, licensed, hard)
        cand_smooth = synthesize_preference_candidate(
            v, f, licensed, np.array([0.5, 0.0, 0.0, -1.5]), hard, prepared=prep
        )
        cand_crisp = synthesize_preference_candidate(
            v, f, licensed, np.array([0.5, 0.0, 0.0, 3.8]), hard, prepared=prep
        )

        for cand in (cand_smooth, cand_crisp):
            self.assertTrue(cand["safety"]["passed"])
            drift = np.linalg.norm(cand["world"][frozen] - v[frozen], axis=1)
            self.assertEqual(float(drift.max()), 0.0)
            self.assertGreater(cand["peak_disp"], 1e-4)

        # Higher log_keep keeps mesh closer to initial pore ripple than low log_keep
        diff_smooth = float(np.linalg.norm(cand_smooth["world"] - v))
        diff_crisp = float(np.linalg.norm(cand_crisp["world"] - v))
        self.assertLess(diff_crisp, diff_smooth)

        # Smoke test transfer_harmonic_disk_hybrid end-to-end
        hyb = transfer_harmonic_disk_hybrid(
            v, f, licensed, hard_protected_mask=hard, ref_vertices=v, ref_faces=f, run_icp=False
        )
        self.assertTrue(hyb["safety"]["passed"])
        self.assertEqual(float(np.linalg.norm(hyb["world"][frozen] - v[frozen])), 0.0)


if __name__ == "__main__":
    unittest.main()
