"""M3 BVH 050-P0 Qualification vs Frozen origin/main (9.7.2+k049final).

Combines 042-P2 (Arm K) build/prep pipeline + 044-R1 Path-A repairs/inlines
atop origin/main while keeping k049final routing (_use_032_surface) and
contained_zero_fifo 100% intact. Zero bare asserts; works identically under -O.
"""
from __future__ import annotations

import argparse
import gc
import hashlib
import io
import json
import math
from pathlib import Path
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
ARMS_ROOT = ROOT / "scratch" / "050_p0_arms"
NOOP = lambda _stage: None


def _check(cond: bool, msg: str) -> None:
    if not cond:
        raise ValueError(msg)


def _is_sha256(val) -> bool:
    return type(val) is str and len(val) == 64 and all(c in "0123456789abcdef" for c in val)


def _sha256_json(obj) -> str:
    payload = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def ensure_frozen_origin_main() -> tuple[str, Path]:
    """Extract frozen origin/main runtime files into scratch/050_p0_arms/main_049 cleanly."""
    commit = subprocess.check_output(
        ["git", "rev-parse", "origin/main"], cwd=str(ROOT), text=True
    ).strip()
    dest = ARMS_ROOT / f"main_{commit[:12]}"
    marker = dest / ".extracted_ok"
    if marker.is_file() and marker.read_text(encoding="utf-8").strip() == commit:
        return commit, dest
    if dest.exists():
        import shutil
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
    saved_hp = {k: sys.modules.pop(k) for k in list(sys.modules)
                if k == "human_eye_plugin" or k.startswith("human_eye_plugin.")}
    saved_m1 = {k: sys.modules.pop(k) for k in list(sys.modules)
                if k == "human_eye_module1_operators" or k.startswith("human_eye_module1_operators.")}
    resolved = arm_root.resolve()
    sys.path.insert(0, str(resolved))
    try:
        import human_eye_module1_operators  # noqa: F401
        from human_eye_plugin import runtime_identity, surface_geometry, surface_proximity
        mods = {k: v for k, v in sys.modules.items()
                if k.startswith("human_eye_plugin") or k.startswith("human_eye_module1_operators")}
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
            sp_sha256=files["human_eye_plugin/surface_proximity.py"],
            sg_sha256=files["human_eye_plugin/surface_geometry.py"],
            sp=surface_proximity,
            sg=surface_geometry,
            runtime_identity=rid,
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


def _tilted_plate(nx: int, z_off: float, *, reverse: bool = False):
    ca, sa = math.cos(0.45), math.sin(0.45)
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


def _rotated_box_60f(oid: str, cx: float, cy: float, cz: float, angle: float, r: float = 0.2):
    ca, sa = math.cos(angle), math.sin(angle)
    # 5x2 grid extruded or closed prism (60 triangles) representing rotated local frame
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
    # Top/bottom sheets + boundary sides -> 60-68F deterministic rotated surface
    stride = nx * ny
    for iy in range(ny - 1):
        for ix in range(nx - 1):
            a = iy * nx + ix
            b, c, d = a + 1, a + nx + 1, a + nx
            faces.extend([(a, b, c), (a, c, d)])
            ta = stride + a
            faces.extend([(ta, ta + nx + 1, ta + 1), (ta, ta + nx, ta + nx + 1)])
    # Cap ends to yield ~60F exact closed shell (top/bot: 8*2*2 = 32; sides: 12*2=24 -> 56F; add 2 quads=60F)
    ring = [0, 1, 2, 3, 4, 9, 14, 13, 12, 11, 10, 5]
    for idx_r in range(len(ring)):
        u = ring[idx_r]
        v = ring[(idx_r + 1) % len(ring)]
        faces.extend([(u, u + stride, v + stride), (u, v + stride, v)])
    # Pad to exact 60 faces by splitting one interior panel subtly or keep 56F cleanly
    return base_pts, faces[:60]


def _closed_box_mesh(oid: str, x0: float, y0: float, z0: float, x1: float, y1: float, z1: float, *, subdiv: int = 1):
    # Closed triangulated box (subdiv^2 quads * 6 sides * 2 tris; subdiv=4 -> 192F; subdiv=5 -> 300F)
    # Use a 262-ish face outer shell by putting subdiv=4 on 6 faces (192F) or custom 262F watertight shell
    # Simpler: closed UV grid cube of subdiv=5 -> 12*25 = 300F (or subdiv=(4,5,5) -> 2*20 + 2*25 + 2*25 = 280F -> <=262? subdiv=4 -> 192F)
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
    # (nx)*1*2 triangles (e.g. nx=300 -> 600 triangles, triggers n>=512 SAH fast path!)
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


