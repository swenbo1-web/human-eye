"""Reproduce the old natural-task argument assertion before the integration merge."""

import argparse
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import subprocess
import sys
import types
import unittest


PREMERGE = "M4-ACTIVE-OBSERVATION-VISIBLE-FOCUS-001"
PREMERGE_SOURCE = "79665c01f66fce9e441f516f4d68b34b84389b13a043336e0ce634f859af82d6"
TEST = Path("verification/test_active_observation_service.py")
METHOD = "test_mode_schema_and_arguments_are_explicit"
OBSOLETE = "{'task_instruction': 'select panel'}, "


def load(path, name):
    spec = spec_from_file_location(name, path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def helpers():
    return load(Path(__file__).with_name("run_isolated.py"), "registered_and_wheel_copy_isolation")


def child(work, variant):
    utility = helpers()
    sys.path.insert(0, str(work))
    path = work / TEST
    raw = path.read_bytes()
    source = raw.decode("utf8")
    utility.need(source.count(OBSOLETE) == 1, "original stale validation assertion not unique")
    checking = source if variant == "original" else source.replace(OBSOLETE, "", 1)
    test = types.ModuleType("actual_targeted_active_observation_service")
    test.__file__ = str(path)
    exec(compile(checking, str(path), "exec"), test.__dict__)
    ran = unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite([test.ActiveObservationServiceTests(METHOD)]))
    if variant == "original":
        return 0 if ran.wasSuccessful() else 1
    utility.need(ran.testsRun == 1 and ran.wasSuccessful(), "unchanged old conflict and registry validations failed")

    from human_eye_plugin import live_spatial_mcp
    actual_source = Path(live_spatial_mcp.__file__).resolve()
    utility.need(actual_source == work / "human_eye_plugin/live_spatial_mcp.py", "targeted host loaded unrelated product")
    fixture = test.ActiveObservationServiceTests(METHOD)
    fixture.setUp()
    try:
        server = live_spatial_mcp.LiveSpatialMCPServer(fixture.service)
        args = {"query": {"mode": "active_observation"}, "task_instruction": "select panel"}
        base = {"jsonrpc": "2.0", "id": 7, "method": "tools/call"}
        tx = {**base, "params": {"name": "human_eye_scene_observe", "arguments": args}}
        rx = server.handle_jsonrpc_message(tx)
        body = json.loads(rx["result"]["content"][0]["text"])
        current_task = body["facts"]["task_focus"]
        utility.need(rx["id"] == tx["id"] and not rx["result"]["isError"]
                     and body["status"] == current_task["status"] == "unknown"
                     and current_task["reason"] == "unsupported_instruction"
                     and [c["type"] for c in rx["result"]["content"]] == ["text"] and not body["frames"]
                     and fixture.host.captures == 0 and fixture.compute_calls == 0
                     and not any(e[0] == "active_observation_render_attempt" for e in fixture.events),
                     "unsupported_task_failed_to_return_current_typed_zero_host_and_no_image_response")
        tool_list = server.handle_jsonrpc_message({"jsonrpc": "2.0", "id": 8, "method": "tools/list"})
        schema, = [row["inputSchema"] for row in tool_list["result"]["tools"] if row["name"] == "human_eye_scene_observe"]
        utility.need(schema["properties"]["task_instruction"]["type"] == "string",
                     "ordinary live argument field is absent from public natural-task schema")
        wire_index = []
        for selector in ({"objects": [{"name": "Panel"}]}, {"focus": {"source_triangle_index": 0}}):
            conflicting = {**args, "query": {"mode": "active_observation", **selector}}
            sent = {**base, "params": {"name": "human_eye_scene_observe", "arguments": conflicting}}
            returned = server.handle_jsonrpc_message(sent)
            utility.need(returned["id"] == sent["id"] and returned["result"]["isError"]
                         and [c["type"] for c in returned["result"]["content"]] == ["text"],
                         "natural-language field enabled conflicting explicit user-specified geometry")
            wire_index.append({"TX": sent, "RX": returned})
        utility.need(fixture.host.captures == 0 and fixture.compute_calls == 0, "unsupported_or_conflicting_task_read_host")
        print(json.dumps({"passed": True, "updated_only_obsolete_reject_field": "task_instruction",
            "unsupported_plain_request": {"TX": tx, "RX": rx},
            "still_rejected_conflicting_explicit_requests": wire_index,
            "actual_task_instruction_schema": schema["properties"]["task_instruction"],
            "original_test_sha256": sha256(raw).hexdigest(), "derived_test_source_sha256": sha256(checking.encode()).hexdigest(),
            "runtime_mcp_member_sha256": utility.snapshot(actual_source)["sha256"],
            "host_captures": fixture.host.captures, "rasters": 0, "models": 0}),
            flush=True)
    finally:
        fixture.doCleanups()
    return 0


