"""Local Python adapter for trusted paired Blender gallery registrations.

This is intentionally not a JSON-RPC file reader. The owner supplies the
registration's exact byte pin, the separately known pair hash and the intent.
The registered PNGs are source evidence, never new pose-history credentials.
"""
from hashlib import sha256
from io import BytesIO
import json
import re
from pathlib import Path
from zipfile import BadZipFile, ZipFile

import numpy as np
from PIL import Image

from ._strip_geometry import Unproved, require
from .reference_strip import LIMITS, SIDES, VIEWS, _measure
from .surface_reference import ReferenceIntent

BAD = "registration_mismatch"
UNSUPPORTED = "unsupported_view"
ARRAYS = {"world", "triangles", "polygons", "triangle_loops", "material_slots"}


def _read(pin, limit=262144):
    require(set(pin) == {"path", "bytes", "sha256"} and type(pin["bytes"]) is int
            and 0 < pin["bytes"] <= limit, BAD)
    path = Path(pin["path"])
    require(path.is_absolute() and path.is_file() and path.stat().st_size == pin["bytes"], BAD)
    with path.open("rb") as file:
        data = file.read(pin["bytes"]+1)
    require(len(data) == pin["bytes"] and sha256(data).hexdigest() == pin["sha256"], BAD)
    return data


def _copied(owner, copy, limit):
    require(copy == dict(owner, path=copy["path"]), BAD)
    return _read(copy, limit)


def _load_mesh(raw, capture):
    with ZipFile(BytesIO(raw)) as archive:
        keys = archive.namelist()
        require(len(keys) == len(ARRAYS) and set(keys) == {s+".npy" for s in ARRAYS}, BAD)
        require(sum(i.file_size for i in archive.infolist()) <= 4_000_000, "budget_exceeded")
        arrays = {}
        for k in sorted(ARRAYS):
            record = capture["arrays"][k]
            shape = tuple(record["shape"])
            expected = "<f8" if k=="world" else "<i4"
            bound = LIMITS[0] if k == "world" else LIMITS[1]
            require(record["dtype"] == expected and 1 <= shape[0] <= bound,
                    "budget_exceeded")
            width = (3,) if k in ("world","triangles","triangle_loops") else ()
            require(shape == (shape[0], *width), BAD)
            # Only NPY 1.0 owned finite numeric arrays. Check size/shape before allocating.
            stream = BytesIO(archive.read(k+".npy"))
            require(np.lib.format.read_magic(stream) == (1,0), BAD)
            dims, fortran, dtype = np.lib.format.read_array_header_1_0(stream)
            require(dims == shape and not fortran and dtype.str == expected, BAD)
            body = stream.read()
            require(sha256(body).hexdigest() == record["sha256"], BAD)
            arrays[k] = np.frombuffer(body, dtype).reshape(shape)
    world, faces = arrays["world"], arrays["triangles"]
    require(np.isfinite(world).all() and np.max(np.abs(world)) < 10000, BAD)
    require(len(world) >= 3 and faces.min() >= 0 and faces.max() < len(world), BAD)
    require(all(len(arrays[k]) == len(faces) for k in ARRAYS-{"world"}), BAD)
    require(all(np.min(arrays[k]) >= 0 for k in ARRAYS-{"world"}), BAD)
    require(np.max(arrays["material_slots"]) < len(capture["materials"]), BAD)
    # A source token is meaningful only on a nonduplicated ordered surface.
    canonical = np.sort(faces, axis=1)
    require(np.all(canonical[:, 1:] > canonical[:, :-1]) and
            len(np.unique(canonical, axis=0)) == len(faces), "topology_mismatch")
    return arrays


def _camera(view, copy, capture):
    raw = _copied(view["file"], copy, 16_777_216)
    width, height = view["full_resolution"]
    require(width == height and 2 <= width <= 4096 and view["crop"] is None and
            view["coordinates"] == "top-left continuous pixel coordinates; x right, y down" and
            re.fullmatch("reference-image:[0-9a-f]{64}", view["image_ref"]), UNSUPPORTED)
    with Image.open(BytesIO(raw)) as image:
        require(image.format == "PNG" and image.size == (width,height) and
                image.mode in ("RGB","RGBA"), BAD)
        if image.mode == "RGBA":
            require(image.getchannel("A").getextrema() == (255,255), UNSUPPORTED)
        image.load()
    found = [cam for cam in capture["cameras"] if cam["world_camera"] == view["world_camera"]
             and cam["scale"] == view["scale"]]
    require(len(found) == 1 and capture["resolution"] == [width,height], BAD)
    camera, = found
    transform = np.asarray(camera["world_camera"], dtype=float)
    require(transform.shape == (4,4) and np.isfinite(transform).all()
            and np.array_equal(transform[3], [0,0,0,1]), UNSUPPORTED)
    rot = transform[:3,:3]
    require(np.max(abs(rot.T @ rot - np.eye(3))) < 1e-6 and np.linalg.det(rot) > 0
            and camera["projection"] == "ORTHO" and camera["shift"] == [0,0]
            and not camera["dof"] and 0 < camera["scale"] < 1000
            and 0 < camera["clip"][0] < camera["clip"][1] < 1e6, UNSUPPORTED)
    return camera


