"""Add a registered RGBA read to the existing bounded numeric worker."""
from __future__ import annotations

from hashlib import sha256
import importlib.util
import inspect
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "numeric.py"
OLD = HERE.parent / "m6_orbit_workflow_018/bridge_executor.py"
OLD_SHA = "45840de756dc24909eda45a7393bb4cddd5588b3bb87bc271aeec36633ae4401"


def load_prior():
    if sha256(OLD.read_bytes()).hexdigest() != OLD_SHA:
        raise ValueError("Pinned bounded Python worker changed")
    spec = importlib.util.spec_from_file_location("bounded_contour_worker_base", OLD)
    prior = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(prior)
    return prior


def update_once(source, a, b):
    if source.count(a) != 1:
        raise ValueError("Pinned worker extension anchor changed")
    return source.replace(a, b, 1)


def registered_rgba(raw):
    """Decode actual alpha on a validated 8-bit non-interlaced RGBA PNG."""
    from io import BytesIO
    import numpy as np
    from PIL.PngImagePlugin import PngImageFile

    if raw[:8] != b"\x89PNG\r\n\x1a\n" or len(raw) < 33 or raw[12:16] != b"IHDR" or raw[24:29] != bytes((8, 6, 0, 0, 0)):
        raise ValueError("registered_alpha_requires_RGBA_PNG")
    with PngImageFile(BytesIO(raw)) as image:
        if image.mode != "RGBA":
            raise ValueError("registered_alpha_requires_RGBA_PNG")
        return np.asarray(image).copy()


def worker():
    prior = load_prior()
    # Resolve Pillow's PNG decoder before the existing audit hook activates.
    from PIL import Image, PngImagePlugin  # noqa: F401

    source = inspect.getsource(prior.worker)
    source = update_once(source, "    def read_image_pixels(role):\n",
                         "    def read_image(role, mode):\n")
    source = update_once(source, "hit = role in image_cache", "hit = (role, mode) in image_cache")
    source = update_once(source, 'pixels = read_png_rgb(raw)',
                         'pixels = read_png_rgb(raw) if mode == "RGB" else registered_rgba(raw)')
    source = update_once(source, '(row["height"], row["width"], 3)',
                         '(row["height"], row["width"], 3 if mode == "RGB" else 4)')
    source = update_once(source, 'image_cache[role] = pixels', 'image_cache[(role, mode)] = pixels')
    source = update_once(source, 'pixels = image_cache[role]', 'pixels = image_cache[(role, mode)]')
    source = update_once(source, 'image_reads.append(dict(role=role, cache_hit=hit,',
                         'image_reads.append(dict(role=role, mode=mode, cache_hit=hit,')
    source = update_once(source, 'decoded_array_bytes=pixels.nbytes, wall_s=',
                         'decoded_array_bytes=pixels.nbytes, decoded_sha256=hashlib.sha256(pixels.tobytes()).hexdigest(), wall_s=')
    source = update_once(source,
                         'namespace.update(read_image_pixels=read_image_pixels, image_roles=tuple(image_rows),',
                         'namespace.update(read_image_pixels=lambda role: read_image(role, "RGB"),\n'
                         '        read_image_rgba=lambda role: read_image(role, "RGBA"), image_roles=tuple(image_rows),')
    source = update_once(source, 'def save_edit(source_ids, values, mode="positions_world"):\n',
                         'def save_edit(source_ids, values, mode="positions_world"):\n'
                         '        if payload["task"].get("contour_write_mode") != "edit":\n'
                         '            raise PermissionError("numeric_proposal_staging_is_disabled_in_read_only_mode")\n')
    marker = {"registered_rgba": registered_rgba}
    exec(compile(source, str(OLD) + ":013-extension", "exec"), prior.__dict__ | marker, marker)
    marker["worker"]()


def execute(code, snapshot, task, payload_folder, audit_path, python=None, timeout_s=45, output_chars=16000):
    prior = load_prior()
    mode = os.environ.get("HUMAN_EYE_CONTOUR013_OWNED_MODE")
    if mode not in ("read_only", "edit"):
        raise ValueError("Fixed owned numeric mode is required")
    prior.__file__ = str(SCRIPT)
    return prior.execute(code, snapshot, {**task, "contour_write_mode": mode}, payload_folder, audit_path,
                         python, timeout_s, output_chars)


if __name__ == "__main__":
    if sys.argv[1:] != ["--worker"]:
        raise SystemExit("use the bounded numeric worker protocol")
    worker()
