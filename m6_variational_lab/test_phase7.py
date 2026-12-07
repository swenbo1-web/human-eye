"""Unit tests for Phase 7 (M6-VARIATIONAL-MANIFOLD-007): Fast Harmonic Router & Listwise Memory."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from m6_variational_lab.fast_harmonic_router import (  # noqa: E402
    compute_intrinsic_slip_routing,
    fast_sample_donor_via_harmonic_disk,
    solve_slip_routed_hybrid,
)
from m6_variational_lab.harmonic_disk_transfer import sample_donor_via_harmonic_disk  # noqa: E402
from m6_variational_lab.listwise_preference import ListwisePreferenceMemoryCell  # noqa: E402
from m6_variational_lab.manifold_solver import expand_rings  # noqa: E402
from m6_variational_lab.spatial_accel import fast_closest_points_on_triangles  # noqa: E402
from m6_variational_lab.sparse_variational import build_fast_submesh_context  # noqa: E402
from m6_variational_lab.test_phase6 import _make_grid_mesh  # noqa: E402


class TestPhase7FastRouterAndListwise(unittest.TestCase):
    def test_fast_donor_disk_and_2d_grid_exact_equivalence(self):
        """Fast pre-cropped BFS + 16x16 2D UV hash matches Phase 6 Harmonic Disk on fold & curved grid."""
        vd_uv, fd = _make_grid_mesh(19, 19, width=2.4, height=2.4)
        u_d, v_d = vd_uv[:, 0], vd_uv[:, 1]
        vd = np.stack((u_d, v_d, 0.55 * np.exp(-(u_d / 0.35) ** 2) - 0.12 * (u_d ** 2 + v_d ** 2)), axis=1)

        vt_uv, ft = _make_grid_mesh(13, 13, width=2.0, height=2.0)
        u_t, v_t = vt_uv[:, 0], vt_uv[:, 1]
        r2 = np.clip(1.0 - np.maximum(np.abs(u_t), np.abs(v_t)), 0.0, 1.0)
        u_eval = u_t + 0.36 * r2 * np.exp(-2.0 * v_t * v_t)
        vt = np.stack((u_t, v_t, 0.55 * np.exp(-(u_eval / 0.35) ** 2) - 0.12 * (u_eval ** 2 + v_t ** 2)), axis=1)
        vt[:, 0] = u_t - 0.32 * r2

        ref_res = sample_donor_via_harmonic_disk(vt, ft, vd, fd)
        fast_res = fast_sample_donor_via_harmonic_disk(vt, ft, vd, fd)

        self.assertGreaterEqual(fast_res["uv_hit_ratio"], 0.95)
        self.assertEqual(fast_res["target_uv_inversions"], 0)
        self.assertEqual(fast_res["donor_uv_inversions"], 0)
        diff_rms = float(np.sqrt(np.mean(np.sum((fast_res["q_sub"] - ref_res["q_sub"]) ** 2, axis=1))))
        self.assertLess(diff_rms, 1e-10, f"Fast harmonic UV differed from Phase 6 reference: diff_rms={diff_rms}")

    def test_slip_router_distinguishes_deep_fold_vs_isometric(self):
        """Intrinsic router picks Harmonic UV on sheared deep fold and Euclidean on near-isometric patches."""
        # 1) Deep tangentially sheared fold
        vd_uv, fd = _make_grid_mesh(19, 19, width=2.4, height=2.4)
        u_d, v_d = vd_uv[:, 0], vd_uv[:, 1]
        vd = np.stack((u_d, v_d, 0.55 * np.exp(-(u_d / 0.35) ** 2) - 0.12 * (u_d ** 2 + v_d ** 2)), axis=1)
        vt_uv, ft = _make_grid_mesh(13, 13, width=2.0, height=2.0)
        u_t, v_t = vt_uv[:, 0], vt_uv[:, 1]
        r2 = np.clip(1.0 - np.maximum(np.abs(u_t), np.abs(v_t)), 0.0, 1.0)
        u_eval = u_t + 0.36 * r2 * np.exp(-2.0 * v_t * v_t)
        vt = np.stack((u_t, v_t, 0.55 * np.exp(-(u_eval / 0.35) ** 2) - 0.12 * (u_eval ** 2 + v_t ** 2)), axis=1)
        vt[:, 0] = u_t - 0.32 * r2
        rim = (np.abs(u_t) > 0.85) | (np.abs(v_t) > 0.85)
        ctx1 = build_fast_submesh_context(vt, ft, ~rim, rim)
        x01 = vt[ctx1.sub_vertex_ids]
        qe1, _, _ = fast_closest_points_on_triangles(x01, vd, fd)
        fh1 = fast_sample_donor_via_harmonic_disk(x01, ctx1.sub_faces, vd, fd)
        rt1 = compute_intrinsic_slip_routing(x01, ctx1.sub_faces, ctx1.internal_local_mask, qe1, fh1["q_sub"])
        self.assertGreaterEqual(rt1["gamma_global"], 0.50)
        self.assertEqual(rt1["route_decision"], "harmonic_uv")

        # 2) Near-isometric mild curved patch (small normal dent, no tangential fold crossing)
        v_iso, f_iso = _make_grid_mesh(15, 15, width=2.0, height=2.0)
        v_iso[:, 2] = 0.12 * np.exp(-1.5 * (v_iso[:, 0] ** 2 + v_iso[:, 1] ** 2))
        v_dented = v_iso.copy()
        r = np.linalg.norm(v_iso[:, :2], axis=1)
        lic = r < 0.72
        ring1, _ = expand_rings(lic, f_iso, rings=1)
        hard = ring1 & ~lic
        v_dented[lic, 2] -= 0.04 * np.exp(-4.0 * (r[lic] ** 2))
        ctx2 = build_fast_submesh_context(v_dented, f_iso, lic, hard)
        x02 = v_dented[ctx2.sub_vertex_ids]
        qe2, _, _ = fast_closest_points_on_triangles(x02, v_iso, f_iso)
        fh2 = fast_sample_donor_via_harmonic_disk(x02, ctx2.sub_faces, v_iso, f_iso)
        rt2 = compute_intrinsic_slip_routing(x02, ctx2.sub_faces, ctx2.internal_local_mask, qe2, fh2["q_sub"])
        self.assertLess(rt2["gamma_global"], 0.15)
        self.assertEqual(rt2["route_decision"], "euclidean")

    def test_solve_slip_routed_hybrid_safety_and_hard_protection(self):
        """Routed solver enforces exact zero drift on frozen regions & passes safety in both modes."""
        v, f = _make_grid_mesh(15, 15, width=2.0, height=2.0)
        v[:, 2] = 0.05 * np.sin(3.0 * v[:, 0]) * np.cos(3.0 * v[:, 1])
        r = np.linalg.norm(v[:, :2], axis=1)
        lic = r < 0.72
        ring1, _ = expand_rings(lic, f, rings=1)
        hard = ring1 & ~lic
        frozen = ~lic

        v_inp = v.copy()
        v_inp[lic, 2] -= 0.05 * np.exp(-3.0 * (r[lic] ** 2))

        for force_h in (False, True):
            res = solve_slip_routed_hybrid(
                v_inp,
                f,
                lic,
                hard_protected_mask=hard,
                ref_vertices=v,
                ref_faces=f,
                run_icp=False,
                force_harmonic=force_h,
            )
            self.assertTrue(res["safety"]["passed"])
            self.assertEqual(float(np.max(np.linalg.norm(res["world"][frozen] - v_inp[frozen], axis=1))), 0.0)
            if not force_h:
                self.assertTrue(res["harmonic_skipped"])
            else:
                self.assertFalse(res["harmonic_skipped"])
                self.assertGreaterEqual(res["uv_diagnostics"]["uv_hit_ratio"], 0.95)

    def test_listwise_per_dof_isolation(self):
        """Updating on pure dome (u0) preferences leaves orthogonal log_keep precision & weights untouched."""
        cell = ListwisePreferenceMemoryCell()
        phi = np.array([1.0, 0.4, 0.5, 0.7, 0.3, 0.2], dtype=np.float64)
        L3_before = cell.L[3].copy()
        H3_before = cell.H[3].copy()
        W3_before = cell.W[:, 3].copy()

        # Construct a pure u0 gallery (all diffs strictly along coordinate 0)
        m, _ = cell.predict(phi)
        g_thetas = [
            m.copy(),
            m + np.array([0.45, 0.0, 0.0, 0.0]),
            m + np.array([-0.45, 0.0, 0.0, 0.0]),
            m + np.array([0.90, 0.0, 0.0, 0.0]),
        ]
        info = cell.update_listwise(phi, g_thetas, win_idx=1)

        self.assertEqual(info["updated_dofs"], [0])
        np.testing.assert_array_equal(cell.L[3], L3_before)
        np.testing.assert_array_equal(cell.H[3], H3_before)
        np.testing.assert_array_equal(cell.W[:, 3], W3_before)
        self.assertGreater(float(np.linalg.norm(cell.L[0] - L3_before)), 0.05)

    def test_listwise_memory_convergence_all_directions(self):
        """Plackett-Luce Listwise Memory learns challenging negative-log_keep Silky persona cleanly."""
        W_silky = np.array(
            [
                [1.10, -0.05, 0.05, -0.35],
                [0.25, -0.10, 0.00, -0.40],
                [0.55, 0.10, 0.00, -0.90],
                [0.10, 0.00, 0.00, 0.25],
                [0.30, -0.05, 0.00, -0.30],
                [0.10, 0.05, 0.05, -0.25],
            ],
            dtype=np.float64,
        )
        rng = np.random.default_rng(77)

        def _sample(n: int) -> np.ndarray:
            f = np.zeros((n, 6), dtype=np.float64)
            f[:, 0] = 1.0
            f[:, 1] = rng.uniform(0.05, 1.0, n)
            f[:, 2] = rng.uniform(0.0, 0.95, n)
            f[:, 3] = rng.uniform(0.2, 0.95, n)
            f[:, 4] = rng.uniform(0.05, 1.2, n)
            f[:, 5] = rng.uniform(0.05, 0.9, n)
            return f

        tr = _sample(16)
        te = _sample(10)
        cell = ListwisePreferenceMemoryCell()
        err_before = float(np.mean([np.linalg.norm(cell.predict(p)[0] - (p @ W_silky)) for p in te]))
        _, std_before = cell.predict(te[0])

        for r_idx in range(4):
            for idx, p in enumerate(tr):
                gallery = cell.propose_gallery(p, round_idx=r_idx, seed=500 + 37 * r_idx + idx)
                gt = p @ W_silky
                dists = [float(np.linalg.norm(c["theta"] - gt)) for c in gallery]
                cell.update_listwise(p, [c["theta"] for c in gallery], win_idx=int(np.argmin(dists)))

        err_after = float(np.mean([np.linalg.norm(cell.predict(p)[0] - (p @ W_silky)) for p in te]))
        _, std_after = cell.predict(te[0])
        self.assertLess(err_after, 0.45 * err_before, f"Listwise failed to converge: {err_before:.3f} -> {err_after:.3f}")
        self.assertTrue(np.all(std_after < std_before))

    def test_listwise_memory_json_roundtrip(self):
        """JSON serialization preserves all 4 independent posteriors & predict outputs identically."""
        cell = ListwisePreferenceMemoryCell()
        phi = np.array([1.0, 0.3, 0.7, 0.85, 0.45, 0.25], dtype=np.float64)
        g = cell.propose_gallery(phi, round_idx=0, seed=11)
        cell.update_listwise(phi, [c["theta"] for c in g], win_idx=1)
        cell.update_direct(phi, np.array([0.9, 0.1, -0.05, 2.1]))

        restored = ListwisePreferenceMemoryCell.from_dict(json.loads(json.dumps(cell.to_dict())))
        m1, s1 = cell.predict(phi)
        m2, s2 = restored.predict(phi)
        np.testing.assert_allclose(m1, m2, atol=1e-12)
        np.testing.assert_allclose(s1, s2, atol=1e-12)
        self.assertEqual(restored.listwise_updates, 1)
        self.assertEqual(restored.direct_updates, 1)


if __name__ == "__main__":
    unittest.main()
