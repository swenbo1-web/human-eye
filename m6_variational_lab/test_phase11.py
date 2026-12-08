"""Unit tests for Phase 11 (M6-VARIATIONAL-MANIFOLD-011):
1. fast_csr_matvec exact equivalence with CSRMatrix.matvec (1D, 2D, and empty rows).
2. solve_fast_biharmonic_extension residual accuracy & speedup over Phase 2-10 PCG.
3. align_collar_fast_compact_se3 locks rotation with vertex compaction & fallback widening.
4. resolve_interpenetration_bvh_pdas clears penetration faster than brute-force PDAS.
5. solve_fast_production_m6 matches Phase 10 on dense meshes and preserves healthy 0.0.
6. solve_fast_production_m6 achieves >= 2.5x speedup on 81x81 high-density sparse PCG.
"""

from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path
from time import perf_counter_ns

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from m6_variational_lab.cross_topology_transfer import _solve_biharmonic_extension  # noqa: E402
from m6_variational_lab.fast_production_engine import (  # noqa: E402
    solve_fast_production_m6,
)
from m6_variational_lab.fast_sparse_solver import (  # noqa: E402
    align_collar_fast_compact_se3,
    fast_csr_matvec,
    resolve_interpenetration_bvh_pdas,
    solve_fast_biharmonic_extension,
)
from m6_variational_lab.manifold_solver import compute_vertex_normals, expand_rings  # noqa: E402
from m6_variational_lab.production_m6_session import (  # noqa: E402
    ProductionM6Config,
    solve_production_m6,
)
from m6_variational_lab.sparse_variational import (  # noqa: E402
    _build_csr_from_coo,
    build_fast_submesh_context,
    resolve_interpenetration_primal_dual,
)
from m6_variational_lab.test_phase6 import _make_grid_mesh  # noqa: E402


def _rot_z(deg: float) -> np.ndarray:
    rad = math.radians(deg)
    c, s = math.cos(rad), math.sin(rad)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]], dtype=np.float64)


