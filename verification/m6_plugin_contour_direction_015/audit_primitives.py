"""Common 015 engineering evidence checks, independent of the candidate broker."""
from __future__ import annotations

from base64 import b64decode
from collections import Counter
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent / "m6_plugin_local_recheck_014"
sys.path.insert(0, str(PREVIOUS))
from audit_originals import body, checked, instance, pin, read, wire, write_new
from audit_pixels import NativeSurface, PIXEL_TOL, SIDES, png_edge, rgba

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-CONTOUR-DIRECTION-015")
INT_RULE = "alpha >=128, outer transition, left inclusive and right exclusive"


def equality_pin(a, b):
    checked(a)
    checked(b)
    return all(a[key] == b[key] for key in ("sha256", "bytes"))


def independent_surface(material, input_pin, camera, current_render=None):
    native = NativeSurface(material["geometry"], material["source_metadata"])
    result = read(checked(material["current_reopen"]))
    arguments = result["argv"]
    assert result["wait_finished"] and result["returncode"] == 0
    assert ("-b" in arguments or "--background" in arguments) and "reopen" in arguments
    source = Path(read(checked(material["source_metadata"]))["file"]).resolve(strict=True)
    assert any(Path(item) == source for item in arguments[1:])
    assert equality_pin(pin(source), input_pin) and equality_pin(material["original_asset"], input_pin)
    builder = Path(material["current_reopen"]["path"]).parent.parent / "build/RESULT.json"
    assert result["pid"] != read(builder)["pid"]
    assert native.camera == camera
    checked(input_pin)
    if current_render:
        actual = rgba(checked(current_render))
        assert actual.shape == (native.height, native.width, 4)
        transferred = material["current_frame_transfer"]
        assert np.array_equal(actual, rgba(checked(transferred["source"])))
        assert sha256(actual.tobytes()).hexdigest() == transferred["rgba_sha256"]
    return native, result["pid"]


def alpha_digest(image):
    return sha256(np.ascontiguousarray(image[..., 3] >= 128).tobytes()).hexdigest()


def observed_call(owner, stage):
    receipt_path = checked(stage["reply"])
    where = receipt_path.parent
    assert where.parent == owner / "business"
    request_path = where / "MCP_REQUEST.json"
    req = read(request_path)
    res, packet = wire(owner, req)
    public = body(res)
    meta = read(receipt_path)
    assert meta["result"] == public and meta["request_id"] == req["id"] and meta["is_error"] == res["isError"]
    client = read(checked(stage["app"]))
    assert client["business_index"] == int(where.name)
    assert client["arguments"] == req["params"]["arguments"] and client["name"] == req["params"]["name"]
    assert client["reply"] == res, "client did not receive the exact native reply"
    assert packet["native_reply_ns"] <= client["end_ns"]
    assert client["begin_ns"] <= packet["native_received_ns"] <= packet["native_reply_ns"] <= client["end_ns"]
    text = next(item["text"] for item in res["content"] if item["type"] == "text")
    images = [b64decode(item["data"], validate=True) for item in res["content"] if item["type"] == "image"]
    actual = {**packet, "result_meta": stage["reply"], "request": pin(request_path), "app": stage["app"],
              "label": stage["label"], "arguments": req["params"]["arguments"],
              "tool": req["params"]["name"], "error": res["isError"], "text_bytes": len(text.encode("utf8")),
              "pngs": [{"bytes": len(image), "sha256": sha256(image).hexdigest()} for image in images],
              "client_ns": client["end_ns"]-client["begin_ns"]}
    return public, images, actual


def normalise_session(value):
    """Strip dynamically bound receipt identifiers only, keeping all numeric evidence."""
    if isinstance(value, list):
        return [normalise_session(item) for item in value]
    if not isinstance(value, dict):
        return value
    private_keys = {"source_uid", "scene_version", "evidence_ref", "native_command_ns"}
    return {key: normalise_session(item) for key, item in value.items() if key not in private_keys}


def signed_relation(delta_x_px, side):
    assert side in SIDES and np.isfinite(delta_x_px) and delta_x_px
    current = "image_right" if delta_x_px > 0 else "image_left"
    adjustment = "image_left" if delta_x_px > 0 else "image_right"
    edge = "outward" if current == side else "inward"
    return current, adjustment, edge


def insist_png_window(raw, source, given_window):
    x0, y0, x1, y1 = given_window
    assert 0 <= x0 < x1 <= source.shape[1] and 0 <= y0 < y1 <= source.shape[0]
    frame = rgba(BytesIO(raw))
    assert np.array_equal(frame, source[y0:y1, x0:x1])
    return int(frame.size)


