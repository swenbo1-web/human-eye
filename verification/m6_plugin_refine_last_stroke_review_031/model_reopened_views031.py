"""Bind a formal model's chosen native delivery to the photographs it received before committing."""
from __future__ import annotations

import argparse
from pathlib import Path
from time import perf_counter_ns
from types import SimpleNamespace
import traceback

import reopened_views031 as cold
import formal031 as formal


RUN = cold.RUN
NEEDED = {"face": ("complete",), "richie": ("complete", "closeup")}
ROLES = formal.scaffold.ROLES
read, write, pin, checked, need = cold.read, cold.write, cold.pin, cold.checked, cold.need


def matching_saved_choice(detail, saved, session):
    keys = ("operation_id", "preview_ref", "review_ref")
    exact = []
    held = []
    for row in detail.get("calls", []):
        if row["op"] != "commit" or row["error"] or row["send_ms"] is None:
            continue
        args = row["args"]
        if args.get("session_id", session) != session or any(args.get(key) != saved[key] for key in keys):
            continue
        if row["status"] == "awaiting_visual_review":
            held.append(row)
        elif row["status"] == "saved":
            keys_for_body = (*keys, "saved_sha256", "selected_geometry_sha256", "evaluated_geometry_sha256")
            need(all(row["body"][key] == saved[key] for key in keys_for_body),
                 "The model's actual commit reply differs from the final on-disk draft")
            exact.append(row)
    return min(exact, key=lambda item: item["send_ms"]) if exact else None, held


def model_rows(detail, view, preview_ref, session, before, posted, raw_image_events=None):
    matches = []
    notices = []
    for call in detail.get("actual_calls", []):
        args = call["arguments"]
        if (args.get("op") != "view_preview" or args.get("session_id", session) != session
                or args.get("preview_ref") != preview_ref or call.get("view_set") != view):
            continue
        item = {"item": call["item"], "received_ms": call["received_ms"],
                "model_evidence_ms": call.get("model_evidence_ms"), "roles": list(call["pictures"])}
        notices.append(item)
        media = call.get("model_content")
        if media is None or call["model_evidence_ms"] is None or set(call["pictures"]) != ROLES[view]:
            continue
        delay = float(call["model_evidence_ms"])
        epoch = int(media["time"]["at_ns"])
        if (not 0 <= delay < before or abs(delay-(epoch-posted)/1e6) > 1e-6
                or raw_image_events is not None and not any(
                    all(media[key] == event[key] for key in ("time", "call_id", "images")) for event in raw_image_events)):
            continue
        role_rows = list(call["pictures"].values())
        original = media["images"][media["mcp_segment_start"]:media["mcp_segment_end"]]
        measured = [(row["sha256"], row["bytes"], row["dimensions"]) for row in original]
        expected = [(row["sha256"], row["bytes"], row["dimensions"]) for row in role_rows]
        if expected == measured and all(row["preview_ref"] == preview_ref for row in role_rows):
            matches.append(call)
    return sorted(matches, key=lambda call: call["model_evidence_ms"]), notices


def app_evidence(leaf, receipt, turn):
    parser = formal.prior.base.audit023
    runner = parser.run
    wire_reader = getattr(runner.prior.prior, "wire", None)
    if wire_reader is None:
        helpers = runner.SETUP.HERE/"observe"/"audit_formal_wire.py"
        wire_reader = runner.SETUP.ctl.load("reopen031_raw_app_envelopes", helpers)
    protocol = leaf/"app_protocol"
    events = wire_reader.app_frames(protocol)
    thread = receipt["opened"]["thread_id"]
    app, _, _, _ = wire_reader.session_events(events, thread)
    wire = formal.prior.base.relay(leaf, read(checked(receipt["budget"])), receipt["app_close"])
    matched, gaps = wire_reader.match_app(app, wire)
    need(not gaps, "A captured tool reply could not be bound uniquely to its real App item")
    items = {port["item_id"]: port for port in matched if port["turn_id"] == turn["turn_id"] and port.get("upstream")}
    return items, parser.exact_model_frames(events, thread, turn["turn_id"]), {
        "actual_app_rx": pin(protocol/"RX.jsonl"), "actual_app_rx_times": pin(protocol/"RX_TIMES.jsonl")}