class TestPhase11(unittest.TestCase):
    def test_fast_csr_matvec_matches_reference_including_empty_rows(self):
        verts, faces = _make_grid_mesh(15, 15, width=2.0, height=2.0)
        r = np.sqrt(verts[:, 0] ** 2 + verts[:, 1] ** 2)
        ctx = build_fast_submesh_context(verts, faces, r <= 0.65)
        A = ctx.A_II_csr

        rng = np.random.default_rng(11)
        x2 = rng.normal(size=(A.nrows, 3))
        x1 = x2[:, 0]
        self.assertLess(float(np.max(np.abs(fast_csr_matvec(A, x2) - A.matvec(x2)))), 1e-12)
        self.assertLess(float(np.max(np.abs(fast_csr_matvec(A, x1) - A.matvec(x1)))), 1e-12)

        # Deliberate sparse matrix with empty rows (row 1 and row 4 have no nonzeros)
        rows = np.array([0, 0, 2, 3, 3], dtype=np.int64)
        cols = np.array([0, 2, 1, 2, 4], dtype=np.int64)
        vals = np.array([2.5, -1.0, 3.0, 1.5, 4.0], dtype=np.float64)
        M_empty = _build_csr_from_coo(5, 5, rows, cols, vals)
        xe2 = rng.normal(size=(5, 3))
        xe1 = xe2[:, 1]
        self.assertLess(float(np.max(np.abs(fast_csr_matvec(M_empty, xe2) - M_empty.matvec(xe2)))), 1e-12)
        self.assertLess(float(np.max(np.abs(fast_csr_matvec(M_empty, xe1) - M_empty.matvec(xe1)))), 1e-12)

    def test_fast_biharmonic_extension_accuracy_and_speedup_on_high_density(self):
        verts, faces = _make_grid_mesh(61, 61, width=2.0, height=2.0)
        verts[:, 2] = 0.06 * (verts[:, 0] ** 2 - verts[:, 1] ** 2)
        r = np.sqrt(verts[:, 0] ** 2 + verts[:, 1] ** 2)
        ctx = build_fast_submesh_context(verts, faces, r <= 0.72, dense_threshold=200)
        self.assertEqual(ctx.solve_mode, "sparse_pcg")

        x0_B = verts[ctx.sub_vertex_ids[ctx.boundary_local_mask]]
        rhs = -fast_csr_matvec(ctx.A_IB_csr, x0_B)
        rhs_norm = np.maximum(np.linalg.norm(rhs, axis=0), 1e-12)

        t0 = perf_counter_ns()
        xb_old = _solve_biharmonic_extension(ctx, x0_B)
        ms_old = (perf_counter_ns() - t0) / 1e6

        t1 = perf_counter_ns()
        xb_fast = solve_fast_biharmonic_extension(ctx, x0_B)
        ms_fast = (perf_counter_ns() - t1) / 1e6

        res_fast = float(np.max(np.linalg.norm(fast_csr_matvec(ctx.A_II_csr, xb_fast) - rhs, axis=0) / rhs_norm))
        self.assertLess(res_fast, 1e-6)
        self.assertLess(float(np.max(np.abs(xb_fast - xb_old))), 3e-3)
        self.assertGreaterEqual(ms_old / max(ms_fast, 1e-6), 2.0)

    def test_fast_compact_se3_icp_locks_rotation_with_tight_and_fallback_crop(self):
        verts, faces = _make_grid_mesh(nx=21, ny=21, width=2.0, height=2.0)
        verts[:, 2] = (
            0.28 * np.exp(-(verts[:, 0] ** 2 + verts[:, 1] ** 2))
            + 0.14 * np.sin(2.1 * verts[:, 0]) * np.cos(1.7 * verts[:, 1])
        )
        v_nrm = compute_vertex_normals(verts, faces)

        R_gt = _rot_z(8.0)
        t_gt = np.array([0.05, -0.04, 0.06], dtype=np.float64)
        front_verts = verts @ R_gt.T + t_gt
        back_verts = front_verts.copy()
        back_verts[:, 2] -= 0.035
        ref_verts = np.vstack([front_verts, back_verts])
        ref_faces = np.vstack([faces, faces[:, ::-1] + len(front_verts)])

        r2 = verts[:, 0] ** 2 + verts[:, 1] ** 2
        collar_mask = (r2 >= 0.25) & (r2 <= 0.72)

        al_tight = align_collar_fast_compact_se3(
            verts[collar_mask],
            ref_verts,
            ref_faces,
            collar_normals=v_nrm[collar_mask],
            n_iter=20,
        )
        self.assertTrue(al_tight["used_tight_crop"])
        self.assertLess(len(al_tight["rv_crop"]), len(ref_verts))
        self.assertLess(al_tight["collar_rms"], 2e-3)
        R_err = al_tight["R"].T @ R_gt
        cos_theta = float(np.clip(0.5 * (np.trace(R_err) - 1.0), -1.0, 1.0))
        self.assertLess(math.degrees(math.acos(cos_theta)), 1.0)

        # Force fallback widening when shifted donor sits outside tight_pad_factor box
        ref_verts_shifted = ref_verts + np.array([0.0, 0.0, 1.5], dtype=np.float64)
        al_fb = align_collar_fast_compact_se3(
            verts[collar_mask],
            ref_verts_shifted,
            ref_faces,
            collar_normals=v_nrm[collar_mask],
            n_iter=20,
            tight_pad_factor=0.30,
            fallback_pad_factor=3.5,
        )
        self.assertFalse(al_fb["used_tight_crop"])
        self.assertLess(al_fb["collar_rms"], 2e-3)

    def test_bvh_pdas_matches_reference_clearance_and_speedup(self):
        v_lid, f_lid = _make_grid_mesh(17, 17, width=2.0, height=2.0)
        r2 = v_lid[:, 0] ** 2 + v_lid[:, 1] ** 2
        v_lid[:, 2] = 0.15 * np.exp(-1.2 * r2)
        r = np.sqrt(r2)
        lic = r <= 0.72
        ring1, _ = expand_rings(lic, f_lid, rings=1)
        hard = ring1 & ~lic
        v_lid_pen = v_lid.copy()
        v_lid_pen[:, 2] -= np.where(r <= 0.35, 0.18 * np.exp(-(r ** 2) / (2.0 * 0.14 ** 2)), 0.0)

        # High-density 41x41 (3,200-tri) eyeball obstacle so O(V*F) vs O(V log F) shows clean win
        obs_v, obs_f = _make_grid_mesh(41, 41, width=2.4, height=2.4)
        obs_r2 = obs_v[:, 0] ** 2 + obs_v[:, 1] ** 2
        obs_v[:, 2] = 0.17 - 0.35 * obs_r2

        ref_pdas = resolve_interpenetration_primal_dual(
            v_lid_pen, f_lid, obs_v, obs_f, lic, hard_protected_mask=hard, min_gap=0.004, max_iters=10, fold_increase_max_deg=25.0
        )
        bvh_pdas = resolve_interpenetration_bvh_pdas(
            v_lid_pen, f_lid, obs_v, obs_f, lic, hard_protected_mask=hard, min_gap=0.004, max_iters=10, fold_increase_max_deg=25.0
        )

        self.assertEqual(ref_pdas["final_penetrating_count"], 0)
        self.assertEqual(bvh_pdas["final_penetrating_count"], 0)
        self.assertGreaterEqual(bvh_pdas["final_min_signed_dist"], 0.003)
        self.assertLess(float(np.max(np.linalg.norm(bvh_pdas["world"] - ref_pdas["world"], axis=1))), 5e-4)
        self.assertGreater(ref_pdas["solve_ms"], bvh_pdas["solve_ms"])

    def test_fast_production_engine_exact_equivalence_on_dense_mesh(self):
        verts, faces = _make_grid_mesh(21, 21, width=2.0, height=2.0)
        verts[:, 2] = 0.06 * (verts[:, 0] ** 2 - 0.5 * verts[:, 1] ** 2)
        r = np.sqrt(verts[:, 0] ** 2 + verts[:, 1] ** 2)
        lic = r <= 0.72
        ring1, _ = expand_rings(lic, faces, rings=1)
        hard = ring1 & ~lic

        dented = verts.copy()
        dented[:, 2] -= np.where(r <= 0.35, 0.14 * np.exp(-(r ** 2) / (2.0 * 0.14 ** 2)), 0.0)

        p10 = solve_production_m6(
            dented, faces, lic, hard, ref_vertices=verts, ref_faces=faces, config=ProductionM6Config(fold_increase_max_deg=12.0)
        )
        p11 = solve_fast_production_m6(
            dented, faces, lic, hard, ref_vertices=verts, ref_faces=faces, config=ProductionM6Config(fold_increase_max_deg=12.0)
        )
        self.assertEqual(p11["diagnostics"]["engine_backend"], "phase11_fast_sparse")
        self.assertEqual(p11["diagnostics"]["solve_mode"], "dense_cholesky")
        self.assertLess(float(np.max(np.linalg.norm(p11["world"] - p10["world"], axis=1))), 1e-10)

        hlth = solve_fast_production_m6(
            verts, faces, lic, hard, ref_vertices=verts, ref_faces=faces
        )
        self.assertEqual(float(np.max(np.linalg.norm(hlth["world"] - verts, axis=1))), 0.0)

    def test_fast_production_engine_high_density_81x81_speedup(self):
        verts, faces = _make_grid_mesh(nx=81, ny=81, width=2.0, height=2.0)
        verts[:, 2] = 0.06 * (verts[:, 0] ** 2 - verts[:, 1] ** 2)
        r = np.sqrt(verts[:, 0] ** 2 + verts[:, 1] ** 2)
        licensed = r <= 0.78
        dented = verts.copy()
        dented[:, 2] -= np.where(r <= 0.58, 0.14 * np.exp(-(r ** 2) / (2.0 * 0.25 ** 2)), 0.0)
        rms_before = float(np.sqrt(np.mean(np.sum((dented[licensed] - verts[licensed]) ** 2, axis=1))))

        cfg = ProductionM6Config(fold_increase_max_deg=12.0, dense_threshold=1200)
        p10 = solve_production_m6(dented, faces, licensed, ref_vertices=verts, ref_faces=faces, config=cfg)
        p11 = solve_fast_production_m6(dented, faces, licensed, ref_vertices=verts, ref_faces=faces, config=cfg)

        self.assertEqual(p11["diagnostics"]["solve_mode"], "sparse_pcg")
        self.assertTrue(p11["safety"]["passed"])
        rms_after = float(np.sqrt(np.mean(np.sum((p11["world"][licensed] - verts[licensed]) ** 2, axis=1))))
        self.assertGreaterEqual(100.0 * (rms_before - rms_after) / rms_before, 95.0)
        speedup = p10["diagnostics"]["timings_ms"]["total_ms"] / max(p11["diagnostics"]["timings_ms"]["total_ms"], 1e-6)
        self.assertGreaterEqual(speedup, 2.5)


if __name__ == "__main__":
    unittest.main()
