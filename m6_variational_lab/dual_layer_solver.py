"""Dual-Layer Protected Solver: Editable Custom Split Normals + Biharmonic Geometry.

Solves the root cause uncovered in Phase 1 Experiment B (Fengchi V21: 132/133
licensed vertices had >3 deg custom-normal divergence up to 96.81 deg).
Provides C1-clamped tangent/normal-field biharmonic fairing and byte-exact
isolated custom_normal + sharp_edge writeback in Blender 5.2 LTS.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
from time import perf_counter_ns
from typing import Any, Dict, Optional, Tuple

import numpy as np

from m6_variational_lab.sparse_variational import (
    CSRMatrix,
    build_fast_submesh_context,
    solve_pcg,
    solve_sparse_biharmonic_fairing,
)


def solve_protected_normal_fairing(
    vertices: np.ndarray,
    faces: np.ndarray,
    orig_vertex_normals: np.ndarray,
    licensed_mask: np.ndarray,
    hard_protected_mask: Optional[np.ndarray] = None,
    geom_weight: float = 2.0,
    dense_threshold: int = 1200,
) -> Dict[str, Any]:
    """Solve C1-clamped biharmonic normal field anchored to geometry & healthy collar.

    Minimizes over movable vertices I:
      n_I^T A_II n_I + 2 n_I^T A_IB n0_B + geom_weight * ||n_I - n_geom_I||_{M_I}^2
    where n_geom is the true face-weighted geometric vertex normal on `vertices`.
    """
    t0 = perf_counter_ns()
    n_global = len(vertices)
    if hard_protected_mask is None:
        hard_protected_mask = np.zeros(n_global, dtype=bool)

    ctx = build_fast_submesh_context(
        vertices, faces, licensed_mask, hard_protected_mask, dense_threshold=dense_threshold
    )
    I = ctx.internal_local_mask
    B = ctx.boundary_local_mask
    n0_sub = orig_vertex_normals[ctx.sub_vertex_ids].astype(np.float64)
    n_geom_sub = ctx.sub_normals.astype(np.float64)

    # Scale geom_weight relative to median diagonal of A_II and M_I for scale invariance
    diag_A = ctx.A_II_csr.diagonal()
    m_I = ctx.mass_diag[I]
    stiffness_scale = float(np.median(diag_A / np.maximum(m_I, 1e-12)))
    gamma = geom_weight * max(stiffness_scale, 1.0)

    rhs_I = -ctx.A_IB_csr.matvec(n0_sub[B]) + (gamma * m_I)[:, None] * n_geom_sub[I]
    if ctx.solve_mode == "dense_cholesky" and ctx.A_II_dense is not None:
        H_II = ctx.A_II_dense + np.diag(gamma * m_I)
        n_I = np.linalg.solve(H_II, rhs_I)
    else:
        row_ids = np.repeat(np.arange(ctx.A_II_csr.nrows, dtype=np.int64), np.diff(ctx.A_II_csr.indptr))
        is_diag = row_ids == ctx.A_II_csr.indices
        new_data = ctx.A_II_csr.data.copy()
        new_data[is_diag] += gamma * m_I[row_ids[is_diag]]
        H_csr = CSRMatrix(
            ctx.A_II_csr.nrows,
            ctx.A_II_csr.ncols,
            ctx.A_II_csr.indptr,
            ctx.A_II_csr.indices,
            new_data,
            ctx.A_II_csr.row_ids,
        )
        n_I, _ = solve_pcg(H_csr, rhs_I)

    # Normalize to unit vectors
    norms = np.linalg.norm(n_I, axis=1, keepdims=True)
    safe = norms[:, 0] > 1e-12
    n_I[safe] /= norms[safe]
    n_I[~safe] = n_geom_sub[I][~safe]

    out_normals = orig_vertex_normals.copy().astype(np.float64)
    out_normals[ctx.sub_vertex_ids[I]] = n_I

    # Measure divergence against true geometric normal before vs after
    global_geom = orig_vertex_normals.copy().astype(np.float64)
    global_geom[ctx.sub_vertex_ids[I]] = n_geom_sub[I]
    movable_global = np.zeros(n_global, dtype=bool)
    movable_global[ctx.sub_vertex_ids[I]] = True

    def _div_deg(a: np.ndarray, b: np.ndarray) -> np.ndarray:
        dots = np.clip(np.einsum("ij,ij->i", a, b), -1.0, 1.0)
        return np.degrees(np.arccos(dots))

    div_before = _div_deg(orig_vertex_normals[movable_global], global_geom[movable_global])
    div_after = _div_deg(out_normals[movable_global], global_geom[movable_global])
    outside_drift = _div_deg(out_normals[~movable_global], orig_vertex_normals[~movable_global])

    return {
        "vertex_normals": out_normals,
        "movable_mask": movable_global,
        "div_before_max_deg": float(div_before.max()) if len(div_before) else 0.0,
        "div_before_median_deg": float(np.median(div_before)) if len(div_before) else 0.0,
        "div_after_max_deg": float(div_after.max()) if len(div_after) else 0.0,
        "div_after_median_deg": float(np.median(div_after)) if len(div_after) else 0.0,
        "outside_max_drift_deg": float(outside_drift.max()) if len(outside_drift) else 0.0,
        "solve_ms": (perf_counter_ns() - t0) / 1e6,
    }


def solve_dual_layer_joint(
    vertices: np.ndarray,
    faces: np.ndarray,
    orig_vertex_normals: np.ndarray,
    licensed_mask: np.ndarray,
    hard_protected_mask: Optional[np.ndarray] = None,
    geom_weight_for_normals: float = 2.0,
    fold_increase_max_deg: float = 8.0,
) -> Dict[str, Any]:
    """Joint Dual-Layer Solver: Biharmonic geometry fairing + matched normal fairing."""
    t0 = perf_counter_ns()
    geo_res = solve_sparse_biharmonic_fairing(
        vertices,
        faces,
        licensed_mask,
        hard_protected_mask,
        fold_increase_max_deg=fold_increase_max_deg,
    )
    norm_res = solve_protected_normal_fairing(
        geo_res["world"],
        faces,
        orig_vertex_normals,
        licensed_mask,
        hard_protected_mask,
        geom_weight=geom_weight_for_normals,
    )
    return {
        "world": geo_res["world"],
        "geo_alpha": geo_res["alpha"],
        "geo_safety": geo_res["safety"],
        "vertex_normals": norm_res["vertex_normals"],
        "movable_mask": norm_res["movable_mask"],
        "normal_stats": {k: v for k, v in norm_res.items() if k not in ("vertex_normals", "movable_mask")},
        "total_solve_ms": (perf_counter_ns() - t0) / 1e6,
    }


def read_blender_loop_normals_and_vertex_avg(obj) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Read current Blender evaluated/stored corner normals, raw INT16_2D, and sharp_edge."""
    mesh = obj.data
    n_v = len(mesh.vertices)
    n_loops = len(mesh.loops)
    n_edges = len(mesh.edges)

    loop_v = np.empty(n_loops, dtype=np.int32)
    mesh.loops.foreach_get("vertex_index", loop_v)
    loop_n = np.empty(n_loops * 3, dtype=np.float32)
    mesh.corner_normals.foreach_get("vector", loop_n)
    loop_n_arr = loop_n.reshape((n_loops, 3)).astype(np.float64)

    vn = np.zeros((n_v, 3), dtype=np.float64)
    np.add.at(vn, loop_v, loop_n_arr)
    norms = np.linalg.norm(vn, axis=1, keepdims=True)
    vn = np.divide(vn, np.maximum(norms, 1e-15))

    raw_custom = np.empty(n_loops * 2, dtype=np.int32)
    if "custom_normal" in mesh.attributes:
        mesh.attributes["custom_normal"].data.foreach_get("value", raw_custom)
    else:
        raw_custom.fill(0)

    sharp_e = np.empty(n_edges, dtype=bool)
    if "sharp_edge" in mesh.attributes:
        mesh.attributes["sharp_edge"].data.foreach_get("value", sharp_e)
    else:
        sharp_e.fill(False)

    return loop_n_arr, vn, raw_custom, sharp_e