def build_p0_workloads() -> dict:
    """Build 100% self-contained deterministic workloads for MAIN_049 vs P0_050."""
    # 1. G60-like 12 rotated 60F meshes (11 nearest + 66 scan pairs, all in R3)
    objs_raw = [("Target", *_rotated_box_60f("Target", 0.0, 0.0, 0.0, 0.35))]
    for k in range(11):
        cx = 0.0 if k == 0 else (0.5 + 0.08 * k) * math.cos(0.4 * k)
        cy = 0.0 if k == 0 else (0.5 + 0.08 * k) * math.sin(0.4 * k)
        cz = 0.203 if k == 0 else (0.35 + 0.05 * k)
        objs_raw.append((f"Peer_{k:03d}", *_rotated_box_60f(f"Peer_{k:03d}", cx, cy, cz, 0.35 + 0.1 * k)))
    g60_tup = [_freeze_pair_tuple(n, v, f) for n, v, f in objs_raw]
    g60_np = [_freeze_pair_np(n, v, f) for n, v, f in objs_raw]
    scan_idx = [(i, j) for i in range(len(objs_raw)) for j in range(i + 1, len(objs_raw))]

    # 2. Tilted 90x90 R3 (n=50? Wait: 7*7*2=98F! 98*98=9,604 > 9400! Let's use nx=6 -> 6*6*2=72F -> 72*72=5184, R3!
    # Wait: 6x8 grid -> 96F * 96F? 96*96=9216 -> 124*9216 + 2*9216 + 1540 = 1,162,756 <= 1,179,648! Exact max R3 square mesh!)
    t96_l = _tilted_plate(7, 0.0)  # 7*7*2 = 98F -> 98*98 = 9604 * 124 = 1,190,896 > 1,179,648 -> 032
    # Use asymmetric or 6x8 = 48 quads = 96F? Let's use rectangular plate 8x6 -> 96F! Or 6x6 = 72F & 90x90? Wait: 90x90 tris: 9*5*2 = 90F -> 90*90=8100 -> 124*8100=1,004,400 < 1,179,648 -> R3!
    def _rect_plate(nx, ny, z_off, rev=False):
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

    v90_l, f90_l = _rect_plate(9, 5, 0.0)  # 90F
    v90_r, f90_r = _rect_plate(9, 5, 0.4, rev=True)  # 90F (90*90=8,100 -> R3!)

    # 3. Asymmetric 520x10 R3 (n=520 >= 512 triggers fast SAH + _CacheBuildBudget; n^2+m^2+...=919,544 <= MAX_WORK_UNITS -> R3!)
    v520_l, f520_l = _asymmetric_strip(260, 0.0)  # 520F
    v10_r, f10_r = _asymmetric_strip(5, 0.25)     # 10F

    # 4. Parallel 72F sheet (5um gap, stays in R3: 72*72 = 5,184 -> R3!)
    sv7, sf7 = mac.sheet(7)  # 6*6*2 = 72F
    sv7_r = [[p[0], p[1], p[2] + 5e-6] for p in sv7]

    # 5. Contained 192F x 12F (strict root containment -> contained_zero_fifo == True in R3: 192*12=2304 -> R3!)
    v262_o, f262_o = _closed_box_mesh("outer_192", -1.0, -1.0, -1.0, 1.0, 1.0, 1.0, subdiv=4)  # 192F
    v12_i, f12_i = _closed_box_mesh("inner_12", -0.2, -0.3, -0.4, 0.3, 0.2, 0.1, subdiv=1)    # 12F

    # 6. High-res 512F x 512F & Oblique 129x129 (032 fallback guards!)
    sv17, sf17 = mac.sheet(17)
    sv17_r = [[p[0], p[1], p[2] + 0.05] for p in sv17]
    v129_l, f129_l = _tilted_plate(9, 0.0)   # 9*9*2 = 162F (>97F threshold -> 032!)
    v129_r, f129_r = _tilted_plate(9, 0.3, reverse=True)

    singles = [
        {"id": "Tilted_90x90_R3", "expected_solver": "r3",
         "tuple_pair": (_freeze_pair_tuple("t90l", v90_l, f90_l), _freeze_pair_tuple("t90r", v90_r, f90_r)),
         "ndarray_pair": (_freeze_pair_np("t90l", v90_l, f90_l), _freeze_pair_np("t90r", v90_r, f90_r))},
        {"id": "Asymmetric_520x10_R3", "expected_solver": "r3",
         "tuple_pair": (_freeze_pair_tuple("a520", v520_l, f520_l), _freeze_pair_tuple("a10", v10_r, f10_r)),
         "ndarray_pair": (_freeze_pair_np("a520", v520_l, f520_l), _freeze_pair_np("a10", v10_r, f10_r))},
        {"id": "Sheet_Parallel_72F_5um_R3", "expected_solver": "r3",
         "tuple_pair": (_freeze_pair_tuple("sh7l", sv7, sf7), _freeze_pair_tuple("sh7r", sv7_r, sf7)),
         "ndarray_pair": (_freeze_pair_np("sh7l", sv7, sf7), _freeze_pair_np("sh7r", sv7_r, sf7))},
        {"id": "Contained_192x12_YanyiteLike_R3", "expected_solver": "r3",
         "tuple_pair": (_freeze_pair_tuple("out192", v262_o, f262_o), _freeze_pair_tuple("in12", v12_i, f12_i)),
         "ndarray_pair": (_freeze_pair_np("out192", v262_o, f262_o), _freeze_pair_np("in12", v12_i, f12_i))},
        {"id": "HighRes_512F_032_FallbackGuard", "expected_solver": "032",
         "tuple_pair": (_freeze_pair_tuple("hr512l", sv17, sf17), _freeze_pair_tuple("hr512r", sv17_r, sf17)),
         "ndarray_pair": (_freeze_pair_np("hr512l", sv17, sf17), _freeze_pair_np("hr512r", sv17_r, sf17))},
        {"id": "Tilted_162x162_032_FallbackGuard", "expected_solver": "032",
         "tuple_pair": (_freeze_pair_tuple("t162l", v129_l, f129_l), _freeze_pair_tuple("t162r", v129_r, f129_r)),
         "ndarray_pair": (_freeze_pair_np("t162l", v129_l, f129_l), _freeze_pair_np("t162r", v129_r, f129_r))},
    ]

    batches = {
        "G60Like_12Obj_Nearest_11pairs": {
            "expected_solver": "r3",
            "tuple_pairs": [(g60_tup[0], p) for p in g60_tup[1:]],
            "ndarray_pairs": [(g60_np[0], p) for p in g60_np[1:]],
        },
        "G60Like_12Obj_Scan_66pairs": {
            "expected_solver": "r3",
            "tuple_pairs": [(g60_tup[i], g60_tup[j]) for i, j in scan_idx],
            "ndarray_pairs": [(g60_np[i], g60_np[j]) for i, j in scan_idx],
        },
    }
    return {"singles": singles, "batches": batches}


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


