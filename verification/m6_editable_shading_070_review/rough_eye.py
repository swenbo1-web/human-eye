"""Retrospective, current-mesh-only localization from two eye corners per side."""
from pathlib import Path
import hashlib
import json

import numpy as np


RUNS = Path("D:/HumanEye/runs")
SOURCE = RUNS / "M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/yunhex/fixture_002/readback_private"
REG = RUNS / "M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/learning/train_007/yunhex/JOB.json"


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-20)


def cross2(a, b):
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


def closest_own_surface(z, px, depth, wanted):
    tri = z["triangles"]
    xy, depths = px[tri], depth[tri]
    low, high = xy.min(1) - 1e-7, xy.max(1) + 1e-7
    passed = []
    for vertex in wanted:
        p = px[vertex]
        ids = np.flatnonzero(((p >= low) & (p <= high)).all(1))
        a, b, c = xy[ids].transpose(1, 0, 2)
        area = cross2(b - a, c - a)
        valid = np.abs(area) > 1e-9
        if not valid.any():
            continue
        a, b, c, area, ids = a[valid], b[valid], c[valid], area[valid], ids[valid]
        v = cross2(p - a, c - a) / area
        w = cross2(b - a, p - a) / area
        u = 1.0 - v - w
        inside = np.minimum(np.minimum(u, v), w) >= -1e-7
        if inside.any():
            surface = np.column_stack((u, v, w))[inside] * depths[ids[inside]]
            if abs(depth[vertex] - surface.sum(1).min()) <= 1e-6:
                passed.append(int(vertex))
    return passed


def shortlist(z, cam, eyes):
    tri = z["triangles"]
    xyz = z["local"].astype(float)
    faces = xyz[tri]
    tn = unit(np.cross(faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0]))
    skin = z["polys"][z["polygon_ids"], 2] == 0
    average = np.zeros_like(xyz)
    for k in range(3):
        a = unit(faces[:, (k + 1) % 3] - faces[:, k])
        b = unit(faces[:, (k + 2) % 3] - faces[:, k])
        angle = np.arctan2(np.linalg.norm(np.cross(a, b), axis=1), (a * b).sum(1))
        np.add.at(average, tri[skin, k], (angle[:, None] * tn)[skin])
    loops = z["loops"]
    native_skin = np.repeat(z["polys"][:, 2] == 0, z["polys"][:, 1])
    angles = np.degrees(np.arccos(np.clip((unit(z["normal"].astype(float)) * unit(average)[loops]).sum(1), -1, 1)))
    score = np.full(len(xyz), -np.inf)
    np.maximum.at(score, loops[native_skin], angles[native_skin])
    matrix = np.array(cam["matrix_world"])
    local = (z["world"] - matrix[:3, 3]) @ matrix[:3, :3]
    width, height = cam["resolution"]
    assert width == height
    px = np.array([width, height]) * (0.5 + local[:, :2] * [1, -1] / cam["ortho_scale"])
    visible, widths = [], {}
    for eye in eyes:
        inner, outer = np.array(eye["inner_canthus"]), np.array(eye["outer_canthus"])
        d = outer - inner
        side = np.array([-d[1], d[0]]) * np.sign(d[0])
        along, below = (px - inner) @ d / (d @ d), (px - inner) @ side / (d @ d)
        roi = (along >= -.15) & (along <= 1.15) & (below >= .12) & (below <= .85) & np.isfinite(score)
        ids = closest_own_surface(z, px, -local[:, 2], np.flatnonzero(roi))
        visible.extend(ids)
        widths.update((idx, float(np.linalg.norm(d))) for idx in ids)
    ordered = sorted(set(visible), key=lambda i: (-score[i], i))
    chosen = []
    for i in ordered:
        if all(np.linalg.norm(px[i] - px[j]) >= .20 * widths[i] for j in chosen):
            chosen.append(i)
            if len(chosen) == 3:
                break
    return ordered, [{"vertex": i, "angle_deg": float(score[i]), "pixel": px[i].tolist()} for i in chosen]


def main():
    reg = json.loads(REG.read_text(encoding="utf-8-sig"))
    packets, ranks, selected, hashes = {}, {}, {}, {}
    for state in ("normal", "lighting_only", "normal_only"):
        p = SOURCE / state / "NATIVE.npz"
        hashes[state] = hashlib.sha256(p.read_bytes()).hexdigest()
        with np.load(p) as f:
            packets[state] = {k: f[k] for k in ("local", "world", "triangles", "polygon_ids", "polys", "normal", "loops", "raw")}
        ranks[state], selected[state] = shortlist(packets[state], reg["camera"], reg["eyes"])
    # Only after each ranking is produced, compare with the private same-topology control.
    healthy, changed = packets["normal"], packets["normal_only"]
    assert np.array_equal(changed["world"], healthy["world"])
    changed_rows = np.any(changed["raw"] != healthy["raw"], axis=1)
    damaged = set(healthy["loops"][changed_rows].tolist())
    report = {}
    for state in ranks:
        order = ranks[state]
        report[state] = {"eligible_count": len(order), "top_three": selected[state],
                         "hits_among_three": sum(i["vertex"] in damaged for i in selected[state]) if state == "normal_only" else None}
    damaged_order = ranks["normal_only"]
    result = {"scope": "Retrospective Yunhex development fixture; two canthi per eye, native skin material 0, front self-visibility of subject mesh only. No independent-source or scene-wide result. No writes.",
              "feature": "Maximum native corner deviation from angle-weighted geometric normal at vertex. At most three peaks separated by 0.20 eye width.",
              "roi_chord_fractions": [-.15, 1.15, .12, .85], "sources": hashes, "changed_corners": int(sum(changed_rows)),
              "changed_vertices": len(damaged), "changed_vertices_in_scope": len(set(damaged_order) & damaged),
              "first_changed_vertex_rank": next((n for n, i in enumerate(damaged_order, 1) if i in damaged), None),
              "health_light_ranking_identical": ranks["normal"] == ranks["lighting_only"] and selected["normal"] == selected["lighting_only"],
              "states": report}
    out = Path(__file__).with_name("ROUGH_EYE.json")
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
