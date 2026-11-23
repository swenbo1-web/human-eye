"""028 owned native host, using the unchanged archived metered worker.

Import and preflight never start Blender. Only start() can create a process;
the caller supplies its exclusive-window authorization and original deadline.
"""
from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import socket
import struct
import sys
import time
import traceback
import uuid


HERE = Path(__file__).resolve().parent
DEFAULT_MANIFEST = HERE / "private/source/SOURCE.json"
DEFAULT_BLENDER = Path("D:/Tools/blender5.2/blender.exe")
ASSET_SHA256 = "7f6452d1d706a9f2db31126eb3aa7d08622e37a28abb9610992006bad5f5ad66"
BLENDER_SHA256 = "284f4041f98e113f3dc10654a7193ffaaa9bfdfec8b87fa116620a48b5f6d4cb"
PINNED_BLOBS = {
    "pose_native_metered": "51665ddfc0c0e16ed1ea62f83f89c4c288edbd3a",
    "wire_meter": "3f2bd9b3b609a658cf78f388933e164250171b54",
    "export_snapshot": "8c3a0aaec304c05c49d6ac518d051ede8cfa3d61",
    "pose_patch": "51e9e46c3b506cbf739250a4f21ca3d3051d4aff",
    "base_snapshot": "81ed08c985cd07285756f4e3271f9378363d36af",
    "edit_snapshot": "0f902b01da0a86c01f2a7d3259b6647a19f61658",
}
FILE_ALIASES = {
    "pose_native_metered": "pose_native_metered.py", "wire_meter": "wire_meter.py",
    "asset": "assembly.blend", "pose_patch": "POSE_PATCH.json",
    "export_snapshot": "export_snapshot.py", "base_snapshot": "BASE_SNAPSHOT.json",
    "edit_snapshot": "EDIT_SNAPSHOT.json",
}


def _need(condition, reason):
    if not condition:
        raise ValueError("live028_" + reason)


