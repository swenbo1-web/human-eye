"""Read-only scoring for an image position in the sealed, single-surface Artec gallery."""
import argparse
import hashlib
import json
from pathlib import Path, PureWindowsPath

import numpy as np


RUN = Path("D:/HumanEye/runs/M6-PLUGIN-MODEL-GUIDED-REFERENCE-077")
INVENTORY_SHA = "cd6f4afc638af6fb90fb6dd8d41cf2d63f4ad3e015ae91886b30bce9528a57ec"


def checked(path, expected):
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise ValueError(f"Source hash mismatch: {path.name}")
    return path


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def project(points, view):
    camera = np.asarray(view["world_camera"])
    size = np.asarray(view["full_resolution"])
    if size[0] != size[1] or view["crop"] is not None:
        raise ValueError("Only sealed square, uncropped orthographic images are supported")
    local = (points - camera[:3, 3]) @ camera[:3, :3]
    pixels = size / 2 + local[..., :2] * np.array([1., -1.]) * size[0] / view["scale"]
    return pixels, local[..., 2]


def determinant(a, b):
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


def nearest_faces(xyz, faces, view, pixel):
    if not np.isfinite(pixel).all() or np.any(pixel < 0) or np.any(pixel >= view["full_resolution"]):
        return []
    uv, depth = project(xyz, view)
    hits = []
    for start in range(0, len(faces), 32768):
        indices = faces[start:start + 32768]
        image_triangles = uv[indices]
        within = ((image_triangles.min(axis=1) <= pixel + 1e-8) &
                  (image_triangles.max(axis=1) >= pixel - 1e-8)).all(axis=1)
        for row in np.flatnonzero(within):
            origin, second, third = image_triangles[row]
            e, f, offset = second - origin, third - origin, pixel - origin
            divisor = determinant(e, f)
            if abs(divisor) < 1e-12:
                continue
            a, b = determinant(offset, f) / divisor, determinant(e, offset) / divisor
            bary = np.array([1 - a - b, a, b])
            distance = float(-bary @ depth[indices[row]])
            if distance > 0 and bary.min() >= -1e-8:
                hits.append((distance, int(start + row), bary))
    if not hits:
        return []
    first = min(h[0] for h in hits)
    # Keep exact shared-edge or coincident hits ambiguous at this numerical precision.
    return [h for h in hits if h[0] - first <= 1e-9]


def assess(root, source, view_name, image_hash, point):
    """Locate one pin on the sealed Artec surface. This confers no write permission."""
    point = np.asarray(point, dtype=float)
    if point.shape != (2,) or not np.isfinite(point).all():
        raise ValueError("Expected two finite original-image pixel coordinates")
    inventory = read(checked(root / "RAW_INVENTORY.json", INVENTORY_SHA))
    pins = {f["relative"]: f["sha256"] for f in inventory["files"]}

    def original(relative):
        return checked(root / relative, pins[relative])

    sources = read(original("gallery/GALLERY.json"))["cases"]["artec"]["sources"]
    item = sources[source]
    view = item["views"][view_name]
    if view["file"]["sha256"] != image_hash:
        raise ValueError("The supplied source image is not this sealed original")
    # The signed gallery embeds its original Windows paths even in a relocated copy.
    def gallery_file(entry):
        relative = PureWindowsPath(entry["path"]).relative_to(PureWindowsPath(RUN)).as_posix()
        return original(relative)

    gallery_file(view["file"])
    cfg = read(original("preflight/p04/artec_B/ARMED.json"))["local_refine"]["expression_repair"]
    worlds = {}
    topology = None
    for name, capture in sources.items():
        if capture["rendered_meshes"] != [capture["object_name"]]:
            raise ValueError("The single-surface scoring assumption does not hold")
        path = gallery_file(capture["native"])
        with np.load(path, allow_pickle=False) as data:
            worlds[name] = data["world"]
            triangles = data["triangles"]
            if topology is not None and not np.array_equal(triangles, topology):
                raise ValueError("No common material coordinates")
            topology = triangles
            if name == source:
                slots = data["material_slots"]
                polygon_ids = data["polygons"]

    xyz = worlds[source]
    first = nearest_faces(xyz, topology, view, point)
    result = {"image_sha256": image_hash, "view": view_name, "source": source, "pixel": point.tolist(),
              "first_faces": [row for _, row, _ in first]}
    if not first:
        outside = np.any(point < 0) or np.any(point >= view["full_resolution"])
        return {**result, "status": "outside_original_image" if outside else "no_first_surface"}
    if len(first) != 1:
        return {**result, "status": "ambiguous_first_surface"}
    _, row, bary = first[0]
    result["first_polygon"] = int(polygon_ids[row])
    vertices = topology[row]
    world = bary @ xyz[vertices]
    camera = np.asarray(view["world_camera"])
    normal = np.cross(xyz[vertices[1]] - xyz[vertices[0]], xyz[vertices[2]] - xyz[vertices[0]])
    length = np.linalg.norm(normal)
    if int(slots[row]) not in item["skin_material_slots"] or length == 0:
        return {**result, "status": "no_registered_skin"}
    normal /= length
    if float(normal @ camera[:3, 2]) <= .15:
        return {**result, "status": "grazing_or_back_facing"}
    views = item["views"]
    frontal = np.asarray(views["front"]["world_camera"])[:3, 2]
    second_name = "oblique" if np.allclose(camera[:3, 2], frontal, rtol=0, atol=1e-5) else "front"
    second_pixel, _ = project(world, views[second_name])
    second = nearest_faces(xyz, topology, views[second_name], second_pixel)
    result.update(second_view=second_name, second_first_faces=[r for _, r, _ in second])
    second_direction = np.asarray(views[second_name]["world_camera"])[:3, 2]
    if len(second) != 1 or second[0][1] != row or normal @ second_direction <= .15:
        return {**result, "status": "not_verified_in_both_views"}
    scale = float(item["units_m"]) * 1000
    error = float(np.linalg.norm(second[0][2] @ xyz[vertices] - world) * scale)
    if error > .002:
        return {**result, "status": "reprojection_mismatch", "second_view_error_mm": error}
    difference = bary @ (worlds["historical"][vertices] - worlds["current"][vertices])
    gap = float(difference @ np.asarray(cfg["direction"]) * scale)
    return {**result, "status": "verified_material_point", "barycentric": bary.tolist(),
            "second_view_error_mm": error, "all_vertices_in_original_license": bool(np.isin(vertices, cfg["licensed"]).all()),
            "signed_history_minus_current_outward_mm": gap,
            "repeat_mm": cfg["same_side_history"]["repeat_mm"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=RUN)
    parser.add_argument("--source", choices=("current", "historical"), required=True)
    parser.add_argument("--view", choices=("front", "oblique", "left_near", "right_near"), required=True)
    parser.add_argument("--image-sha256", required=True)
    parser.add_argument("--pixel", nargs=2, type=float, required=True, metavar=("X", "Y"))
    args = parser.parse_args()
    try:
        result = assess(args.root, args.source, args.view, args.image_sha256, args.pixel)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False))
