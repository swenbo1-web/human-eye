"""Unit tests for Phase 2 Sparse Variational, PDAS, and Dual-Layer Solvers."""
from __future__ import annotations

import sys
from pathlib import Path
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from m6_variational_lab.dual_layer_solver import (
    solve_dual_layer_joint,
    solve_protected_normal_fairing,
)
from m6_variational_lab.manifold_solver import (
    _point_to_triangles_signed_distance,
    build_submesh_context,
    compute_vertex_normals,
    resolve_interpenetration,
)
from m6_variational_lab.sparse_variational import (
    build_fast_submesh_context,
    resolve_interpenetration_primal_dual,
    solve_sparse_biharmonic_fairing,
    solve_sparse_reference_transfer,
)
from m6_variational_lab.test_manifold_solver import make_grid_mesh


class TestPhase2Solvers(unittest.TestCase):
    def test_sparse_biharmonic_matches_phase1_dense_and_pcg(self):
        clean, faces = make_grid_mesh(17, 17, 16.0)
        r = np.linalg.norm(clean[:, :2], axis=1)
        licensed = r <= 5.2
        hard = clean[:, 1] > 4.2

        dented = clean.copy()
        dented[:, 2] -= np.where((r < 3.0) & ~hard, 0.7 * np.exp(-(r ** 2) / 2.5), 0.0)

        ctx1 = build_submesh_context(dented, faces, licensed, hard)
        ctx2 = build_fast_submesh_context(dented, faces, licensed, hard)
        self.assertTrue(np.array_equal(ctx1.sub_vertex_ids, ctx2.sub_vertex_ids))
        A1_II = ctx1.biharmonic_matrix[np.ix_(ctx1.internal_local_mask, ctx1.internal_local_mask)]
        self.assertLess(float(np.max(np.abs(A1_II - ctx2.A_II_dense))), 1e-10)

        res_dense = solve_sparse_biharmonic_fairing(dented, faces, licensed, hard, dense_threshold=5000)
        res_pcg = solve_sparse_biharmonic_fairing(dented, faces, licensed, hard, dense_threshold=1)
        self.assertEqual(res_dense["solve_mode"], "dense_cholesky")
        self.assertEqual(res_pcg["solve_mode"], "sparse_pcg")
        self.assertLess(float(np.max(np.abs(res_dense["world"] - res_pcg["world"]))), 1e-5)

        ref_res = solve_sparse_reference_transfer(dented, clean, faces, licensed, hard, dense_threshold=1)
        err_b = np.linalg.norm(dented[licensed & ~hard] - clean[licensed & ~hard])
        err_a = np.linalg.norm(ref_res["world"][licensed & ~hard] - clean[licensed & ~hard])
        self.assertLess(err_a, 0.05 * err_b)

    def test_pdas_beats_naive_push_and_monotonic_active_set_on_deep_poke(self):
        nx, ny, span = 23, 23, 20.0
        xs = np.linspace(-span / 2.0, span / 2.0, nx)
        ys = np.linspace(-span / 2.0, span / 2.0, ny)
        gx, gy = np.meshgrid(xs, ys, indexing="ij")
        r2 = gx ** 2 + gy ** 2
        faces = []
        for i in range(nx - 1):
            for j in range(ny - 1):
                a = i * ny + j
                b = (i + 1) * ny + j
                c = (i + 1) * ny + (j + 1)
                d = i * ny + (j + 1)
                faces.append([a, b, c])
                faces.append([a, c, d])
        f_arr = np.asarray(faces, dtype=np.int64)

        # Sharp localized poke of depth 1.15 with 0.20 outer clearance
        z_in = 0.012 * (gx ** 2 - 0.3 * gy ** 2) + 1.15 * np.exp(-r2 / 2.2)
        v_in = np.stack([gx.ravel(), gy.ravel(), z_in.ravel()], axis=1)
        z_out = 0.012 * (gx ** 2 - 0.3 * gy ** 2) + 0.20
        v_out = np.stack([gx.ravel(), gy.ravel(), z_out.ravel()], axis=1)

        r = np.linalg.norm(v_out[:, :2], axis=1)
        licensed = r <= 7.5
        hard = r > 7.5
        min_gap = 0.12

        # Naive Push baseline energy
        ctx = build_submesh_context(v_out, f_arr, licensed, hard)
        I = ctx.internal_local_mask
        A_II = ctx.biharmonic_matrix[np.ix_(I, I)]
        ivn = compute_vertex_normals(v_in, f_arr)
        iv0, iv1, iv2 = v_in[f_arr[:, 0]], v_in[f_arr[:, 1]], v_in[f_arr[:, 2]]
        ifn = np.cross(iv1 - iv0, iv2 - iv0)
        ifn /= np.maximum(np.linalg.norm(ifn, axis=1, keepdims=True), 1e-15)
        sd_i, pn_i = _point_to_triangles_signed_distance(v_out[licensed], v_in, f_arr, ifn, ivn)
        naive_out = v_out.copy()
        viol = sd_i < min_gap
        lic_ids = np.flatnonzero(licensed)
        naive_out[lic_ids[viol]] += (min_gap - sd_i[viol] + 1e-5)[:, None] * pn_i[viol]
        u_naive = (naive_out[ctx.sub_vertex_ids] - v_out[ctx.sub_vertex_ids])[I]
        e_naive = float(np.sum(u_naive * (A_II @ u_naive)))

        mono = resolve_interpenetration(v_out, f_arr, v_in, f_arr, licensed, hard, min_gap=min_gap)
        u_mono = (mono["world"][ctx.sub_vertex_ids] - v_out[ctx.sub_vertex_ids])[I]
        e_mono = float(np.sum(u_mono * (A_II @ u_mono)))

        pdas = resolve_interpenetration_primal_dual(v_out, f_arr, v_in, f_arr, licensed, hard, min_gap=min_gap)
        self.assertEqual(pdas["final_penetrating_count"], 0)
        self.assertEqual(pdas["final_below_gap_count"], 0)
        self.assertGreaterEqual(pdas["final_min_signed_dist"], min_gap - 1e-4)
        self.assertTrue(np.array_equal(pdas["world"][hard], v_out[hard]))
        self.assertLess(pdas["bending_energy"], e_naive)
        self.assertLess(pdas["bending_energy"], e_mono)

    def test_protected_normal_fairing_and_dual_layer_joint(self):
        clean, faces = make_grid_mesh(15, 15, 14.0)
        r = np.linalg.norm(clean[:, :2], axis=1)
        licensed = r <= 5.0
        hard = clean[:, 1] > 4.0

        dented = clean.copy()
        dented[:, 2] -= np.where((r < 2.8) & ~hard, 0.5 * np.exp(-(r ** 2) / 2.2), 0.0)

        # Corrupt custom normals ONLY inside licensed region (up to ~60 deg noise)
        geom_n = compute_vertex_normals(dented, faces)
        corrupted_n = geom_n.copy()
        rng = np.random.default_rng(42)
        inside = licensed & ~hard & (r < 3.0)
        corrupted_n[inside] += rng.normal(0.0, 0.45, size=(int(inside.sum()), 3))
        corrupted_n /= np.linalg.norm(corrupted_n, axis=1, keepdims=True)

        nres = solve_protected_normal_fairing(dented, faces, corrupted_n, licensed, hard)
        self.assertEqual(nres["outside_max_drift_deg"], 0.0)
        self.assertLess(nres["div_after_max_deg"], 0.35 * nres["div_before_max_deg"])
        unit_err = np.max(np.abs(np.linalg.norm(nres["vertex_normals"], axis=1) - 1.0))
        self.assertLess(float(unit_err), 1e-12)

        joint = solve_dual_layer_joint(dented, faces, corrupted_n, licensed, hard)
        self.assertTrue(joint["geo_safety"]["passed"])
        self.assertTrue(np.array_equal(joint["world"][hard], dented[hard]))
        self.assertEqual(joint["normal_stats"]["outside_max_drift_deg"], 0.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
