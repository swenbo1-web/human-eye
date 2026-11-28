"""Replay an exact redundant name through the unchanged 002 ordinary service."""
from __future__ import annotations

import argparse
import importlib
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
from time import perf_counter_ns
import traceback


HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REDUNDANT-TARGET-004")
PREVIOUS = HERE.parents[1] / "m6_plugin_nearest_guidance_003/relay/relay.py"
OBSERVE = "human_eye_scene_observe"
STABLE_OBJECT_ID = re.compile(r"blender:[0-9a-f]{64}", re.IGNORECASE | re.ASCII)
ONLY_QUERY_KEYS = {"mode", "objects", "focal_id"}


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


transport = load("_redundant_target_transport", PREVIOUS)


def installed_validator():
    require, read, digest = transport.require, transport.read, transport.digest
    require(digest(transport.PINS) == transport.PINS_SHA256, "unchanged 002 install receipt required")
    pins = read(transport.PINS)
    launcher = Path(pins["arm"]["command_prefix"][-1]).resolve(strict=True)
    require(digest(launcher) == pins["launcher"]["sha256"], "bound launcher source changed")
    bootstrap = load("_redundant_target_launcher", launcher)
    proof = bootstrap.validate_binding(expected_python=sys.executable)
    require(proof["source_sha256"] == transport.SOURCE and proof["identity"]["distribution_version"] == "9.7.2+k049ne002",
            "validator must come from the exact 002 service")
    sys.path.insert(0, proof["module_root"])
    bootstrap.verify_imported_runtime(proof)
    product = importlib.import_module("human_eye_plugin.live_spatial_mcp")
    wire = importlib.import_module("human_eye_plugin.mcp_transport")
    identity, origins = bootstrap.verify_imported_runtime(proof)
    validator_sources = {name: transport.pin(Path(origins[name])) for name in (
        product.__name__, product.validate_query.__module__, wire.__name__,
        "human_eye_plugin.task_query",
    )}
    return wire, product._validate_arguments, {"identity": identity, "validator_sources": validator_sources}


def clean_arguments(args, validate_arguments):
    if not isinstance(args, dict) or "focal_id" in args:
        return None
    query = args.get("query")
    if not isinstance(query, dict) or set(query) != ONLY_QUERY_KEYS or query["mode"] != "surface_nearest":
        return None
    objects = query["objects"]
    if not isinstance(objects, list) or len(objects) != 1:
        return None
    selector = objects[0]
    if not isinstance(selector, dict) or set(selector) != {"name"}:
        return None
    name = selector["name"]
    if (type(name) is not str or type(query["focal_id"]) is not str
            or name != query["focal_id"] or STABLE_OBJECT_ID.fullmatch(name)):
        return None
    cleaned = {**args, "query": {key: val for key, val in query.items() if key != "focal_id"}}
    try:
        # The actual installed validator checks the name selector, session,
        # image flag and every remaining argument under the ordinary mode.
        validate_arguments(OBSERVE, cleaned)
    except (ValueError, TypeError):
        return None
    return cleaned


def outbound(data, arm, wire, validate_arguments):
    """Return the actual forwarded bytes and original envelope metadata."""
    if arm == "A":
        return data, transport.packet(data)
    try:
        request = wire.parse_request(data)
    except wire.RPCInputError:
        return data, transport.packet(data)
    params = request.get("params")
    if (request["method"] != "tools/call" or "id" not in request
            or type(params) is not dict or params.get("name") != OBSERVE):
        return data, request
    cleaned = clean_arguments(params.get("arguments"), validate_arguments)
    if cleaned is None:
        return data, request
    forwarded = {**request, "params": {**params, "arguments": cleaned}}
    encoded = json.dumps(forwarded, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8") + b"\n"
    return encoded, request


class Relay(transport.Relay):
    def __init__(self, folder, arm, wire, validate_arguments, changes):
        super().__init__(folder, arm)
        self.wire, self.validate_arguments, self.changes = wire, validate_arguments, changes

    def forward_input(self, client_input, service_input):
        try:
            with service_input:
                for data in client_input:
                    received = perf_counter_ns()
                    outbound_data, req = outbound(data, self.arm, self.wire, self.validate_arguments)
                    method, message_id = req.get("method"), req.get("id")
                    key = transport.message_key(message_id)
                    if isinstance(method, str) and key is not None:
                        with self.lock:
                            self.pending[key] = method
                    self.archive("client_tx", data, received, message_id, method)
                    forwarded = perf_counter_ns()
                    service_input.write(outbound_data)
                    service_input.flush()
                    changed = outbound_data != data
                    self.archive("service_tx", outbound_data, forwarded, message_id, method, changed)
                    if changed:
                        self.changes.write(json.dumps({"id": message_id, "old_bytes": len(data),
                            "new_bytes": len(outbound_data), "original_nbytes": len(data),
                            "forwarded_nbytes": len(outbound_data), "removed_query_key": "focal_id",
                            "forwarded_once": True, "client_received_ns": received,
                            "service_forward_ns": forwarded}, separators=(",", ":")) + "\n")
                        self.changes.flush()
        except Exception:
            self.errors.append({"stage": "client_to_service", "error": traceback.format_exc()})

    def forward_output(self, service_output, client_output):
        with service_output:
            for data in service_output:
                received = perf_counter_ns()
                obj = transport.packet(data)
                message_id = obj.get("id")
                with self.lock:
                    method = self.pending.pop(transport.message_key(message_id), None) if "method" not in obj else obj["method"]
                self.archive("service_rx", data, received, message_id, method)
                sent = perf_counter_ns()
                client_output.write(data)
                client_output.flush()
                self.archive("client_rx", data, sent, message_id, method)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm", choices=("A", "B"), required=True)
    parser.add_argument("--audit-dir", type=Path, required=True)
    parser.add_argument("--service-config", type=Path, required=True)
    args = parser.parse_args()
    cfg, directory = args.service_config.resolve(), args.audit_dir.resolve()
    transport.require(all(path.is_relative_to(ROOT.resolve()) for path in (cfg, directory)),
                      "relay accepts only the private 004 run")
    command = transport.production_config(cfg)
    wire, validate, proof = installed_validator()
    path = directory / f"relay_{os.getpid()}"
    path.mkdir(parents=True, exist_ok=False)
    transport.save(path / "VALIDATOR.json", proof)
    with (path / "ADAPTATIONS.jsonl").open("x", encoding="utf-8", newline="\n") as changes:
        return 0 if Relay(path, args.arm, wire, validate, changes).run(command, cfg) else 1


if __name__ == "__main__":
    raise SystemExit(main())

