"""Publish independent colour images, and recover only the reviewed save's files."""
from hashlib import sha256
import json
import os
from pathlib import Path
from time import perf_counter_ns
from urllib.parse import quote

from .local_refine_appearance_config import PHOTO_ROLES, PHOTO_VIEWS, SHA


def _require(ok):
    if not ok:
        raise ValueError("local_refine_colour_publication_unverified")


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def registration(spec):
    return _digest([spec[key] for key in ("session_id", "expected_input_sha256", "skin_appearance", "visual")])


def group(spec, kind, identity, preview=None):
    _require(SHA.fullmatch(identity))
    return _digest([registration(spec), kind, identity, preview])


def _stamp(stat):
    _require(stat.st_nlink == 1 and stat.st_ino and 0 < stat.st_size <= 4 * 1024 * 1024)
    return [stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns]


def _check(path, digest):
    _require(path.resolve(strict=True) == path and path.is_file())
    with path.open("rb") as stream:
        original = _stamp(os.fstat(stream.fileno()))
        content = stream.read(original[2] + 1)
        _require(len(content) == original[2] and sha256(content).hexdigest() == digest
                 and _stamp(path.stat()) == original)
    return original


def _image(root, key, role, digest, data=None):
    """Exclusive creation. Missing partners, aliases and replaced files never become a cache hit."""
    _require(SHA.fullmatch(key) and role.isascii() and role.replace("_", "").isalnum())
    folder = root / key
    _require(root.resolve(strict=True) == root)
    if data is not None:
        folder.mkdir(exist_ok=True)
    _require(folder.resolve(strict=True) == folder)
    path = folder / (role.replace("_", "-") + ".png")
    record = path.with_suffix(".json")
    created = False
    if data is not None and not os.path.lexists(record) and not os.path.lexists(path):
        _require(sha256(data).hexdigest() == digest)
        # Never open an existing file for write. An interrupted pair stays untrusted.
        with path.open("xb") as target:
            target.write(data)
            target.flush()
            os.fsync(target.fileno())
        stamp = _check(path, digest)
        with record.open("x", encoding="utf8") as receipt:
            json.dump([key, role, digest, stamp], receipt)
        created = True
    _require(record.resolve(strict=True) == record and record.is_file()
             and record.stat().st_nlink == 1 and record.stat().st_size <= 1024)
    with record.open("rb") as f:
        _require(json.loads(f.read(1025)) == [key, role, digest, _check(path, digest)])
    return path, created


def publish(root, key, row, data):
    role = row["role"]
    path, created = _image(root, key, role, row["sha256"], data)
    label = role.replace("_", " ")
    return {**{k: row[k] for k in ("role", "state", "sha256", "width", "height", "bytes")},
            "path": path.as_posix(), "markdown_link": f"[{label}]({quote(path.as_posix(), safe='/:')})",
            "publication": "written" if created else "reused"}


def originals(root, spec, baseline):
    key = group(spec, "registered", baseline)
    result = {}
    for role in PHOTO_VIEWS:
        pin = spec["skin_appearance"]["photos"][role]["file"]
        path, _ = _image(root, key, role, pin["sha256"])
        result["registered_" + role] = path.as_posix()
    return result


def decision(root, spec, preview, identity, hashes):
    key = group(spec, "review", identity, preview)
    return [_image(root, key, name, digest)[0] for name, digest in zip(PHOTO_ROLES, hashes, strict=True)]


def package(root, spec, proof, actual=None):
    """Never republish missing user files on a save/verify retry."""
    start = perf_counter_ns()
    failure = "independent_blender_verification_required"
    try:
        _require(proof.get("verified") is True and proof["saved"] and proof["saved_file_unchanged"])
        failure = "operation_or_photo_registration_mismatch"
        saved = proof["save_receipt"]
        _require(saved["operation_id"] == spec["operation_id"] and (actual is None or actual == saved))
        for name in ("review_ref", "preview_ref"):
            _require(saved[name] == spec.get(name, saved[name]))
        binding = saved["colour_photos"]
        _require(binding["registration"] == registration(spec))
        failure = "registered_originals_missing_replaced_or_shared"
        links = originals(root, spec, binding["baseline"])
        failure = "review_images_missing_replaced_or_shared"
        files = decision(root, spec, saved["preview_ref"], binding["active"], binding["review_sha256"])
        links.update(repaired_front=files[1].as_posix(), repaired_oblique=files[3].as_posix())
        failure = "editable_file_identity_unverified"
        path = Path(saved["path"])
        _require(path == Path(spec["output_root"]) / ("lift-" + spec["operation_id"] + ".blend")
                 and path.resolve(strict=True) == path and path.stat().st_nlink == 1
                 and saved["saved_sha256"] == proof["saved_file"]["sha256"]
                 and path.stat().st_mtime_ns == proof["saved_file"]["mtime_ns"])
        links["editable_blend"] = path.as_posix()
        return {"status": "complete", "links": links,
                "use": "Give the user all five paths. Only registered_front and registered_oblique are original files.",
                "checked_ns": perf_counter_ns() - start}
    except (ValueError, OSError, KeyError, TypeError, RuntimeError):
        return {"status": "incomplete", "links": {}, "reason": failure, "checked_ns": perf_counter_ns() - start}