def _encoded(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("ascii") + b"\n"


def _save(path, value):
    path = Path(path)
    with path.open("xb") as out:
        raw = _encoded(value)
        out.write(raw)
        out.flush()
        os.fsync(out.fileno())
    _need(path.read_bytes() == raw, "receipt_readback")
    return artifact(path)


def artifact(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return dict(path=str(path), bytes=path.stat().st_size, sha256=digest)


def _error(exc):
    return dict(type=type(exc).__name__, message=str(exc), traceback=traceback.format_exc())


def _check(deadline_ns):
    _need(type(deadline_ns) is int and time.perf_counter_ns() < deadline_ns,
          "original_deadline")


def _source_paths(source_manifest):
    if source_manifest is None:
        source_manifest = DEFAULT_MANIFEST
    if isinstance(source_manifest, (str, Path)):
        path = Path(source_manifest).resolve(strict=True)
        doc = json.loads(path.read_bytes())
        base = path.parent
        manifest_ref = artifact(path)
    else:
        _need(type(source_manifest) is dict, "source_manifest")
        doc = source_manifest
        base = HERE
        manifest_ref = None
    entries = doc.get("files", doc.get("sources", doc))
    if isinstance(entries, list):
        entries = {Path(row["path"]).name: row for row in entries}
    _need(type(entries) is dict, "source_entries")
    paths, refs = {}, {}
    for key, filename in FILE_ALIASES.items():
        row = entries.get(key, entries.get(filename))
        _need(row is not None, "missing_source_" + key)
        row = dict(path=str(row)) if isinstance(row, (str, Path)) else row
        path = Path(row["path"])
        if not path.is_absolute():
            path = base / path
        path = path.resolve(strict=True)
        current = artifact(path)
        for field in ("sha256", "bytes"):
            _need(field not in row or row[field] == current[field], "source_descriptor_" + key)
        if key in PINNED_BLOBS:
            raw = path.read_bytes()
            blob = hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()
            _need(blob == PINNED_BLOBS[key], "frozen_git_blob_" + key)
            current["git_blob"] = blob
        else:
            _need(current["sha256"] == ASSET_SHA256 and current["bytes"] == 711300,
                  "frozen_asset")
        paths[key], refs[key] = path, current
    _need(paths["wire_meter"] == paths["pose_native_metered"].with_name("wire_meter.py"),
          "meter_sibling_binding")
    _need(json.loads(paths["pose_patch"].read_bytes()) ==
          {"object_name": "Obj_008", "location_z_delta_m": -.00075}, "frozen_pose")
    return paths, dict(manifest=manifest_ref, files=refs)


def preflight(source_manifest=None, *, blender=DEFAULT_BLENDER):
    """Check immutable helper/asset/executable bytes without importing a worker."""
    begun = time.perf_counter_ns()
    _, binding = _source_paths(source_manifest)
    binary = artifact(blender)
    _need(binary["sha256"] == BLENDER_SHA256, "frozen_blender_executable")
    return dict(schema="live028-host-preflight-v1", passed=True, launched=False,
                sources=binding, blender=binary, elapsed_ns=time.perf_counter_ns() - begun)


def _load_helper(path):
    name = "_live028_archived_native_" + uuid.uuid4().hex
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def process_identity(pid):
    """Observe an explicitly supplied PID. Does not enumerate or close processes."""
    _need(os.name == "nt", "windows_identity_required")
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                                wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel.QueryFullProcessImageNameW.restype = wintypes.BOOL
    kernel.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    kernel.GetProcessTimes.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        size = wintypes.DWORD(32768)
        image = ctypes.create_unicode_buffer(size.value)
        if not kernel.QueryFullProcessImageNameW(handle, 0, image, ctypes.byref(size)):
            raise ctypes.WinError(ctypes.get_last_error())
        stamps = [wintypes.FILETIME() for _ in range(4)]
        if not kernel.GetProcessTimes(handle, *[ctypes.byref(s) for s in stamps]):
            raise ctypes.WinError(ctypes.get_last_error())
        return dict(pid=pid, image_path=image.value, observed_ns=time.perf_counter_ns(),
                    creation_filetime=(stamps[0].dwHighDateTime << 32) | stamps[0].dwLowDateTime)
    finally:
        kernel.CloseHandle(handle)


def port_identity(host, port, pid):
    """Independent IPv4 TCP owner table observation; does not connect to the host."""
    _need(os.name == "nt", "windows_port_proof_required")
    class Row(ctypes.Structure):
        _fields_ = [(key, wintypes.DWORD) for key in
                    ("state", "local_addr", "local_port", "remote_addr", "remote_port", "pid")]
    iphlp = ctypes.WinDLL("iphlpapi", use_last_error=True)
    api = iphlp.GetExtendedTcpTable
    api.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.ULONG), wintypes.BOOL,
                    wintypes.ULONG, ctypes.c_int, wintypes.ULONG]
    api.restype = wintypes.DWORD
    size = wintypes.ULONG(0)
    result = api(None, ctypes.byref(size), False, socket.AF_INET, 5, 0)
    _need(result in (0, 122), "tcp_table_size_" + str(result))
    data = ctypes.create_string_buffer(size.value)
    result = api(data, ctypes.byref(size), False, socket.AF_INET, 5, 0)
    _need(result == 0, "tcp_table_read_" + str(result))
    count = wintypes.DWORD.from_buffer(data).value
    _need(4 + count * ctypes.sizeof(Row) <= size.value, "tcp_table_bounds")
    rows = []
    for index in range(count):
        row = Row.from_buffer(data, 4 + index * ctypes.sizeof(Row))
        actual_host = socket.inet_ntoa(struct.pack("<I", row.local_addr))
        actual_port = socket.ntohs(row.local_port & 0xffff)
        if actual_host == host and actual_port == port:
            rows.append(dict(host=actual_host, port=actual_port, pid=int(row.pid), state=int(row.state)))
    return dict(host=host, port=port, expected_pid=pid, observed_ns=time.perf_counter_ns(),
                rows=rows, owned_listener=any(row["pid"] == pid and row["state"] == 2 for row in rows),
                any_listener=any(row["state"] == 2 for row in rows), api="GetExtendedTcpTable/OWNER_PID_ALL")


def _bind_snapshot(actual, reference):
    ignored = ("pid", "blend_filepath")
    left = {k: v for k, v in actual.items() if k not in ignored}
    right = {k: v for k, v in reference.items() if k not in ignored}
    _need(left == right, "snapshot_differs_frozen_reference")
    return dict(passed=True, ignored_fields=list(ignored),
                geometry_and_source_sha256=hashlib.sha256(_encoded(left).rstrip(b"\n")).hexdigest(),
                object_count=len(actual["objects"]), counts=actual["counts"])