def materialize(out, view, calls, app_items, preview_ref):
    for seen in calls:
        if (port := app_items.get(seen["item"])) is None:
            continue
        media = seen["model_content"]
        time_ns = media["time"]["at_ns"]
        row = port["upstream"]
        envelope = row.get("provider_reply")
        returned = row["clock"].get("wire_returned_ns")
        if (row["tool"] != formal.TOOL or row["args"] != seen["arguments"] or not envelope
                or envelope.get("isError") or returned is None or returned > time_ns):
            continue
        body = formal.run.OLD.body(envelope)
        ordered_roles = list(seen["pictures"])
        need(body["status"] == "preview_view" and body["view_set"] == view and body["preview_ref"] == preview_ref
             and [img["role"] for img in body["images"]] == ordered_roles,
             "Provider response is not the model's actual current-draft native publication")
        view_path = out/(view.upper()+".json")
        frozen = formal.prior.publication(envelope, out/view, preview_ref)
        for role, picture in frozen["images"].items():
            archived = seen["pictures"][role]
            need(checked(archived["file"]).is_relative_to(RUN)
                 and all(picture[key] == archived[key] for key in ("preview_ref", "evaluated_geometry_sha256",
                                                                  "camera", "sha256", "bytes", "dimensions")),
                 "The actual App image and freshly decoded provider bytes do not agree")
        write(view_path, frozen)
        return {"publication": pin(view_path), "app_item": seen["item"], "app_item_begin": port["begin"],
                "app_item_end": port["end"], "raw_model_call_id": media["call_id"], "actual_model_media_ns": time_ns,
                "actual_model_media_ms": seen["model_evidence_ms"], "view_set": view,
                "provider": {"wire": row["wire_out"], "clock": row["clock"],
                             "response_bytes": row["wire_rx_bytes"], "cleanup": row["cleanup"]},
                "image_pins": {role: row["file"] for role, row in frozen["images"].items()}}
    return None


def no_delivery(case, slot, delivery):
    detail = slot.get("detail", {})
    reverted = [row for row in detail.get("calls", []) if row["op"] == "revert"
                and row["status"] == "reverted" and not row["error"]]
    if slot.get("observed_turn_submissions") == 0:
        label = "unrun"
    elif slot.get("observed_turn_submissions") is None:
        label = "formal_submission_unknown"
    elif delivery.get("status") == "no_saved_draft" and reverted:
        label = "reverted_without_delivery"
    elif delivery.get("status") == "no_saved_draft":
        native = detail.get("focus", {}).get("native_endpoint")
        label = ("original_retained_without_delivery" if native and native.get("unchanged") is True
                 else "no_saved_draft_without_verified_revert")
    elif delivery.get("status") is None:
        label = "delivery_not_observed"
    else:
        label = "delivery_not_independently_verified"
    return {"case": case, "status": label, "formal_status": slot["status"], "delivery_status": delivery.get("status"),
            "cold_verification": "not_run", "verified_revert_calls": reverted, "retried_model_task": False}


