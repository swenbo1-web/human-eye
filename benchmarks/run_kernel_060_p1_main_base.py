"""M3 BVH 060-P1 3-Arm Qualification: MAIN_049 vs P0_050 vs P1_060 atop origin/main.

Tests & benchmarks the pure-Python 050->060 chain integrated onto origin/main:
- Single pairs (R3 & 032 heavy)
- End-to-end task_query.surface_nearest_result (051 pre-tree exclusion + 052/054 032 bounds/slices)
- End-to-end surface_scan.surface_scan_result (056 _ScanTreeCache + 060 R3 bounded first contact slices)
- Capture / residency delta round-trip (052 marshal snapshot hit + 055 _nearest_delta_json / owned decode)
- Independent subprocess OS memory probes (--mem-worker)
Zero bare asserts; works identically under -O.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from fractions import Fraction
import gc
import hashlib
import io
import json
import math
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tarfile
import time
import tracemalloc
from types import SimpleNamespace

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from verification import m3_asset_cases as mac

BENCH_DIR = Path(__file__).resolve().parent
ARMS_ROOT = ROOT / "scratch" / "060_p1_arms"
NOOP = lambda _stage: None


def _check(cond: bool, msg: str) -> None:
    if not cond:
        raise ValueError(msg)


def _is_sha256(val) -> bool:
    return type(val) is str and len(val) == 64 and all(c in "0123456789abcdef" for c in val)


def _sha256_json(obj) -> str:
    payload = json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def ensure_frozen_arm(ref: str, prefix: str) -> tuple[str, Path]:
    commit = subprocess.check_output(
        ["git", "rev-parse", ref], cwd=str(ROOT), text=True
    ).strip()
    dest = ARMS_ROOT / f"{prefix}_{commit[:12]}"
    marker = dest / ".extracted_ok"
    if marker.is_file() and marker.read_text(encoding="utf-8").strip() == commit:
        return commit, dest
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True, exist_ok=True)
    blob = subprocess.check_output(
        [
            "git", "archive", "--format=tar", commit,
            "pyproject.toml",
            "human_eye_hook.py",
            "human_eye_foveated_renderer.py",
            "native_3d_spatial_scratchpad.py",
            "module_2_low_token_mcp_scene_bridge.py",
            "module_3_1_mcp_protocol_ipc_engine.py",
            "module_3_2_vlm_grounding_closed_loop_agent.py",
            "module_3_3_closed_loop_control_engine.py",
            "human_eye_plugin",
            "human_eye_module1_operators",
        ],
        cwd=str(ROOT),
    )
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:") as tf:
        tf.extractall(dest, filter="data")
    marker.write_text(commit + "\n", encoding="utf-8")
    return commit, dest


def load_arm(arm_name: str, arm_root: Path):
    saved_hp = {
        k: sys.modules.pop(k) for k in list(sys.modules)
        if k == "human_eye_plugin" or k.startswith("human_eye_plugin.")
    }
    saved_m1 = {
        k: sys.modules.pop(k) for k in list(sys.modules)
        if k == "human_eye_module1_operators" or k.startswith("human_eye_module1_operators.")
    }
    resolved = arm_root.resolve()
    sys.path.insert(0, str(resolved))
    try:
        import human_eye_module1_operators  # noqa: F401
        from human_eye_plugin import (
            blender_host,
            runtime_identity,
            scene_cache,
            scene_residency,
            surface_geometry,
            surface_proximity,
            surface_scan,
            task_query,
        )
        mods = {
            k: v for k, v in sys.modules.items()
            if k.startswith("human_eye_plugin") or k.startswith("human_eye_module1_operators")
        }
        for mname, mod in mods.items():
            mf = getattr(mod, "__file__", None)
            if mf is not None and not Path(mf).resolve().is_relative_to(resolved):
                raise RuntimeError(f"Cross-arm leak on {arm_name}/{mname}: {mf}")
        rid = runtime_identity.runtime_identity()
        ident = rid["source_sha256"]
        _check(_is_sha256(ident), f"Invalid runtime_source_sha256 for {arm_name}")
        files = {r["path"]: r["sha256"] for r in rid["source_files"]}
        return SimpleNamespace(
            name=arm_name,
            root=resolved,
            mods=mods,
            source_sha256=ident,
            file_count=len(files),
            host_sha256=files["human_eye_plugin/blender_host.py"],
            sp_sha256=files["human_eye_plugin/surface_proximity.py"],
            sg_sha256=files["human_eye_plugin/surface_geometry.py"],
            tq_sha256=files["human_eye_plugin/task_query.py"],
            runtime_identity=rid,
            sp=surface_proximity,
            sg=surface_geometry,
            tq=task_query,
            sc=surface_scan,
            scache=scene_cache,
            bh=blender_host,
            sr=scene_residency,
        )
    finally:
        sys.path.pop(0)
        for k in list(sys.modules):
            if k.startswith("human_eye_plugin") or k.startswith("human_eye_module1_operators"):
                sys.modules.pop(k, None)
        sys.modules.update(saved_m1)
        sys.modules.update(saved_hp)


def activate_arm(arm) -> None:
    for k in list(sys.modules):
        if k.startswith("human_eye_plugin") or k.startswith("human_eye_module1_operators"):
            sys.modules.pop(k, None)
    sys.modules.update(arm.mods)


def _surface_sig(res: dict) -> dict:
    return {
        "measurement_valid": res.get("measurement_valid"),
        "reason": res.get("reason"),
        "distance_m": res.get("distance_m"),
        "_exact_distance_sq": list(res["_exact_distance_sq"]) if "_exact_distance_sq" in res else None,
        "point_a_world": list(res["point_a_world"]) if res.get("point_a_world") is not None else None,
        "point_b_world": list(res["point_b_world"]) if res.get("point_b_world") is not None else None,
        "direction_a_to_b": list(res["direction_a_to_b"]) if res.get("direction_a_to_b") is not None else None,
        "witness_status": res.get("witness_status"),
        "direction_status": res.get("direction_status"),
        "witness_triangle_indices": list(res["witness_triangle_indices"]) if res.get("witness_triangle_indices") is not None else None,
        "exact_witness_triangles": res.get("exact_witness_triangles"),
        "topology": res.get("topology"),
    }


def _nearest_sig(res: dict) -> dict:
    return {
        "result_kind": res.get("result_kind"),
        "status": res.get("status"),
        "focal_id": res.get("focal_id"),
        "nearest_ids": res.get("nearest_ids"),
        "best_known_ids": res.get("best_known_ids"),
        "distance_m": res.get("distance_m"),
        "best_known_distance_m": res.get("best_known_distance_m"),
        "best_known_evidence": res.get("best_known_evidence"),
        "unresolved": res.get("unresolved"),
        "measurement_notes": res.get("measurement_notes"),
        "targets_excluding_focal": res["coverage"]["targets_excluding_focal"],
    }


def _scan_sig(res: dict) -> dict:
    return {
        "result_kind": res.get("result_kind"),
        "status": res.get("status"),
        "threshold_m": res.get("threshold_m"),
        "coverage": res.get("coverage"),
        "matches": res.get("matches"),
        "unresolved": res.get("unresolved"),
        "delivery": res.get("delivery"),
    }


def _freeze_pair_tuple(oid: str, verts, faces):
    tris = []
    for p in faces:
        if len(p) == 3:
            tris.append((int(p[0]), int(p[1]), int(p[2])))
        else:
            for k in range(1, len(p) - 1):
                tris.append((int(p[0]), int(p[k]), int(p[k + 1])))
    tv = tuple((float(v[0]), float(v[1]), float(v[2])) for v in verts)
    tf = tuple(tris)
    return SimpleNamespace(object_id=oid, name=oid, vertices=tv, faces=tf)


def _freeze_pair_np(oid: str, verts, faces):
    tm = _freeze_pair_tuple(oid, verts, faces)
    return SimpleNamespace(
        object_id=oid, name=oid,
        vertices=np.asarray(tm.vertices, dtype=np.float64),
        faces=np.asarray(tm.faces, dtype=np.int64),
    )


def _tilted_plate(nx: int, z_off: float, *, reverse: bool = False, angle: float = 0.45):
    ca, sa = math.cos(angle), math.sin(angle)
    verts = []
    for j in range(nx + 1):
        for i in range(nx + 1):
            x = i / nx
            y = j / nx
            z = z_off + 0.08 * math.sin(3.0 * x) + 0.05 * y
            verts.append((x * ca - y * sa, x * sa + y * ca, z))
    faces = []
    for j in range(nx):
        for i in range(nx):
            a = j * (nx + 1) + i
            b, c, d = a + 1, a + nx + 2, a + nx + 1
            if reverse:
                faces.extend([(a, c, b), (a, d, c)])
            else:
                faces.extend([(a, b, c), (a, c, d)])
    return verts, faces


def _rect_plate(nx: int, ny: int, z_off: float, *, rev: bool = False):
    ca, sa = math.cos(0.45), math.sin(0.45)
    vs = []
    for j in range(ny + 1):
        for i in range(nx + 1):
            x, y = i / max(1, nx), j / max(1, ny)
            z = z_off + 0.08 * math.sin(3.0 * x) + 0.05 * y
            vs.append((x * ca - y * sa, x * sa + y * ca, z))
    fs = []
    row = nx + 1
    for j in range(ny):
        for i in range(nx):
            a = j * row + i
            b, c, d = a + 1, a + 1 + row, a + row
            fs.extend([(a, c, b), (a, d, c)] if rev else [(a, b, c), (a, c, d)])
    return vs, fs


def _rotated_box_60f(cx: float, cy: float, cz: float, angle: float, r: float = 0.2):
    ca, sa = math.cos(angle), math.sin(angle)
    base_pts = []
    nx, ny = 5, 3
    for iz in (0, 1):
        zz = -0.1 if iz == 0 else 0.1
        for iy in range(ny):
            yy = (iy / (ny - 1) - 0.5) * 2.0 * r
            for ix in range(nx):
                xx = (ix / (nx - 1) - 0.5) * 2.0 * r
                base_pts.append((cx + xx * ca - yy * sa, cy + xx * sa + yy * ca, cz + zz))
    faces = []
    stride = nx * ny
    for iy in range(ny - 1):
        for ix in range(nx - 1):
            a = iy * nx + ix
            b, c, d = a + 1, a + nx + 1, a + nx
            faces.extend([(a, b, c), (a, c, d)])
            ta = stride + a
            faces.extend([(ta, ta + nx + 1, ta + 1), (ta, ta + nx, ta + nx + 1)])
    ring = [0, 1, 2, 3, 4, 9, 14, 13, 12, 11, 10, 5]
    for idx_r in range(len(ring)):
        u = ring[idx_r]
        v = ring[(idx_r + 1) % len(ring)]
        faces.extend([(u, u + stride, v + stride), (u, v + stride, v)])
    return base_pts, faces[:60]


def _closed_box_mesh(x0: float, y0: float, z0: float, x1: float, y1: float, z1: float, *, subdiv: int = 1):
    n = subdiv
    verts = []
    vmap = {}

    def vid(x, y, z):
        k = (round(x, 12), round(y, 12), round(z, 12))
        if k not in vmap:
            vmap[k] = len(verts)
            verts.append((x, y, z))
        return vmap[k]

    faces = []
    xs = [x0 + (x1 - x0) * i / n for i in range(n + 1)]
    ys = [y0 + (y1 - y0) * i / n for i in range(n + 1)]
    zs = [z0 + (z1 - z0) * i / n for i in range(n + 1)]
    for i in range(n):
        for j in range(n):
            for z_val, flip in ((z0, True), (z1, False)):
                a, b, c, d = vid(xs[i], ys[j], z_val), vid(xs[i + 1], ys[j], z_val), vid(xs[i + 1], ys[j + 1], z_val), vid(xs[i], ys[j + 1], z_val)
                faces.extend([(a, c, b), (a, d, c)] if flip else [(a, b, c), (a, c, d)])
            for y_val, flip in ((y0, False), (y1, True)):
                a, b, c, d = vid(xs[i], y_val, zs[j]), vid(xs[i + 1], y_val, zs[j]), vid(xs[i + 1], y_val, zs[j + 1]), vid(xs[i], y_val, zs[j + 1])
                faces.extend([(a, c, b), (a, d, c)] if flip else [(a, b, c), (a, c, d)])
            for x_val, flip in ((x0, True), (x1, False)):
                a, b, c, d = vid(x_val, ys[i], zs[j]), vid(x_val, ys[i + 1], zs[j]), vid(x_val, ys[i + 1], zs[j + 1]), vid(x_val, ys[i], zs[j + 1])
                faces.extend([(a, c, b), (a, d, c)] if flip else [(a, b, c), (a, c, d)])
    return verts, faces


def _asymmetric_strip(nx: int, z_off: float):
    verts = []
    for j in range(2):
        for i in range(nx + 1):
            x = i / nx
            y = j * 0.25
            z = z_off + 0.04 * math.sin(6.0 * x) + 0.01 * j
            verts.append((x, y, z))
    faces = []
    row = nx + 1
    for i in range(nx):
        a, b, c, d = i, i + 1, i + 1 + row, i + row
        faces.extend([(a, b, c), (a, c, d)])
    return verts, faces


def _make_nearest_packet(focal_id: str, objs: list[tuple[str, list, list]], host_sha: str, revision: str = "rev-1") -> dict:
    meshes = []
    coverage = []
    instances = {}
    bounds_map = {}
    for idx, (oid, verts, faces) in enumerate(objs):
        vlist = [[float(x), float(y), float(z)] for x, y, z in verts]
        flist = []
        for f in faces:
            if len(f) == 3:
                flist.append([int(f[0]), int(f[1]), int(f[2])])
            else:
                for k in range(1, len(f) - 1):
                    flist.append([int(f[0]), int(f[k]), int(f[k + 1])])
        meshes.append({
            "object_id": oid,
            "name": oid,
            "mark_label": str(idx),
            "vertices": vlist,
            "faces": flist,
        })
        lo = [min(p[k] for p in vlist) for k in range(3)]
        hi = [max(p[k] for p in vlist) for k in range(3)]
        bounds_map[oid] = [lo, hi]
        coverage.append({"object_id": oid, "disposition": "retained", "bounds_world_m": [lo, hi], "bounds_status": "enclosed"})
        instances[oid] = f"inst-{oid}-{idx}"
    return {
        "protocol": "single-read-surface-candidates-v1",
        "result_kind": "acquisition_only_not_nearest_result",
        "scope": "independent_static_triangle_meshes_current_evaluated_surfaces",
        "execution_authority": False,
        "M3_qualification_performed": False,
        "focal_id": focal_id,
        "upper_seed_id": None,
        "witness_upper_bound_m": None,
        "binding": {
            "host_source_sha256": host_sha,
            "unit": "m",
            "coordinate_frame": "world",
            "frame": 1,
            "same_main_thread_read": True,
            "directory_sha256": "a" * 64,
            "scale_length": 1.0,
            "host_identity": {
                "schema_version": "1.0",
                "capture_scope": "complete_scene_meshes",
                "document_epoch": f"bench-{revision}",
                "object_instances": dict(instances),
            },
        },
        "coverage": coverage,
        "capture": {
            "source": "blender",
            "unit": "m",
            "coordinate_frame": "world",
            "revision": revision,
            "meshes": meshes,
            "capture_scope": "surface_nearest_candidates",
            "host_identity": {
                "schema_version": "1.0",
                "capture_scope": "surface_nearest_candidates",
                "document_epoch": f"bench-{revision}",
                "object_instances": dict(instances),
            },
        },
    }


def _make_scan_packet(objs: list[tuple[str, list, list]], threshold_m: float, host_sha: str, revision: str = "scan-1") -> dict:
    coverage = []
    instances = {}
    bounds_map = {}
    vmap = {}
    fmap = {}
    for idx, (oid, verts, faces) in enumerate(sorted(objs, key=lambda r: r[0])):
        vlist = [[float(x), float(y), float(z)] for x, y, z in verts]
        flist = []
        for f in faces:
            if len(f) == 3:
                flist.append([int(f[0]), int(f[1]), int(f[2])])
            else:
                for k in range(1, len(f) - 1):
                    flist.append([int(f[0]), int(f[k]), int(f[k + 1])])
        lo = [min(p[k] for p in vlist) for k in range(3)]
        hi = [max(p[k] for p in vlist) for k in range(3)]
        bounds_map[oid] = [lo, hi]
        vmap[oid] = vlist
        fmap[oid] = flist
        instances[oid] = f"inst-{oid}-{idx}"
        coverage.append({
            "object_id": oid,
            "name": oid,
            "source_status": "supported",
            "source_mode": "evaluated_static",
            "bounds_status": "enclosed",
            "bounds_world_m": [lo, hi],
            "reason": None,
        })

    def _box_lower(left, right):
        gap = max(
            0.0,
            *(math.nextafter(left[0][k] - right[1][k], -math.inf) for k in range(3)),
            *(math.nextafter(right[0][k] - left[1][k], -math.inf) for k in range(3)),
        )
        return gap if math.isfinite(gap) else 0.0

    pairs = []
    retained = set()
    ids_sorted = sorted(bounds_map)
    for i in range(len(ids_sorted)):
        for j in range(i + 1, len(ids_sorted)):
            a, b = ids_sorted[i], ids_sorted[j]
            lb = _box_lower(bounds_map[a], bounds_map[b])
            disp = "excluded_strict_bound" if lb > threshold_m else "retained"
            if disp == "retained":
                retained.update((a, b))
            pairs.append({
                "object_ids": [a, b],
                "lower_bound_m": lb,
                "disposition": disp,
            })

    meshes = [
        {"object_id": oid, "name": oid, "mark_label": str(idx), "vertices": vmap[oid], "faces": fmap[oid]}
        for idx, oid in enumerate(sorted(retained))
    ]
    dir_sha = hashlib.sha256(
        json.dumps(coverage, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
    ).hexdigest()
    return {
        "protocol": "single-read-surface-scan-v1",
        "result_kind": "acquisition_only_not_surface_scan_result",
        "scope": "independent_static_triangle_meshes_current_evaluated_surfaces",
        "M3_qualification_performed": False,
        "execution_authority": False,
        "threshold_m": float(threshold_m),
        "scope_issues": [],
        "coverage": coverage,
        "pairs": pairs,
        "binding": {
            "host_source_sha256": host_sha,
            "unit": "m",
            "coordinate_frame": "world",
            "frame": 1,
            "same_main_thread_read": True,
            "directory_sha256": dir_sha,
            "scale_length": 1.0,
            "host_identity": {
                "schema_version": "1.0",
                "capture_scope": "complete_scene_meshes",
                "document_epoch": f"bench-{revision}",
                "object_instances": dict(instances),
            },
        },
        "capture": {
            "source": "blender",
            "unit": "m",
            "coordinate_frame": "world",
            "revision": revision,
            "meshes": meshes,
            "capture_scope": "surface_scan_candidates",
            "host_identity": {
                "schema_version": "1.0",
                "capture_scope": "surface_scan_candidates",
                "document_epoch": f"bench-{revision}",
                "object_instances": {oid: instances[oid] for oid in sorted(retained)},
            },
        },
    }


def _reverify_pretree_proof(focal_m: dict, peer_m: dict, proof: dict) -> None:
    def _pts(m):
        used = {i for f in m["faces"] for i in f}
        return [tuple(map(Fraction, m["vertices"][i])) for i in used]
    pa, pb = _pts(focal_m), _pts(peer_m)
    method = proof["method"]
    if method == "referenced_aabb":
        sq = Fraction(0)
        for ax in ((1, 0, 0), (0, 1, 0), (0, 0, 1)):
            va = [sum(x * y for x, y in zip(ax, p)) for p in pa]
            vb = [sum(x * y for x, y in zip(ax, p)) for p in pb]
            g = max(Fraction(0), min(va) - max(vb), min(vb) - max(va))
            sq += g * g
        lower = sq
    else:
        _check(method == "witness_axis", f"Unknown proof method: {method}")
        ax = proof["axis"]
        va = [sum(x * y for x, y in zip(ax, p)) for p in pa]
        vb = [sum(x * y for x, y in zip(ax, p)) for p in pb]
        g = max(Fraction(0), min(va) - max(vb), min(vb) - max(va))
        lower = (g * g) / Fraction(sum(x * x for x in ax))
    up_k = proof["upper_sq_key"]
    upper = Fraction(up_k[0], up_k[1]) * (Fraction(2) ** up_k[2])
    _check(lower > upper, f"Exact proof failed: lower={lower} <= upper={upper}")


def build_p1_workloads() -> dict:
    # 1. Nearest D48-like (48 objects, 1 focal + 47 peers along slanted witness axis so most exclude via 051 axis!)
    ca, sa = math.cos(0.42), math.sin(0.42)
    d48_objs = [("Focal_000", *_rotated_box_60f(0.0, 0.0, 0.0, 0.35))]
    for k in range(47):
        step = 0.28 + 0.08 * k
        # Offset mostly along witness direction (0.5, 0.7, 0.5) from oblique boxes so AABB gaps overlap early or axis separates cleanly
        d48_objs.append((f"Peer_{k:03d}", *_rotated_box_60f(step * ca, step * sa, 0.22 + 0.05 * k, 0.35 + 0.04 * k)))

    # 2. Nearest G60-like (12 objects, Peer_000 very close -> incumbent prunes far tilted boxes)
    g60_objs = [("Focal_000", *_rotated_box_60f(0.0, 0.0, 0.0, 0.35))]
    for k in range(11):
        step = 0.0 if k == 0 else (0.45 + 0.09 * k)
        cx = step * ca if k else 0.02
        cy = step * sa if k else 0.02
        cz = 0.205 if k == 0 else (0.32 + 0.06 * k)
        g60_objs.append((f"Peer_{k:03d}", *_rotated_box_60f(cx, cy, cz, 0.35 + 0.1 * k)))

    # 3. Nearest Assembly24-like (mixed close/overlapping + separated peers)
    asm_objs = [("Focal_000", *_rotated_box_60f(0.0, 0.0, 0.0, 0.25, r=0.25))]
    for k in range(23):
        if k < 5:
            cx, cy, cz = 0.06 * (k + 1), 0.04 * k, 0.08 * (k + 1)
        else:
            cx, cy, cz = 0.6 + 0.07 * k, 0.3 + 0.04 * k, 0.25 + 0.05 * k
        asm_objs.append((f"Asm_{k:03d}", *_rotated_box_60f(cx, cy, cz, 0.2 + 0.08 * k, r=0.22)))

    # 4. Nearest 032 Heavy (6 oblique 162F plates -> routes to _use_032_surface=True; exercises 051+052+054 on 032!)
    h032_objs = [("Focal_000", *_tilted_plate(9, 0.0))]  # 162F
    for k in range(5):
        h032_objs.append((f"HPeer_{k:03d}", *_tilted_plate(9, 0.25 + 0.12 * k, reverse=(k % 2 == 0))))

    # 5. Nearest Tied/Overlapping guard (12 concentric/adjacent objects -> zero exclusions possible)
    guard_objs = [("Focal_000", *_rotated_box_60f(0.0, 0.0, 0.0, 0.35))]
    for k in range(12):
        ang = 2.0 * math.pi * k / 12.0
        guard_objs.append((f"Tie_{k:03d}", *_rotated_box_60f(0.35 * math.cos(ang), 0.35 * math.sin(ang), 0.0, 0.35 + 0.05 * k)))

    # 6. Scan workloads: G60-like & Translated identical copies (both with large scan threshold so pairs hit R3 + 056 + 060)
    sv7, sf7 = mac.sheet(6)  # 5*5*2 = 50F (R3)
    trans_scan_objs = []
    for k in range(12):
        # Clustered translations with contacts/intersections across neighbors -> exercises 056 _ScanTreeCache + 060 R3 first contact
        dx = 0.18 * (k % 4)
        dy = 0.18 * (k // 4)
        dz = 0.02 * (k % 3) - 0.01
        tv = [(p[0] + dx, p[1] + dy, p[2] + dz) for p in sv7]
        trans_scan_objs.append((f"Tile_{k:02d}", tv, sf7))

    # 7. Single pairs (both R3 and 032 heavy)
    v90_l, f90_l = _rect_plate(9, 5, 0.0)
    v90_r, f90_r = _rect_plate(9, 5, 0.4, rev=True)
    v520_l, f520_l = _asymmetric_strip(260, 0.0)
    v10_r, f10_r = _asymmetric_strip(5, 0.25)
    sv17, sf17 = mac.sheet(17)  # 512F -> 032
    sv17_r = [[p[0] + 0.02, p[1] - 0.01, p[2] + 0.04] for p in sv17]
    v162_l, f162_l = _tilted_plate(9, 0.0)
    v162_r, f162_r = _tilted_plate(9, 0.3, reverse=True)
    v_con_l, f_con_l = _tilted_plate(6, 0.0)  # 72F -> R3
    v_con_r, f_con_r = _tilted_plate(6, -0.02, reverse=True, angle=0.65)  # crossing R3 contacts (060 slice!)
    v_out, f_out = _closed_box_mesh(-1.0, -1.0, -1.0, 1.0, 1.0, 1.0, subdiv=4)
    v_in, f_in = _closed_box_mesh(-0.2, -0.3, -0.4, 0.3, 0.2, 0.1, subdiv=1)

    singles = [
        {"id": "Tilted_162x162_032_Heavy", "expected_solver": "032", "repeats": 25,
         "tuple_pair": (_freeze_pair_tuple("t162l", v162_l, f162_l), _freeze_pair_tuple("t162r", v162_r, f162_r))},
        {"id": "HighRes_512F_032_Heavy", "expected_solver": "032", "repeats": 8,
         "tuple_pair": (_freeze_pair_tuple("hr512l", sv17, sf17), _freeze_pair_tuple("hr512r", sv17_r, sf17))},
        {"id": "Contact_Intersecting_72F_R3", "expected_solver": "r3", "repeats": 30,
         "tuple_pair": (_freeze_pair_tuple("c72l", v_con_l, f_con_l), _freeze_pair_tuple("c72r", v_con_r, f_con_r))},
        {"id": "Tilted_90x90_R3_Guard", "expected_solver": "r3", "repeats": 30,
         "tuple_pair": (_freeze_pair_tuple("t90l", v90_l, f90_l), _freeze_pair_tuple("t90r", v90_r, f90_r))},
        {"id": "Asymmetric_520x10_R3_Guard", "expected_solver": "r3", "repeats": 30,
         "tuple_pair": (_freeze_pair_tuple("a520", v520_l, f520_l), _freeze_pair_tuple("a10", v10_r, f10_r))},
        {"id": "Contained_192x12_YanyiteLike_R3_Guard", "expected_solver": "r3", "repeats": 30,
         "tuple_pair": (_freeze_pair_tuple("out", v_out, f_out), _freeze_pair_tuple("in", v_in, f_in))},
    ]

    return {
        "nearest_raw": {
            "Nearest_D48Like_47pairs": ("Focal_000", d48_objs, 30, "d48"),
            "Nearest_G60Like_11pairs": ("Focal_000", g60_objs, 30, "g60"),
            "Nearest_Assembly24Like_23pairs": ("Focal_000", asm_objs, 30, "asm24"),
            "Nearest_032Heavy_5pairs": ("Focal_000", h032_objs, 15, "h032"),
            "Nearest_TiedOverlapping_12pairs_Guard": ("Focal_000", guard_objs, 30, "guard"),
        },
        "scan_raw": {
            "Scan_G60Like_12Obj_66pairs": (g60_objs, 2.0, 30, "scang60"),
            "Scan_TranslatedIdentical_12Obj_66pairs": (trans_scan_objs, 1.5, 30, "scantrans"),
        },
        "singles": singles,
    }


def _win32_process_mem() -> dict:
    if sys.platform != "win32":
        return {}
    import ctypes
    from ctypes import wintypes

    class _PMC_EX(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
            ("PrivateUsage", ctypes.c_size_t),
        ]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.K32GetProcessMemoryInfo.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(_PMC_EX), wintypes.DWORD,
    ]
    kernel32.K32GetProcessMemoryInfo.restype = wintypes.BOOL
    pmc = _PMC_EX()
    pmc.cb = ctypes.sizeof(_PMC_EX)
    h = kernel32.GetCurrentProcess()
    if kernel32.K32GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb):
        return {
            "peak_working_set_bytes": int(pmc.PeakWorkingSetSize),
            "working_set_bytes": int(pmc.WorkingSetSize),
            "private_bytes": int(pmc.PrivateUsage),
        }
    return {}


def run_paired_3arm(arms: list, make_call, *, warmup: int = 2, repeats: int = 30, sig_fn) -> dict:
    names = [a.name for a in arms]  # ['MAIN_049', 'P0_050', 'P1_060']
    arm_map = {a.name: a for a in arms}
    fn_map = {a.name: make_call(a) for a in arms}
    rotations = [
        [names[0], names[1], names[2]],
        [names[1], names[2], names[0]],
        [names[2], names[0], names[1]],
        [names[2], names[1], names[0]],
        [names[1], names[0], names[2]],
        [names[0], names[2], names[1]],
    ]

    for _ in range(warmup):
        for an in names:
            activate_arm(arm_map[an])
            fn_map[an]()

    wall_raw = {n: [] for n in names}
    cpu_raw = {n: [] for n in names}
    ref_sigs = {}
    gc.collect()
    gc.disable()
    try:
        for r in range(repeats):
            for an in rotations[r % len(rotations)]:
                activate_arm(arm_map[an])
                fn = fn_map[an]
                t0_c = time.process_time_ns()
                t0_w = time.perf_counter_ns()
                out = fn()
                t1_w = time.perf_counter_ns()
                t1_c = time.process_time_ns()
                wall_raw[an].append((t1_w - t0_w) / 1e6)
                cpu_raw[an].append((t1_c - t0_c) / 1e6)
                sh = _sha256_json(sig_fn(out))
                if an not in ref_sigs:
                    ref_sigs[an] = sh
                else:
                    _check(sh == ref_sigs[an], f"Repeat signature drift on {an} repeat {r}")
    finally:
        gc.enable()

    base_sh = ref_sigs[names[0]]
    for an in names[1:]:
        _check(ref_sigs[an] == base_sh, f"Cross-arm signature mismatch: {names[0]} vs {an}")

    def _summ(vals, cpus):
        sv = sorted(vals)
        k = (len(sv) - 1) * 0.95
        f = int(k)
        c = min(f + 1, len(sv) - 1)
        p95 = sv[f] + (sv[c] - sv[f]) * (k - f)
        return {
            "n": len(vals),
            "raw_wall_ms": [round(x, 4) for x in vals],
            "median_ms": round(statistics.median(vals), 4),
            "mean_ms": round(statistics.mean(vals), 4),
            "p95_ms": round(p95, 4),
            "cpu_median_ms": round(statistics.median(cpus), 4),
        }

    def _pair_diff(ref_key: str, cand_key: str):
        rw, cw = wall_raw[ref_key], wall_raw[cand_key]
        reds = [((r - c) / r) * 100.0 if r > 0 else 0.0 for r, c in zip(rw, cw)]
        deltas = [c - r for r, c in zip(rw, cw)]
        return {
            "paired_median_reduction_pct": round(statistics.median(reds), 2),
            "aggregate_median_ratio": round(statistics.median(rw) / max(1e-9, statistics.median(cw)), 4),
            "paired_median_delta_ms": round(statistics.median(deltas), 4),
            "faster_count": sum(1 for r, c in zip(rw, cw) if c < r),
            "repeats": repeats,
        }

    return {
        "arms": {an: _summ(wall_raw[an], cpu_raw[an]) for an in names},
        "paired_p1_vs_main": _pair_diff(names[0], names[2]),
        "paired_p1_vs_p0": _pair_diff(names[1], names[2]),
        "signature_sha256": base_sh,
    }


def _make_arms():
    main_commit, main_dir = ensure_frozen_arm("origin/main", "main")
    p0_commit, p0_dir = ensure_frozen_arm("freeze/m3-bvh-050-p0-main-base", "p0")
    arm_main = load_arm("MAIN_049", main_dir)
    arm_p0 = load_arm("P0_050", p0_dir)
    arm_p1 = load_arm("P1_060", ROOT)
    return main_commit, p0_commit, [arm_main, arm_p0, arm_p1]


def _load_single_arm(arm_key: str):
    if arm_key == "MAIN_049":
        _, arm_dir = ensure_frozen_arm("origin/main", "main")
        return load_arm("MAIN_049", arm_dir)
    if arm_key == "P0_050":
        _, arm_dir = ensure_frozen_arm("freeze/m3-bvh-050-p0-main-base", "p0")
        return load_arm("P0_050", arm_dir)
    return load_arm("P1_060", ROOT)


def _run_mem_worker(arm_key: str, workload_name: str) -> dict:
    arm = _load_single_arm(arm_key)
    activate_arm(arm)
    wl = build_p1_workloads()

    if workload_name in wl["nearest_raw"]:
        focal, objs, _, tag = wl["nearest_raw"][workload_name]
        pkt = _make_nearest_packet(focal, objs, arm.host_sha256, tag)
        def run_once():
            c = arm.scache.SpatialSceneCache()
            return _nearest_sig(arm.tq.surface_nearest_result(pkt, c, NOOP, _identity=arm.runtime_identity))
    elif workload_name in wl["scan_raw"]:
        objs, thr, _, tag = wl["scan_raw"][workload_name]
        pkt = _make_scan_packet(objs, thr, arm.host_sha256, tag)
        def run_once():
            c = arm.scache.SpatialSceneCache()
            return _scan_sig(arm.sc.surface_scan_result(pkt, c, NOOP, _identity=arm.runtime_identity))
    else:
        spec = next(s for s in wl["singles"] if s["id"] == workload_name)
        la, rb = spec["tuple_pair"]
        def run_once():
            return _surface_sig(arm.sp.measure_surface_proximity(la, rb, NOOP, retain_exact_rank=True, retain_witness_triangles=True))

    _ = run_once()
    gc.collect()
    before = _win32_process_mem()
    tracemalloc.start()
    for _ in range(3):
        _ = run_once()
    _, tm_peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    after = _win32_process_mem()
    return {
        "arm": arm_key,
        "workload": workload_name,
        "runtime_source_sha256": arm.source_sha256,
        "tracemalloc_peak_bytes": int(tm_peak),
        "peak_working_set_bytes": after.get("peak_working_set_bytes"),
        "private_bytes": after.get("private_bytes"),
        "before": before,
        "after": after,
    }


def _build_isolated_display_host(arm, n_objects: int = 12):
    """Instantiate arm.bh.BlenderSceneHost directly with fresh objects & arm-isolated residency module."""
    import itertools
    from verification.test_blender_host_contracts import FakeObject, matrix

    class _TriObj(FakeObject):
        def __init__(self, name: str, x: float, uid: int):
            super().__init__(name, (x, 0.0, 0.0))
            self.session_uid = uid
            self.is_evaluated = True
            self.eval_calls = self.mesh_calls = 0
            self.effective_visible = True
            self.layer_hidden = False
            self.data.vertices = [SimpleNamespace(co=p) for p in ((0.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))]
            self.data.polygons = [SimpleNamespace(vertices=(0, 1, 2), loop_start=0, loop_total=3)]
            self.data.loops = [SimpleNamespace(vertex_index=i) for i in (0, 1, 2)]
            self.data.loop_triangles = [SimpleNamespace(vertices=(0, 1, 2))]
            self.bound_box = list(itertools.product((0.0, 0.0), (0.0, 1.0), (0.0, 1.0)))

        def evaluated_get(self, graph):
            self.eval_calls += 1
            return self

        def to_mesh(self):
            self.mesh_calls += 1
            return super().to_mesh()

        def visible_get(self, *, view_layer):
            return self.effective_visible

        def hide_get(self, *, view_layer):
            return self.layer_hidden

    arm.bh._READONLY_LOADED_HOST_SHA256 = arm.host_sha256
    objs = [_TriObj(f"O{i}", 0.0 if i == 0 else 0.1 * i, 101 + i) for i in range(n_objects)]
    graph = SimpleNamespace(object_instances=[])
    layer = SimpleNamespace(
        name="ActiveLayer",
        as_pointer=lambda: 5001,
        update=lambda: None,
        depsgraph=graph,
        objects=SimpleNamespace(active=objs[0]),
    )
    scene = SimpleNamespace(
        objects=objs,
        session_uid=77,
        unit_settings=SimpleNamespace(scale_length=1.0),
        frame_current=1,
        view_layers=[layer],
    )
    graph.scene_eval = SimpleNamespace(original=scene)
    app = SimpleNamespace(
        driver_namespace={},
        handlers=SimpleNamespace(
            depsgraph_update_post=[], undo_post=[], redo_post=[], load_post=[],
            persistent=lambda cb: cb,
        ),
    )
    bpy = SimpleNamespace(
        app=app,
        context=SimpleNamespace(scene=scene, view_layer=layer, evaluated_depsgraph_get=lambda: graph),
    )
    host = arm.bh.BlenderSceneHost(bpy)
    host._residency_module = arm.sr
    host.identity_metadata = True
    return host, objs


def _host_delta_roundtrip(arm):
    host, objs = _build_isolated_display_host(arm, n_objects=12)
    fid = host.object_id(objs[0])
    try:
        cap = host.capture_nearest_candidates(fid, time.perf_counter_ns() + 60_000_000_000, 1_000_000)
        decoder = arm.sr.SceneDeltaDecoder()
        first_wire = (
            host._nearest_delta_json(cap, None, "req-1")
            if hasattr(host, "_nearest_delta_json")
            else json.dumps({"protocol_version": "1.0", "id": "req-1", "result": host.capture_delta(cap, None)},
                            ensure_ascii=True, allow_nan=False, separators=(",", ":"))
        )
        msg1 = json.loads(first_wire)["result"]
        dec1 = decoder._decode(msg1, owned_payload=True) if hasattr(decoder, "_decode") else decoder.apply(msg1)
        known = decoder.baseline()
        cap2 = host.capture_nearest_candidates(fid, time.perf_counter_ns() + 60_000_000_000, 1_000_000)
        warm_wire = (
            host._nearest_delta_json(cap2, known, "req-2")
            if hasattr(host, "_nearest_delta_json")
            else json.dumps({"protocol_version": "1.0", "id": "req-2", "result": host.capture_delta(cap2, known)},
                            ensure_ascii=True, allow_nan=False, separators=(",", ":"))
        )
        msg2 = json.loads(warm_wire)["result"]
        dec2 = decoder._decode(msg2, owned_payload=True) if hasattr(decoder, "_decode") else decoder.apply(msg2)
        return {
            "first_wire": first_wire,
            "warm_wire": warm_wire,
            "dec1": dec1,
            "dec2": dec2,
        }
    finally:
        host.close_residency()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mem-worker", nargs=2, metavar=("ARM", "WORKLOAD"))
    args = parser.parse_args()
    if args.mem_worker:
        print(json.dumps(_run_mem_worker(args.mem_worker[0], args.mem_worker[1])))
        return 0

    main_commit, p0_commit, arms = _make_arms()
    arm_main, arm_p0, arm_p1 = arms

    # Verify runtime identity parity between P1_060 and origin/main (zero added runtime files)
    _check(arm_main.file_count == arm_p1.file_count, f"Runtime file count drift: {arm_main.file_count} vs {arm_p1.file_count}")

    wl = build_p1_workloads()

    # 1. Parity Audit Gate across all single pairs, nearest queries, scan queries, and host delta
    parity_checks = 0
    for s in wl["singles"]:
        la, rb = s["tuple_pair"]
        res_by_arm = {}
        for a in arms:
            activate_arm(a)
            res_by_arm[a.name] = a.sp.measure_surface_proximity(la, rb, NOOP, retain_exact_rank=True, retain_witness_triangles=True)
        for an in ("P0_050", "P1_060"):
            _check(_surface_sig(res_by_arm["MAIN_049"]) == _surface_sig(res_by_arm[an]), f"Single sig mismatch {s['id']} {an}")
            _check(res_by_arm["MAIN_049"]["work"] == res_by_arm[an]["work"], f"Single work mismatch {s['id']} {an}")
            parity_checks += 1
        _check(res_by_arm["P1_060"]["work"].get("solver_path") == s["expected_solver"], f"Solver route drift {s['id']}")

    nearest_audit_summary = {}
    for nid, (focal, objs, _, tag) in wl["nearest_raw"].items():
        sigs = {}
        proof_details = {}
        kernel_calls = {}
        excluded_cnt = {}
        raw_meshes = {oid: {"vertices": v, "faces": f} for oid, v, f in objs}
        for a in arms:
            activate_arm(a)
            pkt = _make_nearest_packet(focal, objs, a.host_sha256, tag)
            work = {}
            res = a.tq.surface_nearest_result(pkt, a.scache.SpatialSceneCache(), NOOP, diagnostics=work, _identity=a.runtime_identity)
            sigs[a.name] = _nearest_sig(res)
            kernel_calls[a.name] = work["kernel_calls"]
            excluded_cnt[a.name] = res["coverage"]["strictly_excluded"]
            cov = res["coverage"]
            _check(cov["targets_excluding_focal"] == cov["distance_valid"] + cov["strictly_excluded"] + cov["unresolved"], f"Denominator failed {nid}")
            if a.name == "P1_060":
                proofs = work.get("pretree_exclusions", {})
                for oid, pr in proofs.items():
                    _reverify_pretree_proof(raw_meshes[focal], raw_meshes[oid], pr)
                proof_details = {
                    "n_proofs": len(proofs),
                    "methods": sorted({p["method"] for p in proofs.values()}),
                    "all_verified_in_fraction": True,
                }
        for an in ("P0_050", "P1_060"):
            _check(sigs["MAIN_049"] == sigs[an], f"Nearest sig mismatch {nid} {an}")
            parity_checks += 1
        nearest_audit_summary[nid] = {
            "kernel_calls": kernel_calls,
            "strictly_excluded": excluded_cnt,
            "proofs_p1": proof_details,
        }

    scan_audit_summary = {}
    for sid, (objs, thr, _, tag) in wl["scan_raw"].items():
        sigs = {}
        kcalls = {}
        tree_reuses = {}
        for a in arms:
            activate_arm(a)
            pkt = _make_scan_packet(objs, thr, a.host_sha256, tag)
            work = {}
            res = a.sc.surface_scan_result(pkt, a.scache.SpatialSceneCache(), NOOP, diagnostics=work, _identity=a.runtime_identity)
            sigs[a.name] = _scan_sig(res)
            kcalls[a.name] = work["kernel_calls"]
            reuses = sum(p.get("surface_work", {}).get("mesh_cache_tree_reuses", 0) for p in work.get("pairs", {}).values())
            tree_reuses[a.name] = reuses
        for an in ("P0_050", "P1_060"):
            _check(sigs["MAIN_049"] == sigs[an], f"Scan sig mismatch {sid} {an}")
            parity_checks += 1
        scan_audit_summary[sid] = {"kernel_calls": kcalls, "mesh_cache_tree_reuses": tree_reuses}

    def _norm_host_payload(obj: dict) -> dict:
        out = deepcopy(obj)
        def _scrub(node):
            if isinstance(node, dict):
                if "host_source_sha256" in node:
                    node["host_source_sha256"] = "<HOST_SHA>"
                if "document_epoch" in node:
                    node["document_epoch"] = "<DOC_EPOCH>"
                if "instance_id" in node:
                    node["instance_id"] = "<INST_ID>"
                if "revision" in node and isinstance(node["revision"], str) and node["revision"].startswith("blender:"):
                    node["revision"] = "<REV>"
                for v in node.values():
                    _scrub(v)
            elif isinstance(node, list):
                for item in node:
                    _scrub(item)
        _scrub(out)
        return out

    activate_arm(arm_main)
    hd_main = _host_delta_roundtrip(arm_main)
    activate_arm(arm_p1)
    hd_p1 = _host_delta_roundtrip(arm_p1)
    _check(_sha256_json(_norm_host_payload(json.loads(hd_main["first_wire"]))) == _sha256_json(_norm_host_payload(json.loads(hd_p1["first_wire"]))), "First delta wire mismatch")
    _check(_sha256_json(_norm_host_payload(json.loads(hd_main["warm_wire"]))) == _sha256_json(_norm_host_payload(json.loads(hd_p1["warm_wire"]))), "Warm delta wire mismatch")
    _check(_sha256_json(_norm_host_payload(hd_main["dec1"])) == _sha256_json(_norm_host_payload(hd_p1["dec1"])), "Decoded packet 1 mismatch")
    _check(_sha256_json(_norm_host_payload(hd_main["dec2"])) == _sha256_json(_norm_host_payload(hd_p1["dec2"])), "Decoded packet 2 mismatch")
    parity_checks += 4

    # 2. Timed Paired Benchmarks
    nearest_bench = {}
    for nid, (focal, objs, reps, tag) in wl["nearest_raw"].items():
        pkts = {a.name: _make_nearest_packet(focal, objs, a.host_sha256, tag) for a in arms}
        # Uncached request
        nearest_bench[f"{nid}__uncached"] = run_paired_3arm(
            arms,
            lambda a, p=None: (lambda: a.tq.surface_nearest_result(pkts[a.name], a.scache.SpatialSceneCache(), NOOP, _identity=a.runtime_identity)),
            warmup=2, repeats=reps, sig_fn=_nearest_sig,
        )
        # Cached repeat request (SpatialSceneCache pre-populated; exercises validation + fast cached lookup)
        warm_caches = {}
        for a in arms:
            activate_arm(a)
            sc = a.scache.SpatialSceneCache()
            a.tq.surface_nearest_result(pkts[a.name], sc, NOOP, _identity=a.runtime_identity)
            warm_caches[a.name] = sc
        nearest_bench[f"{nid}__cached_repeat"] = run_paired_3arm(
            arms,
            lambda a: (lambda: a.tq.surface_nearest_result(pkts[a.name], warm_caches[a.name], NOOP, _identity=a.runtime_identity)),
            warmup=2, repeats=reps, sig_fn=_nearest_sig,
        )

    scan_bench = {}
    for sid, (objs, thr, reps, tag) in wl["scan_raw"].items():
        pkts = {a.name: _make_scan_packet(objs, thr, a.host_sha256, tag) for a in arms}
        scan_bench[f"{sid}__uncached"] = run_paired_3arm(
            arms,
            lambda a: (lambda: a.sc.surface_scan_result(pkts[a.name], a.scache.SpatialSceneCache(), NOOP, _identity=a.runtime_identity)),
            warmup=2, repeats=reps, sig_fn=_scan_sig,
        )

    singles_bench = {}
    for s in wl["singles"]:
        la, rb = s["tuple_pair"]
        singles_bench[s["id"]] = run_paired_3arm(
            arms,
            lambda a: (lambda: a.sp.measure_surface_proximity(la, rb, NOOP, retain_exact_rank=True, retain_witness_triangles=True)),
            warmup=2, repeats=s["repeats"], sig_fn=_surface_sig,
        )

    # Isolated per-arm host capture (marshal hit) + delta wire + owned decoder round-trip benchmark
    host_obj_map = {}
    for a in arms:
        activate_arm(a)
        h_arm, objs_arm = _build_isolated_display_host(a, n_objects=12)
        fid = h_arm.object_id(objs_arm[0])
        c0 = h_arm.capture_nearest_candidates(fid, time.perf_counter_ns() + 60_000_000_000, 1_000_000)
        dec_arm = a.sr.SceneDeltaDecoder()
        dec_arm.apply(h_arm.capture_delta(c0, None))
        known_arm = dec_arm.baseline()
        host_obj_map[a.name] = (h_arm, fid, dec_arm, json.dumps(known_arm))

    def _run_host_step(a):
        h_arm, fid, dec_arm, kjson = host_obj_map[a.name]
        def fn():
            c = h_arm.capture_nearest_candidates(fid, time.perf_counter_ns() + 60_000_000_000, 1_000_000)
            known = json.loads(kjson)
            if hasattr(h_arm, "_nearest_delta_json"):
                wire = h_arm._nearest_delta_json(c, known, "1")
                parsed = json.loads(wire)["result"]
                out = dec_arm._decode(parsed, owned_payload=True)
            else:
                pkt = h_arm.capture_delta(c, known)
                wire = json.dumps({"protocol_version": "1.0", "id": "1", "result": pkt},
                                  ensure_ascii=True, allow_nan=False, separators=(",", ":"))
                parsed = json.loads(wire)["result"]
                out = dec_arm.apply(parsed)
            return out["protocol"] + ":" + str(len(out["capture"]["meshes"]))
        return fn

    capture_bench = {
        "Capture_ResidentNearest_MarshalAndDelta_30x": run_paired_3arm(
            arms, _run_host_step, warmup=3, repeats=30, sig_fn=lambda x: x
        )
    }
    for h_arm, _, _, _ in host_obj_map.values():
        h_arm.close_residency()

    # 3. Guard Regression Check (Guard workloads only: never regress > 5% AND > 1.0 ms vs MAIN_049 or P0_050)
    guard_regressions = []
    guard_entries = (
        [("nearest", k, v) for k, v in nearest_bench.items() if "Guard" in k]
        + [("single", k, v) for k, v in singles_bench.items() if "Guard" in k]
    )
    for cat, gid, row in guard_entries:
        for ref_key, cmp_key in (("MAIN_049", "paired_p1_vs_main"), ("P0_050", "paired_p1_vs_p0")):
            red = row[cmp_key]["paired_median_reduction_pct"]
            delta_ms = row[cmp_key]["paired_median_delta_ms"]
            if red < -5.0 and delta_ms > 1.0:
                guard_regressions.append({"category": cat, "id": gid, "vs": ref_key, "reduction_pct": red, "delta_ms": delta_ms})

    # 4. Independent Subprocess OS Memory Probes
    mem_probes = []
    for wl_name in ("Nearest_D48Like_47pairs", "Nearest_032Heavy_5pairs", "Scan_G60Like_12Obj_66pairs"):
        for ak in ("MAIN_049", "P0_050", "P1_060"):
            raw = subprocess.check_output(
                [sys.executable, "-B", str(Path(__file__).resolve()), "--mem-worker", ak, wl_name],
                cwd=str(ROOT), text=True,
            ).strip()
            mem_probes.append(json.loads(raw))

    verdict = "P1_READY_FOR_MAIN_REVIEW" if not guard_regressions else "P1_BLOCKED_REGRESSION"

    report = {
        "schema": "m3_bvh_060_p1_qualification_v1",
        "verdict": verdict,
        "base_origin_main": main_commit,
        "p0_freeze_commit": p0_commit,
        "arms": {
            a.name: {
                "runtime_source_sha256": a.source_sha256,
                "file_count": a.file_count,
                "host_sha256": a.host_sha256,
                "surface_proximity_sha256": a.sp_sha256,
                "surface_geometry_sha256": a.sg_sha256,
                "task_query_sha256": a.tq_sha256,
            }
            for a in arms
        },
        "parity_checks_passed": parity_checks,
        "guard_regressions": guard_regressions,
        "nearest_audit": nearest_audit_summary,
        "scan_audit": scan_audit_summary,
        "nearest_benchmarks": nearest_bench,
        "scan_benchmarks": scan_bench,
        "single_pair_benchmarks": singles_bench,
        "capture_benchmarks": capture_bench,
        "memory_probes": mem_probes,
    }
    out_json = BENCH_DIR / "KERNEL_060_P1_RESULTS.json"
    out_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "verdict": verdict,
        "parity_checks_passed": parity_checks,
        "guard_regressions": guard_regressions,
        "main_files": arm_main.file_count,
        "p1_files": arm_p1.file_count,
        "nearest_summary": {
            k: {
                "main_ms": v["arms"]["MAIN_049"]["median_ms"],
                "p0_ms": v["arms"]["P0_050"]["median_ms"],
                "p1_ms": v["arms"]["P1_060"]["median_ms"],
                "vs_main_pct": v["paired_p1_vs_main"]["paired_median_reduction_pct"],
                "vs_p0_pct": v["paired_p1_vs_p0"]["paired_median_reduction_pct"],
                "win_main": f"{v['paired_p1_vs_main']['faster_count']}/{v['paired_p1_vs_main']['repeats']}",
                "win_p0": f"{v['paired_p1_vs_p0']['faster_count']}/{v['paired_p1_vs_p0']['repeats']}",
            }
            for k, v in nearest_bench.items()
        },
        "scan_summary": {
            k: {
                "main_ms": v["arms"]["MAIN_049"]["median_ms"],
                "p0_ms": v["arms"]["P0_050"]["median_ms"],
                "p1_ms": v["arms"]["P1_060"]["median_ms"],
                "vs_main_pct": v["paired_p1_vs_main"]["paired_median_reduction_pct"],
                "vs_p0_pct": v["paired_p1_vs_p0"]["paired_median_reduction_pct"],
            }
            for k, v in scan_bench.items()
        },
        "singles_summary": {
            k: {
                "main_ms": v["arms"]["MAIN_049"]["median_ms"],
                "p0_ms": v["arms"]["P0_050"]["median_ms"],
                "p1_ms": v["arms"]["P1_060"]["median_ms"],
                "vs_main_pct": v["paired_p1_vs_main"]["paired_median_reduction_pct"],
                "vs_p0_pct": v["paired_p1_vs_p0"]["paired_median_reduction_pct"],
            }
            for k, v in singles_bench.items()
        },
        "capture_summary": {
            k: {
                "main_ms": v["arms"]["MAIN_049"]["median_ms"],
                "p1_ms": v["arms"]["P1_060"]["median_ms"],
                "vs_main_pct": v["paired_p1_vs_main"]["paired_median_reduction_pct"],
            }
            for k, v in capture_bench.items()
        },
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
