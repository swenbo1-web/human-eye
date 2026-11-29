"""Exercise real host classification and ordinary stdio with controlled RNA doubles."""
from __future__ import annotations

from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from human_eye_plugin import blender_host
from human_eye_plugin.blender_mcp_host import BlenderMCPHost, RPC_PREFIX
from human_eye_plugin.blender_process import HostRemoteError
from human_eye_plugin.live_service import LiveSpatialService
from human_eye_plugin.live_spatial_mcp import run_stdio_mcp_server
from verification.surface_nearest_entry_001.tests.test_surface_nearest_entry import ActualCandidateHost


ARM = None
DIRECTORY = None
RECORDS = {}
TOOL = "human_eye_scene_observe"
SHORT = "human_eye_surface_nearest"
DISPLAY = '轴 "引号" \\部件'
SESSION = "hint-007-direct-session"
SCOPE_ERROR = "acquisition_object_coverage"


def request(index, arguments, tool=TOOL):
    return {"jsonrpc": "2.0", "id": index, "method": "tools/call",
            "params": {"name": tool, "arguments": arguments}}


def original(name, **extras):
    return {"session_id": SESSION, "focal_id": name, "include_image": False,
            "query": {"mode": "surface_nearest"}, **extras}


def by_name(args):
    copied = deepcopy(args)
    value = copied.pop("focal_id")
    copied["query"]["objects"] = [{"name": value}]
    return {"name": TOOL, "arguments": copied}


def body(packet):
    block, = packet["result"]["content"]
    assert block["type"] == "text"
    return json.loads(block["text"])


def nearest_stable(value):
    keys = ("result_kind", "status", "scope", "focal", "nearest_objects", "distance_m",
            "best_known_objects", "coverage", "unresolved", "execution_authority")
    return {key: value[key] for key in keys}


class Input:
    def __init__(self, rows):
        self.rows = iter(rows)
        self.requests = []

    def readline(self, limit):
        current = next(self.rows, None)
        if current is None:
            return ""
        text = json.dumps(current, ensure_ascii=True, allow_nan=False) + "\n"
        assert len(text) <= limit
        self.requests.append(current)
        return text


