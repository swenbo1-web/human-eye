"""Freeze only the two contract cases, archived prompts and installed runtime.

The run plan contains no answers. Exact independent geometry is in a sibling
private scoring directory and must not be exposed to the consumer.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
from time import perf_counter_ns
import tomllib


HERE = Path(__file__).resolve().parent
VERIFY = HERE.parents[1]
RUNS = Path("D:/HumanEye/runs")
RAW = RUNS / "M6-PLUGIN-FIRST-CALL-MODELS-008/inputs"
ENTRY001 = RUNS / "M6-PLUGIN-FIRST-ANSWER-001"
ENTRY006 = RUNS / "M6-PLUGIN-006-DESKTOP-ACTIVATION/consumer"
RELEASE = "9.7.2+k049ne002mm006"
SOURCE = "3227b50f63de0af593184e9426b4afb437b879a13379e27e1e0168caac62ec8d"
WHEEL = "7b5c445c5ba0aecd7c48e2a438bfc471d89597ebe7ddfe94e36c24368a49f96c"
PROJECT = Path("D:/hefe")
CONTRACT = "7b91be76ec38ea888309e9086d0e5c8a4a6e6020"
TOOLS = {
    "human_eye_scene_observe", "human_eye_arm_twist_observe", "human_eye_clearance_segment",
    "human_eye_transform", "human_eye_connection_status", "human_eye_surface_nearest",
}
GROUPS = (
    ("B02", ("sol", "terra", "luna")),
    ("X3", ("sol", "luna", "terra")),
    ("B02", ("terra", "luna", "sol")),
    ("X3", ("luna", "terra", "sol")),
    ("B02", ("luna", "sol", "terra")),
    ("X3", ("terra", "sol", "luna")),
)


def read(p):
    return json.loads(Path(p).read_bytes())


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        sha = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": sha}


def checked(ref):
    p = Path(ref["path"]).resolve()
    if any(pin(p)[name] != ref[name] for name in ("bytes", "sha256")):
        raise ValueError("Reference changed: " + str(p))
    return p


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, allow_nan=False, indent=2)
        stream.write("\n")
    return pin(path)


def old_prompt(path):
    msg = read(path)
    assert msg["model"] == "gpt-5.6-sol" and msg["effort"] == "medium"
    element, = msg["input"]
    assert element["type"] == "text" and element["text_elements"] == []
    return element["text"]


def public_case(case_id, source, provenance, prior_prompts):
    asset = checked(source["asset"])
    assert asset.suffix == ".blend"
    native_ref = source["native"]
    native = read(checked(native_ref))
    assert (native["frame"], native["subframe"], native["scale"]) == (
        source["frame"], source["subframe"], source["scale"])
    focal = source.get("focal") or source["target"]
    assert focal in native["objects"]
    assert len(native["objects"]) == (24 if case_id == "B02" else 6)
    prompt = source["prompt"]
    original = prompt.encode("utf-8")
    for p in prior_prompts:
        assert old_prompt(p).encode("utf-8") == original, p
    return {
        "case_id": case_id, "asset": source["asset"], "native": native_ref,
        "native_snapshot": native_ref, "frame": native["frame"], "subframe": native["subframe"],
        "scale": native["scale"], "prompt": prompt, "focal": focal, "target": focal,
        "prompt_sha256": hashlib.sha256(original).hexdigest(), "prompt_bytes": len(original),
        "provenance": pin(provenance), "archived_actual_prompts": [pin(p) for p in prior_prompts],
    }


def plan():
    b02_source = ENTRY006 / "CONSUMER_PLAN_VERIFIED.json"
    x3_source = ENTRY001 / "TRIAL_PLAN_002.json"
    b02 = read(b02_source)
    source_plan = read(x3_source)
    x3, = [x for x in source_plan["cases"] if x["case_id"] == "X3"]
    assert b02["effort"] == source_plan["effort"] == "medium"
    assert b02["session_seconds"] == source_plan["session_seconds"] == 600
    assert b02["tool_limit"] == source_plan["tool_limit"] == 12
    cases = {
        "B02": public_case("B02", b02, b02_source, [ENTRY006 / "live_001/turn_1/PROMPT.json"]),
        "X3": public_case("X3", x3, x3_source, [ENTRY001 / f"runtime/formal_001/{s}/turn_1/PROMPT.json"
                                               for s in ("s09", "s10")]),
    }
    groups, slots = [], []
    for group, (case_id, models) in enumerate(GROUPS, 1):
        order = ["gpt-5.6-" + model for model in models]
        groups.append({"group": group, "case_id": case_id, "order": order})
        for pos, model in enumerate(order, 1):
            slots.append({"slot": f"s{len(slots)+1:02}", "group": group, "position": pos,
                          "case_id": case_id, "model": model})
    for case_id in cases:
        for model in ("gpt-5.6-sol", "gpt-5.6-terra", "gpt-5.6-luna"):
            assert sorted(s["position"] for s in slots if s["case_id"] == case_id and s["model"] == model) == [1, 2, 3]
    install_p = ENTRY006 / "OFFICIAL_INSTALL.json"
    install = read(install_p)
    arm = install["arm"]
    assert arm["source_sha256"] == SOURCE and arm["version"] == RELEASE and arm["source_file_count"] == 145
    verified = checked(arm["binding"])
    checked(install["tested_wheel"])
    assert install["tested_wheel"]["sha256"] == WHEEL
    pinset = read(checked(install["tested_candidate"]))
    assert pinset["source_sha256"] == SOURCE and pinset["version"] == RELEASE
    assert read(verified)["source_files"] == pinset["source_manifest"]
    live_file = checked(install["desktop_config"])
    launcher = tomllib.loads(live_file.read_text(encoding="utf-8"))["mcp_servers"]["human_eye_live"]
    assert launcher.get("enabled", True) is True
    assert [launcher["command"], *launcher["args"][:3]] == arm["command_prefix"]
    assert Path(launcher["args"][-1]).resolve() == checked(install["desktop_connector"])
    identity_start = perf_counter_ns()
    done = subprocess.run([*arm["command_prefix"], "identity"], cwd=PROJECT,
                          capture_output=True, timeout=30, check=True)
    identity = json.loads(done.stdout)
    confirmed = identity["runtime_identity"]
    assert confirmed["source_sha256"] == SOURCE and confirmed["distribution_version"] == RELEASE
    assert confirmed["source_files"] == pinset["source_manifest"]
    assert identity["launcher"]["binding_sha256"] == arm["binding"]["sha256"]
    identity_ref = write(RAW / "OFFICIAL_IDENTITY.json", {
        "status": "pass", "source": SOURCE, "version": RELEASE, "identity": identity,
        "desktop_config": pin(live_file), "desktop_connector": install["desktop_connector"],
        "formal_install": pin(install_p), "private_test_wheel": install["tested_wheel"],
        "elapsed_ns": perf_counter_ns() - identity_start,
    })
    catalog = ENTRY006 / "live_001/VISIBLE_CATALOG.json"
    old = checked(b02["catalog_provenance_002"])
    assert set(read(catalog)) == set(read(old)) == TOOLS
    assert read(catalog) == read(old)
    checked(b02["codex_executable"])
    checked(b02["scope"])
    return {
        "schema": "m6-first-call-models-008-inputs-v1", "cycle_id": RAW.parent.name,
        "contract": CONTRACT, "arm": arm, "official_identity": identity_ref, "catalog": pin(catalog),
        "catalog_provenance_002": pin(old), "scope": b02["scope"],
        "codex_executable": b02["codex_executable"], "effort": "medium",
        "session_seconds": 600, "tool_limit": 12, "cases": cases,
        "groups": groups, "slots": slots, "pro_sessions_cap": 18, "paid_api_sessions": 0,
        "model_availability": "verified by a separate zero-turn model/list before slots open",
    }


def private_truth(document):
    began = perf_counter_ns()
    source_plan_p = ENTRY001 / "fixtures/SOURCES_PLAN.json"
    source_plan = read(source_plan_p)
    for name in ("assembly_source", "assembly_original_native", "independent_oracle"):
        checked(source_plan[name])
    b02_reference = checked(read(ENTRY006 / "CONSUMER_PLAN_VERIFIED.json")["oracle"])
    x3_reference = ENTRY001 / "fixtures/recovery_001/TRUTH.json"
    old_truth = {"B02": read(b02_reference), "X3": next(
        x for x in read(x3_reference)["cases"] if x["case_id"] == "X3")}
    proof_code = VERIFY / "m6_plugin_first_answer_001/fixtures/truth.py"
    assert pin(proof_code)["sha256"] == old_truth["B02"]["oracle_sources"][0]["sha256"]
    spec = importlib.util.spec_from_file_location("m6_008_independent_fixture_proof", proof_code)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    results = {}
    for case_id, case in document["cases"].items():
        native = read(checked(case["native"]))
        assert all(o["visible"] for o in native["objects"].values())
        old = old_truth[case_id]
        assert checked(old["asset"]) == checked(case["asset"])
        assert checked(old["native"]) == checked(case["native"])
        ref = b02_reference if case_id == "B02" else x3_reference
        case_t = perf_counter_ns()
        if case_id == "B02":
            result = module.assembly({"target": case["focal"]}, native, source_plan)
            assert result["independent_candidate_checks"] == old["independent_candidate_checks"]
        else:
            result = module.parallel_xy({"target": case["focal"]}, native["objects"])
            assert result["all_pair_squared_gaps"] == old["all_pair_squared_gaps"]
            left = sorted(module.exact_points(native["objects"][case["focal"]]))[0]
            proofs = {}
            for other in result["proved_scope_names"]:
                right = sorted(module.exact_points(native["objects"][other]))[0]
                assert left[:2] == right[:2]
                gap = sum((a-b)**2 for a,b in zip(left, right, strict=True))
                assert str(gap) == result["all_pair_squared_gaps"][other]
                proofs[other] = {"native_matching_projection_points_m": [[str(v) for v in p] for p in (left,right)],
                                 "exact_pair_squared_m": str(gap), "source_triangle_rows": [0,0]}
            result["attained_pair_witnesses"] = proofs
        assert all(result[k] == old[k] for k in (
            "focal", "nearest_all", "distance_squared_m", "distance_m", "display_mm",
            "coverage_total", "proved_scope_names", "unknown_names"))
        assert all(winner not in case["prompt"] for winner in result["nearest_all"])
        assert result["display_mm"] not in case["prompt"]
        results[case_id] = {**result, "winners": result["nearest_all"], "asset": case["asset"],
                            "native": case["native"], "previous_independent_answer": pin(ref),
                            "recompute_ns": perf_counter_ns() - case_t}
    return write(RAW / "private_score/TRUTH.json", {
        "status":"pass", "cycle_id": document["cycle_id"], "plan": pin(RAW/"PLAN.json"),
        "cases": results, "oracle": pin(proof_code), "oracle_source_plan": pin(source_plan_p),
        "excluded_from_consumer": True, "recompute_wall_ns": perf_counter_ns()-began,
    })


if __name__ == "__main__":
    data = plan()
    print(write(RAW / "PLAN.json", data), flush=True)
    print(private_truth(data), flush=True)