def apply_isolated_custom_normals(
    obj,
    target_vertex_normals: np.ndarray,
    movable_vertex_mask: np.ndarray,
    orig_loop_normals: np.ndarray,
    orig_raw_custom: np.ndarray,
    orig_sharp_edges: np.ndarray,
) -> Dict[str, Any]:
    """Write custom normals only for movable loops, restoring non-movable bytes & sharp_edge."""
    mesh = obj.data
    n_loops = len(mesh.loops)
    n_edges = len(mesh.edges)

    loop_v = np.empty(n_loops, dtype=np.int32)
    mesh.loops.foreach_get("vertex_index", loop_v)
    movable_loops = movable_vertex_mask[loop_v]

    edge_verts = np.empty(n_edges * 2, dtype=np.int32)
    mesh.edges.foreach_get("vertices", edge_verts)
    edge_verts = edge_verts.reshape((n_edges, 2))
    # Only edges strictly inside movable vertices may have sharp flags cleared
    interior_edges = movable_vertex_mask[edge_verts[:, 0]] & movable_vertex_mask[edge_verts[:, 1]]

    new_loop_normals = orig_loop_normals.copy()
    new_loop_normals[movable_loops] = target_vertex_normals[loop_v[movable_loops]]

    # 1. Clear interior sharp edges so smooth custom normals take effect cleanly
    if "sharp_edge" in mesh.attributes:
        updated_sharp = orig_sharp_edges.copy()
        updated_sharp[interior_edges] = False
        mesh.attributes["sharp_edge"].data.foreach_set("value", updated_sharp.tolist())

    # 2. Encode custom normals via Blender API
    mesh.normals_split_custom_set(new_loop_normals.astype(np.float32).tolist())

    # 3. Byte-exact restore for all non-interior sharp_edge & non-movable custom_normal INT16_2D rows
    if "sharp_edge" in mesh.attributes:
        after_sharp = np.empty(n_edges, dtype=bool)
        mesh.attributes["sharp_edge"].data.foreach_get("value", after_sharp)
        restored_sharp = np.where(interior_edges, False, orig_sharp_edges)
        mesh.attributes["sharp_edge"].data.foreach_set("value", restored_sharp.tolist())

    if "custom_normal" in mesh.attributes:
        after_raw = np.empty(n_loops * 2, dtype=np.int32).reshape((-1, 2))
        mesh.attributes["custom_normal"].data.foreach_get("value", after_raw.ravel())
        orig_raw_2d = orig_raw_custom.reshape((-1, 2))
        restored_raw = np.where(movable_loops[:, None], after_raw, orig_raw_2d)
        mesh.attributes["custom_normal"].data.foreach_set("value", restored_raw.ravel().tolist())

    mesh.update_tag()
    return {
        "total_loops": n_loops,
        "movable_loops": int(movable_loops.sum()),
        "protected_loops": int((~movable_loops).sum()),
        "interior_edges": int(interior_edges.sum()),
    }


