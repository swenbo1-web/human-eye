"""One additive read-only eye observation over the same private ordinary Blender."""
from __future__ import annotations

import argparse
from base64 import b64encode
from hashlib import sha256
import json
import os
from pathlib import Path
import socket
import sys
from time import perf_counter_ns

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
TOOL = "observe_eye_region"
MODES = ("material", "compare_geometry", "layers")
SPEC = {
    "name": TOOL,
    "description": "Read fixed-scale views of the marked target eye and the other eye on the current character. "
    "Default: original material, locator, frontal and matched oblique eye views. "
    "compare_geometry adds neutral geometry with automatic display normals. "
    "layers separates the principal connected surface from verified nearer disconnected geometry, when present. "
    "After an edit, leave Blender Edit Mode to inspect the updated surface. Observation only.",
    "inputSchema": {"type": "object", "properties": {"mode": {"type": "string", "enum": list(MODES)}},
                    "additionalProperties": False},
}


def pack(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")


def save(path, data):
    with path.open("xb") as stream:
        stream.write(pack(data))


def read(path):
    return json.loads(path.read_bytes())


def image_digest(path):
    raw = path.read_bytes()
    return {"path": str(path), "sha256": sha256(raw).hexdigest(), "bytes": len(raw)}


def sock(config, job):
    code = f"import runpy\nrunpy.run_path({str(HERE / 'native016.py')!r}, init_globals={{'REQUEST': {str(job)!r}}})"
    request = pack({"type": "execute_code", "params": {"code": code}})
    begin = perf_counter_ns()
    data = bytearray()
    response = None
    sent = job.parent / "NATIVE_TX.bin"
    sent.write_bytes(request)
    end = begin + 90_000_000_000
    try:
        with socket.create_connection((config["host"], config["port"]), timeout=2) as conn:
            conn.sendall(request)
            while response is None:
                budget = (end - perf_counter_ns()) / 1e9
                if budget <= 0:
                    raise TimeoutError("private_blender_observation_timeout")
                conn.settimeout(budget)
                block = conn.recv(65536)
                if not block:
                    raise EOFError("private_blender_return_missing")
                data.extend(block)
                if len(data) > 1_000_000:
                    raise ValueError("private_blender_return_size_limit")
                try:
                    response = json.loads(data)
                except (json.JSONDecodeError, UnicodeDecodeError):
                    continue
    finally:
        (job.parent / "NATIVE_RX.bin").write_bytes(data)
        save(job.parent / "NATIVE_CLOCK.json", {"begin_ns": begin, "end_ns": perf_counter_ns(),
            "request_bytes": len(request), "reply_bytes": len(data)})
    if response.get("status") != "success":
        raise RuntimeError("private_native_observer_failed")
    result = read(job.parent / "NATIVE_OBSERVED.json")
    if result["pid"] != config["blender_pid"]:
        raise RuntimeError("current_private_blender_process_changed")
    return result


def crop(path, center):
    width, height = 204, 180
    with Image.open(path) as frame:
        x = max(0, min(frame.width - width, round(center[0]) - width // 2))
        y = max(0, min(frame.height - height, round(center[1] + 16) - height // 2))
        window = [x, y, x+width, y+height]
        return frame.convert("RGB").crop(window), window


def font(size):
    path = Path("C:/Windows/Fonts/segoeui.ttf")
    return ImageFont.truetype(str(path), size) if path.is_file() else ImageFont.load_default()


def assemble(folder, native):
    begin = perf_counter_ns()
    panels = {}
    for row in native["frames"]:
        panels.setdefault(row["panel"], {})[row["view"]] = row
    first = next(iter(panels.values()))["front"]
    with Image.open(folder / first["file"]) as original:
        locator = original.convert("RGB").resize((244, 244), Image.Resampling.LANCZOS)
    locator_draw = ImageDraw.Draw(locator)
    for role, color in (("target", "#ffc360"), ("reference", "#80d5ff")):
        x, y = (c * 244 / 720 for c in first["eyes"][role])
        locator_draw.rectangle((x-17, y-9, x+17, y+23), outline=color, width=2)
    cols = [("front", "target"), ("front", "reference"), ("target_angle", "target"), ("reference_angle", "reference")]
    board = Image.new("RGB", (1114, max(318, 22 + 234*len(panels))), (24, 28, 35))
    draw = ImageDraw.Draw(board)
    board.paste(locator, (10, 37))
    draw.text((11, 9), "Front locator", font=font(18), fill="white")
    draw.text((11, 289), "Orange: target  |  Blue: reference", font=font(13), fill="white")
    crops = []
    for i, (label, frames) in enumerate(panels.items()):
        y = 9 + 234*i
        for col, ((view, eye), caption) in enumerate(zip(cols, (
                "Target · front", "Reference · front", "Target · oblique", "Reference · oblique"), strict=True)):
            x = 274 + 209*col
            row = frames[view]
            thumb, window = crop(folder / row["file"], row["eyes"][eye])
            board.paste(thumb, (x, y+42))
            draw.text((x, y), caption, font=font(15), fill="white")
            label_text = {"material": "Original material", "solid": "Neutral geometry",
                          "principal": "Principal connected surface", "foreground": "Nearer disconnected geometry"}[label]
            draw.text((x, y+20), label_text, font=font(12), fill="#d0d8e8")
            crops.append({"panel": label, "eye": eye, "view": view, "full_frame": row["file"],
                          "window_px": window, "full_image": image_digest(folder / row["file"])})
    path = folder / "EYE_SHEET.png"
    board.save(path, format="PNG", compress_level=3)
    save(folder / "ENCODE.json", {"image": image_digest(path), "crops": crops,
                                 "wall_ns": perf_counter_ns() - begin})
    return path


def call(config, method, params, folder):
    if method != TOOL or not isinstance(params, dict) or set(params) - {"mode"}:
        raise ValueError("invalid_observation_arguments")
    mode = params.get("mode", "material")
    if mode not in MODES:
        raise ValueError("invalid_observation_mode")
    job = folder / "COMMAND.json"
    save(job, {"mode": mode, "work_root": config["work_root"], "blender_pid": config["blender_pid"]})
    native = sock(config, job)
    facts = {key: native[key] for key in ("status", "reason", "mode", "file_basename", "source_object",
        "source_session_uid", "live_version_sha256", "layers", "render_count") if key in native}
    if native["status"] == "observed":
        facts["registration"] = {
            "eye_roles": "orange target is on screen right of the frontal locator; blue same-face reference on screen left",
            "axes": "image right and up refer to the labelled picture, not anatomical left/right",
            "matching_scale": "both front crops share one camera; two oblique cameras have equal scale at matched opposite angles",
            "camera_back_world": {r["view"]: [r["world_camera"][i][2] for i in range(3)] for r in native["frames"]},
            "display_note": "Material uses original shader, UV and authored normals under fixed lights. "
                            "Neutral geometry uses automatic normals on a transient display copy. "
                            "Visible shading does not measure depth or prove left/right surface correspondence."}
    out = [{"type": "text", "text": pack(facts).decode("utf-8")}]
    if native["status"] == "observed":
        image = assemble(folder, native)
        out.append({"type": "image", "data": b64encode(image.read_bytes()).decode("ascii"), "mimeType": "image/png"})
    return {"content": out, "isError": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    config = read(parser.parse_args().config)
    root, work = (Path(config[key]).resolve(strict=True) for key in ("root", "work_root"))
    if (config["host"] != "127.0.0.1" or type(config["port"]) is not int or
            not 1024 <= config["port"] <= 65535 or type(config["blender_pid"]) is not int):
        raise ValueError("private_loopback_scope_required")
    entry = root / str(os.getpid())
    entry.mkdir(exist_ok=False)
    count = 0
    with (entry / "MCP_IN.bin").open("xb") as inc, (entry / "MCP_OUT.bin").open("xb") as out, (
            entry / "WIRE.jsonl").open("xb") as wire:
        for raw in sys.stdin.buffer:
            opened = perf_counter_ns()
            if len(raw) > 32768:
                raise ValueError("observation_frame_size_limit")
            pre = inc.tell()
            inc.write(raw)
            inc.flush()
            request = json.loads(raw)
            op, ident = request["method"], request.get("id")
            params = request.get("params", {})
            if ident is None:
                continue
            if op == "initialize":
                result = {"protocolVersion": params["protocolVersion"], "capabilities": {"tools": {}},
                          "serverInfo": {"name": "private-eye-observation", "version": "016"}}
            elif op == "tools/list":
                result = {"tools": [SPEC]}
            elif op == "resources/list":
                result = {"resources": []}
            elif op == "resources/templates/list":
                result = {"resourceTemplates": []}
            elif op == "ping":
                result = {}
            elif op == "tools/call":
                count += 1
                folder = entry / f"{count:03d}"
                folder.mkdir(exist_ok=False)
                save(folder / "MCP_REQUEST.json", request)
                try:
                    result = call(config, params["name"], params.get("arguments", {}), folder)
                except (ValueError, RuntimeError, EOFError, OSError, KeyError, TypeError) as error:
                    save(folder / "ERROR.json", {"type": type(error).__name__, "message": str(error)})
                    result = {"isError": True, "content": [{"type": "text",
                        "text": "The private observation could not verify or render the current eye view."}]}
            else:
                result = None
            response = ({"result": result} if result is not None else
                        {"error": {"code": -32601, "message": "Method not found"}})
            frame = pack({"jsonrpc": "2.0", "id": ident, **response}) + b"\n"
            start_out = out.tell()
            out.write(frame)
            out.flush()
            wire.write(pack({"id": ident, "method": op, "input_offset": pre, "input_bytes": len(raw),
                             "output_offset": start_out, "output_bytes": len(frame),
                             "received_ns": opened, "before_reply_ns": perf_counter_ns()}) + b"\n")
            wire.flush()
            sys.stdout.buffer.write(frame)
            sys.stdout.buffer.flush()
    save(entry / "CLOSED.json", {"normal_eof": True, "pid": os.getpid(), "calls": count})


if __name__ == "__main__":
    main()
