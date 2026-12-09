"""Planning-only upper bounds on Lee 092. Reads original arrays, prints aggregates.

The optimizer can see the undamaged scan. Its coordinates must never be used as a
stroke or as a runtime reference. It discards visibility/fold/smoothness constraints
to bound what any outward axial stroke could achieve within the old dose and peak.
"""
import hashlib
import json
from pathlib import Path

import numpy as np


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092")
INVENTORY_SHA = "239f204cc9b952d5a07f375db0c1d4fe9f0904bd1eb172ef6fa810c9cbe349f7"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def checked(ref):
    path = Path(ref["path"])
    assert sha(path) == ref["sha256"] and path.stat().st_size == ref["bytes"], path
    return path


def capped(y, peak, total):
    z = np.clip(y, 0., peak)
    if z.sum() <= total:
        return z
    lo, hi = 0., float(y.max())
    for _ in range(65):
        mid = (lo + hi) / 2
        if np.clip(y - mid, 0., peak).sum() > total:
            lo = mid
        else:
            hi = mid
    return np.clip(y - hi, 0., peak)


def optimistic_gain(A, r, peak, total):
    """Bound min ||Ax+r||² by a feasible point and a supporting affine minorant."""
    H, b = A.T @ A, A.T @ r
    lip = float(np.linalg.eigvalsh(H)[-1])
    x = np.zeros(A.shape[1])
    for it in range(20001):
        diff = A @ x + r
        grad = 2. * (A.T @ diff)
        # Exact minimizer of the linear minorant on the capped budget simplex.
        v = np.zeros_like(x)
        left = total
        for i in np.argsort(grad):
            if grad[i] >= 0. or left <= 0.:
                break
            v[i] = min(peak, left)
            left -= v[i]
        gap = max(0., float(grad @ (x - v)))
        f = float(diff @ diff)
        rms = float(np.linalg.norm(r))
        gain_lower = rms - np.sqrt(f)
        # 1e-15 absolute slack in squared objective for double-precision evaluation.
        gain_upper = rms - np.sqrt(max(0., f - gap - 1e-15))
        if gain_upper - gain_lower <= 2e-9:
            break
        x = capped(x - (H @ x + b) / lip, peak, total)
    assert gain_upper - gain_lower <= 2e-9 and x.sum() <= total + 1e-13
    assert np.all(x >= 0.) and np.max(x) <= peak + 1e-13
    return {"gain_lower": float(gain_lower), "gain_upper": float(gain_upper),
            "iterations": it, "primal_dual_gap_squared": gap}


