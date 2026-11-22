"""Owned working paths, immutable identities and sequential process measurement."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "m6_local_reference_016"
TEN = HERE.parent / "m6_repair_consumption_010"
NINE = HERE.parent / "m6_render_transfer_009"
PRIVATE = HERE / "private"
SHARED = PRIVATE / "shared"
CYCLE = "M6-FACE-REFERENCE-017"
BASE = "e6657be8cc1b5be5558baed0121f2de0c402b15d"
PLANNING = "e3b4049aef5fd4bef7cee6b2ea8dacd4a8dea582"
CAMERA_KEYS = ("specification", "camera_matrix_world", "world_to_image_affine_2_by_3",
               "world_to_image_offset", "pixel_convention")
FIT_ROLES = ("view1", "view2")
BAND_ROLES = ("near_normal", "oblique")
ROLES = (*FIT_ROLES, "face_front")
READBACK_KEYS = ("source_ids", "matrix_world", "poly_offsets", "poly_vertices", "faces",
                 "triangle_polygon_ids", "vertices_world", "vertices_local")
PAYLOAD = "private/sessions/c06/payloads/p848f336f76734c9fa7f5fe2b80e5fc3f"

sys.path.insert(1, str(PRIOR))
from common import BLENDER, PYTHON, measure
from fast_png import read_png_rgb
from png_neutral import neutral_png
import numpy as np

import pixel_band
from correspondence import raster

pixel_band.HERE = HERE


def artifact(path):
    path = Path(path).resolve(strict=True)
    data = path.read_bytes()
    return dict(path=str(path), bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


def require(ref):
    path = Path(ref["path"]).resolve(strict=True)
    if not path.is_relative_to(HERE) or artifact(path) != ref:
        raise ValueError("workpiece_bytes_changed_or_outside_017")
    return path


def read(path):
    return json.loads(Path(path).read_bytes())


def fresh(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf8", newline="\n") as out:
        json.dump(obj, out, ensure_ascii=False, indent=2, allow_nan=False)
        out.write("\n")
    return artifact(path)


def arrays(path):
    with np.load(path, allow_pickle=False) as values:
        return {key: values[key] for key in values.files}


def save_arrays(path, **values):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as out:
        np.savez_compressed(out, **values)
    return artifact(path)


def exact(a, b):
    return a.shape == b.shape and a.dtype == b.dtype and a.tobytes() == b.tobytes()


def native_digest(array):
    array = np.ascontiguousarray(array)
    return hashlib.sha256(str(array.dtype).encode() + str(array.shape).encode() + array.tobytes()).hexdigest()


def run_process(command, log, timeout=240):
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("xb") as stream:
        start, epoch = time.perf_counter(), time.time()
        worker = subprocess.run(command, cwd=HERE, stdout=stream, stderr=subprocess.STDOUT,
                                timeout=timeout, check=False)
        wall = time.perf_counter() - start
    return dict(returncode=worker.returncode, start_epoch=epoch, launch_counter=start, wall_s=wall, log=artifact(log), command=command)


def run_blender(dispatch, initial, directory, job):
    directory.mkdir(parents=True, exist_ok=False)
    current = Path(initial["path"]).resolve(strict=True)
    if ((dispatch != "render" or not directory.is_relative_to(PRIVATE / "shared_display"))
            and not current.is_relative_to(HERE)):
        raise ValueError("generation_cannot_open_non_017_blend")
    if artifact(current) != initial:
        raise ValueError("wrong_renderer_input")
    receipt = directory / "receipt.json"
    bound = fresh(directory / "job.json", dict(job, dispatch=dispatch, object_name="surface",
        current_blend=initial["path"], source_original=initial["path"], expected_input_sha256=initial["sha256"],
        receipt_path=str(receipt)))
    process = run_process([str(BLENDER), "--factory-startup", "--disable-autoexec", "--background", "--threads", "1",
        str(current), "--python-exit-code", "23", "--python", str(HERE / "blender_runtime.py"),
        "--", "--job", bound["path"]], directory / "process.log")
    fresh(directory / "process.json", process)
    if process["returncode"] != 0 or not receipt.is_file():
        raise RuntimeError("native_job_failed_inspect_private_log")
    if artifact(current) != initial:
        raise ValueError("renderer_changed_source")
    return read(receipt), dict(job=bound, receipt=artifact(receipt), process=process)


def raw_pixels(ref):
    return read_png_rgb(require(ref).read_bytes())


def finish_images(rows, inputs, destination=None):
    verified, rgb = [], {}
    if len(rows) != len(inputs):
        raise ValueError("render_count_changed")
    if destination is not None:
        destination.mkdir(parents=True, exist_ok=False)
    for row, template in zip(rows, inputs, strict=True):
        camera = {key: row[key] for key in CAMERA_KEYS}
        role = template["role"]
        if camera["specification"]["name"] != role:
            raise ValueError("unexpected_saved_render_role")
        if "camera" in template and camera != template["camera"]:
            raise ValueError("prepared_fitting_camera_changed")
        raw = require(row["image"]).read_bytes()
        decoded = read_png_rgb(raw)
        w, h = camera["specification"]["resolution"]
        if decoded.shape != (h, w, 3):
            raise ValueError("unexpected_render_resolution")
        rgb[role] = decoded
        if destination is not None:
            clean = neutral_png(raw)
            if not exact(read_png_rgb(clean), decoded):
                raise ValueError("PNG_metadata_strip_changed_RGB")
            name = destination / (role + ".png")
            with name.open("xb") as stream:
                stream.write(clean)
            verified.append(dict(role=role, camera=camera, image=artifact(name)))
    return verified, rgb


def band_for(packet, shared):
    context = dict(packet, context_source_ids=packet["F_source_ids"])
    inputs = [dict(role=role, current_rgb=raw_pixels(before["image"]), reference_rgb=raw_pixels(ref["image"]),
        camera=before["camera"], current_identity=before["image"], reference_identity=ref["image"])
        for role, before, ref in zip(BAND_ROLES, shared["before"], shared["reference"], strict=True)]
    return pixel_band.build_pixel_band(context, inputs, raster_fn=raster)


def band_residual(rgb, band):
    return pixel_band.residual_vector({alias: rgb[role] for alias, role in zip(BAND_ROLES, FIT_ROLES, strict=True)}, band)


def scoped_generation(output):
    blocked = []
    legacy = (TEN, NINE, PRIOR / "private")

    def audit(event, args):
        if event != "open" or not isinstance(args[0], (str, bytes, Path)):
            return
        path = Path(os.fsdecode(args[0])).resolve()
        if (any(path.is_relative_to(base) for base in legacy)
                or path.is_relative_to(PRIVATE) and not
                (path.is_relative_to(SHARED) or path.is_relative_to(output))):
            blocked.append(path.name)
            raise PermissionError("candidate_access_limited_to_copied_public_inputs_and_own_outputs")

    sys.addaudithook(audit)
    return blocked
