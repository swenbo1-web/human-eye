"""Scoped ordinary MCP sibling exposing current eye evidence and the B-only pull."""
from __future__ import annotations

import argparse
from base64 import b64encode
import importlib.util
import json
from math import isfinite
import os
from pathlib import Path
import socket
import sys
from time import perf_counter_ns

from PIL import Image, ImageDraw


HERE = Path(__file__).resolve().parent
OLD = HERE.parents[1] / "m6_plugin_fengchi_native_refine_016/observe016.py"
spec = importlib.util.spec_from_file_location("m6_previous_observer_encoding", OLD)
encoding = importlib.util.module_from_spec(spec)
spec.loader.exec_module(encoding)
pack, save, read = encoding.pack, encoding.save, encoding.read

OBSERVE, PULL = "observe_eye_region", "local_surface_pull"
MODES = ("material", "compare_geometry", "layers")
VIEWS = ("front", "target_angle", "reference_angle")
MOVES = ("preview", "weaken", "undo", "restore")
OBS_SPEC = {
    "name": OBSERVE,
    "description": "See the same eye area from current shape-key-evaluated Blender geometry. Default original material, "
                   "with locator and matching crops; compare_geometry and layers give distinct geometric views. "
                   "Optional at selects a 720 × 720 registered frame pixel, with x right and y down. "
                   "A source witness binds the observed transition to the current shape only. The point may be unresolved. "
                   "This tool does not edit.",
    "inputSchema": {"type": "object", "additionalProperties": False, "properties": {
        "mode": {"type": "string", "enum": list(MODES)},
        "at": {"type": "object", "additionalProperties": False, "required": ["view", "pixel"], "properties": {
            "view": {"type": "string", "enum": list(VIEWS)},
            "pixel": {"type": "array", "items": {"type": "integer", "minimum": 0, "maximum": 719},
                      "minItems": 2, "maxItems": 2}}},
    }},
}
PULL_SPEC = {
    "name": PULL,
    "description": "Preview one reversible connected local pull on a current resolved source witness from observe_eye_region. "
                   "For preview provide witness, your world XYZ direction, radius_m from 0.0015 to 0.0085, and "
                   "positive strength_m up to 0.0025 and below 38% of the radius. Edges fade into the original surface. "
                   "The preview appears in the live Blender as one shape key. Weaken sets a smaller fraction; undo and "
                   "restore use the current preview. Returns actual region, displacement, and matched images. Does not save.",
    "inputSchema": {"type": "object", "additionalProperties": False, "required": ["action"], "properties": {
        "action": {"type": "string", "enum": list(MOVES)}, "witness": {"type": "string"},
        "direction_world": {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3},
        "radius_m": {"type": "number"}, "strength_m": {"type": "number"}, "fraction": {"type": "number"},
    }},
}


def transact(config, job):
    code = f"import runpy\nrunpy.run_path({str(HERE / 'wind_native.py')!r}, init_globals={{'REQUEST': {str(job)!r}}})"
    request = pack({"type": "execute_code", "params": {"code": code}})
    input_ = job.parent / "NATIVE_TX.bin"
    input_.write_bytes(request)
    received = bytearray()
    reply = None
    start = perf_counter_ns()
    deadline = start + 90_000_000_000
    try:
        with socket.create_connection((config["host"], config["port"]), timeout=2) as conn:
            conn.sendall(request)
            while reply is None:
                remaining = (deadline - perf_counter_ns()) / 1e9
                if remaining <= 0:
                    raise TimeoutError("native_wind_view_timeout")
                conn.settimeout(remaining)
                chunk = conn.recv(65536)
                if not chunk:
                    raise EOFError("native_wind_result_missing")
                received.extend(chunk)
                try:
                    reply = json.loads(received)
                except (ValueError, UnicodeDecodeError):
                    if len(received) > 1_000_000:
                        raise ValueError("native_wind_result_overflow")
    finally:
        (job.parent / "NATIVE_RX.bin").write_bytes(received)
        save(job.parent / "NATIVE_CLOCK.json", {"begin_ns": start, "end_ns": perf_counter_ns(),
            "request_bytes": len(request), "reply_bytes": len(received)})
    if reply.get("status") != "success":
        raise RuntimeError("actual_native_wind_command_failed")
    proof = read(job.parent / "NATIVE_OBSERVED.json")
    if proof["pid"] != config["blender_pid"]:
        raise RuntimeError("actual_owned_wind_process_changed")
    return proof


