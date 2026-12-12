"""Reconcile actual service replies, decisions, frozen controls and independent edit identities."""
from argparse import ArgumentParser
import json
from pathlib import Path

from ordinary101 import ROOT, PRIOR, PUBLIC, colour, checked_neutral, ensure, pin, put, read
from audit100 import gather

ENG = ROOT / "engineering"
TRIPLES = {"s01": ("b_p1_001", "b_s1_001", "b_preset1_001"),
           "s02": ("b_e2_001", "b_p2_001", "b_preset2_001"),
           "full": ("b_pf_001", "b_sf_001", "b_presetf_001")}
CONTROLS = {
    "b_half_001": "mixed_pretrial_refusal",
    "b_holdout_001": "trial_saved_verified",
    "b_shared_001": "trial_saved_verified",
    "b_lock_001": "strict_lock_retained",
    "b_ticket_001": "rejected_tickets_and_legacy_downgrade",
    "b_camera_001": "stale_predicted_inputs_refused",
    "b_light_001": "stale_predicted_inputs_refused",
    "b_active_001": "active_old_review_strict_guard",
    "b_tighten_001": "upgrade_preserved_refusal",
    "b_legacy_001": "trial_reverted",
    "b_conflict_001": "injected_forecast_mismatch_rolled_back",
}


def prior_witness(selection):
    """100's original strict model branch and ordinary engineering frame on the unchanged lighting."""
    if selection == "full":
        path = PRIOR / "engineering/b_f_005/texture/FORECAST.json"
        return pin(path), read(path)["value"]
    record = read(PUBLIC)["prior_selections"][selection]["first"]
    path = Path(record["service_rx"]["path"])
    ensure(pin(path) == record["service_rx"], "Prior in-wire changed")
    request = json.loads(path.read_bytes().splitlines()[record["line"] - 1])
    ensure(request["params"]["arguments"] == record["request"], "Prior argument mismatch")
    sent = path.with_name("OUT.jsonl")
    frame, = [entry for entry in map(json.loads, sent.read_bytes().splitlines()) if entry.get("id") == request["id"]]
    payload = frame["result"]
    body = payload.get("structuredContent") or json.loads(payload["content"][0]["text"])
    ensure(body["strict_photo_constraint"] and body["reason"] == "original_light_pixels_changed_outside_box",
           "Unexpected old response")
    return {"service_tx": pin(sent), "rpc": request["id"]}, body


def boundary_replay():
    historic = PRIOR / "engineering"
    archived = []
    for identity in ("bg4/foreground", "bg4/wrong_layer", "bg4/healthy", "bg4/light", "bg4/normals",
                     "bg4/geometry", "bm5/texture", "b_w_004/texture"):
        directory = historic / identity
        old = gather(directory / "RESULT.json")
        before, after = (directory / (tag + ".json") for tag in ("NATIVE_BEFORE", "NATIVE_AFTER_FORECAST"))
        reply = read(directory / "FORECAST.json")
        colour.guard(reply)
        ensure(read(before)["response"] == read(after)["response"] and old["status"] == "guards_no_edit"
               and not old["unanswered_requests"] and not old["unmatched_replies"], "Old guard lacks native proof")
        archived.append({"source": identity, "old_product": old["product"], "result": old["result"],
                         "actual": pin(directory / "FORECAST.json"), "reason": reply["value"]["reason"],
                         "unchanged_native": [pin(before), pin(after)]})
    prior = PRIOR / "fixture/B_ARITHMETIC_REPLAY_005.json"
    sign = read(prior)["cases"]["full"]["front"]["outside_box"]
    actual = sign["actual_eligible_with_valid_reference"]["actual_B"]
    adverse = sign["adverse_with_valid_reference"]["actual_B"]
    front = read(ENG / "b_pf_001/texture/FORECAST.json")["value"]["surround_reference"]["views"]["front"]
    ensure(front["regions"]["outside_box"] == actual and actual["closer_only"] == adverse["farther_only"] > 0
           and actual["farther_only"] == adverse["closer_only"] == 0, "Opposite-sign replay not comparable")
    return {"prior_100_only": archived, "negative_diagnostic_not_trial": pin(prior),
            "matched_101_full_original_light": actual, "prior_100_opposite_sign": adverse}


