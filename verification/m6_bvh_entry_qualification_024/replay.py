"""Readonly archived capture replay through the ordinary production MCP stdio.

Only host reads are substituted. Product validation, normalization, selection,
surface kernel, caching, result formatting and stdio publication remain product
code. Replay excludes Blender, sockets and upstream scene-resource decoding;
its timings cannot establish live performance.
"""
from __future__ import annotations

import argparse
import ast
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import time


HERE = Path(__file__).resolve().parent
PRIVATE = HERE / "private"
SCHEMA = "m6-024-readonly-decoded-capture-replay-v1"
PREFIX = "HUMAN_EYE_BLENDER_MCP:"


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def artifact(path):
    path = Path(path).resolve(strict=True)
    raw = path.read_bytes()
    return {"path": str(path), "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def checked(ref):
    current = artifact(ref["path"])
    if any(current[key] != ref[key] for key in ("bytes", "sha256")):
        raise ValueError("archived replay input identity changed: " + str(ref["path"]))
    return Path(current["path"])


def load_json(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate replay JSON key")
            result[key] = value
        return result
    def invalid(value):
        raise ValueError("nonfinite replay JSON value: " + value)
    result = json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=unique, parse_constant=invalid)
    encode(result)
    return result


def fresh(path, value):
    path = Path(path).resolve()
    if not path.is_relative_to((PRIVATE / "replay_inputs").resolve()):
        raise ValueError("replay freezer writes only 024/private/replay_inputs")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(encode(value) + b"\n")
    return artifact(path)


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    sys.modules[name] = result
    spec.loader.exec_module(result)
    return result


def request_envelope(raw):
    """Read the literal JSON request from archived Python; never execute it."""
    code = raw.get("params", {}).get("code")
    if raw.get("type") != "execute_code" or type(code) is not str:
        raise ValueError("not_a_native_execute_code_request")
    tree = ast.parse(code)
    found = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign) and any(isinstance(x, ast.Name) and x.id == "_request" for x in node.targets)
                and isinstance(node.value, ast.Call) and len(node.value.args) == 1
                and isinstance(node.value.args[0], ast.Constant) and type(node.value.args[0].value) is str):
            request = json.loads(node.value.args[0].value)
            if isinstance(request, dict) and isinstance(request.get("command"), str) and isinstance(request.get("params"), dict):
                found.append(request)
    if len(found) != 1:
        raise ValueError("native_request_literal_not_unique_or_unavailable")
    return found[0]


def response_envelope(raw, request):
    if raw.get("status") != "success" or raw.get("result", {}).get("executed") is not True:
        raise ValueError("archived_native_transport_not_successful")
    text = raw["result"].get("result")
    if type(text) is not str:
        raise ValueError("archived_native_stdout_unavailable")
    lines = [line[len(PREFIX):] for line in text.splitlines() if line.startswith(PREFIX)]
    if len(lines) != 1:
        raise ValueError("archived_host_envelope_not_unique")
    packet = json.loads(lines[0])
    if packet.get("id") != request.get("id") or packet.get("protocol_version") != "1.0":
        raise ValueError("archived_native_request_response_binding")
    if "error" in packet or not isinstance(packet.get("result"), dict):
        raise ValueError("archived_host_read_error: " + str(packet.get("error")))
    return packet["result"]


def selector_key(selectors):
    if type(selectors) is not list or not 1 <= len(selectors) <= 4:
        raise ValueError("archived task selectors require 1..4 exact selector objects")
    for row in selectors:
        if type(row) is not dict or set(row) not in ({"name"}, {"id"}) or any(type(x) is not str or not x for x in row.values()):
            raise ValueError("unsupported archived selector")
    return encode(selectors).decode("utf-8")


def _validate_source_geometry(capture, expected):
    if capture.get("unit") != "m" or capture.get("coordinate_frame") != "world" or capture.get("source") != "blender":
        raise ValueError("archive_capture_coordinate_contract")
    checks = {}
    for item in capture.get("meshes", []):
        wanted = expected.get(item.get("name"))
        if wanted is None:
            raise ValueError("archive_capture_object_not_in_frozen_scene")
        valid = {"object_id": item["object_id"] == wanted["object_id"],
                 "world_vertices": encode(item["vertices"]) == encode(wanted["vertices_world"]),
                 "ordered_faces": item["faces"] == wanted["triangles"]}
        if not all(valid.values()):
            raise ValueError("decoded_archive_differs_from_frozen_native_source: " + item["name"] + ": " + str(valid))
        checks[item["name"]] = {**valid, "vertices_sha256": hashlib.sha256(encode(item["vertices"])).hexdigest(),
                                "faces_sha256": hashlib.sha256(encode(item["faces"])).hexdigest()}
    if not checks:
        raise ValueError("empty_archived_capture")
    return checks