def verify_edit(before, after):
    """Record exact before/after changes; frozen snapshot binding supplies values."""
    previous = {obj["name"]: obj for obj in before["objects"]}
    current = {obj["name"]: obj for obj in after["objects"]}
    _need(previous.keys() == current.keys() and len(previous) == 24, "edit_object_identity")
    changed = [name for name in previous if previous[name] != current[name]]
    _need(changed == ["Obj_008"], "edit_only_registered_object")
    a, b = previous["Obj_008"], current["Obj_008"]
    allowed = {"location", "matrix_world", "matrix_local", "matrix_basis", "vertices_world"}
    _need({k: v for k, v in a.items() if k not in allowed} ==
          {k: v for k, v in b.items() if k not in allowed}, "edit_mesh_display_nontransform_unchanged")
    _need(a["location"][:2] == b["location"][:2], "edit_xy_location_unchanged")
    matrix_changes = {}
    for key in ("matrix_world", "matrix_local", "matrix_basis"):
        cells = [[i, j] for i in range(4) for j in range(4) if a[key][i][j] != b[key][i][j]]
        _need(cells == [[2, 3]], "edit_only_z_matrix_" + key)
        matrix_changes[key] = dict(before=a[key], after=b[key], changed_cells=cells,
                                   actual_z_delta=b[key][2][3] - a[key][2][3])
    for key in before:
        if key not in ("objects", "pid", "blend_filepath"):
            _need(before[key] == after[key], "edit_scene_field_" + key)
    return dict(passed=True, changed_objects=changed, unchanged_other_objects=23,
                requested_location_z_delta_m=-.00075, actual_local_z_delta_m=b["location"][2] - a["location"][2],
                old_location=a["location"], new_location=b["location"], matrices=matrix_changes,
                native_mesh_topology_material_names_display_and_other_fields_unchanged=True,
                exact_full_snapshot_reference_binding_required=True,
                material_node_protection="unchanged original worker _scene_state fingerprint and accepted edit fingerprint")