def check_triple(selection, identities):
    earlier, control = prior_witness(selection)
    evidence = {}
    for path_type, gen in zip(("material", "strict", "preset"), identities):
        folder = ENG / gen / "texture"
        result = read(folder / "RESULT.json")
        new = read(folder / "FORECAST.json")
        repeat = read(folder / "FORECAST_REPEAT.json")
        body = new["value"]
        measurement = body["surround_reference"]
        second = repeat["value"]["surround_reference"]
        ensure(control["footprint"] == body["footprint"] and measurement["views"] == control["surround_reference"]["views"]
               and second["views"] == measurement["views"], "Different material or actual measured effects")
        ensure(measurement["renders_completed"] == 6 and second["renders_completed"] == 0 and second["cache_hit"]
               and body["trial_unused"] and repeat["value"]["trial_unused"], "Unexpected comparison cost")
        ensure(read(folder / "NATIVE_BEFORE.json")["response"] == read(folder / "NATIVE_AFTER_REPEAT.json")["response"],
               "Requery changed native state")
        if path_type == "preset":
            ensure(body["strict_photo_constraint"] and new["request"]["preserve_outside_photo_pixels"]
                   and result["status"] == "strict_pretrial_refusal", "Explicit strict no longer held")
        else:
            checked_neutral(new)
            split = checked_neutral(repeat)
            ensure("preserve_outside_photo_pixels" not in new["request"] and not body["strict_photo_constraint"]
                   and split["conditions"]["material_and_improvement"]["met"]
                   and not split["conditions"]["exact_photo"]["met"], "Selected a policy too early")
            name = "PREVIEW" if path_type == "material" else "STRICT_DECISION"
            choice = read(folder / (name + ".json"))
            key = "try_colour" if path_type == "material" else "check_strict"
            ensure(choice["request"] == colour.action(repeat["value"]["next_requests"][key]),
                   "Submitted choice is not the actual offered request")
            if path_type == "strict":
                value = choice["value"]
                ensure(value["strict_photo_constraint"] and value["trial_unused"] and not value["temporary_live_colour_write"]
                       and value["reason"] == "original_light_pixels_changed_outside_box"
                       and result["status"] == "strict_pretrial_refusal", "Ineffective strict decision")
            elif selection == "s01":
                ensure(result["status"] == "trial_saved_verified" and pin(result["delivery"]["path"]) == result["delivery"],
                       "Missing actual saved copy")
            else:
                ensure(result["status"] == "trial_reverted" and result["native_unchanged"], "Revert differs")
        evidence[path_type] = {"result": pin(folder / "RESULT.json"), "status": result["status"],
                               "first": pin(folder / "FORECAST.json"), "repeat": pin(folder / "FORECAST_REPEAT.json")}
    return {"selection": selection, "prior_witness": earlier, "forecast_paths": evidence,
            "same_footprint_and_views_as_100": True}


def audit_slot(path):
    slot = gather(path)
    data = read(path)
    tag = path.parent.parent.name
    slot["generation"] = tag
    ensure(not slot["unanswered_requests"] and not slot["unmatched_replies"]
           and data["owned_close"]["exit_code"] == 0 and data["owned_close"]["original_addon_unchanged"],
           "Uncertain service receipt or exit")
    if tag in CONTROLS:
        ensure(data["status"] == CONTROLS[tag], tag)
    if data.get("forecast_actual_candidate_byte_agreement") is not None:
        ensure(data["forecast_actual_candidate_byte_agreement"], "Predicted and rendered image bytes differ")
        trial = read(path.parent / "PREVIEW.json")
        viewed = read(path.parent / "DRAFT_ORIGINALS.json")
        result = trial["value"]
        forecast = data["report"]
        ensure(result["protection"] == "material_and_improvement" and viewed["value"]["render_process"] is None
               and len(viewed["images"]) == len(data["review_originals"]) == 4, "Missing original images or rerender")
        for view, row in result["rendered_fit"]["views"].items():
            ensure(row["candidate_rgb_sha256"] == forecast["views"][view]["rgb_sha256"]["candidate"]
                   and not row["registered_same_state_difference"]["different_pixels"], "Active draft differs")
    for rpc in slot["wire"]:
        raw = read(rpc["wire"]["path"])
        rpc["stage"] = Path(rpc["wire"]["path"]).stem
        body = raw["value"]
        rpc.update({k: body[k] for k in ("strict_photo_constraint", "trial_unused", "read_only", "writes",
                    "temporary_live_colour_write", "temporary_colour_layer_restored_exactly",
                    "persistent_scene_writes", "protection", "colour_edit_authorized") if k in body})
        if "protection_choice" in body:
            rpc["comparison"] = body["protection_choice"]
    return slot


def main(path):
    ensure(path.resolve().is_relative_to(ENG), "Audit must remain local")
    windows = [audit_slot(p) for p in sorted(ENG.glob("*/*/RESULT.json"))]
    coverage = {window["generation"] for window in windows}
    ensure(set(CONTROLS).union(*(set(keys) for keys in TRIPLES.values())) <= coverage, "Missing required slot")
    trials = [check_triple(*items) for items in TRIPLES.items()]
    return put(path, {"cycle": ROOT.name, "actual_ordinary_windows": windows, "competence": trials,
                      "negative_replay": boundary_replay(), "prior_registration": pin(PUBLIC),
                      "business_count": sum(len(row["wire"]) for row in windows),
                      "sum_of_windows_ns_not_elapsed": sum(row["whole_ns"] for row in windows),
                      "memory_note": "100ms Windows RSS samples, owner + service + descendants, comparison windows only. "
                                     "Several isolated processes could run concurrently. No speed ranking."})


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, default=ENG / "ORDINARY_101.json")
    print(main(cli.parse_args().output))
