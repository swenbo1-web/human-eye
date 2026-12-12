"""Audit ordinary 102 wire identity, native vetoes, every owner close and isolated costs."""
import json
from argparse import ArgumentParser
from pathlib import Path
from stock102 import ROOT, legacy, BASE, BOX, ensure, read, pin, put, colour
from audit100 import gather

ENG = ROOT / "engineering"
B = "d7d28cba91a62028533f7d145571360552fa2724"
EXPECTED = {
    "a_002": "driver_failure",
    "b_save_001": "trial_saved_verified",
    "b_revert_001": "trial_reverted",
    "b_strict_001": "strict_pretrial_refusal",
    "b_legacy_001": "trial_reverted",
    "b_lock_001": "strict_lock_retained",
    "b_ticket_001": "rejected_tickets_and_legacy_downgrade",
    "b_stale_001": "stale_predicted_inputs_refused",
    "b_healthy_001": "guards_no_edit",
    "b_missing_001": "guards_no_edit",
    "b_uv_001": "guards_no_edit",
    "b_width_001": "guards_no_edit",
    "b_lee_001": "trial_reverted",
    "b_fore_read_001": "readonly_forecast_qualified",
    "b_foreground_001": "trial_saved_verified",
    "b_shared_001": "trial_saved_verified",
}
BAD_REFERENCE = {
    "b_healthy_001": "no_qualified_colour_edit",
    "b_missing_001": "trusted_reference_not_selected_or_available",
    "b_uv_001": "local_refine_colour_reference_not_same_ordered_material_surface",
    "b_width_001": "local_refine_colour_image_pixel_format_unverified",
}


def raw(folder, name):
    return read(folder / (name + ".json"))


def measured(folder, name):
    return raw(folder, name)["value"]


def no_movement(folder, *checkpoints):
    origin = raw(folder, "NATIVE_BEFORE")["response"]
    ensure(all(origin == raw(folder, x)["response"] for x in checkpoints), str(checkpoints))


def scan_forecast(folder, out, generation):
    forecast = raw(folder, "FORECAST")
    value = forecast["value"]
    if generation in BAD_REFERENCE:
        ensure(value.get("reason") == BAD_REFERENCE[generation], str(value.get("reason")))
        colour.guard(forecast)
        no_movement(folder, "NATIVE_AFTER_FORECAST")
        return
    choice = legacy.checked_neutral(forecast)
    ensure(choice["conditions"]["material_and_improvement"]["met"]
           and not choice["conditions"]["exact_photo"]["met"]
           and "preserve_outside_photo_pixels" not in forecast["request"], generation)
    proof = value["surround_reference"]
    ensure(proof["renders_completed"] == 6 and value["trial_unused"], generation)
    no_movement(folder, "NATIVE_AFTER_FORECAST")
    if (folder / "FORECAST_REPEAT.json").exists():
        again = raw(folder, "FORECAST_REPEAT")
        same = again["value"]["surround_reference"]
        ensure(legacy.checked_neutral(again) == choice and again["value"]["trial_unused"]
               and same["views"] == proof["views"] and same["renders_completed"] == 0 and same["cache_hit"],
               "Repeated comparison changed the offered protection")
        no_movement(folder, "NATIVE_AFTER_REPEAT")
    footprint = value["footprint"]
    out["forecast_effects"] = proof["views"]
    out["proposed_count"] = footprint["proposed_texels"]
    out["retained"] = footprint["retained"]
    for view, measurement in proof["views"].items():
        total = measurement["regions"]["whole"]
        ensure(total["closer_only"] == total["changed_pixels"] > 0 and total["max_error_increase_dn"] == 0
               and total["previously_equal_now_different"] == 0, generation + " " + view)
    ensure(proof["views"]["front"]["regions"]["outside_box"]["changed_pixels"] > 0, generation)
    if generation == "b_lee_001":
        previous = legacy.ROOT / "engineering/b_pf_001/texture/FORECAST.json"
        old = read(previous)["value"]
        ensure(old["footprint"] == footprint and old["surround_reference"]["views"] == proof["views"],
               "Lee old population or prediction changed")
        out["lee_all_footprint_and_both_views_equal_to_101"] = pin(previous)
        return
    ensure(forecast["request"]["box"] == BOX, "Wrong scope")
    covered = {tuple(r["texel_top_left"]) for r in footprint["proposed"]}
    retained = {tuple(r["texel_top_left"]): r for r in footprint["retained"]}
    known = {(2311, 1385), (2311, 1386), (2312, 1386)}
    ensure(known <= retained.keys() and not covered.intersection(retained)
           and len(covered) + len(retained) == footprint["atlas_differing_texels"] == 197, "Missing counterexample")
    for point in known:
        r = retained[point]
        ensure(r["hit_face"] == r["face"] and tuple(r["hit_texel_top_left"]) != point, "Wrong same-face projection")
    if folder.name == "foreground":
        ensure(retained[(2305, 1386)]["reason"] == "foreground_inside_texel_footprint", generation)
    validate_work(footprint)