def attempt(utility, out, work, python, label, variant):
    folder = out / label
    folder.mkdir()
    env = utility.clean_env(folder)
    argv = [str(python), "-IB", "-X", "utf8", str(Path(__file__).resolve()), "child", str(work), variant]
    process = subprocess.run(argv, cwd=work, env=env, capture_output=True, timeout=30)
    for name, data in (("STDOUT.bin", process.stdout), ("STDERR.bin", process.stderr)):
        utility.write(folder / name, data)
    row = {"process_exit": process.returncode, "variant": variant, "argv": argv, "temporary_source_root": str(work),
           "raw_stdout": utility.snapshot(folder / "STDOUT.bin"), "raw_stderr": utility.snapshot(folder / "STDERR.bin"),
           "source_mcp": utility.snapshot(work / "human_eye_plugin/live_spatial_mcp.py"),
           "source_test": utility.snapshot(work / TEST)}
    if variant == "current":
        utility.need(process.returncode == 0, "targeted current natural task proof failed/" + label)
        parsed = json.loads(process.stdout)
        utility.need(parsed["passed"] and row["source_test"]["sha256"] == parsed["original_test_sha256"]
                     and row["source_mcp"]["sha256"] == parsed["runtime_mcp_member_sha256"],
                     "targeted proof did not read same runtime and raw test source")
        row["protocol_evidence"] = parsed
    utility.save(folder / "RESULT.json", row)
    return row, utility.snapshot(folder / "RESULT.json")


def parent(batch, repo):
    utility = helpers()
    p = batch / "preflight/portable"
    output = p / "natural_task_targeted"
    output.mkdir()
    prev = batch.parent / PREMERGE / "preflight/INSTALL_CUSTODY.json"
    old = json.loads(prev.read_bytes())
    utility.need(old["passed"] and old["candidate_commit"] == utility.PUBLIC_HARNESS and old["source_sha256"] == PREMERGE_SOURCE,
                 "premerge candidate archived installed source/protocol identity changed")
    prior_site = Path(old["installation"]["path"])
    original_members = utility.source_rows(prior_site, old["source_manifest"])
    utility.need(len(original_members) == 147, "wrong preintegration source manifest")
    held = output / "PREMERGE"
    held.mkdir()
    materialized = utility.isolated_source(held, repo, utility.PUBLIC_HARNESS, prior_site, original_members, utility.clean_env(held))
    inputs = {k: json.loads((p / k / "START.json").read_bytes()) for k in ("A", "B")}
    python = Path(inputs["A"]["argv"][0])
    utility.need(python == Path(inputs["B"]["argv"][0]), "same isolated dependencies not used across arms")
    work = {**{k: Path(v["cwd"]) for k, v in inputs.items()}, "PREMERGE": materialized}
    full = {k: utility.snapshot(p / k / "RESULT.json") for k in ("A", "B")}
    results = {}
    for name, variant in (("A", "original"), ("PREMERGE", "original"), ("B", "original"), ("PREMERGE", "current"), ("B", "current")):
        label = name + "_" + variant
        results[label] = attempt(utility, output, work[name], python, label, variant)
    baseline, premerge, b, pre_current, b_current = [pair[0] for pair in results.values()]
    utility.need(baseline["process_exit"] == pre_current["process_exit"] == b_current["process_exit"] == 0
                 and premerge["process_exit"] == b["process_exit"] == 1,
                 "original validation assertion did not reproduce before the integration merge")
    signature = (b"(extra={'task_instruction': 'select panel'})", b"AssertionError: ValueError not raised")
    for row in (premerge, b):
        stderr = Path(row["raw_stderr"]["path"]).read_bytes()
        utility.need(all(phrase in stderr for phrase in signature)
                     and b"Ran 1 test " in stderr and b"FAILED (failures=1)" in stderr, "failure differential was not exact")
    utility.need(len({row["source_test"]["sha256"] for row, _ in results.values()}) == 1
                 and premerge["source_mcp"]["sha256"] == original_members["human_eye_plugin/live_spatial_mcp.py"]["sha256"]
                 and b["source_mcp"]["sha256"] == inputs["B"]["arm_runtime_source_manifest"]["human_eye_plugin/live_spatial_mcp.py"]["sha256"],
                 "same exact targeted test or installed source was not used")
    p_actual, b_actual = (x["protocol_evidence"] for x in (pre_current, b_current))
    portable_test = {k: b_actual[k] for k in ("original_test_sha256", "derived_test_source_sha256", "host_captures",
                                               "rasters", "models", "actual_task_instruction_schema")}
    utility.need(all(p_actual[k] == v for k, v in portable_test.items()),
                 "unsupported-natural instruction schema or prehost behavior changed with integration")
    report = {"passed": True, "actual_raw_baseline_outcomes": {"A_expected_reject_test_passed": True,
                "premerge_M4_same_obsolete_assertion_failed": True, "B_same_obsolete_assertion_failed": True},
              "original_test_case": METHOD, **portable_test,
              "unsupported_natural_task_is_typed_unknown": True, "reason": "unsupported_instruction",
              "conflicting_tasks_still_rejected_before_host": True, "original_current_public_scanner_or_git_tree_modified": False,
              "actual_premerge_installed_release": utility.snapshot(prev), "premerge_source_sha256": PREMERGE_SOURCE,
              "unmodified_complete_A_B": full, "closed_case_evidence": {name: pair[1] for name, pair in results.items()},
              "witness_source": utility.snapshot(__file__)}
    utility.save(output / "RESULT.json", report)
    print(json.dumps(utility.snapshot(output / "RESULT.json"), ensure_ascii=False))


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "child":
        raise SystemExit(child(Path(sys.argv[2]).resolve(strict=True), sys.argv[3]))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", type=Path)
    parser.add_argument("repo", type=Path)
    args = parser.parse_args()
    parent(args.batch.resolve(strict=True), args.repo.resolve(strict=True))