def verify_revert(case, slot, prior):
    """Audit the real photographs and the exact native outcome when the model declines."""
    leaf = checked(slot["receipt"]).parent
    receipt = read(leaf/"RESULT.json")
    turn = read(checked(receipt["turns"][0]))
    start = read(leaf/"REGISTERED_SELECTED.json")
    state = read(leaf/"NATIVE_STATE_PROOF.json")
    detail = slot["detail"]
    choice, = [item for item in detail["calls"] if item["op"]=="revert" and item["status"]=="reverted"]
    app_items, source_frames, raw = app_evidence(leaf,receipt,turn)
    owned, = [port for port in app_items.values() if port["upstream"]["clock"]==choice["clock"]]
    posted = turn["posted_ns"]
    before = min(choice["send_ms"],(owned["begin"]["at_ns"]-posted)/1e6)
    restored = start["selected"]["preview"]
    need(choice["body"]["restored_selected_preview_ref"]==restored["preview_ref"]
         and choice["body"]["shape_key_coordinate_sha256"]==restored["shape_key_coordinate_sha256"]
         and choice["body"]["evaluated_geometry_sha256"]==restored["evaluated_geometry_sha256"]
         and state["unchanged"] and not state["deliveries"],"Reversion did not leave the accepted medium intact")
    grade = read(RUN/"scoring"/case/"GRADE.json")
    ordinary = read(checked(grade["native_view_reopen"]))
    preview = choice["args"]["preview_ref"]
    packets = {}
    for view in NEEDED[case]:
        found, _ = model_rows(detail,view,preview,start["context"]["session_id"],before,posted,source_frames)
        need(found,"A required same-draft packet did not reach the model before its decision")
        packet = found[0]
        for role, photo in packet["pictures"].items():
            pin(checked(photo["file"]))
            need(photo["sha256"]==grade["views"][view][role]["sha256"]
                 and ordinary["published_vs_reopened"][role]["byte_exact"],
                 "Formal model saw other pixels than the independently reopened engineering endpoint")
        packets[view] = {"model_evidence_ms":packet["model_evidence_ms"],
                         "picture_hashes":{role:photo["sha256"] for role,photo in packet["pictures"].items()}}
    return {**prior,**raw,"earliest_revert_ms":before,"required_packets_before_revert":packets,
            "cold_engineering_reference":grade["native_view_reopen"],"native_revert":pin(leaf/"NATIVE_STATE_PROOF.json"),
            "new_model_turns":0}


def verify_slot(case, slot, out, product_src):
    delivery_path = checked(slot["delivery"]) if slot.get("delivery") else None
    delivery = read(delivery_path) if delivery_path else {}
    if delivery.get("status") != "verified":
        declined = no_delivery(case,slot,delivery)
        if declined["status"]=="reverted_without_delivery":
            return verify_revert(case,slot,declined)
        return declined
    result = {"case": case, "delivery": slot["delivery"], "file": delivery["file"],
              "cold_verification": "not_run", "retried_model_task": False}
    saved = delivery["reopen"]["save_receipt"]
    need(checked(delivery["file"]) == Path(saved["path"]).resolve(strict=True)
         and saved["saved_sha256"] == delivery["file"]["sha256"], "Delivery file/two-key receipt differs")
    need(slot["observed_turn_submissions"] == 1, "Only the actual single approved formal turn admits its model delivery")
    detail = slot.get("detail")
    if not detail:
        return {**result, "status": "formal_media_audit_missing", "missing": list(NEEDED[case]),
                "audit_failure": slot.get("audit_failure")}
    receipt_path = checked(slot["receipt"])
    leaf = receipt_path.parent
    receipt = read(receipt_path)
    turn_pin, = receipt["turns"]
    turn = read(checked(turn_pin))
    session = read(leaf/"REGISTERED_SELECTED.json")["context"]["session_id"]
    need(session == formal.SESSION, "The real formal session and case binding differ")
    posted = turn["posted_ns"]
    need(isinstance(posted, int), "Formal turn did not provide its actual request clock")
    choice, held = matching_saved_choice(detail, saved, session)
    if choice is None:
        return {**result, "status": "saved_without_bound_model_choice", "held_choices": held}
    app_items, model_image_events, raw_protocol = app_evidence(leaf, receipt, turn)
    choices = [port for port in app_items.values() if port["upstream"]["clock"] == choice["clock"]]
    if len(choices) != 1 or choices[0]["begin"] is None:
        return {**result, "status": "save_call_has_no_actual_app_start", "choice": choice, **raw_protocol}
    selected = choices[0]
    # Bound by the earlier of the observed App item start and its wire initiation.
    choice_ms = min(choice["send_ms"], (selected["begin"]["at_ns"]-posted)/1e6)
    prefix = {"operation_id": saved["operation_id"], "preview_ref": saved["preview_ref"],
              "choice_request_ms": choice_ms, "choice": choice, "held_choices": held,
              "actual_choice_app_item": selected["item_id"], "actual_choice_app_begin": selected["begin"],
              "receipt": pin(receipt_path), "turn": turn_pin, **raw_protocol}
    observed = {view: model_rows(detail, view, saved["preview_ref"], session, choice_ms, posted, model_image_events)
                for view in NEEDED[case]}
    missing = [view for view, (rows, _) in observed.items() if not rows]
    if missing:
        return {**result, **prefix, "status": "missing_same_draft_media_before_choice",
                "missing": missing, "observed_view_attempts": {key: pair[1] for key, pair in observed.items()}}
    images = out/"chosen_media"
    images.mkdir(parents=True, exist_ok=False)
    media = {view: materialize(images, view, candidates, app_items, saved["preview_ref"])
             for view, (candidates, _) in observed.items()}
    missing = [view for view, capture in media.items() if capture is None]
    if missing:
        return {**result, **prefix, "status": "actual_wire_media_missing", "missing": missing, "model_media": media}
    latest = max(record["actual_model_media_ms"] for record in media.values())
    observed_proof = {**prefix, "media": media, "all_required_media_arrived_ms": latest,
                      "explicit_reselection_after_media_ms": choice_ms-latest}
    write(images/"PROVENANCE.json", observed_proof)
    cold_output = out/"cold"
    status = cold.audit(SimpleNamespace(case=case, delivery=delivery_path, complete=images/"COMPLETE.json",
                        closeup=images/"CLOSEUP.json" if case=="richie" else None,
                        product_src=product_src, output=cold_output, blender=cold.BLENDER, timeout_s=90.))
    return {**result, **prefix, "status": "verified_model_selected_delivery" if status=="verified" else "cold_verification_failed",
            "observed_photo_proof": pin(images/"PROVENANCE.json"), "cold_verification": status,
            "cold_evidence": pin(cold_output/"RESULT.json")}


