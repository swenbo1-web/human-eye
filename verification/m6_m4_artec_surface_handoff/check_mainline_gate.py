"""Replay the stock M4 stop and calibrate its 960px camera on the sealed M6 mesh."""
import hashlib
import json
from pathlib import Path
import subprocess

import numpy as np


HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M4-M6-ARTEC-CURRENT-SURFACE-HANDOFF-001")
SLOT = ROOT / "producer/slots/ARTEC_RECOVERY"
M4 = "e0597ddaadc9dcc24946e5fbde17ade392bf91d3"


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"path": path.as_posix(), "sha256": digest}


def first_intersection(pixel, uv, world, faces, slots, polygons, pose):
    projected = uv[faces]
    candidates = np.flatnonzero(((projected.min(axis=1) <= pixel) & (pixel <= projected.max(axis=1))).all(axis=1))
    hits = []
    for i in candidates:
        a, b, c = projected[i]
        matrix = np.column_stack((b - a, c - a))
        if abs(np.linalg.det(matrix)) < 1e-12:
            continue
        u, v = np.linalg.solve(matrix, pixel - a)
        weights = np.array([1-u-v, u, v])
        if weights.min() < -1e-10:
            continue
        point = weights @ world[faces[i]]
        depth = -((point - pose[:3, 3]) @ pose[:3, 2])
        if depth > 0:
            hits.append((depth, int(i), weights, point))
    _, index, weights, point = min(hits, key=lambda hit: hit[0])
    return {"continuous_m6_xy": pixel.tolist(), "triangle": index, "polygon": int(polygons[index]),
            "slot": int(slots[index]), "vertices": faces[index].tolist(),
            "barycentric": weights.tolist(), "world_m": point.tolist()}


def calibrate(handoff, stage):
    gallery = handoff["gallery"]
    optics = stage["test_only_optical_settings"]
    camera = optics["camera"]
    pose = np.array(gallery["front_orthographic_camera_to_world"])
    assert np.array_equal(pose, camera["matrix_world"])
    assert camera["type"] == "ORTHO" and camera["shift_xy"] == [0, 0]
    assert camera["ortho_scale"] == gallery["orthographic_width_in_world_units"]
    assert optics["resolution"] == [960, 960, 100] and optics["pixel_aspect"] == [1, 1]
    assert gallery["full_resolution_px"] == [1440, 1440] and gallery["crop"] is None
    old = handoff["ordinary_m6"]["current_endpoint_from_wire"]
    old_pixel = np.array(old["pixel"])
    ratio = optics["resolution"][0] / gallery["full_resolution_px"][0]
    col, row = np.floor(old_pixel * ratio).astype(int)
    center_in_m6 = (np.array([col, row]) + 0.5) / ratio
    mesh = handoff["current"]["native_arrays"]
    assert pin(Path(mesh["path"]))["sha256"] == mesh["sha256"]
    with np.load(mesh["path"], allow_pickle=False) as f:
        world, faces, slots, polygons = (f[k] for k in ("world", "triangles", "material_slots", "polygons"))
    local = (world - pose[:3, 3]) @ pose[:3, :3]
    size = gallery["full_resolution_px"][0]
    world_units_per_pixel = camera["ortho_scale"] / size
    uv = np.column_stack((size / 2 + local[:, 0] / world_units_per_pixel, size / 2 - local[:, 1] / world_units_per_pixel))
    hits = [first_intersection(p, uv, world, faces, slots, polygons, pose) for p in (old_pixel, center_in_m6)]
    assert hits[0]["triangle"] == old["triangle"] == 73251
    assert hits[1]["triangle"] == 73258 and [int(row), int(col)] == [375, 668]
    separation = np.linalg.norm(np.array(hits[0]["world_m"]) - hits[1]["world_m"]) * 1000
    return {"scope": "Offline first intersections of the sealed current mesh, with the actual temporary camera. No M4 frame was issued.",
            "m4_nearest_integer_row_column": [int(row), int(col)], "m6_original": hits[0],
            "m6_at_same_960_pixel_center": hits[1], "two_material_points_distance_mm": float(separation)}