def freeze(source_root=None):
    """Seal the first actual decoded packet for each already-frozen selector.

    Default source is completed 024 diagnostic native WIRE, whose source identity
    matches current fixed inputs. Older M3 packets are not silently merged or
    rebound to current host epochs. No source is chosen using performance values.
    """
    start, cpu = time.perf_counter(), time.process_time()
    inputs = module("_024_replay_frozen_inputs", HERE / "inputs.py")
    document = inputs.load()
    scenes = document["scenes"] if isinstance(document, dict) else document
    source_root = (PRIVATE / "diagnostic" if source_root is None else Path(source_root)).resolve(strict=True)
    output_root = PRIVATE / "replay_inputs"
    if (output_root / "FREEZE.json").exists():
        receipt = load_json(output_root / "FREEZE.json")
        for ref in receipt["scenes"].values():
            checked(ref)
        return receipt
    decoder_module = module("_024_replay_exact_scene_decoder",
        PRIVATE / "runtime/A/repo/human_eye_plugin/scene_residency.py")
    pending, unsupported = {}, []
    for scene in scenes:
        scene_id = scene["id"]
        folder = source_root / scene_id
        scene_receipt = folder / "SCENE.json"
        evidence = load_json(scene_receipt)
        if evidence.get("scene") != scene_id or evidence.get("Blender_close", {}).get("process_reaped") is not True:
            raise ValueError("replay_source_not_a_completed_owned_actual_scene")
        expected = {row["name"]: row for row in inputs.scene_objects(scene)}
        decoder = decoder_module.SceneDeltaDecoder()
        selected, full, directory = {}, None, None
        records, rejected = [], []
        for wire in sorted((folder / "native/WIRE").iterdir()):
            if not wire.is_dir():
                continue
            request_path, response_path = wire / "REQUEST.bin", wire / "RESPONSE.bin"
            if not request_path.exists() or not response_path.exists():
                rejected.append({"wire": str(wire), "reason": "incomplete_archived_wire_attempt"})
                continue
            try:
                request = request_envelope(load_json(request_path))
                command = request["command"]
                if command not in ("capture", "capture_task", "capture_directory"):
                    rejected.append({"wire": str(wire), "reason": "not_a_supported_capture_read", "command": command})
                    continue
                raw = response_envelope(load_json(response_path), request)
                capture = decoder.apply(raw) if command != "capture_directory" else copy.deepcopy(raw)
                geometry = None if command == "capture_directory" else _validate_source_geometry(capture, expected)
                selection = request["params"].get("selectors") if command == "capture_task" else None
                if command == "capture_task" and capture.get("task_selection", {}).get("selectors") != selection:
                    raise ValueError("decoded_task_capture_selection_disagrees_with_request")
                packet_path = output_root / (scene_id + "_packets") / (wire.name + "_" + command + ".json")
                record = {"command": command, "params": request["params"], "wire_sequence": wire.name,
                          "request": artifact(request_path), "response": artifact(response_path),
                          "source_geometry_checks": geometry, "selection": selection,
                          "source_had_explicit_resource_payload": bool(raw.get("resources")),
                          "decoded_capture_sha256": hashlib.sha256(encode(capture)).hexdigest(),
                          "packet_path": packet_path, "capture": capture}
                records.append(record)
                if command == "capture_task":
                    selected.setdefault(selector_key(selection), record)
                elif command == "capture":
                    full = full or record
                else:
                    directory = directory or record
            except (ValueError, SyntaxError, KeyError, TypeError) as error:
                rejected.append({"wire": str(wire), "reason": str(error),
                                 "request": artifact(request_path), "response": artifact(response_path)})
        case_coverage = []
        for case in scene["cases"]:
            query = case["query"]
            available = bool(full) if query["mode"] == "source_region" else selector_key(query["objects"]) in selected
            case_coverage.append({"case": case["id"], "query": query, "available": available,
                                  "scope": "decoded archived capture replay; no actual Blender request"})
            if not available:
                unsupported.append({"scene": scene_id, "case": case["id"], "reason": "no_exact_archived_capture_for_frozen_selector"})
        if directory is None:
            unsupported.append({"scene": scene_id, "operation": "capture_directory", "reason": "diagnostic_source_has_no_directory_capture"})
        pending[scene_id] = {"scene": scene, "records": records, "selected": selected, "full": full, "directory": directory,
                             "case_coverage": case_coverage, "rejected": rejected,
                             "scene_receipt": artifact(scene_receipt), "wire_index": artifact(folder / "native/WIRE/INDEX.json")}
    output_root.mkdir(parents=True, exist_ok=True)
    manifests = {}
    for scene_id, value in pending.items():
        for row in value["records"]:
            row["decoded_capture"] = fresh(row.pop("packet_path"), row.pop("capture"))
        manifest = {"schema": SCHEMA, "scene_id": scene_id, "execution_origin": "archived_transport_replay",
                    "read_only": True, "Blender_started": False, "live_capture_performed": False,
                    "timing_scope": "ordinary production stdio/service/kernel over archived decoded captures; excludes Blender/socket/resource decode",
                    "selection_rule": "first successful exact selector packet in archived wire order; no performance selection",
                    "frozen_inputs": artifact(PRIVATE / "inputs/INPUTS.json"),
                    "scene_snapshot": value["scene"]["snapshot"], "source_scene_receipt": value["scene_receipt"],
                    "source_wire_index": value["wire_index"],
                    "selected_captures": {key: row["decoded_capture"] for key, row in value["selected"].items()},
                    "full_capture": value["full"]["decoded_capture"] if value["full"] else None,
                    "directory_capture": value["directory"]["decoded_capture"] if value["directory"] else None,
                    "source_packets": value["records"], "case_coverage": value["case_coverage"],
                    "unsupported_source_records": value["rejected"],
                    "unsupported_operations": [row for row in unsupported if row["scene"] == scene_id]}
        manifests[scene_id] = fresh(output_root / (scene_id + ".json"), manifest)
    receipt = {"schema": SCHEMA, "status": "frozen", "scenes": manifests, "unsupported": unsupported,
               "source_root": str(source_root), "new_Blender_runs": 0, "new_MCP_requests": 0,
               "wall_s": time.perf_counter()-start, "cpu_s": time.process_time()-cpu,
               "freezer": artifact(__file__)}
    fresh(output_root / "FREEZE.json", receipt)
    return receipt