class LiveHost:
    @classmethod
    def start(cls, *, workspace, deadline_ns, exclusive_window, source_manifest=None,
              blender=DEFAULT_BLENDER, max_calls=128):
        begun = time.perf_counter_ns()
        _need(type(exclusive_window) is str and bool(exclusive_window.strip()), "exclusive_window_token_required")
        _check(deadline_ns)
        workspace = Path(workspace).resolve()
        _need(workspace.is_relative_to(HERE) and not workspace.exists(), "new_owned_workspace_required")
        workspace.parent.mkdir(parents=True, exist_ok=True)
        attempt = workspace.with_name(workspace.name + "_HOST_START_ATTEMPT.json")
        _save(attempt, dict(schema="live028-host-start-attempt-v1", started_ns=begun,
                            original_deadline_ns=deadline_ns, exclusive_window=exclusive_window,
                            workspace=str(workspace), launcher_pid=os.getpid(), automatic_retries=0))
        self = cls()
        self._native = None
        self._snapshots = {}
        self.close_result = None
        self.edit_receipt = None
        try:
            self._paths, self._binding = _source_paths(source_manifest)
            binary = artifact(blender)
            _need(binary["sha256"] == BLENDER_SHA256, "frozen_blender_executable")
            _check(deadline_ns)
            helper = _load_helper(self._paths["pose_native_metered"])
            self._native = helper.NativeSession.start(blender=str(blender), asset=self._paths["asset"],
                workspace=workspace, deadline_ns=deadline_ns, condition="P", max_calls=max_calls,
                expected_asset_sha256=ASSET_SHA256, qa_pose_patch=self._paths["pose_patch"])
            self.workspace, self.ready, self.process = self._native.workspace, self._native.ready, self._native.process
            self.config = self._native.config
            self.host, self.port = self._native.host, self._native.port
            self._owned_pid = self.process.pid
            self._identity = process_identity(self._owned_pid)
            _need(os.path.normcase(str(Path(self._identity["image_path"]).resolve())) ==
                  os.path.normcase(str(Path(blender).resolve())), "owned_process_executable")
            port = port_identity(self.host, self.port, self._owned_pid)
            _need(port["owned_listener"], "owned_port_listener")
            self.start_receipt = dict(schema="live028-owned-start-v1", passed=True, sources=self._binding,
                blender=binary, original_deadline_ns=deadline_ns, exclusive_window=exclusive_window,
                launcher_pid=os.getpid(), owned_process=self._identity, popen_pid=self.process.pid,
                command=self.process.args, port_proof=port, ready=self.ready,
                elapsed_ns=time.perf_counter_ns() - begun, automatic_retries=0)
            _save(workspace / "HOST_START.json", self.start_receipt)
            _check(deadline_ns)
            return self
        except BaseException as exc:
            failure = _error(exc)
            if self._native is not None:
                try:
                    failure["owned_cleanup"] = self._native.close()
                except BaseException as cleanup:
                    failure["cleanup_error"] = _error(cleanup)
            failure.update(started_ns=begun, ended_ns=time.perf_counter_ns(), original_deadline_ns=deadline_ns)
            _save(workspace.with_name(workspace.name + "_HOST_START_FAILURE.json"), failure)
            raise

    def run(self, code, *, timeout_s=30):
        _need(self.close_result is None, "already_closed")
        return self._native.run(code, timeout_s=timeout_s)

    def snapshot(self, state, *, output=None, label=None):
        state = state.upper()
        _need(state in ("BASE", "REPEAT", "EDIT"), "snapshot_state")
        _need(state != "EDIT" or self.edit_receipt is not None, "edit_receipt_required")
        _need(state == "EDIT" or self.edit_receipt is None, "base_after_edit")
        target = self.workspace.parent if output is None else Path(output).resolve()
        _need(target.is_relative_to(HERE), "snapshot_output_owned_scope")
        target.mkdir(parents=True, exist_ok=True)
        label = state if label is None else label
        _need(type(label) is str and label and Path(label).name == label, "snapshot_label")
        begun = time.perf_counter_ns()
        receipt = self.run(self._paths["export_snapshot"].read_text(encoding="utf8"), timeout_s=30)
        _save(target / (label + "_SNAPSHOT_RECEIPT.json"), receipt)
        response = receipt["response"]
        _need(response.get("status") == "success", "snapshot_response")
        actual = json.loads(response["result"]["result"])
        _save(target / (label + "_ACTUAL_SNAPSHOT.json"), actual)
        _need(actual["pid"] == self._owned_pid and
              Path(actual["blend_filepath"]).resolve() == Path(self.config["asset_copy"]).resolve(), "snapshot_owned_pid_path")
        reference_key = "edit_snapshot" if state == "EDIT" else "base_snapshot"
        reference = json.loads(self._paths[reference_key].read_bytes())
        binding = _bind_snapshot(actual, reference)
        binding.update(state=state, source_reference=artifact(self._paths[reference_key]),
                       actual_snapshot=artifact(target / (label + "_ACTUAL_SNAPSHOT.json")),
                       elapsed_ns=time.perf_counter_ns() - begun)
        _save(target / (label + "_SOURCE_BINDING.json"), binding)
        if state == "EDIT":
            edit = verify_edit(self._snapshots["BASE"], actual)
            _save(target / (label + "_NATIVE_EDIT_VERIFICATION.json"), edit)
        self._snapshots[state] = actual
        self.last_snapshot_receipt = receipt
        return actual

    def qa_advance(self, *, timeout_s=30):
        _need(self.close_result is None, "already_closed")
        _need("BASE" in self._snapshots, "independent_before_snapshot_required")
        begun = time.perf_counter_ns()
        _save(self.workspace / "HOST_EDIT_ATTEMPT.json", dict(started_ns=begun, automatic_retries=0,
            original_deadline_ns=self.config["deadline_ns"], target="Obj_008", requested_z_delta_m=-.00075))
        try:
            receipt = self._native.qa_advance(timeout_s=timeout_s)
            self.edit_receipt = receipt
            _save(self.workspace / "HOST_EDIT_RECEIPT.json", dict(original_helper_receipt=receipt,
                elapsed_ns=time.perf_counter_ns() - begun, automatic_retries=0))
            return receipt
        except BaseException as exc:
            _save(self.workspace / "HOST_EDIT_FAILURE.json", dict(error=_error(exc),
                elapsed_ns=time.perf_counter_ns() - begun, automatic_retries=0,
                disposition="unknown or failed edit is never replayed; inspect original helper files"))
            raise

    edit_once = qa_advance

    def events(self):
        path = self.workspace / "WORKER_EVENTS.jsonl"
        return [json.loads(line) for line in path.read_bytes().splitlines() if line] if path.exists() else []

    def status(self):
        return self._native.status()

    def close(self):
        if self.close_result is not None:
            return self.close_result
        begun = time.perf_counter_ns()
        _need(self.process is self._native.process and self.process.pid == self._owned_pid,
              "only_original_owned_popen_close")
        result = self._native.close()
        self.close_result = result
        proof = dict(schema="live028-owned-close-proof-v1", original_close=result,
                     owned_pid=self._owned_pid, original_process_identity=self._identity,
                     elapsed_ns=time.perf_counter_ns() - begun,
                     port_proof=port_identity(self.host, self.port, self._owned_pid),
                     source_files_unchanged=all(artifact(path)["sha256"] == self._binding["files"][key]["sha256"]
                                                for key, path in self._paths.items()),
                     worker_events=self.events(), status=self.status())
        proof["passed"] = bool(result["process_reaped"] and result["exit_code"] == 0 and
                               result["error"] is None and proof["source_files_unchanged"] and
                               not proof["port_proof"]["owned_listener"])
        _save(self.workspace / "HOST_CLOSE_PROOF.json", proof)
        return result


start_native = LiveHost.start


def snapshot(native, state, output):
    return native.snapshot(state, output=output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--blender", type=Path, default=DEFAULT_BLENDER)
    parser.add_argument("--preflight", action="store_true", required=True)
    args = parser.parse_args()
    print(json.dumps(preflight(args.source_manifest, blender=args.blender), indent=2))


if __name__ == "__main__":
    main()
