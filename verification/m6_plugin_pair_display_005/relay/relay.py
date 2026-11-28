"""Add the frozen millimetre display to an eligible production pair reply."""
from __future__ import annotations

import argparse
from copy import deepcopy
import importlib.util
import json
import math
import os
from pathlib import Path
import sys
from time import perf_counter_ns
import traceback


HERE = Path(__file__).resolve().parent
VERIFY = HERE.parents[1]
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-PAIR-DISPLAY-005")
IMPORTER = VERIFY / "m6_plugin_redundant_target_004/adapter/relay.py"
OBSERVE = "human_eye_scene_observe"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


bootstrap = load("_pair_display_installed_bootstrap", IMPORTER)
tools = bootstrap.transport
PINS, SOURCE, pin, read, require, save = tools.PINS, tools.SOURCE, tools.pin, tools.read, tools.require, tools.save


def installed_display():
    # Bootstrap only. No 004 input adaptation function is called.
    wire, validate, proof = bootstrap.installed_validator()
    product = sys.modules[validate.__module__]
    selector = sys.modules["human_eye_plugin.task_query"].validate_object_selector
    return wire, selector, product.project_surface_scan_brief, proof


def request_pair(req, validate_selector):
    params = req.get("params")
    if req.get("method") != "tools/call" or not isinstance(params, dict) or params.get("name") != OBSERVE:
        return None
    args = params.get("arguments")
    query = args.get("query") if isinstance(args, dict) else None
    if not isinstance(query, dict) or query.get("mode") != "task":
        return None
    objects, facts = query.get("objects"), query.get("requested_facts")
    if not isinstance(objects, list) or len(objects) != 2 or not isinstance(facts, list) or "surface_proximity" not in facts:
        return None
    if any(type(obj) is not dict or set(obj) != {"name"} for obj in objects):
        return None
    try:
        a, b = (validate_selector(obj)["name"] for obj in objects)
    except (TypeError, ValueError):
        return None
    return (a, b) if a != b else None


def value_for_pair(body, pair):
    if (not isinstance(body, dict) or body.get("result_kind") != "task_query"
            or body.get("unit") != "m" or body.get("coordinate_frame") != "world"
            or body.get("execution_authority") is not False):
        return None
    binding, facts = body.get("binding"), body.get("facts")
    if not isinstance(binding, dict) or not isinstance(facts, dict):
        return None
    bindings = binding.get("objects")
    if not isinstance(bindings, list) or len(bindings) != 2 or any(not isinstance(row, dict) for row in bindings):
        return None
    if tuple(row.get("name") for row in bindings) != pair:
        return None
    fact = facts.get("surface_proximity")
    if not isinstance(fact, dict) or fact.get("status") != "measured":
        return None
    value = fact.get("value")
    if not isinstance(value, dict) or "distance_mm" in value:
        return None
    m = value.get("distance_m")
    if type(m) not in (int, float) or m < 0 or type(m) is float and not math.isfinite(m):
        return None
    return value


def as_scan_mm(distance_m, project_scan):
    # Delegate conversion and its overflow fallback to the installed scan
    # display projector rather than copying the arithmetic into the relay.
    one = project_scan({"result_kind": "surface_scan", "status": "complete",
                        "unit": "m", "coordinate_frame": "world",
                        "matches": [{"objects": [{"name": "left", "id": "a"},
                                                 {"name": "right", "id": "b"}],
                                     "distance_m": distance_m}]})
    require(one is not None and len(one["matches"]) == 1, "installed scan display rejected a finite distance")
    return one["matches"][0][one["match_columns"].index("distance_mm")]


def inserted(value, mm):
    result = {}
    for key, token in value.items():
        result[key] = token
        if key == "distance_m":
            result["distance_mm"] = mm
    return result