class NearestNameHint(unittest.TestCase):
    def config(self, label):
        directory = DIRECTORY / label
        directory.mkdir(exist_ok=False)
        site = Path(blender_host.__file__).resolve().parents[1]
        config = directory / "CONFIG.json"
        config.write_text(json.dumps({"schema_version": "1.0", "enabled": True, "project_root": str(site),
                                     "quad_size": 64, "state_file": "STATE.json", "audit_file": "AUDIT.jsonl"}),
                          encoding="utf8")
        return config

    def stdio(self, label, host, rows, *, auto_follow=False):
        config = self.config(label)
        service = LiveSpatialService(config, host=host)
        output = io.StringIO()

        def commands():
            yield from rows
            if auto_follow:
                initial = body(json.loads(output.getvalue().splitlines()[-1]))
                args = rows[-1]["params"]["arguments"]
                correction = initial["correction"] if ARM == "B" else {
                    "same_session": by_name(args), "default_session": {
                        "name": SHORT, "arguments": {"target": {"name": args["focal_id"]}}}}
                yield {"jsonrpc": "2.0", "id": 102, "method": "tools/call",
                       "params": correction["same_session"]}
                yield {"jsonrpc": "2.0", "id": 103, "method": "tools/call",
                       "params": correction["default_session"]}

        source = Input(commands())
        run_stdio_mcp_server(service, source, output)
        packets = [json.loads(row) for row in output.getvalue().splitlines()]
        self.assertEqual([p["id"] for p in packets], [r["id"] for r in source.requests])
        self.assertFalse(service.state_path.exists())
        ledger = [json.loads(line) for line in service.audit_path.read_text(encoding="utf8").splitlines()]
        RECORDS[label] = {"requests": source.requests, "responses": packets,
                          "audit": str(service.audit_path)}
        return packets, ledger, source.requests

    def assert_error(self, packet, error, *, hint=False):
        self.assertTrue(packet["result"]["isError"])
        value = body(packet)
        self.assertEqual(value["status"], "error")
        self.assertEqual(value["error"], error)
        self.assertIs(value["automatic_retry"], False)
        self.assertIs(value["executed"], False)
        self.assertIs(value["execution_authority"], False)
        self.assertIs(value["connector_state_write_attempted"], False)
        self.assertEqual("correction" in value, hint and ARM == "B")
        return value

    def assert_no_capture_work(self, host, *, count=1):
        self.assertEqual(len(host.candidate_calls), count)
        self.assertEqual((host.scene_calls, host.selected_calls, host.name_calls, host.calls), (0, 0, 0, 0))
        for call in host.candidate_calls:
            self.assertEqual(call["evaluated_reads"], [0] * len(host.objects))
            self.assertEqual(call["mesh_expansions"], [0] * len(host.objects))
            if count:
                self.assertEqual(call["object_directory_traversals"], 1)

    def test_direct_hint_keeps_full_context_and_is_a_live_named_request(self):
        host = ActualCandidateHost((0., 2., -2., 100.))
        host.objects[0].name = host.objects[0].name_full = DISPLAY
        task_context = {"task_id": "hint-task-007", "task_run_id": "same-run"}
        args = original(DISPLAY, task_context=task_context, task_instruction="Read the nearest surface.",
                        response_detail="full")
        packets, ledger, sent = self.stdio("direct", host, [request(101, args)], auto_follow=True)
        before = self.assert_error(packets[0], SCOPE_ERROR, hint=True)
        if ARM == "B":
            hint = before["correction"]
            self.assertEqual(set(hint), {"name", "message", "same_session", "default_session"})
            self.assertEqual(hint["name"], DISPLAY)
            self.assertTrue(isinstance(hint["message"], str) and hint["message"].strip())
            self.assertEqual(hint["same_session"], by_name(args))
            self.assertEqual(hint["default_session"], {"name": SHORT, "arguments": {"target": {"name": DISPLAY}}})
            self.assertEqual(sent[1]["params"], hint["same_session"])
            self.assertEqual(sent[2]["params"], hint["default_session"])
        self.assertEqual(sent[0]["params"]["arguments"], args)
        slow, short = map(body, packets[1:])
        self.assertFalse(any(p["result"]["isError"] for p in packets[1:]))
        self.assertEqual(nearest_stable(slow), nearest_stable(short))
        self.assertEqual(slow["distance_m"], 2.)
        self.assertEqual(len(slow["nearest_objects"]), 2)
        self.assertEqual(slow["coverage"]["unresolved"], 0)
        self.assertEqual(len(host.candidate_calls), 3)
        self.assertEqual((host.scene_calls, host.selected_calls, host.name_calls, host.calls), (0, 0, 0, 0))
        first, slow_call, short_call = host.candidate_calls
        self.assertEqual((first["focal_id"], first["selector"]), (DISPLAY, None))
        self.assertEqual((first["object_directory_traversals"], first["evaluated_reads"], first["mesh_expansions"]),
                         (1, [0] * 4, [0] * 4))
        self.assertEqual((slow_call["selector"], short_call["selector"]), ({"name": DISPLAY}, {"name": DISPLAY}))
        trace_rows = {row["trace"]["annotations"].get("mcp_request_id"): row["trace"]
                      for row in ledger if row["event"] == "request_trace"}
        explicit = trace_rows[102]["correlation"]["session_id"]
        default = trace_rows[103]["correlation"]["session_id"]
        self.assertEqual(explicit, SESSION)
        self.assertTrue(default.startswith("mcp-") and default != explicit)
        for key, expected in task_context.items():
            trace = trace_rows[102]
            self.assertEqual(trace["annotations"].get(key, trace["correlation"].get(key)), expected)
        RECORDS["direct_name_error"] = {"body": before, "focal_id": DISPLAY,
                                       "attempts": host.candidate_calls}

    def test_current_exact_display_required_and_valid_id_wins(self):
        host = ActualCandidateHost()
        passing = host.focal_id
        host.objects[1].name = host.objects[1].name_full = passing
        legal, _, _ = self.stdio("valid_id", host, [request(1, original(passing))])
        got = body(legal[0])
        self.assertFalse(legal[0]["result"]["isError"])
        self.assertEqual(got["focal"]["id"], passing)
        self.assertEqual(got["focal"]["name"], "O0")
        self.assertEqual(got["distance_m"], 2.)
        self.assertNotIn("correction", got)
        self.assertEqual(len(host.candidate_calls), 1)

    def test_name_not_found_and_case_mismatch_leave_old_error(self):
        host = ActualCandidateHost()
        packets, _, _ = self.stdio("missing_names", host,
            [request(1, original("absent")), request(2, original("o0"))])
        for packet in packets:
            self.assert_error(packet, SCOPE_ERROR)
        self.assert_no_capture_work(host, count=2)

    def test_ambiguous_display_name_with_distinct_ids(self):
        host = ActualCandidateHost()
        host.objects[0].name = host.objects[1].name = "ambiguous"
        self.assertNotEqual(host.backend.object_id(host.objects[0]), host.backend.object_id(host.objects[1]))
        packets, _, _ = self.stdio("ambiguous_name", host, [request(1, original("ambiguous")),
            request(2, by_name(original("ambiguous"))["arguments"])])
        self.assert_error(packets[0], SCOPE_ERROR)
        self.assert_error(packets[1], "acquisition_selector_ambiguous")
        self.assert_no_capture_work(host, count=2)

    def test_repeat_object_ids_override_unique_name(self):
        host = ActualCandidateHost()
        host.objects[2].name_full = host.objects[1].name_full
        ids = [host.backend.object_id(obj) for obj in host.objects]
        self.assertEqual(len(set(ids)), 2)
        packets, _, _ = self.stdio("duplicate_ids", host, [request(1, original("O0")),
                                                          request(2, original(host.focal_id))])
        for packet in packets:
            self.assert_error(packet, SCOPE_ERROR)
        self.assert_no_capture_work(host, count=2)

    def test_insufficient_meshes_override_unique_name(self):
        host = ActualCandidateHost((0.,))
        packets, _, _ = self.stdio("insufficient", host, [request(1, original("O0"))])
        self.assert_error(packets[0], SCOPE_ERROR)
        self.assert_no_capture_work(host)

    def test_scan_shared_old_code_has_no_hint(self):
        host = ActualCandidateHost()
        host.objects[2].name_full = host.objects[1].name_full
        packets, _, _ = self.stdio("scan_duplicate_ids", host.backend,
            [request(1, {"include_image": False, "query": {"mode": "surface_scan", "threshold_m": 1.}})])
        self.assert_error(packets[0], SCOPE_ERROR)
        self.assertEqual(sum(obj.eval_calls + obj.mesh_calls for obj in host.objects), 0)

    def test_invalid_or_incompatible_arguments_stop_before_host(self):
        host = ActualCandidateHost()
        packets, _, _ = self.stdio("invalid_arguments", host, [
            request(1, original("   ")),
            request(2, original("O0", query={"mode": "surface_nearest", "objects": [{"name": "O0"}]})),
            request(3, original("O0", include_image=True)),
            request(4, {"focal_id": "O0", "query": {"mode": "surface_nearest"}, "include_image": False}),
            request(5, original("O0", task_context={"task_id": "missing-run"})),
        ])
        for packet in packets:
            value = body(packet)
            self.assertTrue(packet["result"]["isError"] and "correction" not in value)
            self.assertIs(value["automatic_retry"], False)
        self.assert_no_capture_work(host, count=0)

    def test_filtered_scene_scope_precedes_name_hint(self):
        host = ActualCandidateHost()
        host.backend.object_names = frozenset({"O1"})
        packets, _, _ = self.stdio("ineligible_scope", host, [request(1, original("O0"))])
        self.assert_error(packets[0], "object_names must cover every scene mesh, including hidden meshes")
        self.assert_no_capture_work(host)

    def test_scene_replacement_resolves_only_current_name(self):
        host = ActualCandidateHost()
        old = host.backend.scene
        new_host = ActualCandidateHost()
        new_host.backend.scene.session_uid = old.session_uid + 1
        new_host.backend.scene.objects[0].name = new_host.backend.scene.objects[0].name_full = DISPLAY
        host.backend.bpy.context.scene = new_host.backend.scene
        host.backend.bpy.context.view_layer = new_host.backend.view_layer
        # The two calls exercise scene-switch input and the original exact target;
        # replacing the object does not make the old display label current.
        packets, _, _ = self.stdio("scene_replacement", host.backend, [
            request(1, original("O0")), request(2, original(DISPLAY))])
        self.assert_error(packets[0], SCOPE_ERROR)
        self.assert_error(packets[1], SCOPE_ERROR, hint=True)
        self.assertIs(host.backend.scene, new_host.backend.scene)

    def test_tcp_fixed_host_envelope_from_original_capture_failure(self):
        site = Path(blender_host.__file__).resolve().parents[1]
        remote = BlenderMCPHost(site)
        base = ActualCandidateHost()
        remote._resident_ready = True
        named = SimpleNamespace(_resident_tag=remote._resident_tag, _mcp_resident_host=base)
        raw = []

        def exchange(payload):
            data = json.loads(payload)
            self.assertEqual(data["type"], "execute_code")
            stream = io.StringIO()
            with redirect_stdout(stream):
                exec(data["params"]["code"], {})
            native = stream.getvalue()
            self.assertTrue(native.startswith(RPC_PREFIX) and native.endswith("\n"))
            message = json.loads(native[len(RPC_PREFIX):])
            raw.append(message)
            return {"status": "success", "result": {"executed": True, "result": native}}

        with patch.dict(sys.modules, {remote._resident_slot: named}), patch.object(remote, "_exchange", exchange):
            packets, _, _ = self.stdio("tcp_envelope", remote, [request(1, original("O0"))])
        self.assertEqual(len(raw), 1)
        self.assertEqual(raw[0]["error"]["message"], SCOPE_ERROR)
        self.assertIs(raw[0]["error"]["mutation_uncertain"], False)
        self.assertEqual(raw[0]["error"].get("nearest_name"), "O0" if ARM == "B" else None)
        self.assert_error(packets[0], "BlenderHostError: " + SCOPE_ERROR, hint=True)
        self.assert_no_capture_work(base)
        RECORDS["tcp_envelope"]["original_native_wire"] = raw

    def test_remote_annotation_mismatched_value_or_nonordinary_scope_is_ignored(self):
        base = ActualCandidateHost()
        invalid = [
            (TOOL, original("O0"), {"type": "BlenderHostError", "message": SCOPE_ERROR,
                                    "mutation_uncertain": False, "nearest_name": "O1"}),
            (TOOL, original("O0"), {"type": "BlenderHostError", "message": SCOPE_ERROR,
                                    "mutation_uncertain": True, "nearest_name": "O0"}),
            (TOOL, original("O0"), {"type": "OtherError", "message": SCOPE_ERROR,
                                    "mutation_uncertain": False, "nearest_name": "O0"}),
            (SHORT, {"target": {"id": "O0"}}, {"type": "BlenderHostError", "message": SCOPE_ERROR,
                                              "mutation_uncertain": False, "nearest_name": "O0"}),
        ]
        for i, (tool, args, data) in enumerate(invalid):
            with self.subTest(i=i), patch.object(base, "capture_nearest_candidates", side_effect=HostRemoteError(data)):
                packets, _, _ = self.stdio("remote_annotation_" + str(i), base, [request(1, args, tool)])
                self.assert_error(packets[0], data["type"] + ": " + data["message"])