def verify_dual_layer_cold_reopen(
    blend_path: Path,
    obj_name: str,
    orig_raw_custom: np.ndarray,
    orig_loop_normals: np.ndarray,
    movable_vertex_mask: np.ndarray,
    blender_exe: Path,
    tmp_dir: Path,
    blender_cfg_dir: Path,
    shape_key_name: Optional[str] = None,
) -> Dict[str, Any]:
    """Cold-reopen saved blend in fresh Blender process and verify:
    1) Non-movable loops have 0-byte custom_normal drift & 0.0 corner_normal diff.
    2) Shape key (if present) is reversible (0->1->0).
    3) Adding a downstream +1.0 mm expression shape key after custom-normal edit
       actually moves the evaluated surface by 1.000000 mm (editable downstream!).
    """
    check_npz = tmp_dir / "_dl_reopen_ref.npz"
    np.savez(
        check_npz,
        orig_raw=orig_raw_custom.astype(np.int32),
        orig_ln=orig_loop_normals.astype(np.float32),
        movable_v=movable_vertex_mask.astype(bool),
    )
    script = tmp_dir / "_dl_reopen_check.py"
    sk_str = repr(shape_key_name) if shape_key_name else "None"
    code = f"""
import json, bpy, numpy as np
bpy.ops.wm.open_mainfile(filepath=r"{blend_path}")
obj = bpy.data.objects[r"{obj_name}"]
m = obj.data
ref = np.load(r"{check_npz}", allow_pickle=False)
n_v = len(m.vertices)
n_l = len(m.loops)

loop_v = np.empty(n_l, dtype=np.int32)
m.loops.foreach_get("vertex_index", loop_v)
prot_loops = ~ref["movable_v"][loop_v]

raw_now = np.empty(n_l * 2, dtype=np.int32)
m.attributes["custom_normal"].data.foreach_get("value", raw_now)
prot_raw_diff = int(np.count_nonzero(np.any(raw_now.reshape(-1, 2)[prot_loops] != ref["orig_raw"].reshape(-1, 2)[prot_loops], axis=1)))

ln_now = np.empty(n_l * 3, dtype=np.float32)
m.corner_normals.foreach_get("vector", ln_now)
prot_ln_diff = float(np.max(np.abs(ln_now.reshape(-1, 3)[prot_loops] - ref["orig_ln"].reshape(-1, 3)[prot_loops])))

def eval_world():
    dg = bpy.context.evaluated_depsgraph_get()
    eo = obj.evaluated_get(dg)
    em = eo.to_mesh()
    buf = np.empty(n_v * 3, dtype=np.float32)
    em.vertices.foreach_get("co", buf)
    eo.to_mesh_clear()
    mw = np.asarray(obj.matrix_world, dtype=np.float64)
    return (buf.reshape((n_v, 3)).astype(np.float64) @ mw[:3, :3].T) + mw[:3, 3]

sk_name = {sk_str}
sk_reversible = True
sk_peak_mm = 0.0
if sk_name is not None and m.shape_keys is not None:
    for kb in m.shape_keys.key_blocks:
        kb.value = 0.0
    bpy.context.view_layer.update()
    w0 = eval_world()
    kb = m.shape_keys.key_blocks[sk_name]
    kb.value = 1.0
    bpy.context.view_layer.update()
    w1 = eval_world()
    sk_peak_mm = float(np.max(np.linalg.norm((w1 - w0) * 1000.0, axis=1)))
    kb.value = 0.0
    bpy.context.view_layer.update()
    w_back = eval_world()
    sk_reversible = float(np.max(np.linalg.norm(w_back - w0, axis=1))) < 1e-6
    kb.value = 1.0
    bpy.context.view_layer.update()

# Downstream editability test: add a simulated +1.0 mm expression shape key on movable vertices
w_base = eval_world()
if m.shape_keys is None:
    obj.shape_key_add(name="Basis", from_mix=False)
expr_kb = obj.shape_key_add(name="_Test_Downstream_Expr_1mm", from_mix=False)
mw_inv = np.asarray(obj.matrix_world.inverted(), dtype=np.float64)
local_co = np.empty(n_v * 3, dtype=np.float32)
m.vertices.foreach_get("co", local_co)
local_co = local_co.reshape((n_v, 3)).astype(np.float64)
# Shift movable vertices along world +X (1.0 mm = 0.001 m)
w_expr = (local_co @ np.asarray(obj.matrix_world, dtype=np.float64)[:3, :3].T) + np.asarray(obj.matrix_world, dtype=np.float64)[:3, 3]
mov_ids = np.flatnonzero(ref["movable_v"])
w_expr[mov_ids, 0] += 0.001
local_expr = (w_expr @ mw_inv[:3, :3].T) + mw_inv[:3, 3]
expr_kb.data.foreach_set("co", local_expr.astype(np.float32).ravel())
expr_kb.value = 1.0
bpy.context.view_layer.update()
w_after_expr = eval_world()
downstream_expr_mm = float(np.max(np.linalg.norm((w_after_expr[mov_ids] - w_base[mov_ids]) * 1000.0, axis=1)))

print("DL_REOPEN_JSON:" + json.dumps({{
    "protected_loops_byte_drift": prot_raw_diff,
    "protected_loops_normal_max_diff": prot_ln_diff,
    "shape_key_peak_mm": sk_peak_mm,
    "shape_key_reversible": sk_reversible,
    "downstream_1mm_expr_actual_mm": downstream_expr_mm,
}}))
"""
    script.write_text(code, encoding="utf-8")
    env = os.environ.copy()
    env["TEMP"] = str(tmp_dir)
    env["TMP"] = str(tmp_dir)
    env["BLENDER_USER_CONFIG"] = str(blender_cfg_dir)
    proc = subprocess.run(
        [str(blender_exe), "--background", "--factory-startup", "--python", str(script)],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    for line in proc.stdout.splitlines():
        if line.startswith("DL_REOPEN_JSON:"):
            return json.loads(line[len("DL_REOPEN_JSON:"):])
    raise RuntimeError(f"Dual-layer cold reopen check failed:\n{proc.stdout}\n{proc.stderr}")