def transformed(request, response, validate_selector, project_scan):
    pair = request_pair(request, validate_selector)
    original_work = response.get("result")
    if not pair or "error" in response or not isinstance(original_work, dict) or original_work.get("isError") is not False:
        return None
    output = deepcopy(response)
    result = output["result"]
    bodies, text_parts = [], {}
    if "structuredContent" in result:
        bodies.append(("result.structuredContent", result["structuredContent"]))
    content = result.get("content", [])
    if not isinstance(content, list):
        return None
    for i, block in enumerate(content):
        if not isinstance(block, dict) or block.get("type") != "text" or not isinstance(block.get("text"), str):
            continue
        parsed = tools.packet(block["text"])
        if "result_kind" in parsed or "facts" in parsed:
            text_parts[i] = parsed
            bodies.append((f"result.content[{i}].text", parsed))
    if not bodies:
        return None
    measured = [value_for_pair(body, pair) for _, body in bodies]
    if any(value is None for value in measured):
        return None
    # Match the original metre representation, including signed zero, before
    # applying one identical presentation value to all exposed copies.
    metres = {json.dumps(value["distance_m"], allow_nan=False) for value in measured}
    if len(metres) != 1:
        return None
    mm = as_scan_mm(measured[0]["distance_m"], project_scan)
    for (_, body), value in zip(bodies, measured, strict=True):
        body["facts"]["surface_proximity"]["value"] = inserted(value, mm)
    for index, body in text_parts.items():
        result["content"][index]["text"] = json.dumps(body, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return output, {"representations": [name for name, _ in bodies], "distance_m": measured[0]["distance_m"], "distance_mm": mm}


def visible_bytes(data, request, wire, selector, project_scan):
    body = tools.packet(data)
    if not request or body.get("id") != request.get("id"):
        return data, None
    try:
        changed = transformed(request, body, selector, project_scan)
        if changed is None:
            return data, None
        output, receipt = changed
        encoded = wire.encode_response(output).encode("ascii")
        if data.endswith(b"\r\n"):
            encoded = encoded.removesuffix(b"\n") + b"\r\n"
        return (encoded, receipt) if json.loads(encoded) == output else (data, None)
    except (ValueError, TypeError, OverflowError, RecursionError):
        return data, None


def request_key(packet):
    if "id" not in packet:
        return None
    message_id = packet["id"]
    return (type(None), None) if message_id is None else tools.message_key(message_id)


class Relay(tools.Relay):
    def __init__(self, folder, arm, wire, selector, project_scan, changes):
        super().__init__(folder, arm)
        self.wire, self.selector, self.project_scan, self.changes = wire, selector, project_scan, changes

    def forward_input(self, client_input, service_input):
        try:
            with service_input:
                for data in client_input:
                    received = perf_counter_ns()
                    request = tools.packet(data)
                    method, message_id = request.get("method"), request.get("id")
                    key = request_key(request)
                    if isinstance(method, str) and key is not None:
                        with self.lock:
                            self.pending[key] = request
                    self.archive("client_tx", data, received, message_id, method)
                    forwarded = perf_counter_ns()
                    service_input.write(data)
                    service_input.flush()
                    self.archive("service_tx", data, forwarded, message_id, method)
        except Exception:
            self.errors.append({"stage": "client_to_service", "error": traceback.format_exc()})

    def forward_output(self, service_output, client_output):
        with service_output:
            for data in service_output:
                received = perf_counter_ns()
                obj = tools.packet(data)
                message_id = obj.get("id")
                with self.lock:
                    request = self.pending.pop(request_key(obj), None) if "method" not in obj else None
                method = obj.get("method") or (request or {}).get("method")
                self.archive("service_rx", data, received, message_id, method)
                output, receipt = (visible_bytes(data, request, self.wire, self.selector, self.project_scan)
                                   if self.arm == "B" else (data, None))
                sent = perf_counter_ns()
                client_output.write(output)
                client_output.flush()
                self.archive("client_rx", output, sent, message_id, method, receipt is not None)
                if receipt is not None:
                    self.changes.write(json.dumps({"id": message_id, **receipt, "service_bytes": len(data),
                        "client_bytes": len(output), "added_bytes": len(output)-len(data),
                        "service_received_ns": received, "client_forwarded_ns": sent},
                        separators=(",", ":"), allow_nan=False) + "\n")
                    self.changes.flush()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm", choices=("A", "B"), required=True)
    parser.add_argument("--audit-dir", type=Path, required=True)
    parser.add_argument("--service-config", type=Path, required=True)
    args = parser.parse_args()
    cfg, directory = args.service_config.resolve(), args.audit_dir.resolve()
    require(all(path.is_relative_to(ROOT.resolve()) for path in (cfg, directory)),
            "relay accepts only the private 005 run")
    command = tools.production_config(cfg)
    wire, selector, project_scan, proof = installed_display()
    path = directory / f"relay_{os.getpid()}"
    path.mkdir(parents=True, exist_ok=False)
    save(path / "DISPLAY_SOURCE.json", proof)
    with (path / "DISPLAY_CHANGES.jsonl").open("x", encoding="utf-8", newline="\n") as changes:
        return 0 if Relay(path, args.arm, wire, selector, project_scan, changes).run(command, cfg) else 1


if __name__ == "__main__":
    raise SystemExit(main())

