"""Compare actual image delivery and projected vertex motion on previously saved drafts."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image


def read(path):
    return json.loads(path.read_bytes().decode("utf-8-sig"))


def image_array(pin):
    path = Path(pin["path"])
    assert hashlib.sha256(path.read_bytes()).hexdigest() == pin["sha256"]
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB")).astype(np.int16)


def geometry(path, matrix_name, faces_name):
    with np.load(path, allow_pickle=False) as data:
        matrix = data[matrix_name]
        points = data["points"].astype(np.float64) @ matrix[:3, :3].T + matrix[:3, 3]
        return points, data[faces_name]


def anchor_depth(points, faces, source_row, weights, camera):
    # The first geometric hit on this one mesh. Materials and other scene objects are not sampled.
    xyz = (points - camera[:3, 3]) @ camera[:3, :3]
    target = weights @ xyz[faces[source_row]]
    tri = xyz[faces]
    delta = target[:2] - tri[:, 0, :2]
    u, v = tri[:, 1, :2] - tri[:, 0, :2], tri[:, 2, :2] - tri[:, 0, :2]
    det = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
    usable = np.abs(det) > 1e-18
    s = np.divide(delta[:, 0] * v[:, 1] - delta[:, 1] * v[:, 0], det, where=usable, out=np.zeros_like(det))
    t = np.divide(u[:, 0] * delta[:, 1] - u[:, 1] * delta[:, 0], det, where=usable, out=np.zeros_like(det))
    hits = np.flatnonzero(usable & (s >= -1e-9) & (t >= -1e-9) & (s+t <= 1+1e-9))
    assert source_row in hits
    z = (1-s[hits]-t[hits]) * tri[hits, 0, 2] + s[hits] * tri[hits, 1, 2] + t[hits] * tri[hits, 2, 2]
    assert abs(z[hits == source_row].item() - target[2]) < 1e-10
    first_index = int(np.argmax(z))
    return dict(source_triangle=source_row, first_triangle=int(hits[first_index]),
                distance_ahead_of_anchor_mm=max(0.0, float(z[first_index] - target[2])) * 1000)


def examine(before, after, triangles, registration, receipt, role):
    item = read(receipt)["images"]
    left, right = item[role + "_before"], item[role + "_preview"]
    assert left["camera"] == right["camera"]
    a, b = image_array(left["png"]), image_array(right["png"])
    assert a.shape == b.shape
    camera = left["camera"]
    full_width, full_height = camera["full_resolution"]
    assert full_width == full_height and registration["units_m"] == 1
    crop = camera["crop"] or [0, 0, full_width, full_height]
    assert a.shape[:2] == (crop[3] - crop[1], crop[2] - crop[0])
    transform = np.array(camera["world_camera"])
    basis = transform[:3, :3]
    assert np.allclose(basis.T @ basis, np.eye(3), atol=1e-6)
    moved = np.any(after != before, axis=1)
    delta = after[moved] - before[moved]
    pixel_scale = full_width / camera["scale"]
    motion = np.linalg.norm(delta @ basis[:, :2], axis=1) * pixel_scale
    screen = (before[moved] - transform[:3, 3]) @ basis[:, :2]
    screen = screen * [pixel_scale, -pixel_scale] + np.array([full_width, full_height]) / 2
    in_frame = np.all((screen >= crop[:2]) & (screen < crop[2:]), axis=1)
    row = registration["source_triangle"]
    assert np.array_equal(triangles[row], registration["source_vertices"])
    weights = np.array(registration["barycentric"])
    assert np.linalg.norm(weights @ before[triangles[row]] - registration["point_world"]) < 2e-6
    # Count actual RGB differences at all delivered pixels, independently of vertex motion.
    rgb_diff = np.abs(b - a).max(axis=2)
    return dict(role=role, width_px=a.shape[1], height_px=a.shape[0],
                bytes_before=left["png"]["bytes"], bytes_after=right["png"]["bytes"],
                before_png_sha256=left["png"]["sha256"], after_png_sha256=right["png"]["sha256"],
                mm_per_image_plane_pixel=1000 / pixel_scale, moved_points=int(moved.sum()),
                before_in_frame=int(in_frame.sum()), max_3d_motion_mm=float(np.linalg.norm(delta, axis=1).max()*1000),
                max_2d_motion_px=float(motion.max()), points_moving_at_least_one_pixel=int((motion >= 1).sum()),
                pixels_with_any_rgb_change=int((rgb_diff > 0).sum()), pixels_with_channel_delta_ge_8=int((rgb_diff >= 8).sum()),
                max_rgb_delta=int(rgb_diff.max()),
                before_anchor=anchor_depth(before, triangles, row, weights, transform),
                after_anchor=anchor_depth(after, triangles, row, weights, transform))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    wind = args.runs / "M6-PLUGIN-LOCAL-REFINE-ENTRY-021-R1"
    face = args.runs / "M6-PLUGIN-DENT-REPAIR-022"
    wind_native = wind / "fixture/independent_visual_002"
    wind_scene = wind / "runtime/primary_002"
    wind_reg = read(wind / "fixture/REGISTRATION.json")
    before, triangles = geometry(wind_native / "before/EVALUATED.npz", "matrix_world", "native_triangles")
    rows = {}
    for name, receipt in [("light", "LIGHT_VIEW-01"), ("subtle", "SUBTLE_VIEW-01")]:
        after, final_faces = geometry(wind_native / name / "EVALUATED.npz", "matrix_world", "native_triangles")
        assert np.array_equal(triangles, final_faces)
        jobs = [(role, wind_scene / (receipt + ".json")) for role in ("front", "target_angle")]
        if name == "subtle":
            jobs.append(("portrait", wind_scene / "SELECTED_PORTRAIT.json"))
        rows["fengchi_" + name] = [examine(before, after, triangles, wind_reg, rec, role) for role, rec in jobs]
    score = face / "fixture_face/private_scoring"
    before, triangles = geometry(score / "before_damaged/GEOMETRY.npz", "matrix", "faces")
    after, final_faces = geometry(score / "score_001/damaged_fixed/GEOMETRY.npz", "matrix", "faces")
    assert np.array_equal(triangles, final_faces)
    reg = read(face / "fixture_face/damaged/REGISTRATION.json")
    receipt = face / "runtime/face_lift_001/VIEW.json"
    rows["face_fixed_lift"] = [examine(before, after, triangles, reg, receipt, role) for role in ("front", "target_angle")]
    approved, reference_faces = geometry(score / "before_reference/GEOMETRY.npz", "matrix", "faces")
    assert np.array_equal(triangles, reference_faces)
    ring_anchor = triangles[reg["source_triangle"]]
    weights = np.asarray(reg["barycentric"])
    outward = np.asarray(reg["view_direction_outward"])
    remaining = dict(before=float(weights @ (approved-before)[ring_anchor] @ outward * 1000),
                     after=float(weights @ (approved-after)[ring_anchor] @ outward * 1000))
    result = dict(scope="Archived engineering readbacks only. Screen motion excludes depth. RGB differences are descriptive. Mesh ray ignores alpha and other objects. No new model decisions.",
                  cases=rows, face_scorer_only_signed_anchor_gap_mm=remaining)
    encoded = json.dumps(result, indent=2, allow_nan=False) + "\n"
    if args.output:
        args.output.write_bytes(encoded.encode("utf8"))
    else:
        print(encoded, end="")


if __name__ == "__main__":
    main()