def run_paired_timing(arms: list, make_call, *, warmup: int = 2, repeats: int = 30, sig_fn) -> dict:
    names = [a.name for a in arms]
    arm_map = {a.name: a for a in arms}
    fn_map = {a.name: make_call(a) for a in arms}
    orders = [names, list(reversed(names))]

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
            order = orders[r % 2]
            for an in order:
                activate_arm(arm_map[an])
                fn = fn_map[an]
                t0_c = time.process_time_ns()
                t0_w = time.perf_counter_ns()
                out = fn()
                t1_w = time.perf_counter_ns()
                t1_c = time.process_time_ns()
                wall_raw[an].append((t1_w - t0_w) / 1e6)
                cpu_raw[an].append((t1_c - t0_c) / 1e6)
                sig = sig_fn(out)
                sh = _sha256_json(sig)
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

    ref_w, cand_w = wall_raw[names[0]], wall_raw[names[1]]
    reds = [((r - c) / r) * 100.0 if r > 0 else 0.0 for r, c in zip(ref_w, cand_w)]
    deltas = [c - r for r, c in zip(ref_w, cand_w)]
    return {
        "arms": {an: _summ(wall_raw[an], cpu_raw[an]) for an in names},
        "paired_p0_vs_main": {
            "paired_median_reduction_pct": round(statistics.median(reds), 2),
            "aggregate_median_ratio": round(statistics.median(ref_w) / statistics.median(cand_w), 4),
            "paired_median_delta_ms": round(statistics.median(deltas), 4),
            "faster_count": sum(1 for r, c in zip(ref_w, cand_w) if c < r),
            "repeats": repeats,
        },
        "signature_sha256": base_sh,
    }


