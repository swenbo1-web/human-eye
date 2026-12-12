"""Validate retained service receipts against selected App, ordinary and cold-render evidence."""
import ast
from copy import deepcopy
import json
from pathlib import Path
from subprocess import check_output

from intake100 import ROOT, read, pin, intake


VERSION = "b45bb8b8ab0ad7b665eecfc89ff6aa8fcbf71e2a"
PAIRS = [("b_f_005", "texture", "full_005"), ("b_h_003", "texture", "half_003"),
         ("b_t_005", "holdout", "holdout_005"), ("b_sh_003", "shared", "shared_003"),
         ("b_str_005", "texture", None)]


def verify_gates(draft):
    """Fault cases using actual proof fields. No Blender session or state substitutions."""
    product = check_output(["git", "show", VERSION + ":human_eye_plugin/local_refine_appearance.py"])
    source = ast.parse(product)
    guard, = (part for part in source.body if isinstance(part, ast.FunctionDef) and part.name == "_draft_gate")
    ns = {}
    exec(compile(ast.Module(body=[guard], type_ignores=[]), "<isolated draft policy>", "exec"), ns)
    results = {}
    for case in ["clean", "missing_oblique", "candidate_mismatch", "baseline_mismatch", "missing_result",
                 "strict_late", "another_selection", "strict_missing"]:
        state = {}
        request = deepcopy(draft)
        if case == "missing_oblique":
            del request["rendered_fit"]["views"]["oblique"]
        if case == "candidate_mismatch":
            request["rendered_fit"]["views"]["front"]["candidate_rgb_sha256"] = "f"*64
        if case == "baseline_mismatch":
            request["rendered_fit"]["views"]["oblique"]["registered_same_state_difference"]["different_pixels"] = 1
        if case in ("strict_late", "strict_missing"):
            state["strict"] = request["source"]["selection_binding"]
        if case == "another_selection":
            state["strict"] = ["other", {}]
        if case in ("missing_result", "strict_missing"):
            request["rendered_fit"] = None
        results[case] = ns["_draft_gate"](state, request)
        assert bool(results[case]) == (case != "clean")
    return results


def evidence(name, case, checked):
    folder = ROOT / "engineering" / name / case
    result = read(folder / "RESULT.json")
    assert result["source_unchanged"] and result["owned_close"]["process_reaped"]
    assert not result["owned_close"]["released_port"]["any_listener"]
    native = [read(folder / (label + ".json"))["response"] for label in
              ("NATIVE_BEFORE", "NATIVE_AFTER_FORECAST", "NATIVE_AFTER_REPEAT")]
    assert native[0] == native[1] == native[2]
    first, again = [read(folder / (name + ".json")) for name in ("FORECAST", "FORECAST_REPEAT")]
    a, b = [q["value"]["surround_reference"] for q in (first, again)]
    assert not a["cache_hit"] and a["renders_completed"] == 6
    assert b["cache_hit"] and b["renders_completed"] == 0
    assert a["views"] == b["views"]
    for one, repeat in zip(a["originals_delivery"]["files"], b["originals_delivery"]["files"], strict=True):
        assert one["publication"] == "written" and repeat == dict(one, publication="reused")
    assert not first["value"]["writes"] and not again["value"]["writes"]
    assert a["material"]["verified_outside_selection_texel_writes_in_candidate"] == 0
    images = {item["role"]: item for item in a["originals_delivery"]["files"]}
    assert len(images) == 6
    for item in images.values():
        assert pin(Path(item["path"]))["sha256"] == item["sha256"]
    wire = next(response for response in map(json.loads, (folder / "production/RX.jsonl").open("rb"))
                if response.get("id") == first["rpc_id"])
    message, *binary = wire["result"]["content"]
    assert json.loads(message["text"]) == first["value"] and len(binary) == 3
    footprint = first["value"]["footprint"]
    assert len(footprint["proposed"]) + len(footprint["retained"]) == footprint["atlas_differing_texels"]
    detail = {"folder": str(folder), "input": pin(folder / "RESULT.json"), "live_unchanged_during_read": True,
              "typical_first_text_length": len(message["text"]),
              "first_text_locations": {k: message["text"].find('"' + k + '"') for k in
                                       ["surround_reference", "outside_box", "next_requests", "originals_delivery", "footprint"]},
              "views": a["views"], "material": a["material"], "calls_sec": {},
              "group_sample_peak_bytes": read(folder / "FORECAST_MEMORY.json")["sampled_group_peak_bytes"],
              "cold": None, "whole_experiment_seconds": result["wall_ns"] / 1e9}
    for path in folder.glob("*.json"):
        row = read(path)
        if type(row) is dict and "arrived_op" in row:
            detail["calls_sec"][path.stem] = row["wall_ns"]/1e9
    if not checked:
        assert result["status"] == "strict_pretrial_refusal"
        assert "assessment_ref" not in first["value"] and "next_requests" not in first["value"]
        assert read(ROOT / "fixture/B_STRICT_s02_005.json")["strict_no_trial_no_model_no_save"]
        return detail
    cold = ROOT / "fixture" / ("native_B_" + checked) / "COLD_CHECK.json"
    actual = read(cold)
    assert actual["same_state_and_active_layer_pixels_exact"] and actual["all_actual_owners_inside"]
    assert actual["native_changed"] == a["material"]["proposed_texels"]
    assert actual["unchanged"] == a["material"]["retained_differing_texels"]
    detail["cold"] = pin(cold)
    preview = read(folder / "DRAFT_ORIGINALS.json")["value"]
    assert preview["preview_ref"] == actual["preview_ref"]
    observed = preview["rendered_fit"]
    expected = {}
    for angle in ("front", "oblique"):
        view = observed["views"][angle]
        assert view["before_sha256"] == images[angle + "_source"]["sha256"]
        assert view["preview_sha256"] == images[angle + "_candidate"]["sha256"]
        expected[angle] = a["views"][angle]["rgb_sha256"]["candidate"]
        assert view["candidate_rgb_sha256"] == expected[angle]
        assert view["registered_same_state_difference"]["different_pixels"] == 0
    if name == "b_f_005":
        detail["supplementary_policy_unit_checks"] = verify_gates({
            "source": {"expected_candidate_rgb_sha256": expected, "main_view": "front",
                       "selection_binding": [first["request"]["picture_ref"], first["request"]["box"]]},
            "rendered_fit": observed})
    return detail


def main():
    assert intake() == read(ROOT / "intake/INPUTS.json")
    results = {name: evidence(name, kind, proof) for name, kind, proof in PAIRS}
    for slot, calls in [("s01", 6), ("s02", 2)]:
        root = ROOT / "consumer/p005" / slot
        row = read(root / "APP_ZERO_MODEL_ATTESTATION.json")
        assert len(row["actual_business"]) == calls and row["no_model"]
        assert row["closes"]["app"]["exit_code"] == 0 and not row["closes"]["app"]["forced"]
        assert read(root / "RESULT.json")["count_actual_turns"] == 0
    for case, opens in [("b_u_004", True), ("b_u_005", False)]:
        for step in ("STRICT_WITHOUT_REPREDICTION", "OMITTED_AFTER_UPGRADE", "FALSE_AFTER_UPGRADE"):
            data = read(ROOT / "engineering" / case / "texture" / (step + ".json"))["value"]
            assert data["colour_edit_authorized"] is opens and not data["writes"]
    with (ROOT / "intake/COMPARED.json").open("x") as stream:
        json.dump(results, stream, indent=2)
    print({k: v["first_text_locations"] for k,v in results.items()})


if __name__ == "__main__":
    main()