def _load_side(source, files, capture, closed):
    require(capture["schema"] == "m4.reference_capture.v1" and
            capture["source"] == files["source"] and capture["native"] == files["native"]
            and capture["pid"] == closed["pid"] and capture["binary"] == closed["binary"]
            and not capture["original_changed"] and capture["writes"] == 0
            and capture["geometry_edit_authorized"] is False, BAD)
    require(capture["matches"] == dict.fromkeys(ARRAYS, True), BAD)
    _copied(source["source"], files["source"], 64_000_000)
    for key in ("object_name","frame","units_m","rendered_meshes"):
        require(source[key] == capture[key], BAD)
    require(source["units_m"] == 1 and capture["active_meshes"] == source["rendered_meshes"]
            == [source["object_name"]] and capture["view_layers"] == [capture["active_layer"]]
            and capture["engine"] == "BLENDER_WORKBENCH" and capture["aspect"] == [1,1]
            and capture["percentage"] == 100, UNSUPPORTED)
    require(not any(capture[k] for k in ("unexpected","excluded","instances","modifiers",
                "animated","override","cropped","xray","backface","sequencer","compositor",
                "film_transparent")), UNSUPPORTED)
    require(source["skin_material_slots"] and all(type(i) is int and 0 <= i < len(capture["materials"])
            for i in source["skin_material_slots"]), BAD)
    require(all(m["rgba"][3] == 1 and not m["cull"] for m in capture["materials"]), UNSUPPORTED)
    array = _copied(source["native"], files["native"], 8_000_000)
    mesh = _load_mesh(array, capture)
    views = {k:_camera(source["views"][k], files["views"][k], capture) for k in VIEWS}
    cols = [np.asarray(views[k]["world_camera"])[:3,2] for k in VIEWS]
    require(np.linalg.norm(np.cross(*cols)) > 1e-6, UNSUPPORTED)
    # Depth and physical plane distances below use the exact front frame.
    front = np.asarray(views["front"]["world_camera"])[:3,:3]
    require(np.array_equal(abs(front).sum(axis=0), [1,1,1]) and
            np.array_equal(front.T @ front, np.eye(3)), UNSUPPORTED)
    return mesh, views


def _registered_pair(registration, pair_sha256, intent):
    """Resolve the same two pinned captures for strip and grid observations."""
    require(type(intent) is ReferenceIntent and intent.correspondence == "same_index_from_owned_copy"
            and intent.provenance == pair_sha256, BAD)
    meta = json.loads(_read(registration))
    require(meta["schema"] == "m4.reference_registration.v1" and set(meta["capture"]) == set(SIDES), BAD)
    info = json.loads(_read(meta["input"]))
    require(info["case"] == meta["case"] and info["pair"]["sha256"] == pair_sha256, BAD)
    owner = json.loads(_read(info["pair"]))["cases"]["registered"]["sources"]
    sources = info["sources"]
    require(set(sources) == set(owner) == set(SIDES), BAD)
    closed = json.loads(_read(meta["closed"]))
    require(closed["returncode"] == 0 and b"Blender quit" in _read(closed["log"], 4194304), BAD)
    meshes, cameras, receipts = {}, {}, {}
    for side in SIDES:
        source = sources[side]
        require(source["object_name"] == intent.semantic_target and
                all(re.fullmatch("[0-9a-f]{64}", source[key]) for key in
                    ("geometry_sha256","appearance_sha256")), BAD)
        require(all(source[k] == owner[side][k] for k in source if k != "views")
                and source["views"] == {k:owner[side]["views"][k] for k in VIEWS}, BAD)
        record = receipts[side] = json.loads(_read(meta["capture"][side]))
        meshes[side], cameras[side] = _load_side(source, info["files"][side], record, closed)
    a, b = SIDES
    require(all(receipts[a][k] == receipts[b][k] for k in ("object_matrix","edges")), "topology_mismatch")
    require(sources[a]["skin_material_slots"] == sources[b]["skin_material_slots"] and
            receipts[a]["materials"] == receipts[b]["materials"], "material_mismatch")
    require(sources[a]["frame"] == sources[b]["frame"], BAD)
    require(cameras[a]["front"]["world_camera"] == cameras[b]["front"]["world_camera"]
            and cameras[a]["front"]["scale"] == cameras[b]["front"]["scale"]
            and sources[a]["views"]["front"]["full_resolution"]
            == sources[b]["views"]["front"]["full_resolution"], "projection_mismatch")
    return meta, info, meshes, sources, cameras


def _observe(registration, pair_sha256, intent, request, deadline):
    meta, info, meshes, sources, cameras = _registered_pair(registration, pair_sha256, intent)
    anchor, segments, work = _measure(meshes, sources, cameras, request, deadline=deadline)
    return dict(schema="m4.reference_strip.v1", case=meta["case"], request=request,
                sources=sources, anchor=anchor, segments=segments,
                evidence=dict(pair=info["pair"], registration=registration, capture=meta["capture"]),
                work=work, read_only=True, geometry_edit_authorized=False, writes=0)


def observe_registered(registration, *, pair_sha256, intent, request, deadline=None):
    """Observe a pinned operator-owned pair. Deadline is absolute perf_counter seconds.

    Reject untrusted input before publishing geometry. Once bound, an incomplete
    optical proof produces an unknown segment with no usable displacement bound.
    """
    try:
        return _observe(registration, pair_sha256, intent, request, deadline)
    except Unproved:
        raise
    except (OSError, BadZipFile, EOFError, KeyError, IndexError, TypeError,
            ValueError, OverflowError, AttributeError) as exc:
        raise Unproved(BAD) from exc
