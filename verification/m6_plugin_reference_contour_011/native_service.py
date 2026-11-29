"""Private ordinary Blender MCP broker with an optional contour tool."""
from __future__ import annotations

import argparse
import base64
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import re
import shutil
import socket
import struct
import zlib
import sys
import time

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from run_engineering import checked, identity, read, run_job, save

BACKEND = HERE / "native_backend.py"
NUMERICAL = HERE.parent / "m6_orbit_workflow_018/bridge_executor.py"
URI = "reference://registered/front"
READ_TIMEOUT = 40


def pack(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")


def png_pixels_only(raw):
    if raw[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("expected_png")
    out = bytearray(raw[:8])
    offset = 8
    while offset < len(raw):
        length, kind = struct.unpack_from(">I4s", raw, offset)
        after = offset + length + 12
        if after > len(raw) or zlib.crc32(raw[offset+4:after-4]) != struct.unpack_from(">I", raw, after-4)[0]:
            raise ValueError("invalid_png_chunk")
        if kind not in (b"tEXt", b"iTXt", b"zTXt", b"tIME"):
            out.extend(raw[offset:after])
        offset = after
        if kind == b"IEND" and offset == len(raw):
            return bytes(out)
    raise ValueError("incomplete_png")


def schema(name, description, fields=None, required=()):
    return {"name": name, "description": description,
            "inputSchema": {"type": "object", "properties": fields or {},
                            "required": list(required), "additionalProperties": False}}


TOOLS = [
    schema("blender_reference", "Read the registered full-character reference PNG and its front camera."),
    schema("blender_scene", "List the current real Blender meshes, world bounds and camera. Set image=true to render the current registered front view.",
           {"image": {"type": "boolean"}}),
    schema("blender_compute", "Run bounded numeric Python on one selected current Blender mesh. V and faces hold world vertices and triangle vertex rows; source_ids are native indices. image_cameras and read_image_pixels('reference' or 'current') provide registered RGB views. Use save_edit(ids, xyz, mode='positions_world') or mode='displacements_world' to stage a bounded proposal without writing the scene.",
           {"mesh": {"type": "string"}, "code": {"type": "string"}}, ("mesh", "code")),
    schema("blender_apply", "Apply a staged proposal to the private Blender copy once. Use a stable operation_id. This performs a real sparse vertex edit and saves a fresh Blender file.",
           {"proposal": {"type": "string"}, "operation_id": {"type": "string"}}, ("proposal", "operation_id")),
    schema("blender_deliver", "Save the current private Blender copy if needed, independently reopen it, and return before/after front-view evidence. Can deliver a deliberately unchanged model."),
]
CONTOUR = schema("find_reference_contour", "Compare the registered whole-character reference against the current Blender shoulder/sleeve outline. Return verified native source witnesses, the local direction, and a staged sparse proposal if a local edit is supported.")


class Broker:
    def __init__(self, config):
        self.root = Path(config["root"]).resolve(strict=True)
        self.host, self.port = config["host"], config["port"]
        if self.host != "127.0.0.1" or not 1024 <= self.port <= 65535:
            raise ValueError("owned_loopback_listener_required")
        self.input = checked(config["input_blend"])
        self.input_ref = identity(self.input)
        self.tools = TOOLS + ([CONTOUR] if config["arm"] == "B" else [])
        self.by_name = {value["name"]: value for value in self.tools}
        self.base_ref = checked(config["public_reference"])
        images = self.root / "images"
        images.mkdir()
        for folder in ("payloads", "delivery", "snapshots/v0", "business"):
            (self.root / folder).mkdir(parents=True)
        self.reference = images / "reference.png"
        self.reference.write_bytes(png_pixels_only(self.base_ref.read_bytes()))
        self.ref_identity = identity(self.reference)
        self.initial_image = None
        self.inventory = None
        self.registered = {}
        self.delivered = None
        self.commit = None
        self.pending = None
        self.call_count = 0
        self.tool_cap = config.get("tool_cap", 18)
        if self.tool_cap != 18:
            raise ValueError("fixed_formal_tool_cap_required")
        self.blender_pid = None
        save(self.root / "CATALOG.json", self.tools)

    def native(self, label, **parameters):
        job = self.call_path / label
        job.mkdir()
        request_path = job / "COMMAND.json"
        save(request_path, {"action": label, "blender_input": str(self.input), **parameters})
        snippet = ("import runpy\n"
                   f"runpy.run_path({str(BACKEND)!r}, init_globals={{'REQUEST': {str(request_path)!r}}})")
        raw = pack({"type": "execute_code", "params": {"code": snippet}})
        (job / "NATIVE_TX.bin").write_bytes(raw)
        began = time.perf_counter_ns()
        deadline = began + READ_TIMEOUT * 1_000_000_000
        response = bytearray()
        body = None
        try:
            with socket.create_connection((self.host, self.port), timeout=READ_TIMEOUT) as conn:
                conn.sendall(raw)
                while body is None:
                    remaining = (deadline - time.perf_counter_ns()) / 1e9
                    if remaining <= 0:
                        raise TimeoutError("owned_native_deadline")
                    conn.settimeout(remaining)
                    data = conn.recv(65536)
                    if not data:
                        raise EOFError("owned_native_response_missing")
                    response.extend(data)
                    if len(response) > 2_000_000:
                        raise ValueError("owned_native_reply_too_large")
                    try:
                        body = json.loads(response)
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        continue
            if body["status"] != "success":
                raise RuntimeError("owned_native_command_failed")
            received = read(job / "BLENDER_RESULT.json")
            pid = received["owned_blender_pid"]
            if self.blender_pid is not None and self.blender_pid != pid:
                raise RuntimeError("owned_native_process_changed")
            self.blender_pid = pid
            return job, received
        finally:
            (job / "NATIVE_RX.bin").write_bytes(response)
            save(job / "CLOCK.json", {"start_ns": began, "end_ns": time.perf_counter_ns(),
                                     "tx_bytes": len(raw), "rx_bytes": len(response),
                                     "received_status": body.get("status") if isinstance(body, dict) else None})

    def scene_facts(self):
        if self.inventory is None:
            _, self.inventory = self.native("inventory")
        return self.inventory

    def current_render(self):
        # Cache only the initial camera frame; edits are saved and independently rendered separately.
        if self.initial_image is None:
            if self.commit or self.pending:
                raise ValueError("initial_frame_was_not_captured_before_edit")
            target, _ = self.native("render")
            self.initial_image = target / "CURRENT.png"
            (self.root / "images/current.png").write_bytes(png_pixels_only(self.initial_image.read_bytes()))
        return self.initial_image

    @staticmethod
    def image(path):
        raw = png_pixels_only(Path(path).read_bytes())
        return {"type": "image", "data": base64.b64encode(raw).decode("ascii"), "mimeType": "image/png"}

    @staticmethod
    def public(value):
        return {k: v for k, v in value.items() if k != "owned_blender_pid"}

    def register(self, path, mesh):
        token = "proposal-" + identity(path)["sha256"][:24]
        self.registered[token] = (path, mesh, identity(path))
        return token

    def locate(self):
        job, result = self.native("contour", reference=str(self.reference))
        if result["status"] == "local_deviation":
            result["proposal"] = self.register(job / "PROPOSAL.json", result["mesh"])
        return self.public(result)

    def compute(self, mesh, script):
        if self.pending or self.commit:
            raise ValueError("numeric_staging_is_for_the_unedited_version")
        if not isinstance(mesh, str) or not isinstance(script, str) or not 1 <= len(script) <= 12000:
            raise ValueError("mesh_and_bounded_python_required")
        facts = self.scene_facts()
        self.current_render()
        job, capture = self.native("capture", mesh=mesh)
        obj_path = job / "MESH.npz"
        key = capture["source_sha256"]
        packet = self.root / "snapshots/v0" / (key + ".npz")
        if not packet.exists():
            shutil.copyfile(obj_path, packet)
        elif identity(obj_path)["sha256"] != identity(packet)["sha256"]:
            raise RuntimeError("cached_current_mesh_packet_changed")
        with np.load(packet, allow_pickle=False) as values:
            arrays = {name: {"shape": list(values[name].shape), "dtype": str(values[name].dtype)} for name in values.files}
        binding = {"version": 0, "session_key": sha256(str(self.root).casefold().encode()).hexdigest(), "schema": arrays}
        encoded = json.dumps(binding, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        descriptor = {**identity(packet), "binding": binding, "cache_key": sha256(encoded).hexdigest()}
        images = [{"role": role, "camera": facts["camera"], **identity(self.root / f"images/{role}.png"),
                   "width": facts["camera"]["width"], "height": facts["camera"]["height"]}
                  for role in ("reference", "current")]
        spec = importlib.util.spec_from_file_location("bounded_geometry_executor", NUMERICAL)
        worker = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(worker)
        result, audit = worker.execute(script, {"version": 0, "case_path": str(self.root),
                                     "image_inputs": images, "array_packet": descriptor},
                                     {"purpose": "inspect registered front evidence and current Blender geometry"},
                                     self.root / "payloads", self.call_path / "executor", python=sys.executable)
        proposals = []
        for row in result.get("created_payloads", []):
            owned = self.root / "payloads" / (row["payload_id"] + ".npz")
            with np.load(owned, allow_pickle=False) as edits, np.load(packet, allow_pickle=False) as original:
                ids = edits["source_ids"]
                base = original["vertices"][ids]
                mode = row["mode"]
                shift = edits[mode] if mode == "displacements_world" else edits[mode] - base
                delta = shift @ np.linalg.inv(original["matrix"][:3, :3]).T
                positions = np.asarray(original["positions_local"][ids] + delta, dtype=np.float32)
                doc = {"mesh": mesh, "source_uid": capture["source_uid"], "source_sha256": key,
                       "ids": ids.tolist(), "positions_local": positions.tolist()}
            candidate = self.call_path / (row["payload_id"] + ".json")
            save(candidate, doc)
            proposals.append({"proposal": self.register(candidate, mesh), "points": row["points"]})
        return {"status": audit["status"], "stdout": result.get("stdout"), "error": result.get("error"),
                "created_proposals": proposals, "capture": self.public(capture)}

    def apply(self, token, op):
        if not isinstance(op, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,48}", op):
            raise ValueError("safe_stable_operation_id_required")
        if self.commit:
            if (token, op) == (self.commit["token"], self.commit["operation"]):
                return {**self.commit["public"], "idempotent_receipt": True}
            raise ValueError("one_edit_per_private_result")
        if self.pending:
            if (token, op) != (self.pending["token"], self.pending["operation"]):
                raise ValueError("different_edit_already_pending")
            return self.recover_edit()
        if self.delivered:
            raise ValueError("result_already_delivered")
        if token not in self.registered:
            raise ValueError("current_staged_proposal_required")
        self.current_render()
        path, mesh, expected = self.registered[token]
        if identity(path) != expected or identity(self.input) != self.input_ref:
            raise ValueError("staged_edit_source_changed")
        job = self.call_path / "edit"
        self.pending = {"token": token, "operation": op, "proposal": expected, "mesh": mesh, "job": str(job)}
        save(self.call_path / "PENDING.json", self.pending)
        try:
            self.native("edit", proposal=str(path))
        except Exception:
            # Trust only the owned saved file and its independently reopenable receipt.
            return self.recover_edit()
        return self.recover_edit()

    def recover_edit(self):
        p = self.pending
        job = Path(p["job"])
        saved = job / "result.blend"
        result = job / "BLENDER_RESULT.json"
        if not (saved.is_file() and result.is_file()):
            raise ValueError("edit_state_unconfirmed_no_write_repeated")
        native = read(result)
        if not native["written"]:
            raise ValueError("edit_receipt_not_confirmed")
        reopened = self.independent_readback(saved, p["mesh"])
        if reopened["exact_digest"] != native["after_sha256"]:
            raise RuntimeError("independent_edit_digest_mismatch")
        output = {"status": "saved_and_independently_reopened",
                  **self.public(native), "saved_sha256": identity(saved)["sha256"]}
        self.commit = {**p, "public": output, "saved": identity(saved), "readback": reopened}
        save(self.root / "COMMITTED.json", self.commit)
        self.pending = None
        self.inventory = None
        return output

    def independent_readback(self, saved, mesh):
        child = self.root / "delivery" / f"reopen_{self.call_count:03d}"
        readback = run_job(child, saved, {"action": "reopen", "mesh": mesh})
        # The NPZ retains the native arrays even for decisions that preserve geometry.
        # Match the same digest independently from its exact local/triangle/matrix encoding.
        native = read(checked(readback["source_metadata"]))
        with np.load(checked(readback["geometry"]), allow_pickle=False) as arrays:
            obj, = [o for o in native["objects"] if o["name"] == mesh]
            digest = sha256()
            for a in (arrays["local"], arrays["triangles"], arrays["polygon_ids"],
                      np.array(obj["matrix"], dtype=np.float64)):
                digest.update(a.tobytes())
        return {**readback, "exact_digest": digest.hexdigest()}

    def deliver(self):
        if self.delivered:
            return self.delivered
        self.current_render()
        if self.pending:
            raise ValueError("unconfirmed_edit_requires_same_operation_receipt")
        if self.commit:
            saved, reopened = self.commit["saved"], self.commit["readback"]
        else:
            job, preserved = self.native("preserve")
            saved = identity(job / "result.blend")
            reopened = self.independent_readback(checked(saved), preserved["mesh"])
        if identity(self.input) != self.input_ref:
            raise RuntimeError("owned_input_bytes_changed")
        body = {"status": "delivery_complete", "edited": self.commit is not None,
                "saved_sha256": saved["sha256"], "geometry_sha256": reopened["exact_digest"],
                "images_in_order": ["before", "after"], "independently_reopened": True}
        images = [identity(self.initial_image), reopened["front"]]
        save(self.root / "DELIVERY.json", {"public": body, "saved": saved, "readback": reopened, "images": images,
                                          "delivered_ns": time.perf_counter_ns()})
        self.delivered = body, [self.image(checked(ref)) for ref in images]
        return self.delivered

    def call(self, name, args):
        if name not in self.by_name or type(args) is not dict:
            raise ValueError("unavailable_tool_or_arguments")
        props = self.by_name[name]["inputSchema"]
        if set(args) - set(props["properties"]) or set(props["required"]) - set(args):
            raise ValueError("tool_argument_shape_mismatch")
        if name == "blender_reference":
            facts = self.scene_facts()
            return {"uri": URI, "sha256": self.ref_identity["sha256"], "camera": facts["camera"]}, [self.image(self.reference)]
        if name == "blender_scene":
            facts = self.public(self.scene_facts())
            image = args.get("image", False)
            if type(image) is not bool:
                raise ValueError("image_flag_must_be_boolean")
            if not image:
                return facts, []
            current = (checked(self.commit["readback"]["front"]) if self.commit else self.current_render())
            return facts, [self.image(current)]
        if name == "find_reference_contour":
            if self.commit or self.pending:
                raise ValueError("contour_reads_initial_editable_version")
            return self.locate(), []
        if name == "blender_compute":
            return self.compute(args["mesh"], args["code"]), []
        if name == "blender_apply":
            return self.apply(args["proposal"], args["operation_id"]), []
        return self.deliver()

    def response(self, frame):
        if "id" not in frame:
            return None
        request_id = frame["id"]
        method = frame["method"]
        args = frame.get("params", {})
        if method == "initialize":
            result = {"protocolVersion": args.get("protocolVersion", "2024-11-05"),
                      "capabilities": {"tools": {}, "resources": {}},
                      "serverInfo": {"name": "current-blender", "version": "011"}}
        elif method == "tools/list":
            result = {"tools": self.tools}
        elif method == "resources/list":
            result = {"resources": [{"uri": URI, "name": "Full character reference", "mimeType": "image/png"}]}
        elif method == "resources/templates/list":
            result = {"resourceTemplates": []}
        elif method == "resources/read" and args.get("uri") == URI:
            result = {"contents": [{"uri": URI, "mimeType": "image/png", "blob": self.image(self.reference)["data"]}]}
        elif method == "ping":
            result = {}
        elif method == "tools/call":
            self.call_count += 1
            self.call_path = self.root / "business" / f"{self.call_count:03d}"
            self.call_path.mkdir()
            save(self.call_path / "MCP_REQUEST.json", frame)
            start_ns = time.perf_counter_ns()
            try:
                if self.call_count > self.tool_cap:
                    raise ValueError("fixed_session_tool_budget_exhausted")
                value, images = self.call(args["name"], args.get("arguments", {}))
                is_error = value.get("status") in ("error", "failed", "execution_error", "timeout")
            except Exception as e:
                save(self.call_path / "ERROR.json", {"exception_type": type(e).__name__, "message": str(e)})
                text = str(e)
                value = {"status": "error",
                         "reason": text if re.fullmatch(r"[a-z0-9_]{1,120}", text) else "private_owned_tool_failure"}
                images, is_error = [], True
            result = {"isError": is_error, "content": [{"type": "text", "text": pack(value).decode("utf8")}, *images]}
            save(self.call_path / "MCP_REPLY_META.json", {"name": args["name"], "request_id": request_id,
                 "result": value, "is_error": is_error, "begin_ns": start_ns, "end_ns": time.perf_counter_ns(),
                 "result_bytes": len(pack(result)),
                 "images": [{"bytes": len(base64.b64decode(i["data"])),
                             "sha256": sha256(base64.b64decode(i["data"])).hexdigest()} for i in images]})
        else:
            return {"jsonrpc": "2.0", "id": request_id, "error": {"code": -32601, "message": "Method not found"}}
        return {"jsonrpc": "2.0", "id": request_id, "result": result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    broker = Broker(read(parser.parse_args().config))
    for line in sys.stdin.buffer:
        if len(line) > 256 * 1024:
            raise ValueError("owned_stdio_request_too_large")
        frame = json.loads(line)
        reply = broker.response(frame)
        if reply is not None:
            sys.stdout.buffer.write(pack(reply) + b"\n")
            sys.stdout.buffer.flush()
    save(broker.root / "STDIO_CLOSED.json", {"calls": broker.call_count, "pending_edit": broker.pending,
         "normal_eof": True, "blender_pid": broker.blender_pid, "closed_ns": time.perf_counter_ns()})


if __name__ == "__main__":
    main()