def check_inputs(leaf, owned, surface, fixture, public_camera):
    assert checked(leaf["owned"]).is_file()
    assert equality_pin(leaf["owned"], fixture["blend"])
    assert public_camera == surface.camera
    reference_source = pin(owned / "images/reference.png")
    assert equality_pin(reference_source, fixture["reference"])
    report = read(owned / "NATIVE_SCOPE.json")
    assert report["mode"] == "read_only" and equality_pin(report["input_blend"], leaf["owned"])
    assert leaf["guard"]["mode"] == "read_only"
    assert leaf["guard"]["actual"] == {"pid": leaf["owner_pid"], "auto": False, "save_version": 0}
    assert leaf["model_submissions"] == 0 and not leaf["unexpected_blends"]
    assert leaf["app_close"]["exit_code"] == 0 and not leaf["app_close"]["pids"] and leaf["app_close"]["readers_joined"]
    assert leaf["gui_close"]["process_reaped"] and not leaf["gui_close"]["released_port"]["any_listener"]
    assert leaf["gui_close"]["source_unchanged"] and leaf["gui_close"]["owned_copy_unchanged"]
    audit_files = [p for p in owned.rglob("*.blend")]
    assert not audit_files and not (owned / "COMMITTED.json").exists() and not (owned / "DELIVERY.json").exists()
    assert not list(owned.glob("business/*/contour/PROPOSAL.json"))
    return reference_source


def native_clock(owner, live_pid, reference, source):
    operations, known = [], set()
    for path in sorted(owner.glob("business/*/*/CLOCK.json")):
        stage = path.parent.name
        note = read(path)
        assert note["end_ns"] >= note["start_ns"]
        assert note["received_status"] == "success"
        jobs = [path.with_name(name).stat().st_size for name in ("NATIVE_TX.bin","NATIVE_RX.bin")]
        assert jobs == [note["tx_bytes"], note["rx_bytes"]]
        response_path = path.with_name("BLENDER_RESULT.json")
        response = read(response_path)
        assert response["owned_blender_pid"] == live_pid
        if stage == "contour":
            assert response["source_sha256"] == source.digest and response["mesh"] == source.body
            assert response["reference_alpha_sha256"] == alpha_digest(rgba(checked(reference)))
            assert response["metrics"]["view"]["camera_world"] == source.camera["matrix_world"]
        if "native_command_ns" in response:
            assert 0 <= response["native_command_ns"] <= note["end_ns"] - note["start_ns"]
        operations.append({"action": stage, "clock": pin(path), "result": pin(response_path),
                           "wall_ns": note["end_ns"] - note["start_ns"], "native_ns": response.get("native_command_ns"),
                           "tx_bytes": note["tx_bytes"], "rx_bytes": note["rx_bytes"]})
        known.add(stage)
    assert not known.intersection({"edit", "preserve", "author_save", "local_recheck"})
    return {"operations": operations, "calls": len(operations), "counts": dict(Counter(x["action"] for x in operations)),
            "live_TCP_ms": sum(x["wall_ns"] for x in operations) / 1e6,
            "live_TCP_tx_bytes": sum(x["tx_bytes"] for x in operations),
            "live_TCP_rx_bytes": sum(x["rx_bytes"] for x in operations)}


def native_observation_base(response):
    """Retain native geometry/counts while ignoring CPU, path and ephemeral identity."""
    metrics = response["metrics"]
    values = {key: response.get(key) for key in (
        "status", "reason", "reference_alpha_sha256", "top_candidates", "mesh", "source_sha256",
        "focus", "contact_summary", "full_endpoint_geometry", "selected_endpoint_geometry"
    )}
    return {"values": values, "metrics": {key: value for key, value in metrics.items() if not key.endswith("_ns")}}


def outline_at(surface, side, row, current_frame, reference_frame):
    assert side in SIDES and 0 <= row < surface.height
    accuracy_x = surface.extent(row+.5, side)
    reference_x = png_edge(reference_frame, side, row, 0, surface.width)
    current_png_x = png_edge(current_frame, side, row, 0, surface.width)
    assert reference_x is not None and current_png_x is not None
    return accuracy_x, current_png_x, reference_x


def verify_witness(surface, witness, row, side):
    # 014 checks projected coordinates, barycentric shape, native polygon-loop membership,
    # first subject intersection and reconstruction against the saved geometry.
    return surface.witness({"row": row, "witness": witness}, side, exact_inset=False)