class ReplayHost:
    """Complete decoded packet reader. Every unsupported operation is refused."""
    timeout_s = 30.0

    def __init__(self, manifest_path):
        self.manifest_path = Path(manifest_path).resolve(strict=True)
        self.manifest = load_json(self.manifest_path)
        if self.manifest.get("schema") != SCHEMA or self.manifest.get("execution_origin") != "archived_transport_replay":
            raise ValueError("not_a_frozen_024_decoded_replay_manifest")
        checked(self.manifest["frozen_inputs"])
        self._closed = False
        self._packets = {}
        refs = list(self.manifest["selected_captures"].values()) + [self.manifest.get("full_capture"), self.manifest.get("directory_capture")]
        for ref in refs:
            if ref is not None:
                path = checked(ref)
                self._packets[str(path)] = load_json(path)
        self.provenance = {"execution_origin": "archived_transport_replay", "manifest": artifact(self.manifest_path),
                           "live_Blender_connection": False, "live_geometry_revalidation": False,
                           "timing_eligible_for_live_performance_claim": False}

    @property
    def is_alive(self):
        return not self._closed

    def close(self):
        self._closed = True

    def _capture(self, ref, operation):
        if self._closed:
            raise RuntimeError("archived_replay_host_closed")
        if ref is None:
            raise ValueError("archived_replay_operation_unavailable: " + operation)
        return copy.deepcopy(self._packets[str(Path(ref["path"]).resolve())])

    def capture_scene(self):
        return self._capture(self.manifest.get("full_capture"), "capture_scene")

    def capture_task_scene(self, selectors):
        return self._capture(self.manifest["selected_captures"].get(selector_key(selectors)), "capture_task_exact_selectors")

    def capture_directory(self, deadline_ns, max_response_bytes):
        if type(deadline_ns) is not int or time.perf_counter_ns() >= deadline_ns:
            raise ValueError("directory_deadline_exceeded")
        packet = self._capture(self.manifest.get("directory_capture"), "capture_directory")
        if type(max_response_bytes) is not int or len(encode(packet)) > max_response_bytes:
            raise ValueError("directory_document_budget")
        return packet

    def native_observation_capabilities(self):
        return None

    def apply_action(self, *args, **kwargs):
        raise PermissionError("archived_replay_is_read_only")


def install(production_server, replay_captures):
    """Wrap only service construction; no socket, Blender or product source edit."""
    if getattr(production_server, "_qualification_replay_installed", False):
        raise ValueError("024 replay install called twice")
    path = Path(replay_captures).resolve(strict=True)
    original = production_server.construct_live_service
    def construct(config):
        host = ReplayHost(path)
        service = original(config)  # Product constructor does not open a socket.
        previous = service.host
        service.host = host
        previous.close()
        service._read_source_identity()  # Rebind host identity and fresh read context.
        service._qualification_replay = copy.deepcopy(host.provenance)
        service.record_event("qualification_archived_transport_replay", **host.provenance)
        sys.stderr.write("M6_024_ARCHIVED_TRANSPORT_REPLAY " + host.provenance["manifest"]["sha256"] + "\n")
        sys.stderr.flush()
        return service
    production_server.construct_live_service = construct
    production_server._qualification_replay_installed = True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("freeze",))
    parser.add_argument("--source-root", type=Path)
    args = parser.parse_args()
    receipt = freeze(args.source_root)
    print(json.dumps({"status": receipt["status"], "scenes": receipt["scenes"], "unsupported": receipt["unsupported"],
                      "wall_s": receipt["wall_s"]}, ensure_ascii=False, allow_nan=False))
