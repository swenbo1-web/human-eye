"""Open only the genuine publication paths named in the actual 056 final."""
from __future__ import annotations

from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
from time import perf_counter_ns
from urllib.parse import unquote

from freeze056 import HERE, ROLES, pin, write
from audit054_blind import require
from audit055_images import png


INLINE = re.compile(r"(?<!!)\[([^\]\n]*)\]\(\s*(?:<([^>\n]+)>|([^\s)]+))(?:\s+[^)]+)?\)")
INLINE_IMAGE = re.compile(r"!\[([^\]\n]*)\]\(\s*(?:<([^>\n]+)>|([^\s)]+))(?:\s+[^)]+)?\)")
DEFINITION = re.compile(r"(?m)^\s*\[([^\]\n]+)\]:\s*(?:<([^>\n]+)>|([^\s]+))(?:\s+[^\n]*)?$")
REF = re.compile(r"!?\[([^\]\n]+)\]\[([^\]\n]*)\]")


def final_targets(text):
    """Recognize link syntax rendered by the normal app; bare local paths don't count."""
    if text is None:
        return []
    candidates = [
        {"label": match.group(1), "target": match.group(2) or match.group(3), "offset": match.start(),
         "spelling": match.group(0), "kind": kind, "angle_delimited": match.group(2) is not None}
        for kind, pattern in (("markdown_link", INLINE), ("markdown_image", INLINE_IMAGE))
        for match in pattern.finditer(text)
    ]
    defs = {" ".join(row.group(1).casefold().split()): (row.group(2) or row.group(3), row.group(2) is not None)
            for row in DEFINITION.finditer(text)}
    for match in REF.finditer(text):
        normal = " ".join((match.group(2) or match.group(1)).casefold().split())
        if normal in defs:
            target, angle = defs[normal]
            candidates.append({"label": match.group(1), "target": target, "offset": match.start(),
                               "spelling": match.group(0), "kind": "markdown_reference", "angle_delimited": angle})
    return sorted(candidates, key=lambda item: item["offset"])


def local_spelling(text):
    """Only actual local drive paths are eligible for ordinary-user verification."""
    token = unquote(text)
    if re.match(r"^/[A-Za-z]:[/\\]", token):
        token = token[1:]
    if not re.match(r"^[A-Za-z]:[/\\]", token) or any(char in token for char in "\0\r\n?#"):
        return None
    path = Path(token)
    return path if path.is_absolute() else None


def open_exact(target, manifest, authorized, *, closed_ns, fresh_receipt_dir):
    """Native file read after teardown, constrained to observed published bindings."""
    stated = local_spelling(target)
    if stated is None or stated != Path(manifest["path"]) or not stated.is_file():
        return {"status": "missing_or_unsupported_local_target", "target": target}
    actual = stated.resolve(strict=True)
    archive = authorized.resolve(strict=True)
    promised = Path(manifest["path"]).resolve(strict=True)
    if not actual.is_relative_to(archive) or actual != promised or stated.is_symlink():
        return {"status": "wrong_or_unapproved_target", "target": target}
    before = perf_counter_ns()
    require(before >= closed_ns, "reopen occurred before all scoped owners closed")
    request = fresh_receipt_dir / f"{manifest['role']}_REQUEST.json"
    receipt = fresh_receipt_dir / f"{manifest['role']}_OPEN.json"
    fresh_receipt_dir.mkdir(exist_ok=True, parents=True)
    width, height = ROLES[manifest["role"]]
    write(request, {"path": str(actual), "sha256": manifest["sha256"], "bytes": manifest["bytes"], "width": width,
                    "height": height, "reader": pin(HERE / "Open-Png056.ps1")})
    process = subprocess.run(["pwsh.exe", "-NoProfile", "-NonInteractive", "-File", str(HERE / "Open-Png056.ps1"),
                              "-Path", str(actual)], check=True, capture_output=True, timeout=30,
                             creationflags=subprocess.CREATE_NO_WINDOW)
    identity = json.loads(process.stdout)
    decoded = perf_counter_ns()
    require(identity["sha256"] == manifest["sha256"] and identity["bytes"] == manifest["bytes"]
            and (identity["width"], identity["height"]) == (width, height) and identity["pixel_format"] == "Rgb24"
            and identity["rgb_sha256"] == manifest["decoded_rgb_sha256"] and identity["administrator_token"] is False,
            "ordinary-user opening differs from authenticated original pixels or opened with elevated privilege")
    sid_hash = sha256(identity.pop("windows_sid").encode()).hexdigest()
    write(receipt, {"actual_win_native_decoding": identity, "ordinary_user_sid_sha256": sid_hash,
                    "opened_ended_ns": decoded, "terminal": process.returncode})
    return {"status": "opened_exact_png", "original_link_target": target, "opened": pin(actual), "pixels": identity,
            "same_user_sid_sha256": sid_hash, "fresh_process": identity["process_id"], "open_receipt": pin(receipt),
            "opening_clock": {"start_ns": before, "native_open_and_decode_ns": identity["open_and_decode_ns"], "closed_ns": decoded},
            "known_owned_close_ns": closed_ns, "desktop_preview_seen": None, "personally_clicked": None}


def offered_png(block, claimed):
    require(block.get("type") == "image" and block.get("mimeType") == "image/png", "publication not sourced from original PNG block")
    data = b64decode(block["data"], validate=True)
    info = png(data)
    require(sha256(data).hexdigest() == claimed["sha256"] and info["bytes"] == claimed["bytes"],
            "publication's origin differs from genuine payload")
    return info
