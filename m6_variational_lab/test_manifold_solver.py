"""Unit tests for Protected Variational Surface Manifold Engine."""
from __future__ import annotations

import sys
from pathlib import Path
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from m6_variational_lab.manifold_solver import (
    apply_safety_projection,
    build_submesh_context,
    compute_continuous_manifold_ceiling,
    detect_curvature_anomaly_mask,
    generate_pareto_candidates,
    resolve_interpenetration,
    solve_biharmonic_fairing,
    solve_reference_guided_biharmonic,
)


def make_grid_mesh(nx: int = 19, ny: int = 19, span: float = 20.0):
    xs = np.linspace(-span / 2.0, span / 2.0, nx)
    ys = np.linspace(-span / 2.0, span / 2.0, ny)
    gx, gy = np.meshgrid(xs, ys, indexing="ij")
    verts = np.stack([gx.ravel(), gy.ravel(), np.zeros(nx * ny)], axis=1)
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


class TestManifoldSolver(unittest.TestCase):
    def test_planar_nullspace_and_dent_recovery(self):
        clean, faces = make_grid_mesh(19, 19, 20.0)
        r = np.linalg.norm(clean[:, :2], axis=1)
        licensed = r <= 6.5
        hard = (clean[:, 1] > 5.0) | (r > 7.5)

        # Inject smooth dent inside licensed & non-hard region
        dent_profile = np.where((r < 4.0) & ~hard, -1.2 * np.exp(-(r ** 2) / 4.5), 0.0)
        dented = clean.copy()
        dented[:, 2] += dent_profile

        ctx = build_submesh_context(dented, faces, licensed, hard)
        fair_sub = solve_biharmonic_fairing(dented, ctx)
        reconstructed = dented.copy()
        reconstructed[ctx.sub_vertex_ids] = fair_sub

        # Exact zero motion on hard-protected & unlicensed
        self.assertTrue(np.array_equal(reconstructed[hard], dented[hard]))
        self.assertTrue(np.array_equal(reconstructed[~licensed], dented[~licensed]))

        # Near-exact recovery of flat plane
        err_after = np.max(np.abs(reconstructed[:, 2] - clean[:, 2]))
        self.assertLess(err_after, 0.08)

    def test_curved_surface_c1_preservation_and_healthy_gating(self):
        clean, faces = make_grid_mesh(21, 21, 20.0)
        # Curved quadratic cheek surface z = 0.02 * (x^2 + 0.5 * y^2)
        clean[:, 2] = 0.02 * (clean[:, 0] ** 2 + 0.5 * clean[:, 1] ** 2)
        r = np.linalg.norm(clean[:, :2], axis=1)
        licensed = r <= 6.0
        hard = clean[:, 1] > 4.5

        # Healthy negative control: anomaly gating must stay silent!
        gated_healthy, ginfo = detect_curvature_anomaly_mask(clean, faces, licensed, hard)
        self.assertFalse(ginfo["anomaly_detected"])
        self.assertEqual(int(gated_healthy.sum()), 0)

        # Inject dent and verify gating detects core while ignoring far normal corners
        dented = clean.copy()
        dented[:, 2] -= np.where((r < 3.0) & ~hard, 0.9 * np.exp(-(r ** 2) / 2.2), 0.0)
        gated_dent, ginfo_dent = detect_curvature_anomaly_mask(dented, faces, licensed, hard)
        self.assertTrue(ginfo_dent["anomaly_detected"])
        self.assertGreater(int(gated_dent.sum()), 12)
        self.assertLess(int(gated_dent.sum()), int(licensed.sum()))

        out = generate_pareto_candidates(dented, faces, licensed, hard, use_anomaly_gating=True)
        self.assertEqual(out["status"], "solved")
        c0 = out["candidates"]["C0_fair"]["world"]
        self.assertTrue(np.array_equal(c0[hard], dented[hard]))
        self.assertTrue(out["candidates"]["C0_fair"]["safety"]["passed"])

        ceiling = compute_continuous_manifold_ceiling(
            dented, clean, out["submesh_context"], out["spectral"]
        )
        rms_before = float(np.sqrt(np.mean((dented[licensed, 2] - clean[licensed, 2]) ** 2)))
        rms_ceil = float(np.sqrt(np.mean((ceiling["world"][licensed, 2] - clean[licensed, 2]) ** 2)))
        self.assertLess(rms_ceil, 0.35 * rms_before)

    def test_degenerate_triangle_robustness(self):
        verts, faces = make_grid_mesh(9, 9, 10.0)
        # Collapse one interior edge almost to zero
        verts[40] = verts[39] + np.array([1e-13, 0.0, 0.0])
        licensed = np.linalg.norm(verts[:, :2], axis=1) <= 3.5
        out = generate_pareto_candidates(verts, faces, licensed)
        for cand in out["candidates"].values():
            self.assertTrue(np.isfinite(cand["world"]).all())

    def test_safety_projection_clamps_extreme_folds(self):
        clean, faces = make_grid_mesh(11, 11, 10.0)
        r = np.linalg.norm(clean[:, :2], axis=1)
        licensed = r <= 3.5
        ctx = build_submesh_context(clean, faces, licensed)
        x0 = clean[ctx.sub_vertex_ids]
        extreme = x0.copy()
        # Push center up by huge amount to trigger >8 deg fold / flip
        center = int(np.argmin(r[ctx.sub_vertex_ids]))
        extreme[center, 2] += 8.0
        safe_sub, alpha, guard = apply_safety_projection(
            x0, extreme, ctx.sub_faces, ctx.internal_local_mask, fold_increase_max_deg=8.0
        )
        self.assertLess(alpha, 1.0)
        self.assertTrue(guard["passed"])
        self.assertEqual(guard["flipped_faces"], 0)
        self.assertEqual(guard["extra_folds_above_limit"], 0)

    def test_reference_transfer_and_active_set_interpenetration(self):
        clean, faces = make_grid_mesh(15, 15, 14.0)
        # Reference has realistic dimple within 8-deg fold feasibility
        ref = clean.copy()
        r = np.linalg.norm(ref[:, :2], axis=1)
        ref[:, 2] += 0.18 * np.exp(-(r ** 2) / 5.0)
        licensed = r <= 5.5
        hard = clean[:, 1] > 4.5
        res = solve_reference_guided_biharmonic(clean, ref, faces, licensed, hard)
        self.assertTrue(res["safety"]["passed"])
        self.assertTrue(np.array_equal(res["world"][hard], clean[hard]))
        err_before = np.linalg.norm(clean[licensed & ~hard] - ref[licensed & ~hard])
        err_after = np.linalg.norm(res["world"][licensed & ~hard] - ref[licensed & ~hard])
        self.assertLess(err_after, 0.15 * err_before)

        # Interpenetration test: inner body dome poking through outer cloth shell
        inner, inner_faces = make_grid_mesh(15, 15, 14.0)
        inner[:, 2] = 0.9 * np.exp(-(np.linalg.norm(inner[:, :2], axis=1) ** 2) / 6.0) - 0.1
        outer, outer_faces = make_grid_mesh(15, 15, 14.0)
        outer[:, 2] = 0.05  # Penetrated in the center by 0.75 units!
        outer_licensed = np.linalg.norm(outer[:, :2], axis=1) <= 5.5
        outer_hard = np.linalg.norm(outer[:, :2], axis=1) > 5.5

        interp = resolve_interpenetration(
            outer, outer_faces, inner, inner_faces, outer_licensed, outer_hard, min_gap=0.15
        )
        self.assertGreater(interp["initial_penetrating_count"], 5)
        self.assertEqual(interp["final_penetrating_count"], 0)
        self.assertGreaterEqual(interp["final_min_signed_dist"], 0.149)
        self.assertTrue(np.array_equal(interp["world"][outer_hard], outer[outer_hard]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