def validate_work(footprint):
    dense = footprint["dense_scan"]
    ensure(dense["atlas_dimensions"] == [4096, 4096] and dense["material_faces"] == 300000,
           "Incomplete image or partial scan")
    for profile in footprint["visible_whole_footprints"].values():
        tally = profile["work"]
        for field, cap in (("box_rows", 30_000_000), ("exact_pairs", 12_000), ("clip_units", 200_000)):
            ensure(tally[field] <= tally[field + "_cap"] == cap, "Original cap failure")


def trial(folder, out, generation):
    brief = "SELECTION" if generation == "b_legacy_001" else "FORECAST_REPEAT"
    assessment = raw(folder, brief)
    active = raw(folder, "PREVIEW")
    result = active["value"]
    view = raw(folder, "DRAFT_ORIGINALS")
    reviewed = measured(folder, "REVIEW")
    ensure(colour.action(colour.allowed(assessment)) == active["request"], "Actual request differs from offer")
    ensure(len(view["images"]) == len(out["opened_originals_after_exit"]) == 4
           and reviewed["preview_ref"] == view["value"]["preview_ref"] == result["preview_ref"], "Wrong review")
    footprint = assessment["value"]["footprint"]
    ensure(result["actually_restored"] == footprint["proposed"] and result["geometry_and_corner_normals_preserved"]
           and result["changed_texels"] == footprint["proposed_texels"], "Trial different from actual offer")
    out["restored_texels"] = result["changed_texels"]
    if brief == "SELECTION":
        ensure("compare_surround_reference" not in assessment["request"], "Not a legacy request")
        validate_work(footprint)
    else:
        ensure(result["protection"] == "material_and_improvement" and out["same_candidate_and_actual_preview"]
               and view["value"]["render_process"] is None, "Unknown trial or unnecessary rerender")
        for name, measured_view in result["rendered_fit"]["views"].items():
            prediction = out["forecast_effects"][name]
            ensure(measured_view["candidate_rgb_sha256"] == prediction["rgb_sha256"]["candidate"]
                   and measured_view["registered_same_state_difference"]["different_pixels"] == 0
                   and measured_view["whole_image"]["different_pixels"] == prediction["regions"]["whole"]["changed_pixels"],
                   "Wrong actual image")
    if out["status"] == "trial_saved_verified":
        written = measured(folder, "SAVE")
        check = written["verification"]
        worker = check["verification"]["process"]
        replay = measured(folder, "VERIFY")
        ensure(pin(out["saved"]["path"]) == out["saved"] and worker["exit_code"] == 0 and worker["process_reaped"]
               and check["verified"] and not check["verification_cache_hit"]
               and replay["verified"] and replay["verification_cache_hit"] and not replay["save_reapplied"],
               "Unverified ordinary save")
        out["save_includes_readback_ns"] = check["elapsed_ns"]
        out["save_includes_new_process_ns"] = worker["duration_ns"]
    else:
        no_movement(folder, "NATIVE_AFTER_REVERT" if brief == "SELECTION" else "AFTER_ACTUAL_REVERT")
        ensure(not list((folder / "delivery").glob("*.blend")), "Unexpected file on revert")