def visual_delta(folder, native):
    started = perf_counter_ns()
    sheet = Image.new("RGB", (440, 434), (24, 28, 35))
    draw = ImageDraw.Draw(sheet)
    displays = []
    for x, (phase, frames) in enumerate((("before", native["before_frames"]), ("after", native["after_frames"]))):
        for y, frame in enumerate(frames):
            path = folder / phase / frame["file"]
            image, window = encoding.crop(path, frame["eyes"]["target"])
            position = 10 + 213*x, 30 + 206*y
            sheet.paste(image, position)
            view = "front" if y == 0 else "oblique"
            draw.text((position[0], position[1]-21), f"{phase.capitalize()} · {view}", fill="white", font=encoding.font(15))
            displays.append({"phase": phase, "view": frame["view"], "window_px": window,
                             "actual_image": encoding.image_digest(path)})
    output = folder / "PULL_COMPARISON.png"
    sheet.save(output, format="PNG", compress_level=3)
    save(folder / "ENCODE.json", {"image": encoding.image_digest(output), "panels": displays,
                                 "wall_ns": perf_counter_ns()-started})
    return output


def public_witness(row):
    small = {key: row[key] for key in ("view", "pixel", "status", "witness", "reason") if key in row}
    for role in ("visible_source", "principal_source"):
        if role in row:
            small[role] = {key: row[role][key] for key in ("source_polygon", "material_slot", "depth")}
    return small


def is_number(value):
    return type(value) in (float, int) and isfinite(value)


