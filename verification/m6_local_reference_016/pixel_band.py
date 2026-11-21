"""Freeze a public-input pixel band before any 016 candidate or probe render.

Selection and crop coordinates use only the initial current mesh, its visible
same-side ROI, matched public RGB arrays and camera metadata. No method label,
candidate result, private target, or blinded presentation assignment is accepted.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import time

import numpy as np

HERE = Path(__file__).resolve().parent
ROLES = ("near_normal", "oblique")
SCHEMA = "M6-LOCAL-REFERENCE-016.pixel_band.v1"
DIFFERENCE_FLOOR_DN = 3
DILATION_RADIUS_PX = 8
CROP_PADDING_PX = 24
MINIMUM_CROP_SIDE_PX = 192


def public_spec():
    return dict(schema=SCHEMA, roles=list(ROLES), difference_floor_DN=DIFFERENCE_FLOOR_DN,
        seed="max(abs(current_RGB-reference_RGB), RGB channel) > 3 on visible same-side ROI",
        visible_ROI="015 pixel-center nearest-depth raster of the full current mesh; visible face has all three source IDs in context and touches F",
        dilation="square Chebyshev dilation, radius 8 pixels, intersected again with initial visible same-side ROI",
        dilation_radius_pixels=DILATION_RADIUS_PX,
        empty_seed="use all initial visible same-side ROI pixels in that view; fail if that ROI is empty",
        ordering="registered view order, then row-major (row,column), then RGB channel",
        residual="(candidate_RGB-reference_RGB)/(255*sqrt(2*3*N_view))",
        objective="one half of each view's mean squared signed RGB residual in [0,1] units; spatial rows never change for probes",
        crop="common square side across views, max(192, each band bbox side plus 2*24), clipped to common frame size; per-view bbox center, floor top/left, translate inside frame",
        crop_padding_pixels=CROP_PADDING_PX, minimum_crop_side_pixels=MINIMUM_CROP_SIDE_PX)


def _array_id(value):
    value = np.ascontiguousarray(value)
    return dict(dtype=str(value.dtype), shape=list(value.shape), bytes=value.nbytes,
                sha256=hashlib.sha256(value.tobytes()).hexdigest())


def _file_id(path):
    path = Path(path).resolve()
    raw = path.read_bytes()
    return dict(path=str(path), bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf8")


def _readonly(value):
    result = np.ascontiguousarray(value).copy()
    result.setflags(write=False)
    return result


def _rgb(value):
    value = np.asarray(value)
    if value.dtype != np.uint8 or value.ndim != 3 or value.shape[2] != 3:
        raise ValueError("decoded_neutral_RGB_requires_uint8_H_by_W_by_3")
    return value


def _dilate(seed, radius):
    """Exact square binary dilation with a summed-area table; no wrapping."""
    padded = np.pad(seed, radius, constant_values=False)
    integral = np.pad(padded, ((1, 0), (1, 0))).cumsum(0, dtype=np.int64).cumsum(1, dtype=np.int64)
    width = 2 * radius + 1
    return (integral[width:, width:] - integral[:-width, width:]
            - integral[width:, :-width] + integral[:-width, :-width]) > 0


def _geometry(packet):
    keys = ("vertices_world", "faces", "source_ids", "context_source_ids", "F_source_ids")
    data = {key: np.asarray(packet[key]) for key in keys}
    v, f, ids = (data[key] for key in keys[:3])
    if v.shape != (len(ids), 3) or not np.isfinite(v).all():
        raise ValueError("finite_public_world_geometry_required")
    if f.ndim != 2 or f.shape[1] != 3 or not np.issubdtype(f.dtype, np.integer):
        raise ValueError("public_triangle_row_indices_required")
    if not len(f) or f.min() < 0 or f.max() >= len(ids):
        raise ValueError("public_triangle_row_index_out_of_range")
    for key in keys[2:]:
        values = data[key]
        if (values.ndim != 1 or not np.issubdtype(values.dtype, np.integer)
                or not len(values) or len(np.unique(values)) != len(values)
                or not np.isin(values, ids).all()):
            raise ValueError("unique_public_source_domain_required_" + key)
    source_faces = ids[f]
    eligible = (np.isin(source_faces, data["context_source_ids"]).all(axis=1)
                & np.isin(source_faces, data["F_source_ids"]).any(axis=1))
    return data, eligible


def build_pixel_band(packet, views, *, raster_fn=None):
    """Build immutable arrays without reading any data file or writing output.

    ``views`` has exactly the registered roles. Each row contains ``role``,
    ``reference_rgb``, ``current_rgb`` and ``camera``. Optional image identities
    are retained as provenance only. RGB arrays must already be decoded from
    neutral public PNGs. ``raster_fn`` follows 015's raster signature.
    """
    if raster_fn is None:
        import correspondence
        if Path(correspondence.__file__).resolve().parent != HERE:
            raise ValueError("default_raster_must_be_the_owned_016_copy")
        raster_fn = correspondence.raster
    if len(views) != 2 or {row["role"] for row in views} != set(ROLES):
        raise ValueError("exactly_two_registered_public_views_required")
    by_role = {row["role"]: row for row in views}
    data, eligible = _geometry(packet)
    arrays, rows, shapes = {}, [], []
    for index, role in enumerate(ROLES):
        row = by_role[role]
        current, reference = _rgb(row["current_rgb"]), _rgb(row["reference_rgb"])
        if current.shape != reference.shape:
            raise ValueError("reference_current_RGB_shapes_must_match")
        height, width = current.shape[:2]
        shapes.append((height, width))
        camera = json.loads(_canonical(row["camera"]))
        front = np.asarray(raster_fn(data["vertices_world"], data["faces"], camera, width, height))
        if (front.shape != (height, width) or not np.issubdtype(front.dtype, np.integer)
                or front.min() < -1 or front.max() >= len(eligible)):
            raise ValueError("015_raster_face_buffer_invalid")
        visible = (front >= 0) & eligible[np.maximum(front, 0)]
        if not visible.any():
            raise ValueError("no_visible_same_side_ROI_" + role)
        signed = current.astype(np.int16) - reference.astype(np.int16)
        seed = visible & (np.max(np.abs(signed), axis=2) > DIFFERENCE_FLOOR_DN)
        selected = (_dilate(seed, DILATION_RADIUS_PX) & visible) if seed.any() else visible.copy()
        yy, xx = np.nonzero(selected)
        prefix = "view" + str(index) + "_"
        arrays[prefix + "rows"] = _readonly(yy.astype(np.int64))
        arrays[prefix + "columns"] = _readonly(xx.astype(np.int64))
        arrays[prefix + "reference_RGB"] = _readonly(reference[yy, xx])
        arrays[prefix + "initial_current_RGB"] = _readonly(current[yy, xx])
        count = len(yy)
        rows.append(dict(role=role, height=height, width=width, selected_pixels=count,
            visible_ROI_pixels=int(visible.sum()), seed_pixels=int(seed.sum()),
            selection_mode="dilated_public_difference" if seed.any() else "empty_seed_visible_ROI_fallback",
            residual_scale=1.0 / (255.0 * math.sqrt(2.0 * 3.0 * count)),
            band_bbox=dict(top=int(yy.min()), bottom=int(yy.max()) + 1,
                           left=int(xx.min()), right=int(xx.max()) + 1),
            camera=camera, reference_RGB=_array_id(reference), initial_current_RGB=_array_id(current),
            **{key: row[key] for key in ("reference_identity", "current_identity") if key in row}))
    if shapes[0] != shapes[1]:
        raise ValueError("two_view_common_frame_shape_required")
    height, width = shapes[0]
    wanted = max([MINIMUM_CROP_SIDE_PX] + [max(row["band_bbox"]["bottom"] - row["band_bbox"]["top"],
        row["band_bbox"]["right"] - row["band_bbox"]["left"]) + 2 * CROP_PADDING_PX for row in rows])
    side = min(wanted, height, width)
    for row in rows:
        box = row["band_bbox"]
        top = int(np.clip(math.floor((box["top"] + box["bottom"] - side) / 2), 0, height - side))
        left = int(np.clip(math.floor((box["left"] + box["right"] - side) / 2), 0, width - side))
        row["crop"] = dict(top=top, bottom=top + side, left=left, right=left + side,
            side=side, pixel_scale=1, display_resampling="caller may apply the same fixed enlargement to all four columns")
    source_file = Path(raster_fn.__code__.co_filename)
    metadata = dict(schema=SCHEMA, specification=public_spec(), roles=list(ROLES),
        public_geometry={key: _array_id(value) for key, value in data.items()},
        raster_source=_file_id(source_file) if source_file.is_file() else None,
        raster_callable=raster_fn.__module__ + "." + raster_fn.__qualname__,
        views=rows, common_crop_side=side, arrays={key: _array_id(value) for key, value in arrays.items()})
    metadata["binding_sha256"] = hashlib.sha256(_canonical(metadata)).hexdigest()
    return dict(metadata=metadata, arrays=arrays)


def residual_vector(candidate_RGB_by_role, frozen):
    """Return signed RGB residuals at the frozen spatial rows, with equal view weight."""
    if set(candidate_RGB_by_role) != set(ROLES):
        raise ValueError("both_registered_candidate_views_required")
    pieces = []
    for index, row in enumerate(frozen["metadata"]["views"]):
        rgb = _rgb(candidate_RGB_by_role[row["role"]])
        if rgb.shape[:2] != (row["height"], row["width"]):
            raise ValueError("candidate_frame_shape_changed")
        prefix = "view" + str(index) + "_"
        arrays = frozen["arrays"]
        values = rgb[arrays[prefix + "rows"], arrays[prefix + "columns"]].astype(np.float64)
        values -= arrays[prefix + "reference_RGB"].astype(np.float64)
        pieces.append((values * row["residual_scale"]).ravel(order="C"))
    return np.concatenate(pieces)


def crop_slices(frozen, role):
    row = next(item for item in frozen["metadata"]["views"] if item["role"] == role)
    crop = row["crop"]
    return slice(crop["top"], crop["bottom"]), slice(crop["left"], crop["right"])


def _validate_frozen(frozen):
    metadata = dict(frozen["metadata"])
    binding = metadata.pop("binding_sha256")
    if (metadata["schema"] != SCHEMA or metadata["specification"] != public_spec()
            or hashlib.sha256(_canonical(metadata)).hexdigest() != binding):
        raise ValueError("pixel_band_metadata_binding_changed")
    if {key: _array_id(value) for key, value in frozen["arrays"].items()} != metadata["arrays"]:
        raise ValueError("frozen_pixel_row_or_reference_array_changed")


def freeze_pixel_band(frozen, output_dir):
    """Persist input bindings and row/column arrays once, before caller probes."""
    _validate_frozen(frozen)
    directory = Path(output_dir).resolve()
    if not directory.is_relative_to((HERE / "private").resolve()):
        raise ValueError("pixel_band_freeze_must_be_inside_016_private")
    directory.mkdir(parents=True, exist_ok=True)
    archive, record = directory / "PIXEL_BAND.npz", directory / "PIXEL_BAND.json"
    if archive.exists() or record.exists():
        raise FileExistsError("pixel_band_already_exists_load_the_frozen_rows")
    with archive.open("xb") as stream:
        np.savez_compressed(stream, **frozen["arrays"])
    result = dict(schema=SCHEMA, status="frozen_before_probes", epoch=time.time(),
        implementation=_file_id(__file__), arrays=_file_id(archive), metadata=frozen["metadata"])
    with record.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
    return _file_id(record)


def load_pixel_band(record_path):
    record = json.loads(Path(record_path).read_bytes())
    if record["schema"] != SCHEMA or record["metadata"]["specification"] != public_spec():
        raise ValueError("pixel_band_specification_changed")
    if _file_id(record["arrays"]["path"]) != record["arrays"]:
        raise ValueError("frozen_pixel_band_archive_changed")
    if _file_id(__file__) != record["implementation"]:
        raise ValueError("pixel_band_implementation_changed_after_freeze")
    metadata = dict(record["metadata"])
    expected_binding = metadata.pop("binding_sha256")
    if hashlib.sha256(_canonical(metadata)).hexdigest() != expected_binding:
        raise ValueError("pixel_band_metadata_binding_changed")
    metadata["binding_sha256"] = expected_binding
    with np.load(record["arrays"]["path"], allow_pickle=False) as archive:
        arrays = {key: _readonly(archive[key]) for key in archive.files}
    frozen = dict(metadata=metadata, arrays=arrays)
    _validate_frozen(frozen)
    return frozen


def synthetic_preflight():
    """Pure synthetic checks; no asset, image file, target or candidate is opened."""
    packet = dict(vertices_world=np.zeros((5, 3)), faces=np.asarray([[0, 1, 2], [2, 3, 4]]),
        source_ids=np.arange(5), context_source_ids=np.arange(3), F_source_ids=np.arange(5))
    reference = np.full((32, 40, 3), 100, dtype=np.uint8)
    first, second = reference.copy(), reference.copy()
    first[10, 12] = [110, 90, 100]
    second[29, 28] = [110, 90, 100]
    first[12, 35] = [255, 0, 255]  # Another visible side must not seed the band.
    first[25, 3] = [103, 100, 100]  # Exactly the floor is not a seed.
    views = [dict(role=role, current_rgb=rgb, reference_rgb=reference, camera={})
             for role, rgb in zip(ROLES, (first, second))]

    def synthetic_raster(vertices, faces, camera, width, height):
        buffer = np.zeros((height, width), dtype=np.int32)
        buffer[:, 30:] = 1
        buffer[:2] = -1
        return buffer

    frozen = build_pixel_band(packet, views, raster_fn=synthetic_raster)
    reversed_views = build_pixel_band(packet, views[::-1], raster_fn=synthetic_raster)
    residual = residual_vector(dict(zip(ROLES, (first, second))), frozen)
    plus = residual_vector({role: np.full_like(reference, 110) for role in ROLES}, frozen)
    minus = residual_vector({role: np.full_like(reference, 90) for role in ROLES}, frozen)
    first_stop = 3 * frozen["metadata"]["views"][0]["selected_pixels"]
    outside_candidate = reference.copy()
    outside_candidate[0, 0] = [255, 0, 255]
    zero_views = [dict(row, current_rgb=reference) for row in views]
    zero = build_pixel_band(packet, zero_views, raster_fn=synthetic_raster)
    checks = dict(view_order_is_fixed=frozen["metadata"] == reversed_views["metadata"],
        spatial_rows_preserved=all(np.all(np.diff(frozen["arrays"][f"view{i}_rows"] * 40
            + frozen["arrays"][f"view{i}_columns"]) > 0) for i in range(2)),
        visible_same_side_only=all(np.all(frozen["arrays"][f"view{i}_columns"] < 30)
            and np.all(frozen["arrays"][f"view{i}_rows"] >= 2) for i in range(2)),
        signed_residual_has_both_signs=bool((residual > 0).any() and (residual < 0).any()),
        signed_residual_not_absolute=bool(np.array_equal(plus, -minus)),
        equal_view_normalization=bool(np.isclose(plus @ plus, (10 / 255) ** 2, rtol=1e-14, atol=0)),
        unequal_band_counts=frozen["metadata"]["views"][0]["selected_pixels"] != frozen["metadata"]["views"][1]["selected_pixels"],
        each_unequal_view_has_half_weight=bool(np.isclose(plus[:first_stop] @ plus[:first_stop], .5 * (10 / 255) ** 2,
            rtol=1e-14, atol=0) and np.isclose(plus[first_stop:] @ plus[first_stop:], .5 * (10 / 255) ** 2, rtol=1e-14, atol=0)),
        floor_and_other_side_are_not_seeds=all(row["seed_pixels"] == 1 for row in frozen["metadata"]["views"]),
        probe_pixels_do_not_reselect_rows=bool(not residual_vector({role: outside_candidate for role in ROLES}, frozen).any()),
        no_zero_residual_from_nonzero_RGB=bool(np.linalg.norm(residual) > 0),
        same_crop_size_both_views=len({row["crop"]["side"] for row in frozen["metadata"]["views"]}) == 1,
        array_rows_are_read_only=all(not value.flags.writeable for value in frozen["arrays"].values()),
        zero_seed_fallback_explicit=all(row["selection_mode"] == "empty_seed_visible_ROI_fallback" for row in zero["metadata"]["views"]),
        zero_current_residual_exact=bool(not residual_vector({role: reference for role in ROLES}, zero).any()))
    try:
        build_pixel_band(packet, views, raster_fn=lambda *args: np.full((32, 40), -1, dtype=np.int32))
    except ValueError as exc:
        checks["no_visible_ROI_fails_explicitly"] = str(exc).startswith("no_visible_same_side_ROI_")
    else:
        checks["no_visible_ROI_fails_explicitly"] = False
    return dict(status="pass" if all(checks.values()) else "fail", checks=checks,
                asset_inputs_opened=0, new_Blender_processes=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--synthetic-preflight", action="store_true", required=True)
    parser.parse_args()
    outcome = synthetic_preflight()
    print(json.dumps(outcome, ensure_ascii=False))
    if outcome["status"] != "pass":
        raise SystemExit(1)
