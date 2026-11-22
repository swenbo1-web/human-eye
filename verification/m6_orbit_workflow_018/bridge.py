"""Matched stdio geometry tools over one isolated orbit-editing session."""

import argparse
import base64
import contextlib
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import struct
import sys
import time
import uuid

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from bridge_executor import execute, legacy

import numpy as np

PAYLOAD_ID = re.compile(r"p[0-9a-f]{32}")
OPERATION_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")


class PublicError(ValueError):
    """A diagnostic safe to include in a model-facing tool response."""


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".next")
    temporary.write_text(json.dumps(value, ensure_ascii=True, allow_nan=False, indent=2) + "\n",
                         encoding="utf8", newline="\n")
    temporary.replace(path)


def read(path):
    return json.loads(Path(path).read_bytes())


def identity(path):
    path = Path(path).resolve()
    raw = path.read_bytes()
    return dict(path=str(path), bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode("utf8")).hexdigest()


def owned(path, root):
    path = Path(path)
    path = (path if path.is_absolute() else root / path).resolve()
    if not path.is_relative_to(root):
        raise ValueError("artifact_outside_isolated_directory")
    return path


def adapter_module(path):
    path = Path(path).resolve()
    spec = importlib.util.spec_from_file_location("_orbit018_adapter", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def tool(name, description, properties=None, required=()):
    return dict(name=name, description=description, inputSchema=dict(type="object",
                properties=properties or {}, required=list(required), additionalProperties=False))


def schemas(route):
    ref = dict(type="string", pattern="^p[0-9a-f]{32}$")
    tools = [
        tool("images", "View the common input images, or current saved views after an edit."),
        tool("state", "Read the current version, pending-save flag and saved operation receipts."),
        tool("inspect", "Inspect the current native Blender geometry, selected source IDs and geometric audit fields.",
             dict(source_ids=dict(type="array", items=dict(type="integer")),
                  fields=dict(type="array", items=dict(type="string")))),
        tool("execute_python", "Run bounded NumPy/SciPy Python on current geometry. V and V0 are current and initial world coordinates, faces are triangles, source_ids preserve asset identity, I_ids are editable and protected_ids must remain fixed. G contains all public numeric arrays, including reference-side selection and object transform. read_image_pixels(role) reads a delivered PNG. save_edit(ids, values, mode='positions_world' or 'displacements_world') creates a version-bound payload. Use preview to view it and submit_edit to save it.",
             dict(code=dict(type="string")), ("code",)),
        tool("preview", "Render matched views from the current saved model or a temporary copy containing a current-version payload. Rendering a candidate leaves the saved version unchanged.",
             dict(payload_id=ref)),
        tool("submit_edit", "Save a version-bound payload and independently reopen the result. Provide payload_id, or zero=true for an explicit unchanged save, together with observed version and a unique operation_id. Retry an uncertain save with the identical arguments or query state.",
             dict(payload_id=ref, zero=dict(type="boolean"), expected_version=dict(type="integer", minimum=0),
                  operation_id=dict(type="string", pattern="^[A-Za-z0-9_-]{1,64}$")),
             ("expected_version", "operation_id")),
        tool("save_readback", "Independently reopen the current saved model and return actual technical checks."),
    ]
    if route == "m6":
        tools.append(tool("m6_preview", "Calculate an optional current-version geometry candidate within the same editable region. The returned payload can be inspected, rendered and submitted with the common tools.",
                          dict(include_rows=dict(type="boolean"))))
    return tools


def require_args(arguments, allowed, required=()):
    if not isinstance(arguments, dict) or not set(required) <= set(arguments) <= set(allowed):
        raise PublicError("invalid_arguments")


def public_image(row):
    return {key: row[key] for key in ("role", "bytes", "sha256", "width", "height", "mimeType", "camera") if key in row}


def image_row(path, item):
    observed = identity(path)
    raw = Path(path).read_bytes()
    if raw[:8] != b"\x89PNG\r\n\x1a\n" or raw[12:16] != b"IHDR":
        raise ValueError("bound_image_requires_PNG")
    width, height = struct.unpack(">II", raw[16:24])
    row = dict(observed, role=item["role"], width=width, height=height, mimeType="image/png")
    if "camera" in item:
        row["camera"] = item["camera"]
    for key in ("bytes", "sha256", "width", "height"):
        if key in item and item[key] != row[key]:
            raise ValueError("image_identity_changed")
    return row


def compact_receipt(result):
    fields = ("version", "status", "operation_id", "independently_reopened", "idempotent_receipt",
              "native_vertex_assignments", "zero_rows_skipped")
    output = {key: result[key] for key in fields if key in result}
    quality = result.get("quality", result.get("technical"))
    if isinstance(quality, dict):
        output["technical"] = dict(status=quality.get("status"), checks=quality.get("checks", {}),
            actual_changed_vertices=quality.get("displacement", {}).get("changed_vertices",
                                    quality.get("actual_changed_vertices")))
    return output


def neutral_public(value):
    """Reject accidental exposure of private absolute filesystem locations."""
    if isinstance(value, dict):
        for item in value.values():
            neutral_public(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            neutral_public(item)
    elif isinstance(value, str) and re.search(r"(?:[A-Za-z]:[/\\]|\\\\)", value):
        raise ValueError("absolute_private_path_in_public_response")
    return value


class Bridge:
    def __init__(self, options):
        self.options = options
        self.case = options.case.resolve()
        self.session = options.session.resolve()
        self.audit = options.audit.resolve()
        private = HERE / "private"
        if any(not path.is_relative_to(private) for path in (self.case, self.session, self.audit)):
            raise ValueError("bridge_directories_must_belong_to_owned_batch")
        if self.case == self.session or self.session.is_relative_to(self.case) or self.case.is_relative_to(self.session):
            raise ValueError("case_and_session_must_be_separate")
        if self.audit.is_relative_to(self.case):
            raise ValueError("audit_must_be_outside_common_input")
        self.adapter = adapter_module(options.adapter)
        self.task = read(self.case / "task.json")
        self.initial_images = self.load_images(self.task["images"], self.case)
        if len(self.initial_images) != self.task.get("image_count", len(self.task["images"])):
            raise ValueError("image_count_mismatch")
        if any(not Path(row["path"]).is_relative_to(self.case / "images") for row in self.initial_images):
            raise ValueError("initial_images_must_belong_to_case_images")
        self.initial_hashes = [identity(self.case / name) for name in ("task.json", "input.npz")]
        self.public_task = dict(self.task)
        self.public_task["images"] = [public_image(row) for row in self.initial_images]
        neutral_public(self.public_task)
        self.audit.mkdir(parents=True, exist_ok=False)
        self.payloads = self.session / "payloads"
        self.payloads.mkdir(exist_ok=True)
        self.registry_path = self.session / "payload_registry.json"
        self.registry = read(self.registry_path) if self.registry_path.exists() else {}
        self.started = time.perf_counter()
        self.calls = []
        self.tools = schemas(options.route)
        self.state()

    def remaining(self):
        return self.options.deadline_epoch - time.time()

    def state(self):
        result = self.adapter.load_state(self.session)
        if type(result.get("version")) is not int or result["version"] < 0:
            raise ValueError("invalid_session_version")
        result = dict(result)
        for key in ("current_npz", "initial_npz", "current_blend"):
            result[key] = str(owned(result[key], self.session))
        return result

    def load_images(self, items, folder):
        rows = []
        for item in items:
            path = owned(item["path"], folder)
            rows.append(image_row(path, item))
        if not rows or len({row["role"] for row in rows}) != len(rows):
            raise ValueError("nonempty_unique_image_roles_required")
        return rows

    def initial_unchanged(self):
        files = self.initial_hashes + self.initial_images
        return all(identity(row["path"])["sha256"] == row["sha256"] for row in files)

    def validate_payload(self, path, state):
        with np.load(path, allow_pickle=False) as packet, np.load(state["initial_npz"], allow_pickle=False) as initial:
            modes = set(packet.files) & {"positions_world", "displacements_world"}
            if len(modes) != 1 or set(packet.files) != {"source_ids", *modes}:
                raise PublicError("invalid_sparse_payload_fields")
            ids, values = packet["source_ids"], packet[next(iter(modes))]
            if ids.ndim != 1 or ids.dtype.kind not in "iu" or not len(ids) or len(np.unique(ids)) != len(ids):
                raise PublicError("source_ids_must_be_nonempty_unique_integers")
            if not np.isin(ids, initial["I_ids"]).all():
                raise PublicError("source_ids_outside_editable_region")
            if values.shape != (len(ids), 3) or values.dtype.kind not in "fiu" or not np.isfinite(values).all():
                raise PublicError("payload_values_must_be_finite_N_by_3")

    def register(self, path, state, origin):
        path = owned(path, self.session)
        self.validate_payload(path, state)
        ident = "p" + uuid.uuid4().hex
        destination = self.payloads / (ident + ".npz")
        destination.write_bytes(path.read_bytes())
        record = dict(payload_id=ident, observed_version=state["version"], origin=origin,
                      source_geometry=identity(state["current_npz"]), file=identity(destination))
        self.registry[ident] = record
        write(self.registry_path, self.registry)
        return record

    def register_created(self, ident, state):
        if not isinstance(ident, str) or not PAYLOAD_ID.fullmatch(ident):
            raise ValueError("invalid_worker_payload_identifier")
        path = self.payloads / (ident + ".npz")
        self.validate_payload(path, state)
        record = dict(payload_id=ident, observed_version=state["version"], origin="model_calculation",
                      source_geometry=identity(state["current_npz"]), file=identity(path))
        if ident in self.registry and self.registry[ident] != record:
            raise ValueError("payload_identifier_rebound")
        self.registry[ident] = record
        write(self.registry_path, self.registry)

    def lookup(self, ident, version, state):
        if not isinstance(ident, str) or ident not in self.registry:
            raise PublicError("unknown_payload")
        record = self.registry[ident]
        if record["observed_version"] != version:
            raise PublicError("stale_payload")
        path = owned(record["file"]["path"], self.payloads)
        if identity(path) != record["file"]:
            raise ValueError("registered_payload_changed")
        if version == state["version"] and record["source_geometry"] != identity(state["current_npz"]):
            raise PublicError("payload_source_geometry_changed")
        return path

    def snapshot(self, state, images):
        started, cpu = time.perf_counter(), time.process_time()
        folder = self.session / "snapshots" / ("v" + str(state["version"]))
        manifest_path = folder / "manifest.json"
        sources = [identity(state["current_npz"]), identity(state["initial_npz"])]
        hit = manifest_path.exists()
        if hit:
            descriptor = read(manifest_path)
            if descriptor["binding"]["sources"] != sources or identity(descriptor["path"])["sha256"] != descriptor["sha256"]:
                raise ValueError("snapshot_source_or_packet_changed")
        else:
            with np.load(state["current_npz"], allow_pickle=False) as current, np.load(state["initial_npz"], allow_pickle=False) as initial:
                fields = {key: current[key] for key in current.files if current[key].dtype.kind in "biuf"}
                fields["vertices"] = current["vertices_world"] if "vertices_world" in current else current["vertices"]
                fields["initial_vertices"] = initial["vertices_world"] if "vertices_world" in initial else initial["vertices"]
                for key in ("I_ids", "protected_ids"):
                    fields[key] = initial[key]
                fields["F_ids"] = initial["F_source_ids"] if "F_source_ids" in initial else initial.get("F_ids", initial["I_ids"])
                for key in initial.files:
                    if key not in fields and initial[key].dtype.kind in "biuf":
                        fields[key] = initial[key]
            if not {"faces", "source_ids", "I_ids", "protected_ids"} <= set(fields):
                raise ValueError("required_geometry_packet_fields_missing")
            folder.mkdir(parents=True, exist_ok=False)
            packet = folder / "geometry.npz"
            np.savez(packet, **fields)
            binding = dict(version=state["version"], session_key=hashlib.sha256(str(self.session).casefold().encode()).hexdigest(),
                           sources=sources, schema={key: dict(dtype=str(value.dtype), shape=list(value.shape)) for key, value in fields.items()})
            descriptor = dict(identity(packet), binding=binding, cache_key=digest(binding))
            write(manifest_path, descriptor)
        cost = dict(cache_hit=hit, wall_s=time.perf_counter() - started, CPU_s=time.process_time() - cpu,
                    packet_bytes=descriptor["bytes"])
        return dict(version=state["version"], array_packet=descriptor, image_inputs=images,
                    case_path=str(self.case), snapshot_cost=cost)

    def render(self, state, payload=None):
        binding = dict(version=state["version"], saved=identity(state["current_blend"]),
                       geometry=identity(state["current_npz"]), payload=identity(payload) if payload else None)
        root = self.session / "preview" / digest(binding)[:24]
        manifest = root / "manifest.json"
        if manifest.exists():
            result = read(manifest)
            if result["binding"] != binding:
                raise ValueError("preview_binding_changed")
            rows = self.load_images(result["images"], self.session / "preview")
            return rows, dict(cache_hit=True, render_invoked=False, manifest=identity(manifest))
        attempt = sum(path.is_dir() for path in root.glob("attempt*"))
        output = root / ("attempt" + str(attempt).zfill(2))
        output.mkdir(parents=True, exist_ok=False)
        args = dict(expected_version=state["version"], payload_path=str(payload) if payload else None,
                    payload_sha256=identity(payload)["sha256"] if payload else None, output_dir=str(output),
                    deadline_epoch=self.options.deadline_epoch)
        result = self.adapter.preview(self.session, args)
        rows = self.load_images(result["images"], output)
        if self.state() != state or identity(state["current_blend"]) != binding["saved"] or identity(state["current_npz"]) != binding["geometry"]:
            raise ValueError("preview_modified_saved_state")
        write(manifest, dict(binding=binding, images=rows, callback=result))
        return rows, dict(cache_hit=False, render_invoked=True, manifest=identity(manifest))

    def fit_images(self, state):
        if state["version"] == 0:
            return self.initial_images, dict(cache_hit=True, render_invoked=False)
        rows, cost = self.render(state)
        current = {row["role"]: row for row in rows}
        combined = [current.pop(row["role"], row) for row in self.initial_images]
        return combined + list(current.values()), cost

    def image_result(self, rows, state, kind):
        result = dict(images=[public_image(row) for row in rows], version=state["version"],
                      delivery_kind=kind, transport="native_MCP_ImageContent")
        blocks = []
        for row in rows:
            actual = identity(row["path"])
            if actual != {key: row[key] for key in actual}:
                raise ValueError("image_changed_before_delivery")
            blocks.append(dict(type="image", data=base64.b64encode(Path(row["path"]).read_bytes()).decode("ascii"), mimeType="image/png"))
        return result, dict(images=rows), blocks, False

    def dispatch(self, name, args, folder, record):
        if name not in {item["name"] for item in self.tools}:
            raise PublicError("tool_unavailable")
        state = self.state()
        version = state["version"]
        if name == "images":
            require_args(args, ())
            rows, cost = self.fit_images(state)
            record["preview"] = cost
            return self.image_result(rows, state, "initial_views" if version == 0 else "saved_views")
        if name == "state":
            require_args(args, ())
            return dict(version=version, pending=bool(state.get("pending")),
                        operations=[compact_receipt(row) for row in state.get("operations", [])]), state, [], False
        if name == "inspect":
            require_args(args, ("source_ids", "fields"))
            if "source_ids" in args and (not isinstance(args["source_ids"], list) or any(type(value) is not int for value in args["source_ids"])):
                raise PublicError("integer_source_id_list_required")
            if "fields" in args and (not isinstance(args["fields"], list) or any(not isinstance(value, str) for value in args["fields"])):
                raise PublicError("field_name_list_required")
            before = [identity(state[key]) for key in ("current_blend", "current_npz")]
            result = self.adapter.inspect(self.session, dict(args, deadline_epoch=self.options.deadline_epoch))
            if self.state() != state or before != [identity(state[key]) for key in ("current_blend", "current_npz")]:
                raise ValueError("inspect_modified_saved_state")
            return result["public"], result, [], False
        if name == "preview":
            require_args(args, ("payload_id",))
            payload = self.lookup(args["payload_id"], version, state) if "payload_id" in args else None
            rows, cost = self.render(state, payload)
            record["preview"] = cost
            return self.image_result(rows, state, "candidate_preview" if payload else "saved_preview")
        if name == "execute_python":
            require_args(args, ("code",), ("code",))
            if not isinstance(args["code"], str) or len(args["code"]) > 40000:
                raise PublicError("bounded_code_string_required")
            rows, cost = self.fit_images(state)
            snapshot = self.snapshot(state, rows)
            record.update(preview=cost, snapshot=snapshot["snapshot_cost"])
            result, execution = execute(args["code"], snapshot, self.public_task, self.payloads, folder / "python",
                timeout_s=min(self.options.python_timeout_s, max(0.001, self.remaining())), output_chars=self.options.python_output_chars)
            for item in result.get("created_payloads", []):
                self.register_created(item["payload_id"], state)
            record["execution"] = execution
            public = {key: result[key] for key in ("stdout", "stderr", "created_payloads", "observed_version", "truncated") if key in result}
            for key in ("stdout", "stderr"):
                public[key] = re.sub(r"(?:[A-Za-z]:[/\\]|\\\\)\S+", "[isolated path]", public.get(key, ""))
            if result.get("error") is not None:
                public.update(error="numeric_execution_failed", error_kind=result["error"]["type"])
            return public, execution, [], result.get("error") is not None
        if name == "submit_edit":
            require_args(args, ("payload_id", "zero", "expected_version", "operation_id"), ("expected_version", "operation_id"))
            expected, op = args["expected_version"], args["operation_id"]
            if type(expected) is not int or expected < 0 or not isinstance(op, str) or not OPERATION_ID.fullmatch(op):
                raise PublicError("invalid_operation_or_version")
            if ("payload_id" in args) == (args.get("zero") is True) or "zero" in args and type(args["zero"]) is not bool:
                raise PublicError("provide_payload_or_explicit_zero")
            ident = args.get("payload_id")
            if ident is None:
                ident = "p" + digest(dict(version=expected, operation=op))[:32]
                if ident not in self.registry:
                    if expected != version:
                        raise PublicError("stale_version")
                    with np.load(state["initial_npz"], allow_pickle=False) as initial:
                        selected = initial["I_ids"][:1]
                    np.savez_compressed(self.payloads / (ident + ".npz"), source_ids=selected,
                                        displacements_world=np.zeros((1, 3), dtype=np.float64))
                    self.register_created(ident, state)
                    self.registry[ident]["origin"] = "explicit_zero"
                    write(self.registry_path, self.registry)
            path = self.lookup(ident, expected, state)
            result = self.adapter.submit_edit(self.session, path, expected, op)
            write(folder / "CALLBACK_RESULT.json", result)
            if result.get("independently_reopened") is not True:
                raise ValueError("submission_missing_actual_independent_readback")
            record.update(payload_id=ident, payload_origin=self.registry[ident]["origin"], operation_id=op)
            public = compact_receipt(result)
            return public, dict(operation=result, payload=self.registry[ident]), [], result.get("status") not in ("saved_and_independently_read", "pass")
        if name == "save_readback":
            require_args(args, ())
            result = self.adapter.save_readback(self.session)
            write(folder / "CALLBACK_RESULT.json", result)
            if result.get("independently_reopened") is not True:
                raise ValueError("readback_missing_actual_independent_reopen")
            return compact_receipt(result), result, [], False
        require_args(args, ("include_rows",))
        if "include_rows" in args and type(args["include_rows"]) is not bool:
            raise PublicError("boolean_include_rows_required")
        before = [identity(state[key]) for key in ("current_blend", "current_npz")]
        result = self.adapter.m6_preview(self.session, dict(args, expected_version=version,
                                                         deadline_epoch=self.options.deadline_epoch))
        if result["observed_version"] != version or self.state() != state or before != [identity(state[key]) for key in ("current_blend", "current_npz")]:
            raise ValueError("proposal_version_or_saved_state_changed")
        if result.get("payload_path") is None:
            public = dict(status="failed", observed_version=version, facts=result.get("facts", {}),
                          error="geometry_preview_unavailable")
            return public, dict(callback=result, registered=False), [], True
        item = self.register(result["payload_path"], state, "m6_preview")
        public = dict(payload_id=item["payload_id"], observed_version=version, facts=result.get("facts", {}))
        if args.get("include_rows"):
            with np.load(item["file"]["path"], allow_pickle=False) as packet:
                public.update({key: packet[key].tolist() for key in packet.files})
        record["proposal"] = dict(payload_id=item["payload_id"], origin="m6_preview")
        return public, dict(payload=item, callback=result), [], False

    def call(self, params):
        started, cpu = time.perf_counter(), time.process_time()
        index = len(self.calls) + 1
        folder = self.audit / ("tool_" + str(index).zfill(2))
        folder.mkdir(exist_ok=False)
        write(folder / "REQUEST.json", params)
        name, args = params.get("name"), params.get("arguments", {})
        record = dict(index=index, name=name, status="running")
        try:
            if index > self.options.max_tool_calls:
                raise PublicError("fixed_tool_call_budget_exhausted")
            if self.remaining() <= 0:
                raise PublicError("fixed_session_deadline_exhausted")
            if not self.initial_unchanged():
                raise ValueError("common_input_identity_changed")
            with contextlib.redirect_stdout(sys.stderr):
                payload, private, blocks, error = self.dispatch(name, args, folder, record)
            neutral_public(payload)
            write(folder / "PRIVATE_RESULT.json", private)
            record["status"] = "tool_error" if error else "completed"
        except PublicError as exc:
            payload, blocks, error = dict(error=str(exc)), [], True
            record["status"] = "rejected"
        except Exception as exc:
            write(folder / "PRIVATE_ERROR.json", dict(type=type(exc).__name__, message=str(exc)))
            payload, blocks, error = dict(error="tool_execution_failed", follow_up="Query state if a save receipt is uncertain."), [], True
            record["status"] = "failed"
        write(folder / "COMPLETE_RESULT.json", payload)
        complete = json.dumps(payload, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
        result = dict(content=[dict(type="text", text=complete), *blocks], isError=error)
        record.update(wall_s=time.perf_counter() - started, CPU_s=time.process_time() - cpu,
            public_text_UTF8_bytes=len(complete.encode()), public_image_count=len(blocks),
            public_image_bytes=sum(row["bytes"] for row in payload.get("images", [])),
            image_base64_bytes=sum(len(block["data"]) for block in blocks), truncated=payload.get("truncated", False),
            image_delivery_kind=payload.get("delivery_kind"), image_version=payload.get("version"))
        self.calls.append(record)
        write(folder / "RESPONSE.json", result)
        write(folder / "COST.json", record)
        self.save(False)
        return result

    def save(self, closed):
        write(self.audit / "BRIDGE_RESULT.json", dict(route=self.options.route, closed=closed, calls=self.calls,
            process_id=os.getpid(), process_metrics=legacy.lifetime_metrics(), wall_s=time.perf_counter() - self.started,
            source_unchanged=self.initial_unchanged(), images_unchanged=self.initial_unchanged(),
            initial_input_identities_before=self.initial_hashes, initial_input_identities_after=[identity(row["path"]) for row in self.initial_hashes],
            image_inputs=self.initial_images, payload_registry=list(self.registry.values()), actual_state=self.state(),
            scope="Per-session numerical workers and native adapter callbacks. CPython file guard inherited from 010; no OS sandbox certification."))

    def serve(self):
        try:
            for raw in sys.stdin.buffer:
                try:
                    request = json.loads(raw)
                except (UnicodeError, json.JSONDecodeError):
                    self.reply(dict(jsonrpc="2.0", id=None, error=dict(code=-32700, message="parse_error")))
                    continue
                if not isinstance(request, dict) or request.get("jsonrpc") != "2.0" or not isinstance(request.get("method"), str):
                    self.reply(dict(jsonrpc="2.0", id=request.get("id") if isinstance(request, dict) else None,
                                    error=dict(code=-32600, message="invalid_request")))
                    continue
                ident, method = request.get("id"), request["method"]
                if ident is None:
                    continue
                params = request.get("params", {})
                if method == "initialize":
                    result = dict(protocolVersion=params.get("protocolVersion", "2024-11-05"),
                                  capabilities=dict(tools=dict(listChanged=False)), serverInfo=dict(name="task_geometry", version="018"))
                elif method == "tools/list":
                    result = dict(tools=self.tools)
                elif method == "tools/call" and isinstance(params, dict):
                    result = self.call(params)
                elif method == "ping":
                    result = {}
                else:
                    self.reply(dict(jsonrpc="2.0", id=ident, error=dict(code=-32601, message="method_unavailable")))
                    continue
                response = dict(jsonrpc="2.0", id=ident, result=result)
                if method == "tools/call":
                    self.calls[-1]["stdio_response_UTF8_bytes"] = len(self.encoded(response))
                    write(self.audit / ("tool_" + str(len(self.calls)).zfill(2)) / "COST.json", self.calls[-1])
                    self.save(False)
                self.reply(response)
        finally:
            self.save(True)

    @staticmethod
    def encoded(response):
        return (json.dumps(response, ensure_ascii=True, allow_nan=False) + "\n").encode("utf8")

    def reply(self, response):
        sys.stdout.buffer.write(self.encoded(response))
        sys.stdout.buffer.flush()


def prepare(case, session, adapter):
    """Use the trusted creator once, then validate the isolated v0 packet layout."""
    case, session = Path(case).resolve(), Path(session).resolve()
    if any(not path.is_relative_to(HERE / "private") for path in (case, session)):
        raise ValueError("prepared_directories_must_belong_to_owned_batch")
    if session.is_relative_to(case) or case.is_relative_to(session):
        raise ValueError("case_and_session_must_be_separate")
    if session.exists():
        raise ValueError("fresh_session_directory_required")
    before = [identity(case / name) for name in ("task.json", "input.npz")]
    module = adapter_module(adapter)
    result = module.prepare_session(case, session)
    state = module.load_state(session)
    if state["version"] != 0 or state.get("operations") != [] or state.get("pending") is not None:
        raise ValueError("pristine_session_state_required")
    for key in ("current_npz", "initial_npz", "current_blend"):
        owned(state[key], session)
    if identity(owned(state["initial_npz"], session))["sha256"] != before[1]["sha256"]:
        raise ValueError("session_initial_packet_must_equal_common_input")
    if before != [identity(row["path"]) for row in before]:
        raise ValueError("creator_changed_common_input")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", type=Path, required=True)
    parser.add_argument("--session", type=Path, required=True)
    parser.add_argument("--audit", type=Path)
    parser.add_argument("--route", choices=("native", "m6"), default="native")
    parser.add_argument("--adapter", type=Path, default=HERE / "adapter.py")
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--max-tool-calls", type=int, default=16)
    parser.add_argument("--deadline-epoch", type=float, default=time.time() + 7200)
    parser.add_argument("--python-timeout-s", type=float, default=45)
    parser.add_argument("--python-output-chars", type=int, default=8000)
    args = parser.parse_args()
    if args.prepare:
        prepare(args.case, args.session, args.adapter)
        return
    if args.audit is None or args.max_tool_calls < 1 or args.python_timeout_s <= 0 or args.python_output_chars < 1:
        parser.error("positive limits and an audit directory are required")
    Bridge(args).serve()


if __name__ == "__main__":
    main()