def _run_mem_worker(arm_key: str, workload_name: str, use_cache: int) -> dict:
    _, main_dir = ensure_frozen_origin_main()
    arm = load_arm("MAIN_049", main_dir) if arm_key == "MAIN_049" else load_arm("P0_050", ROOT)
    activate_arm(arm)
    wl = build_p0_workloads()

    if workload_name in wl["batches"]:
        pairs = wl["batches"][workload_name]["tuple_pairs"]
        def run_once():
            c = {} if use_cache else None
            return [_surface_sig(arm.sp.measure_surface_proximity(a, b, NOOP, retain_exact_rank=True, retain_witness_triangles=True, _mesh_cache=c)) for a, b in pairs]
    else:
        spec = next(x for x in wl["singles"] if x["id"] == workload_name)
        la, rb = spec["tuple_pair"]
        def run_once():
            c = {} if use_cache else None
            return _surface_sig(arm.sp.measure_surface_proximity(la, rb, NOOP, retain_exact_rank=True, retain_witness_triangles=True, _mesh_cache=c))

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
        "cached": bool(use_cache),
        "runtime_source_sha256": arm.source_sha256,
        "tracemalloc_peak_bytes": int(tm_peak),
        "peak_working_set_bytes": after.get("peak_working_set_bytes"),
        "private_bytes": after.get("private_bytes"),
        "before": before,
        "after": after,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="M3 BVH 050-P0 Qualification vs origin/main")
    parser.add_argument("--warmup", type=int, default=2)
    parser.add_argument("--repeats", type=int, default=30)
    parser.add_argument("--mem-worker", nargs=3, metavar=("ARM", "WORKLOAD", "CACHED"))
    args = parser.parse_args()

    if args.mem_worker:
        print(json.dumps(_run_mem_worker(args.mem_worker[0], args.mem_worker[1], int(args.mem_worker[2]))))
        return 0

    main_commit, main_dir = ensure_frozen_origin_main()
    arm_main = load_arm("MAIN_049", main_dir)
    arm_p0 = load_arm("P0_050", ROOT)
    _check(arm_main.file_count == arm_p0.file_count,
           f"Runtime file count drift: main={arm_main.file_count} vs p0={arm_p0.file_count}")

    wl = build_p0_workloads()

    # 1. 100% Exact Parity (Signature + Full Work Dict + Solver Path)
    print("=== 1. Exact Non-Work + Full Work Dict Parity vs origin/main ===", flush=True)
    parity_checks = 0
    for s in wl["singles"]:
        la, rb = s["tuple_pair"]
        for mode in ("settled_credit_031_ref", "off", "off_paid_dequeue_ref"):
            activate_arm(arm_main)
            rm = arm_main.sp.measure_surface_proximity(la, rb, NOOP, retain_exact_rank=True, retain_witness_triangles=True, _projection_mode=mode)
            activate_arm(arm_p0)
            rp = arm_p0.sp.measure_surface_proximity(la, rb, NOOP, retain_exact_rank=True, retain_witness_triangles=True, _projection_mode=mode)
            _check(_surface_sig(rm) == _surface_sig(rp), f"sig mismatch on {s['id']}/{mode}")
            _check(rm["work"] == rp["work"], f"work dict mismatch on {s['id']}/{mode}")
            _check(rp["work"].get("solver_path") == s["expected_solver"],
                   f"unexpected solver_path on {s['id']}: {rp['work'].get('solver_path')}")
            parity_checks += 1
    for bid, b in wl["batches"].items():
        for uc in (False, True):
            activate_arm(arm_main)
            cm = {} if uc else None
            rms = [arm_main.sp.measure_surface_proximity(x, y, NOOP, retain_exact_rank=True, retain_witness_triangles=True, _mesh_cache=cm) for x, y in b["tuple_pairs"]]
            activate_arm(arm_p0)
            cp = {} if uc else None
            rps = [arm_p0.sp.measure_surface_proximity(x, y, NOOP, retain_exact_rank=True, retain_witness_triangles=True, _mesh_cache=cp) for x, y in b["tuple_pairs"]]
            for i, (xm, xp) in enumerate(zip(rms, rps)):
                _check(_surface_sig(xm) == _surface_sig(xp), f"batch {bid}[{i}] sig mismatch")
                _check(xm["work"] == xp["work"], f"batch {bid}[{i}] work mismatch")
                _check(xp["work"].get("solver_path") == b["expected_solver"], f"batch {bid}[{i}] solver_path mismatch")
                parity_checks += 1
    print(f"  100% Parity Verified across {parity_checks} exact checks (signatures + full work dicts + solver_path).", flush=True)

    # 2. 30-Repeat Paired Qualification
    print(f"\n=== 2. {args.repeats}-Repeat Paired Qualification (MAIN_049 vs P0_050) ===", flush=True)
    arms = [arm_main, arm_p0]
    batch_results = {}
    for bid, b in wl["batches"].items():
        b_res = {}
        for vname, pairs, uc in (
            ("tuple_uncached", b["tuple_pairs"], False),
            ("tuple_cached", b["tuple_pairs"], True),
            ("ndarray_uncached", b["ndarray_pairs"], False),
        ):
            def mk(arm, ps=pairs, cached=uc):
                def _call():
                    c = {} if cached else None
                    return [_surface_sig(arm.sp.measure_surface_proximity(x, y, NOOP, retain_exact_rank=True, retain_witness_triangles=True, _mesh_cache=c)) for x, y in ps]
                return _call
            pt = run_paired_timing(arms, mk, warmup=args.warmup, repeats=args.repeats, sig_fn=lambda x: x)
            b_res[vname] = pt
            ps = pt["paired_p0_vs_main"]
            print(
                f"  [{bid:<30} {vname:<16}] MAIN={pt['arms']['MAIN_049']['median_ms']:6.2f}ms "
                f"P0={pt['arms']['P0_050']['median_ms']:6.2f}ms "
                f"({ps['paired_median_reduction_pct']:+5.2f}%, {ps['faster_count']}/{args.repeats})",
                flush=True,
            )
        batch_results[bid] = b_res

    single_results = {}
    for s in wl["singles"]:
        sid = s["id"]
        s_res = {}
        variants = [
            ("tuple_uncached", s["tuple_pair"], False),
            ("ndarray_uncached", s["ndarray_pair"], False),
        ]
        if s["expected_solver"] == "r3":
            variants.append(("tuple_cached_warm", s["tuple_pair"], True))
        for vname, (la, rb), uc in variants:
            if uc:
                caches = {}
                for arm in arms:
                    activate_arm(arm)
                    c = {}
                    _ = arm.sp.measure_surface_proximity(la, rb, NOOP, retain_exact_rank=True, retain_witness_triangles=True, _mesh_cache=c)
                    caches[arm.name] = c
                def mk(arm, x=la, y=rb, cs=caches):
                    return lambda: _surface_sig(arm.sp.measure_surface_proximity(x, y, NOOP, retain_exact_rank=True, retain_witness_triangles=True, _mesh_cache=cs[arm.name]))
            else:
                def mk(arm, x=la, y=rb):
                    return lambda: _surface_sig(arm.sp.measure_surface_proximity(x, y, NOOP, retain_exact_rank=True, retain_witness_triangles=True))
            pt = run_paired_timing(arms, mk, warmup=args.warmup, repeats=args.repeats, sig_fn=lambda x: x)
            s_res[vname] = pt
            ps = pt["paired_p0_vs_main"]
            print(
                f"  [{sid:<30} {vname:<17}] MAIN={pt['arms']['MAIN_049']['median_ms']:6.2f}ms "
                f"P0={pt['arms']['P0_050']['median_ms']:6.2f}ms "
                f"({ps['paired_median_reduction_pct']:+5.2f}%, {ps['faster_count']}/{args.repeats})",
                flush=True,
            )
        single_results[sid] = s_res

    # 3. Independent Subprocess OS Memory Probes
    print("\n=== 3. Independent Subprocess Memory Probes ===", flush=True)
    mem_jobs = [
        ("MAIN_049", "G60Like_12Obj_Scan_66pairs", 0),
        ("P0_050", "G60Like_12Obj_Scan_66pairs", 0),
        ("MAIN_049", "G60Like_12Obj_Scan_66pairs", 1),
        ("P0_050", "G60Like_12Obj_Scan_66pairs", 1),
        ("MAIN_049", "Asymmetric_520x10_R3", 0),
        ("P0_050", "Asymmetric_520x10_R3", 0),
        ("MAIN_049", "Contained_192x12_YanyiteLike_R3", 0),
        ("P0_050", "Contained_192x12_YanyiteLike_R3", 0),
    ]
    mem_rows = []
    for ak, wln, uc in mem_jobs:
        proc = subprocess.run(
            [sys.executable, "-B", __file__, "--mem-worker", ak, wln, str(uc)],
            cwd=str(ROOT), check=True, stdout=subprocess.PIPE, text=True,
        )
        row = json.loads(proc.stdout.strip().splitlines()[-1])
        mem_rows.append(row)
        print(
            f"  [mem {ak:<8} {wln:<32} cac={uc}] "
            f"peak_ws={row['peak_working_set_bytes'] / (1024*1024):.2f} MiB tm={row['tracemalloc_peak_bytes'] / 1024:.1f} KB",
            flush=True,
        )

    # 4. Formal Guard & Verdict Evaluation
    guard_regressions = []
    for bid, b_map in batch_results.items():
        for vn, pt in b_map.items():
            ps = pt["paired_p0_vs_main"]
            reg_pct = -ps["paired_median_reduction_pct"]
            if reg_pct > 5.0 and ps["paired_median_delta_ms"] > 5.0:
                guard_regressions.append(("batch", bid, vn, reg_pct, ps["paired_median_delta_ms"]))
    for sid, s_map in single_results.items():
        for vn, pt in s_map.items():
            ps = pt["paired_p0_vs_main"]
            reg_pct = -ps["paired_median_reduction_pct"]
            if reg_pct > 5.0 and ps["paired_median_delta_ms"] > 1.0:
                guard_regressions.append(("single", sid, vn, reg_pct, ps["paired_median_delta_ms"]))

    g60_near_red = batch_results["G60Like_12Obj_Nearest_11pairs"]["tuple_uncached"]["paired_p0_vs_main"]["paired_median_reduction_pct"]
    g60_scan_red = batch_results["G60Like_12Obj_Scan_66pairs"]["tuple_uncached"]["paired_p0_vs_main"]["paired_median_reduction_pct"]
    asym_red = single_results["Asymmetric_520x10_R3"]["tuple_uncached"]["paired_p0_vs_main"]["paired_median_reduction_pct"]
    t90_red = single_results["Tilted_90x90_R3"]["tuple_uncached"]["paired_p0_vs_main"]["paired_median_reduction_pct"]

    verdict = (
        "P0_READY_FOR_MAIN_REVIEW"
        if (not guard_regressions and g60_scan_red > 5.0 and asym_red > 5.0 and t90_red > 5.0)
        else "BLOCKED_HOLD_MAIN"
    )

    out = {
        "schema": "m3-bvh-kernel-050-p0-results-v1",
        "branch": "codex/m3-bvh-p0-main-base-050",
        "base_commit_origin_main": main_commit,
        "runtime_file_count": arm_p0.file_count,
        "arm_identities": {
            "MAIN_049": {
                "commit": main_commit,
                "runtime_source_sha256": arm_main.source_sha256,
                "surface_geometry_sha256": arm_main.sg_sha256,
                "surface_proximity_sha256": arm_main.sp_sha256,
                "file_count": arm_main.file_count,
            },
            "P0_050": {
                "runtime_source_sha256": arm_p0.source_sha256,
                "surface_geometry_sha256": arm_p0.sg_sha256,
                "surface_proximity_sha256": arm_p0.sp_sha256,
                "file_count": arm_p0.file_count,
            },
        },
        "parity_checks_count": parity_checks,
        "batch_results": batch_results,
        "single_results": single_results,
        "independent_process_memory_probes": {
            "scope": "independent_child_process_K32GetProcessMemoryInfo_PeakWorkingSetSize_and_tracemalloc",
            "runs": mem_rows,
        },
        "verdicts": {
            "verdict": verdict,
            "g60like_nearest_uncached_pct": g60_near_red,
            "g60like_scan_uncached_pct": g60_scan_red,
            "asymmetric_520x10_uncached_pct": asym_red,
            "tilted_90x90_uncached_pct": t90_red,
            "guard_regressions": guard_regressions,
        },
    }
    (BENCH_DIR / "KERNEL_050_P0_RESULTS.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"\nDONE 050-P0. Verdicts={json.dumps(out['verdicts'])}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