def ordinary(path):
    folder = path.parent
    generation = folder.parent.name
    baseline = generation.startswith("a_")
    out = gather(path)
    original = read(path)
    cfg = raw(folder, "ARMED")
    scope = cfg["local_refine"]["skin_appearance"]["writable_polygons"]
    commit = read(out["product"]["path"])["product"]["commit"]
    stdio = folder / "production"
    closed = raw(stdio, "CLOSED")
    ensure(out["status"] == EXPECTED[generation] and commit == (BASE if baseline else B)
           and original["owned_close"]["exit_code"] == 0 and original["owned_close"]["original_addon_unchanged"]
           and not closed["forced"] and not out["unanswered_requests"] and not out["unmatched_replies"],
           generation + " uncertain state")
    ensure(len(scope) <= 256 and cfg["request_budget_s"] == 110, "Different workload limits")
    out.update(generation=generation, commit=commit, writable_count=len(scope),
               writable_over_99999=sum(p >= 100000 for p in scope), max_face_id=max(scope),
               stdio_exit=closed, request_and_response_streams=[pin(stdio / x) for x in ("TX.jsonl", "RX.jsonl")])
    tx = {frame["id"]: len(line) for line in (stdio / "TX.jsonl").read_bytes().splitlines(keepends=True)
          if (frame := json.loads(line)).get("method") == "tools/call"}
    if baseline:
        err = (stdio / "STDERR.txt").read_text().strip()
        ensure(not tx and closed["exit_code"] == 2 and err.endswith("local_refine_colour_trusted_scope_required"),
               "Unexpected A refusal")
        out["startup_error"] = err
        return out
    ensure(closed["exit_code"] == 0, generation)
    out["peaks"] = {}
    for item in ["all_memory", "forecast_memory", "repeated_memory"]:
        if item in original:
            sample = read(original[item]["path"])
            ensure(sample["failure"] is None and sample["samples"], item)
            out["peaks"][item] = {"working_set_bytes": sample["sampled_group_peak_bytes"],
                                  "sample_count": len(sample["samples"]), "raw": original[item]}
    if (folder / "FORECAST.json").exists():
        scan_forecast(folder, out, generation)
    if out["status"].startswith("trial_"):
        trial(folder, out, generation)
    if generation == "b_strict_001":
        rejected = measured(folder, "STRICT_DECISION")
        ensure(rejected["trial_unused"] and rejected["strict_photo_constraint"] and
               not rejected["temporary_live_colour_write"] and
               rejected["reason"] == "original_light_pixels_changed_outside_box", "Strict decision not enforced")
        no_movement(folder, "AFTER_DECISION")
    if generation == "b_stale_001":
        no_movement(folder, "AFTER_EXTERNAL_TEST")
        ensure(raw(folder, "TRUE_LIGHT_CHANGE")["response"] == raw(folder, "EXTERNAL_CHANGE_KEPT")["response"]
               != raw(folder, "NATIVE_BEFORE")["response"], "External test inconclusive")
    for call in out["wire"]:
        p = Path(call["wire"]["path"])
        actual = read(p)["value"]
        call.update(stage=p.stem, request_bytes_including_terminator=tx[call["rpc"]])
        if "surround_reference" in actual and actual["surround_reference"]:
            call["forecast_process"] = actual["surround_reference"].get("render_process")
        for field in ("strict_photo_constraint", "trial_unused", "read_only", "writes", "temporary_live_colour_write",
                      "protection", "before_render_process", "render_process", "colour_edit_authorized"):
            if field in actual:
                call[field] = actual[field]
        if call.get("native_ns") is not None:
            call["total_less_native_ns_not_network_only"] = call["elapsed_ns"] - call["native_ns"]
        if "footprint" in call:
            evidence = call.pop("footprint")
            call["scan"] = {k: evidence[k] for k in ("dense_scan", "visible_whole_footprints",
                            "proposed_texels", "unknown_texels", "reasons") if k in evidence}
    return out


def main(output):
    ensure(output.parent.resolve() == ENG, "Receipts must stay in the engineering directory")
    slots = [ordinary(path) for path in sorted(ENG.glob("*/*/RESULT.json"))]
    ensure({s["generation"] for s in slots} == EXPECTED.keys(), "Missing independent slot")
    for s in slots:
        print(s["generation"], s["status"], len(s["wire"]), round(s["whole_ns"]/1e9, 3))
    return put(output, {"cycle": ROOT.name, "actual_ordinary_windows": slots,
                        "business_count": sum(len(slot["wire"]) for slot in slots),
                        "summed_concurrent_window_ns": sum(slot["whole_ns"] for slot in slots),
                        "clock_scope": "Elapsed times contain nested work. No sum of overlapping phases. "
                                       "Durations include concurrent isolated windows and monitoring.",
                        "memory": "100 ms working sets for private GUI, service and descendants "
                                  "after startup, within comparisons and within all business calls."})


if __name__ == "__main__":
    cli = ArgumentParser()
    cli.add_argument("--output", type=Path, default=ENG / "ORDINARY_102.json")
    print(main(cli.parse_args().output))