def verify_all(audit_path, output, src):
    started = perf_counter_ns()
    audit = read(audit_path)
    batch = read(checked(audit["batch"]))
    release = read(checked(batch["release"]))
    product = read(src.parent/"PRODUCT.json")["product"]
    need(release["settings"]["product"] == formal.prior.prev.product_pin(product),
         "The independent renderer must use the same isolated product as the real model turn")
    need(output.is_relative_to(RUN) and audit_path.is_relative_to(RUN),
         "Both formal records and post-close evidence must be within this private 031 run")
    audit_slots = {slot["case"]: slot for slot in audit["slots"]}
    batch_slots = {slot["case"]: slot for slot in batch["slots"]}
    need(audit_slots.keys() == batch_slots.keys() and set(audit_slots) <= set(NEEDED)
         and len(audit_slots) == len(audit["slots"]) == len(batch["slots"]), "The formal denominator or case list changed")
    output.mkdir(parents=True, exist_ok=False)
    results = {}
    for case, slot in audit_slots.items():
        at = perf_counter_ns()
        common = {key: slot.get(key) for key in ("case", "status", "observed_turn_submissions", "receipt", "delivery")}
        need(all(batch_slots[case].get(key)==value for key, value in common.items()), "The audit moved a formal slot")
        try:
            result = verify_slot(case, slot, output/case, src)
        except Exception:
            result = {"case": case, "status": "evidence_processing_error", "failure": traceback.format_exc(),
                      "retried_model_task": False}
        if (leaf := output/case).is_dir():
            write(leaf/"MODEL_DELIVERY.json", {**result, "elapsed_ns": perf_counter_ns()-at})
        results[case] = {**result, "elapsed_ns": perf_counter_ns()-at}
    output_status = {"audit": pin(audit_path), "batch": audit["batch"], "per_case": results,
                     "elapsed_ns": perf_counter_ns()-started, "new_model_turns": 0}
    write(output/"MODEL_READBACK.json", output_status)
    return output_status


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--product-src", type=Path, default=RUN/"candidate_final/src")
    args = parser.parse_args()
    result = verify_all(args.audit.resolve(strict=True), args.output.resolve(), args.product_src.resolve(strict=True))
    for case, row in result["per_case"].items():
        print(case, row["status"])
