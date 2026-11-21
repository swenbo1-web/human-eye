"""Bind the frozen public packet and verify actual endpoint files."""
import hashlib
from pathlib import Path
import shutil

from common import HERE, identity, read, write
from engine import artifact
from fast_png import read_png_rgb
from png_neutral import neutral_png
import numpy as np

CYCLE = "M6-LOCAL-REFERENCE-016"
BASE = "a7b99020713c5fd15d5b19becc787a45fa9939e3"
OLD = HERE.parent / "m6_constrained_repair_015"
PRIVATE = HERE / "private"
SHARED = PRIVATE / "shared"
REVIEW = HERE / "review"
ROLES = ("near_normal", "oblique")
CAMERA_KEYS = ("specification", "camera_matrix_world", "world_to_image_affine_2_by_3",
               "world_to_image_offset", "pixel_convention")
TOPOLOGY = ("source_ids", "matrix_world", "poly_offsets", "poly_vertices")
INITIAL_KEYS = (*TOPOLOGY, "faces", "triangle_polygon_ids", "vertices_world", "vertices_local", "vertices")
ARCHIVED_PUBLIC = {
    "input": "private/public/damage/INPUT.json",
    "public_packet": "private/public/damage/geometry.npz",
    "spec": "private/public/damage/geometry_spec.json",
    "initial": "private/initial/damage/saved/model.blend",
    "initial_mesh": "private/initial/damage/reopened/readback.npz",
    "initial_scene": "private/initial/damage/reopened/scene.json",
    "initial_receipt": "private/jobs/damaged_reopen/receipt.json",
    **{f"{kind}/{role}": f"private/public/damage/{kind}/{role}.png"
       for kind in ("current", "reference") for role in ROLES},
}


def fresh(path, value):
    path = HERE / path
    if path.exists():
        raise FileExistsError(path)
    write(path, value)


def require(ref):
    path = Path(ref["path"]).resolve(strict=True)
    if not path.is_relative_to(HERE) or artifact(path) != ref:
        raise ValueError("owned_artifact_identity_mismatch")
    return path


def bind_copy(ref, destination):
    source = OLD / ref["path"]
    if identity(source) != dict(ref, path=str(source)):
        raise ValueError("archived_015_public_bytes_changed")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("xb") as output, source.open("rb") as original:
        shutil.copyfileobj(original, output)
    copy = artifact(destination)
    if any(copy[key] != ref[key] for key in ("bytes", "sha256")):
        raise ValueError("shared_copy_binding_mismatch")
    return copy


def store_npz(path, **arrays):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        np.savez_compressed(stream, **arrays)
    return artifact(path)


def load_npz(ref):
    with np.load(require(ref), allow_pickle=False) as arrays:
        return {key: arrays[key] for key in arrays.files}


def exact(first, second):
    return (first.dtype == second.dtype and first.shape == second.shape
            and first.tobytes() == second.tobytes())


def pixels(row):
    rgb = read_png_rgb(require(row["image"]).read_bytes())
    if (rgb.shape != (640, 640, 3) or rgb.size != row["samples"]
            or hashlib.sha256(rgb.tobytes()).hexdigest() != row["RGB_sha256"]):
        raise ValueError("published_RGB_binding_mismatch")
    return rgb


def view_inputs(source):
    rows = []
    for role, current, reference in zip(ROLES, source["current"], source["reference"], strict=True):
        if current["role"] != role or reference["role"] != role or current["camera"] != reference["camera"]:
            raise ValueError("unmatched_frozen_cameras")
        rows.append(dict(role=role, current_rgb=pixels(current), reference_rgb=pixels(reference),
            camera=current["camera"], current_identity=current["image"], reference_identity=reference["image"]))
    return rows


def render_pixels(items, current, neutral_dir=None):
    rows, rgb = [], {}
    if neutral_dir is not None:
        neutral_dir.mkdir(parents=True, exist_ok=False)
    for item, template in zip(items, current, strict=True):
        role = template["role"]
        camera = {key: item[key] for key in CAMERA_KEYS}
        if camera != template["camera"]:
            raise ValueError("actual_render_camera_changed")
        raw = require(item["image"]).read_bytes()
        pixels_raw = read_png_rgb(raw)
        if pixels_raw.shape != (640, 640, 3):
            raise ValueError("unexpected_actual_RGB_shape")
        rgb[role] = pixels_raw
        if neutral_dir is not None:
            cleaned = neutral_png(raw)
            if not exact(pixels_raw, read_png_rgb(cleaned)):
                raise ValueError("neutralization_changed_decoded_pixels")
            destination = neutral_dir / (role + ".png")
            with destination.open("xb") as stream:
                stream.write(cleaned)
            rows.append(dict(role=role, camera=camera, image=artifact(destination),
                RGB_sha256=hashlib.sha256(pixels_raw.tobytes()).hexdigest(), samples=int(pixels_raw.size)))
    return rows, rgb


def prepare(bound, timings, build_band, measure):
    with measure(timings, "source_copy_and_binding"):
        mapping = {name: bind_copy(bound[name], SHARED / output) for name, output in {
            "input": "archive_INPUT.json", "public_packet": "geometry.npz", "spec": "geometry_spec.json",
            "initial": "input.blend", "initial_mesh": "input.npz", "initial_scene": "scene.json",
            "initial_receipt": "input_receipt.json",
            **{f"{kind}/{role}": f"{kind}/{role}.png" for kind in ("current", "reference") for role in ROLES},
        }.items()}
        archived = read(require(mapping["input"]))
        for section in ("current", "reference"):
            for row in archived[section]:
                name = f"{section}/{row['role']}"
                if any(row["image"][key] != bound[name][key] for key in ("sha256", "bytes")):
                    raise ValueError("public_image_descriptor_changed")
        for name in ("public_packet", "spec"):
            if any(archived[name][key] != mapping[name][key] for key in ("sha256", "bytes")):
                raise ValueError("public_packet_descriptor_changed")
        arrays = load_npz(mapping["public_packet"])
        mesh = load_npz(mapping["initial_mesh"])
        receipt = read(require(mapping["initial_receipt"]))
        if (receipt["status"] != "read_actual_saved_blend" or not receipt["input_unchanged"]
                or receipt["writer_arrays_or_receipts_read"]
                or any(receipt[claim]["sha256"] != mapping[key]["sha256"] for claim, key in
                      (("input_blend", "initial"), ("readback_npz", "initial_mesh"),
                       ("scene_signature_json", "initial_scene")))
                or not all(exact(arrays[key], mesh[key]) for key in INITIAL_KEYS)
                or len(arrays["F_source_ids"]) != 102 or len(arrays["I_ids"]) != 40
                or archived["marker"]["edge"] != [8, 118]):
            raise ValueError("wrong_015_saved_public_workpiece")
        source = {**mapping, "marker": archived["marker"]}
        for section in ("current", "reference"):
            source[section] = [dict(row, image=mapping[f"{section}/{row['role']}"]) for row in archived[section]]
        source["views"] = [row["camera"]["specification"] for row in source["current"]]
        scene = read(require(source["initial_scene"]))
        if scene.get("libraries") or any(image["source"] == "FILE" and not image["packed_bytes"] for image in scene["images"]):
            raise ValueError("review_models_require_no_external_linked_assets")
    with measure(timings, "public_view_and_crop_preparation"):
        band = build_band(arrays, view_inputs(source))
        source["crops"] = {row["role"]: row["crop"] for row in band["metadata"]["views"]}
        source["presentation_band_commitment"] = band["metadata"]["binding_sha256"]
    fresh(SHARED / "INPUT.json", source)
    return source

