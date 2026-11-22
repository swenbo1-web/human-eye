"""Synthetic protocol fixture. This module never launches or represents Blender."""

import hashlib
import json
from pathlib import Path
import shutil
import struct
import zlib

import numpy as np


def write(path, value):
    Path(path).write_text(json.dumps(value, allow_nan=False, indent=2) + "\n", encoding="utf8")


def png(path, value=100):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff)
    data = b"\x89PNG\r\n\x1a\n"
    data += chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0))
    data += chunk(b"IDAT", zlib.compress((b"\x00" + bytes([value, 40, 50]) * 2) * 2))
    Path(path).write_bytes(data + chunk(b"IEND", b""))


def prepare_session(case, session):
    session.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(case / "input.npz", session / "input.npz")
    shutil.copyfile(case / "synthetic.blend", session / "before.blend")
    state = dict(version=0, current_npz="input.npz", initial_npz="input.npz", current_blend="before.blend",
                 operations=[], pending=None, fixture_scope="synthetic protocol only")
    write(session / "session.json", state)
    return dict(status="prepared_synthetic")


def load_state(session):
    return json.loads((session / "session.json").read_bytes())


def inspect(session, args):
    state = load_state(session)
    with np.load(session / state["current_npz"], allow_pickle=False) as data:
        public = dict(version=state["version"], vertex_count=len(data["source_ids"]), source_ids=data["I_ids"].tolist())
    return dict(public=public, fixture_scope="synthetic protocol only")


def preview(session, args):
    state = load_state(session)
    if args["expected_version"] != state["version"]:
        raise ValueError("stale_preview")
    value = 120 if args["payload_path"] else 100
    if args["payload_path"]:
        if hashlib.sha256(Path(args["payload_path"]).read_bytes()).hexdigest() != args["payload_sha256"]:
            raise ValueError("candidate_SHA_changed")
    rows = []
    for role in ("front", "angled"):
        path = Path(args["output_dir"]) / (role + ".png")
        png(path, value)
        rows.append(dict(path=str(path), role=role))
    return dict(images=rows, fixture_scope="synthetic PNG protocol only, zero Blender invocations")


def submit_edit(session, payload_path, expected_version, operation_id):
    state = load_state(session)
    sha = hashlib.sha256(Path(payload_path).read_bytes()).hexdigest()
    for operation in state["operations"]:
        if operation["operation_id"] == operation_id:
            if operation["payload_sha256"] != sha or operation["expected_version"] != expected_version:
                raise ValueError("operation_rebound")
            return dict(operation, idempotent_receipt=True)
    if expected_version != state["version"]:
        raise ValueError("stale_version")
    with np.load(session / state["current_npz"], allow_pickle=False) as packet:
        data = {key: packet[key] for key in packet.files}
    with np.load(payload_path, allow_pickle=False) as payload:
        ids = payload["source_ids"]
        mode = "displacements_world" if "displacements_world" in payload else "positions_world"
        positions = data["vertices_world"][ids] + payload[mode] if mode == "displacements_world" else payload[mode]
    if not np.isin(ids, data["I_ids"]).all() or np.max(np.linalg.norm(positions - data["vertices_world"][ids], axis=1)) > .1:
        raise ValueError("synthetic_edit_scope_or_budget_exceeded")
    data["vertices_world"][ids] = positions
    version = state["version"] + 1
    destination = session / ("saved_" + str(version) + ".npz")
    np.savez(destination, **data)
    blend = session / ("saved_" + str(version) + ".blend")
    blend.write_bytes(b"SYNTHETIC_PROTOCOL_FIXTURE_ONLY\n" + hashlib.sha256(destination.read_bytes()).digest())
    with np.load(destination, allow_pickle=False) as reopened:
        assert np.array_equal(reopened["vertices_world"], data["vertices_world"])
    operation = dict(version=version, status="saved_and_independently_read", independently_reopened=True,
                     operation_id=operation_id, payload_sha256=sha, expected_version=expected_version,
                     quality=dict(status="pass", checks=dict(synthetic_npz_reopened=True)))
    state.update(version=version, current_npz=destination.name, current_blend=blend.name)
    state["operations"].append(operation)
    write(session / "session.json", state)
    return operation


def save_readback(session):
    state = load_state(session)
    with np.load(session / state["current_npz"], allow_pickle=False) as packet:
        count = len(packet["vertices_world"])
    return dict(version=state["version"], status="pass", independently_reopened=True,
                quality=dict(status="pass", checks=dict(synthetic_npz_reopened=count == 6)),
                fixture_scope="synthetic NPZ reader, zero Blender invocations")


def m6_preview(session, args):
    state = load_state(session)
    if (session / "synthetic_fail_preview").exists():
        return dict(payload_path=None, observed_version=state["version"],
                    facts=dict(status="failed", reason="synthetic_surface_support_missing"))
    (session / "proposals").mkdir(exist_ok=True)
    path = session / "proposals" / "synthetic_candidate.npz"
    np.savez(path, source_ids=np.array([1], dtype=np.int64), displacements_world=np.array([[0., 0., .01]]))
    return dict(payload_path=str(path), observed_version=state["version"],
                facts=dict(fixture_scope="synthetic protocol only", outer_changed_vertices=0))
