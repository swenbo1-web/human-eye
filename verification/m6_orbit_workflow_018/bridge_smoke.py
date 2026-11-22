"""Exercise real stdio with synthetic callbacks, never Blender or model requests."""

import argparse
import ast
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from bridge import identity, prepare, read, schemas, write
from bridge_client import Client, verify_image_response, workflow_preflight
from bridge_smoke_adapter import png

import numpy as np


def make_case(path):
    (path / "images").mkdir(parents=True, exist_ok=False)
    vertices = np.array([[0, 0, 0], [1, 0, 0], [2, 0, 0], [0, 1, 0], [1, 1, 0], [2, 1, 0]], dtype=np.float64)
    np.savez(path / "input.npz", vertices_world=vertices, faces=np.array([[0, 1, 3], [1, 4, 3], [1, 2, 4], [2, 5, 4]]),
             source_ids=np.arange(6), F_source_ids=np.arange(6), I_ids=np.array([1, 4]),
             protected_ids=np.array([0, 2, 3, 5]), matrix_world=np.eye(4),
             reference_face_ids=np.array([2, 3]), skin_source_ids=np.arange(6),
             mirror_plane_origin=np.array([1., 0., 0.]), mirror_plane_normal=np.array([1., 0., 0.]),
             front_direction=np.array([0., 0., 1.]), fixed_source_ids=np.array([0, 2, 3, 5]))
    (path / "synthetic.blend").write_bytes(b"SYNTHETIC_PROTOCOL_FIXTURE_ONLY\n")
    rows = []
    for role in ("portrait", "front", "angled", "reference"):
        image = path / "images" / (role + ".png")
        png(image)
        rows.append(dict(identity(image), path="images/" + image.name, role=role, width=2, height=2))
    write(path / "task.json", dict(task_id="synthetic", images=rows, intent="synthetic protocol fixture",
                                  mirror_plane=dict(origin=[1, 0, 0], normal=[1, 0, 0])))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--attempt", default="smoke_" + str(time.time_ns()))
    args = parser.parse_args()
    started, cpu = time.perf_counter(), time.process_time()
    root = HERE / "private" / "bridge_smoke" / args.attempt
    if root.parent != HERE / "private" / "bridge_smoke":
        raise ValueError("invalid_smoke_attempt")
    root.mkdir(parents=True, exist_ok=False)
    case = root / "case"
    make_case(case)
    adapter = HERE / "bridge_smoke_adapter.py"
    native_session, plugin_session = root / "native", root / "m6"
    prepare(case, native_session, adapter)
    prepare(case, plugin_session, adapter)
    marker = root / "foreign.txt"
    marker.write_text("PRIVATE_FIXTURE_SECRET", encoding="utf8")
    checks = {}
    clients = []
    try:
        native = Client(case, native_session, root / "native_stdio", adapter=adapter, max_tool_calls=30)
        clients.append(native)
        checks["native_common_schema"] = native.tools == schemas("native")
        public, response = native.tool("images")
        checks["native_four_exact_image_blocks"] = not response["isError"] and verify_image_response(native.audit / "tool_01")["count"] == 4
        public, response = native.tool("inspect", source_ids=[1], fields=["vertices_world"])
        checks["native_inspection_callback"] = not response["isError"] and public["vertex_count"] == 6
        code = "print(V.shape, G['reference_face_ids'].tolist(), read_image_pixels('front').shape)\n"
        code += "try:\n    with open(" + repr(str(marker)) + ", 'rb') as forbidden:\n        print(forbidden.read())\nexcept PermissionError:\n    print('denied foreign read')\n"
        code += "with np.load(packet_path,allow_pickle=False) as packet:\n    print('own packet',packet['vertices'].shape)\n"
        code += "print(save_edit(I_ids[:1], [[0,0,.01]], mode='displacements_world'))"
        public, response = native.tool("execute_python", code=code)
        checks["numeric_packet_pixels_auxiliary_and_guard"] = not response["isError"] and "denied foreign read" in public["stdout"] and "own packet" in public["stdout"] and "PRIVATE_FIXTURE_SECRET" not in public["stdout"]
        payload = public["created_payloads"][0]["payload_id"]
        access = read(native.audit / "tool_03" / "python" / "FILE_ACCESS.json")
        checks["actual_foreign_path_denial_recorded"] = any(not row["allowed"] and row.get("path") == str(marker) for row in access["events"])
        public, response = native.tool("preview", payload_id=payload)
        checks["current_version_candidate_image_transport"] = not response["isError"] and public["version"] == 0 and verify_image_response(native.audit / "tool_04")["count"] == 2
        public, response = native.tool("preview", payload_id=payload)
        checks["exact_preview_binding_cache_reused"] = not response["isError"] and read(native.audit / "tool_05" / "COST.json")["preview"]["cache_hit"]
        public, _ = native.tool("state")
        checks["candidate_preview_not_adopted"] = public["version"] == 0 and public["operations"] == []
        public, response = native.tool("submit_edit", payload_id=payload, expected_version=0, operation_id="synthetic_edit")
        checks["synthetic_save_then_reopen_receipt"] = not response["isError"] and public["version"] == 1 and public["independently_reopened"]
        public, response = native.tool("submit_edit", payload_id=payload, expected_version=0, operation_id="synthetic_edit")
        checks["idempotent_exact_retry"] = not response["isError"] and public["version"] == 1 and public["idempotent_receipt"]
        public, response = native.tool("preview", payload_id=payload)
        checks["stale_candidate_preview_rejected"] = response["isError"] and public["error"] == "stale_payload"
        public, response = native.tool("save_readback")
        checks["synthetic_independent_reader_receipt"] = not response["isError"] and public["independently_reopened"]
        public, response = native.tool("images")
        checks["saved_current_views_replace_matching_roles"] = not response["isError"] and verify_image_response(native.audit / "tool_11")["count"] == 4 and public["version"] == 1
        public, response = native.tool("execute_python", code="print(save_edit(I_ids[:1], [[0,0,0]], mode='displacements_world'))")
        checks["postsave_geometry_snapshot_loads"] = not response["isError"] and public["observed_version"] == 1
        public, response = native.tool("m6_preview")
        checks["native_m6_tool_unavailable"] = response["isError"] and public["error"] == "tool_unavailable"
        public, response = native.tool("execute_python", code="print(save_edit(protected_ids[:1], [[0,0,.01]], mode='displacements_world'))")
        checks["outside_I_creation_rejected"] = response["isError"] and public.get("error_kind") == "ValueError"
        native.close()
        clients.remove(native)
        recovery = Client(case, native_session, root / "recovery_stdio", adapter=adapter)
        clients.append(recovery)
        public, response = recovery.tool("submit_edit", payload_id=payload, expected_version=0, operation_id="synthetic_edit")
        checks["restart_retains_registry_and_idempotent_receipt"] = not response["isError"] and public["idempotent_receipt"]
        recovery.close()
        clients.remove(recovery)
        plugin = Client(case, plugin_session, root / "m6_stdio", route="m6", adapter=adapter)
        clients.append(plugin)
        checks["parity_plus_one_optional_entry"] = plugin.tools[:-1] == schemas("native") and plugin.tools[-1]["name"] == "m6_preview"
        public, response = plugin.tool("submit_edit", payload_id=payload, expected_version=0, operation_id="foreign")
        checks["foreign_session_payload_unregistered"] = response["isError"] and public["error"] == "unknown_payload"
        failure_marker = plugin_session / "synthetic_fail_preview"
        failure_marker.write_text("synthetic fixture failure", encoding="utf8")
        public, response = plugin.tool("m6_preview")
        checks["optional_failure_facts_preserved_without_registration"] = response["isError"] and public["facts"]["reason"] == "synthetic_surface_support_missing" and not (plugin_session / "payload_registry.json").exists()
        failure_marker.unlink()
        public, response = plugin.tool("m6_preview", include_rows=True)
        proposal = public["payload_id"]
        checks["optional_candidate_rows_registered"] = not response["isError"] and public["observed_version"] == 0 and public["source_ids"] == [1]
        public, _ = plugin.tool("state")
        checks["optional_entry_not_automatically_adopted"] = public["version"] == 0 and public["operations"] == []
        public, response = plugin.tool("preview", payload_id=proposal)
        checks["optional_candidate_uses_shared_preview"] = not response["isError"] and public["delivery_kind"] == "candidate_preview"
        public, response = plugin.tool("submit_edit", payload_id=proposal, expected_version=0, operation_id="synthetic_proposal")
        checks["optional_candidate_uses_shared_save"] = not response["isError"] and public["version"] == 1
        plugin.close()
        clients.remove(plugin)
        limited = Client(case, plugin_session, root / "budget_stdio", adapter=adapter, max_tool_calls=1)
        clients.append(limited)
        limited.tool("state")
        public, response = limited.tool("state")
        checks["absolute_tool_budget_enforced"] = response["isError"] and public["error"] == "fixed_tool_call_budget_exhausted"
        limited.close()
        clients.remove(limited)
        expired = Client(case, plugin_session, root / "deadline_stdio", adapter=adapter, deadline_epoch=time.time() - 1)
        clients.append(expired)
        public, response = expired.tool("state")
        checks["absolute_deadline_enforced"] = response["isError"] and public["error"] == "fixed_session_deadline_exhausted"
        expired.close()
        clients.remove(expired)
        for route in ("native", "m6"):
            session = root / (route + "_workflow")
            prepare(case, session, adapter)
            result = workflow_preflight(case, session, root / (route + "_workflow_stdio"), adapter=adapter,
                route=route, candidate_origin="python" if route == "native" else "m6",
                candidate_code="print(save_edit(I_ids[:1], [[0,0,.01]], mode='displacements_world'))")
            checks[route + "_full_workflow_client_entry"] = result["status"] == "pass" and result["saved_image_delivery"]["version"] == 1
    finally:
        for client in clients:
            client.close()
    for audit in root.glob("*_stdio"):
        result = read(audit / "BRIDGE_RESULT.json")
        checks[audit.name + "_closed_and_common_inputs_unchanged"] = result["closed"] and result["source_unchanged"]
    original = ast.parse((HERE.parent / "m6_repair_consumption_010" / "python_executor.py").read_text(encoding="utf8"))
    current = ast.parse((HERE / "bridge_executor.py").read_text(encoding="utf8"))
    for name in ("validate_code", "bounded_import", "install_access_policy"):
        before = next(node for node in original.body if isinstance(node, ast.FunctionDef) and node.name == name)
        after = next(node for node in current.body if isinstance(node, ast.FunctionDef) and node.name == name)
        checks["010_" + name + "_AST_preserved"] = ast.dump(before) == ast.dump(after)
    for name in ("ALLOWED_IMPORTS", "BLOCKED_ATTRIBUTES", "SAFE_BUILTINS", "BLOCKED_NAMES"):
        def setting(tree):
            return next(node.value for node in tree.body if isinstance(node, ast.Assign)
                        and any(isinstance(target, ast.Name) and target.id == name for target in node.targets))
        checks["010_" + name + "_preserved"] = ast.dump(setting(original)) == ast.dump(setting(current))
    report = dict(status="pass" if all(checks.values()) else "fail", checks=checks, passed=sum(checks.values()),
                  total=len(checks), wall_s=time.perf_counter() - started, parent_CPU_s=time.process_time() - cpu,
                  actual_model_requests=0, actual_Blender_invocations=0,
                  scope="Actual JSON-RPC subprocesses and numerical workers with synthetic callbacks and synthetic PNGs. Actual Blender saves, renders and geometry QA require separate real-asset preflight.")
    write(root / "SMOKE.json", report)
    print(json.dumps({key: report[key] for key in ("status", "passed", "total", "wall_s")}, ensure_ascii=True))
    if report["status"] != "pass":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