class Service:
    def __init__(self, config):
        self.config = config
        self.source_refs = {}

    def observation(self, args):
        mode = args.get("mode", "material")
        at = args.get("at")
        if set(args) - {"mode", "at"} or mode not in MODES:
            raise ValueError("request_a_declared_eye_observation_mode")
        if at is not None:
            if not isinstance(at, dict) or set(at) != {"view", "pixel"} or at["view"] not in VIEWS:
                raise ValueError("declare_the_registered_view_and_its_full_frame_pixel")
            pixel = at["pixel"]
            if not isinstance(pixel, list) or len(pixel) != 2 or not all(type(v) is int and 0 <= v < 720 for v in pixel):
                raise ValueError("pixel_must_be_in_the_720_square_frame")
        return {"operation": "observe", "mode": mode, "at": at}

    def pull(self, args):
        action = args.get("action")
        keys = {"preview": {"action", "witness", "direction_world", "radius_m", "strength_m"},
                "weaken": {"action", "fraction"}, "undo": {"action"}, "restore": {"action"}}
        if action not in keys or set(args) != keys[action]:
            raise ValueError("use_the_exact_declared_arguments_for_the_requested_pull_action")
        if action == "preview":
            learned = self.source_refs.get(args["witness"]) if isinstance(args["witness"], str) else None
            direction = args["direction_world"]
            if not learned or not isinstance(direction, list) or len(direction) != 3 or not all(map(is_number, direction)):
                raise ValueError("choose_a_current_resolved_source_witness_and_world_direction")
            if not all(is_number(args[k]) for k in ("radius_m", "strength_m")):
                raise ValueError("finite_radius_and_strength_required")
            args = {**args, **learned}
        elif action == "weaken" and not is_number(args["fraction"]):
            raise ValueError("finite_weakening_fraction_required")
        return {"operation": "pull", "arguments": args}

    def call(self, name, args, folder):
        if not isinstance(args, dict):
            raise ValueError("expected_an_argument_object")
        if name == OBSERVE:
            plan = self.observation(args)
        elif name == PULL and self.config["variant"] == "B":
            plan = self.pull(args)
        else:
            raise ValueError("tool_is_not_available_in_this_session")
        job = folder / "COMMAND.json"
        save(job, {"work_root": self.config["work_root"], "blender_pid": self.config["blender_pid"], **plan})
        native = transact(self.config, job)
        fields = ("status", "reason", "action", "mode", "file_basename", "source_object", "source_session_uid",
                  "live_version_sha256", "layers", "before_version", "actual_write", "render_count")
        public = {key: native[key] for key in fields if key in native}
        image = None
        if native["status"] == "observed":
            for witness in native["witnesses"]:
                if key := witness.get("witness"):
                    self.source_refs[key] = {"at": {"view": witness["view"], "pixel": witness["pixel"]},
                                             "live_version_sha256": witness["live_version_sha256"]}
            public["witnesses"] = native["witnesses"] if args.get("at") else [public_witness(r) for r in native["witnesses"]]
            public["registered_view_scope"] = "720 px square frame; image x right and y down. Orange marks the target. Blue marks the other eye. "
            public["crop_coordinates"] = [{"panel": r["panel"], "view": r["view"], "eye_centres_px": r["eyes"]}
                                          for r in native["frames"]]
            image = encoding.assemble(folder, native)
        elif native["status"] == "preview_adjusted":
            image = visual_delta(folder, native)
        out = [{"type": "text", "text": pack(public).decode("utf8")}]
        if image:
            out.append({"type": "image", "data": b64encode(image.read_bytes()).decode("ascii"), "mimeType": "image/png"})
        return {"content": out, "isError": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    config = read(parser.parse_args().config)
    root, work = (Path(config[key]).resolve(strict=True) for key in ("root", "work_root"))
    if (config["host"] != "127.0.0.1" or type(config["port"]) is not int or not 1024 <= config["port"] <= 65535
            or type(config["blender_pid"]) is not int or config["variant"] not in ("A", "B")):
        raise ValueError("invalid_private_wind_scene_configuration")
    instance = root / str(os.getpid())
    instance.mkdir()
    service = Service(config)
    visible = [OBS_SPEC] if config["variant"] == "A" else [OBS_SPEC, PULL_SPEC]
    ordinal = 0
    with (instance / "MCP_IN.bin").open("xb") as inc, (instance / "MCP_OUT.bin").open("xb") as out, (
            instance / "WIRE.jsonl").open("xb") as wire:
        for raw in sys.stdin.buffer:
            opened = perf_counter_ns()
            inc.write(raw)
            inc.flush()
            req = json.loads(raw)
            identifier, method = req.get("id"), req["method"]
            if identifier is None:
                continue
            args = req.get("params") or {}
            call_index = None
            if method == "initialize":
                result = {"protocolVersion": args["protocolVersion"], "capabilities": {"tools": {}},
                          "serverInfo": {"name": "private-eye-surface", "version": "017"}}
            elif method == "tools/list":
                result = {"tools": visible}
            elif method == "resources/list":
                result = {"resources": []}
            elif method == "resources/templates/list":
                result = {"resourceTemplates": []}
            elif method == "prompts/list":
                result = {"prompts": []}
            elif method == "ping":
                result = {}
            elif method == "tools/call":
                ordinal += 1
                call_index = ordinal
                folder = instance / f"{ordinal:03}"
                folder.mkdir()
                save(folder / "MCP_REQUEST.json", req)
                try:
                    result = service.call(args["name"], args.get("arguments", {}), folder)
                except (ValueError, OSError, RuntimeError) as error:
                    result = {"isError": True, "content": [{"type": "text", "text": str(error)}]}
            else:
                result = {}
            response = pack({"jsonrpc": "2.0", "id": identifier, "result": result}) + b"\n"
            out.write(response)
            out.flush()
            wire.write(pack({"id": identifier, "method": method, "call_index": call_index,
                             "opened_ns": opened, "closed_ns": perf_counter_ns(),
                             "request_bytes": len(raw), "reply_bytes": len(response)}) + b"\n")
            wire.flush()
            sys.stdout.buffer.write(response)
            sys.stdout.buffer.flush()


if __name__ == "__main__":
    main()