def run():
    h = read(HERE / "ARTEC_CURRENT.json")
    assert pin(Path(h["current"]["blend"]["path"])) == {k: h["current"]["blend"][k] for k in ("path", "sha256")}
    receipts = []
    for num, code in [(4, "native_appearance_render_configuration_unsupported"), (5, "native_appearance_geometry_budget")]:
        d = SLOT / "public" / f"{num:03}"
        tx, rx = read(d / "TX.bin"), read(d / "RX.bin")
        assert tx["id"] == rx["id"] == num and tx["params"]["name"] == "human_eye_scene_observe"
        assert tx["params"]["arguments"] == {"include_image": True, "query": {"mode": "native_appearance"}}
        content = rx["result"]["content"]
        assert len(content) == 1 and content[0]["type"] == "text"
        body = json.loads(content[0]["text"])
        assert body["error"] == "ValueError: " + code and body["tool_outcome"] == "unknown"
        assert not any(body[k] for k in ("host_mutation_started", "executed", "verified", "execution_authority"))
        receipts.append({"id": num, "error": code, "frames": 0, "tx": pin(d / "TX.bin"), "rx": pin(d / "RX.bin")})
    independent = ROOT / "review_admin/MAINLINE_BLOCKER_AUDIT.json"
    controls = ROOT / "review_admin/CALIBRATION_CONTROLS.json"
    assert pin(independent)["sha256"] == "6c390280daa0636b74b32aead0a69abeb9e489e09cf575adbe074aa0dcf1335a"
    assert pin(controls)["sha256"] == "f4caf96cab128275ebc3e391f91d42d94c3568154092554ed6b8616da2791a79"
    a = read(independent)
    assert a["fixed_m4"] == M4 and a["current_sha"] == h["current"]["blend"]["sha256"]
    assert all(row["bits_equal"] for row in a["source_parts"].values())
    assert a["production_native_frames"] == a["new_m4_verified_surface_points"] == a["actual_m6_current_readback_from_m4"] == 0
    assert a["original_startup_failure"]["business_calls"] == 0 and a["stock_m4_test"]["renders"] == 0
    assert a["stock_m4_test"]["service_exit"] == a["stock_m4_test"]["blender_exit"] == 0
    assert not read(controls)["actual_m4_parent_or_child_credited"] and not read(controls)["new_m6_service_read_credited"]
    source = subprocess.check_output(["git", "show", M4 + ":human_eye_plugin/native_appearance.py"], cwd=HERE, text=True, encoding="utf8")
    assert "sum(len(mesh['faces']) for mesh in capture['meshes']) <= 131072" in source
    assert "sum(len(mesh['vertices']) for mesh in capture['meshes']) <= 65536" in source
    stage = read(SLOT / "native/control/001_RX.json")["result"]
    assert stage["geometry"]["geometry_equal_to_077_current"]
    assert stage["geometry"]["vertices"] == a["vertices"] == 150002 and stage["geometry"]["triangles"] == a["triangles"] == 300000
    return {"m4_baseline": M4, "stock_counts": {"assets_attempted": 1, "joint_handoffs": 0,
            "native_photo_requests": 2, "native_frames": 0, "new_m6_service_points": 0, "formal_model_submissions": 0},
            "source": {"vertices": a["vertices"], "triangles": a["triangles"], "global_stock_caps": {"vertices": 65536, "faces": 131072}},
            "ordinary_photo_receipts": receipts, "initial_startup": a["original_startup_failure"],
            "stock_recovery_session": a["stock_m4_test"], "m4_independent_report": pin(independent),
            "existing_coordinate_calibration": pin(controls), "independent_960_calibration": calibrate(h, stage),
            "candidate_policy": "Keep stock 0/1. Qualify an isolated bounded full-source candidate separately using real ordinary native parent/child and a new ordinary M6 readback of the measured point. Keep offline or source-only calibration and later shared-18-call model evaluation distinct."}


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=2))