def run():
    ip = ROOT / "RAW_INVENTORY.json"
    assert sha(ip) == INVENTORY_SHA
    refs = {x["relative"].replace(chr(92), "/"): x for x in load_json(ip)["files"]}
    def get(rel):
        return load_json(checked(refs[rel]))
    dom = get("scoring/INDEPENDENT_DOMAIN.json")["lee"]
    arms = get("scoring/LEE_ACTUAL_ARMS_092.json")
    declared = get("engineering_inputs/LEE_READY.json")["public_permit"]
    permit = declared["licensed"]
    old = arms["B"]["numeric"]
    with np.load(checked(dom["source"]["arrays"]), allow_pickle=False) as src:
        current, faces = src["current_mesh_xyz"], src["current_faces"]
        orig_faces, uv = src["source_ids"], src["uv"]
    with np.load(checked(dom["known_history"]["arrays"]), allow_pickle=False) as hist:
        truth = hist["current_mesh_xyz"]
        assert np.array_equal(faces, hist["current_faces"])
    with np.load(checked(old["arrays"]), allow_pickle=False) as raw:
        saved = raw["world"]
        assert np.array_equal(current, raw["off_world"]) and np.array_equal(faces, raw["faces"])
    u = dom["scene_units_per_U"]
    assert np.array_equal(current[:, :2], truth[:, :2]) and np.array_equal(current[:, :2], saved[:, :2])
    r = (current[:, 2] - truth[:, 2]) / u
    actual = (saved[:, 2] - current[:, 2]) / u
    moved = np.flatnonzero(actual)
    assert actual.min() >= 0. and len(moved) == 6 and len(permit) == 30
    assert set(moved) <= set(permit)
    dose, peak = float(actual.sum()), float(actual.max())
    tri = faces[[i for i in dom["native_domain_face_ids"] if i != dom["center"]["triangle"]]]
    assert len(tri) == 67
    pos = truth[tri] / u
    area = np.linalg.norm(np.cross(pos[:, 1]-pos[:, 0], pos[:, 2]-pos[:, 0]), axis=1)/2.
    w = np.sqrt(area / area.sum() / 3.)[:, None]
    tr2 = np.roll(tri, 1, axis=1)
    def area_op(z):
        return (w * (z[tri] + z[tr2]) / 2.).ravel()
    # The zero-shift held-out line is one of five necessary transition checks.
    # Reproject the fixed chart in the actual orthographic front camera. Axial movement
    # preserves these barycentrics as long as each registered material face remains valid.
    ls = dom["lines"]["line_p"]
    s = ls["indices"]
    line_tri = faces[orig_faces[s]]
    reg = load_json(checked(dom["source"]["registration"]))
    chart, cam = reg["chart"]["target"], reg["observation"]["cameras"]["front"]
    frame = np.asarray(cam["world_camera"])
    assert np.array_equal(frame[:3, :3], np.eye(3)) and old["lines"]["line_p"]["variants"][0]["known_sites"] == len(s)
    pix = np.asarray(chart["origin_px"]) + uv[s] @ np.asarray([chart["u_px"], chart["v_px"]])
    xy = frame[:2, 3] + (pix / cam["full_resolution"] - .5) * np.array([1., -1.]) * cam["scale"]
    bxy = current[line_tri, :2]
    pairs = np.linalg.solve((bxy[:, 1:] - bxy[:, :1]).transpose(0, 2, 1),
                            (xy - bxy[:, 0])[:, :, None])[:, :, 0]
    bary = np.column_stack((1.-pairs.sum(axis=1), pairs))
    assert bary.min() >= 0 and np.max(abs(np.einsum("ij,ijk->ik", bary, bxy)-xy)) < 1e-12
    dx = np.diff(uv[s, ls["axis_uv"]])
    def slope_op(z):
        return np.diff((bary * z[line_tri]).sum(axis=1)) / dx / np.sqrt(len(dx))
    out = {"frozen_faces": len(tri), "scale_scene_mm_per_U": dom["scene_mm_per_U"],
           "actual_total_scene_mm": dose * u * 1000, "actual_peak_scene_mm": peak * u * 1000,
           "original_inventory_sha256": INVENTORY_SHA, "objectives": {}}
    for name, op, a, b, gate, tol in (
        ("unmarked_area_axial_rms_U", area_op,
         old["area_score"]["unmarked"]["before"]["axial_rms_U"],
         old["area_score"]["unmarked"]["after"]["axial_rms_U"], dom["strict_gain_U"], 5e-13),
        ("parallel_slope_rms_zero_shift", slope_op,
         old["lines"]["line_p"]["variants"][0]["rms_slope_before"],
         old["lines"]["line_p"]["variants"][0]["rms_slope_after"],
         old["lines"]["line_p"]["repeat_slope_two_stations"], 1e-10)):
        residual = op(r)
        before = float(np.linalg.norm(residual))
        after = float(np.linalg.norm(op(r + actual)))
        assert abs(before-a) < tol and abs(after-b) < tol, (name, before, a, after, b)
        row = dict(recomputed_before=before, recomputed_after=after, actual_gain=before-after, gate=gate)
        for group, ids in (("six_original_movers", moved), ("all_thirty_permitted", sorted(permit))):
            A = np.stack([op(np.asarray(np.arange(len(r)) == i, dtype=float)) for i in ids], axis=1)
            row[group] = optimistic_gain(A, residual, peak, dose)
            if group == "all_thirty_permitted" and name == "parallel_slope_rms_zero_shift":
                # Sensitivity only. These two settings are not an equal-actual-dose comparison.
                for label, p, d in (
                    ("raise_only_total_to_original_tool_ceiling", peak, declared["total_mm"]/(1000*u)),
                    ("raise_only_peak_to_original_tool_ceiling", declared["peak_mm"]/(1000*u), dose)):
                    row[label] = dict(total_scene_mm=d*1000*u, peak_scene_mm=p*1000*u,
                                      **optimistic_gain(A, residual, p, d))
        out["objectives"][name] = row
    return out


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=2))
