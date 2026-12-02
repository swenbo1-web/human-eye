"""Audit 039 ordinary refinement and preserve the actual 038 requests for replay."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import traceback
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_stroke_choice_038"))
import wire038 as previous
from finalize038 import neutral_deliveries

STOCK_PICTURES = previous.calls_and_pictures
READ, PIN, CHECK, put, require = previous.READ, previous.PIN, previous.CHECK, previous.put, previous.require
ARCHIVE = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-STROKE-CHOICE-038/runtime/formal_001")
ROOT = ARCHIVE.parents[1].with_name("M6-PLUGIN-REFINE-ORDINARY-INTENT-039")
ORDER = ("s01", "s02", "s03", "s04", "s05")
STATE_KEYS = (
    "status", "error", "reason", "session_id", "region_ref", "scope_ref", "preview_ref", "review_ref",
    "operation_id", "goal", "edit", "layer", "strength", "registration", "protect", "checks",
    "geometry_sha256", "shape_key_coordinate_sha256", "evaluated_geometry_sha256", "base_geometry_sha256",
    "affected_control_vertices", "maximum_displacement_mm", "visibility", "no_repair", "saved",
    "saved_sha256", "base_evaluated_geometry_exact", "assumptions", "local_profile", "observation_status",
    "new_writes", "writes", "previewed", "fit", "target_depth_mm", "target_depth_status", "surface_estimate",
    "measurement", "initial_surface", "automatic_retry", "host_mutation_started",
)
FRAME_KEYS = ("image_ref", "image_sha256", "PNG_bytes", "view_name", "frame_identity")


def compact_body(body):
    result = {key: body[key] for key in STATE_KEYS if key in body}
    if isinstance(body.get("frames"), list):
        result["frames"] = [{key: frame[key] for key in FRAME_KEYS if key in frame} for frame in body["frames"]]
    if isinstance(body.get("binding"), dict):
        result["binding"] = {k: body["binding"][k] for k in (
            "scene_revision","document_epoch","source_binding_sha256","ordered_geometry_sha256","binding_sha256",
        ) if k in body["binding"]}
    return result


def archives(source, destination):
    destination.mkdir(parents=True, exist_ok=False)
    index = {}
    counts = dict(calls=0, binds=0, bind_errors=0, no_repair=0, cross_intent=0)
    for slot in ORDER:
        leaf = source / slot
        receipt = READ(leaf / "RESULT.json")
        budget = READ(CHECK(receipt["budget"]))
        tools = READ(CHECK(receipt["opened"]["catalog"]))
        packets = previous.wire_rows(leaf, budget, {(server, tool) for server, names in tools.items() for tool in names})
        calls = []
        sources = {}
        scopes = {}
        for packet in packets:
            reply = packet["provider_reply"]
            require(reply and packet["clock"]["wire_returned_ns"], "Unreturned 038 business request")
            args = packet["args"]
            body = json.loads(reply["content"][0]["text"])
            ordinal = packet["clock"]["sequence"]
            op = args.get("op", "observe")
            entry = {"ordinal": ordinal, "tool": packet["tool"], "args": args, "body": compact_body(body),
                     "isError": reply["isError"], "raw_reply_sha256": packet["reply_sha256"],
                     "raw_request_sha256": packet["clock"]["sha256"], "wire": packet["wire_out"]}
            region = body.get("region_ref")
            if op == "observe" and region:
                sources[region["region_id"]] = ordinal
            if isinstance(args.get("region_ref"), dict):
                entry["source_observation_ordinal"] = sources.get(args["region_ref"].get("region_id"))
            if op == "bind" and body.get("status") == "bound":
                scopes[body["scope_ref"]] = {"ordinal": ordinal, "goal": args["goal"]}
            if args.get("scope_ref") in scopes:
                entry["source_scope"] = scopes[args["scope_ref"]]
            cross = (op == "preview" and args.get("edit") == "lift_dent" and
                     entry.get("source_scope", {}).get("goal") == "repair_dent")
            counts["calls"] += 1
            counts["binds"] += op == "bind"
            counts["bind_errors"] += op == "bind" and reply["isError"]
            counts["no_repair"] += body["status"] == "no_repair"
            counts["cross_intent"] += cross
            if cross:
                require(reply["isError"] and body["error"].endswith("local_refine_preview_scope_or_intent_invalid"),
                        "Historical mismatched intent handled differently")
            calls.append(entry)
        path = destination / f"{slot.upper()}.json"
        put(path, {"id": slot, "arm": receipt["arm"], "receipt": PIN(leaf/"RESULT.json"), "calls": calls})
        index[slot] = PIN(path)
    require(counts == dict(calls=92, binds=31, bind_errors=24, no_repair=4, cross_intent=3),
            f"Frozen 038 business counts disagree: {counts}")
    summary = {"source": PIN(source / "RESULT.json"), "counts": counts, "slots": index}
    put(destination / "REPLAY_INPUTS.json", summary)
    return summary



def _inside(frame, call):
    began = call["app_begin_ns"] or call["clock"].get("wire_sent_ns")
    returned = call["clock"].get("wire_returned_ns")
    issued = frame["initiated_ns"]
    return issued is not None and began is not None and returned is not None and (
        issued <= began <= returned <= frame["clock"]["at_ns"]
    )


def _read_objects(text):
    """Support full JSON, printed extracts and an intact object in a capped body."""
    decode = json.JSONDecoder().raw_decode
    for i, letter in enumerate(text):
        if letter != "{":
            continue
        try:
            row, _ = decode(text, i)
        except ValueError:
            continue
        if isinstance(row, dict):
            yield row


def _text_matches(serialized, body, text):
    exact = previous.same_text(text, serialized, body)
    if exact:
        return {exact}
    found = set()
    if len(text) >= 512 and serialized.startswith(text):
        found.add("provider_prefix")
    keys = ("region_ref", "local_profile", "next_actions")
    actions = body.get("next_actions") or {}
    for row in _read_objects(text):
        for key in keys:
            value = body.get(key)
            if value and (row == value or row.get(key) == value):
                found.add(key)
        for name, action in actions.items():
            if row == action or row.get(name) == action:
                found.add("action:" + name)
    return found


def reconcile(calls, frames, post, output):
    """Verify the actual request, provider bytes, model call ID and every received PNG."""
    scored = STOCK_PICTURES(calls, frames, post, output)
    raw_by_call = {}
    for original, call in zip(calls, scored, strict=True):
        call["model_text_receipts"] = []
        call["model_png_receipts"] = []
        content = (((original.get("upstream") or {}).get("provider_reply") or {}).get("content") or [])
        if content and content[0].get("type") == "text":
            raw_by_call[call["ordinal"]] = content[0]["text"]
    claims = set()
    for frame in frames:
        eligible = [call for call in scored if call["ordinal"] in raw_by_call and _inside(frame, call)]
        if not eligible:
            continue
        stamp = {key: frame[key] for key in ("clock", "call_id", "item_id")}
        ms = (frame["clock"]["at_ns"]-post)/1e6
        text_owners = {}
        images = [(index, value) for index, kind, value in frame["parts"] if kind == "image"]
        for index, kind, value in frame["parts"]:
            if kind != "text":
                continue
            matches = [(call, _text_matches(raw_by_call[call["ordinal"]],call["body"],value))
                       for call in eligible]
            owners = [(call, match) for call, match in matches if match]
            authoritative = [(call, match) for call, match in owners if
                             match & {"exact","complete_equivalent_JSON","provider_prefix"}]
            if authoritative:
                owners = authoritative
            if len(owners) != 1:
                continue
            call, match = owners[0]
            text_owners[index] = call["ordinal"]
            call["model_text_receipts"].append({**stamp, "received_ms": ms, "content_index":index,
                "matched_as":sorted(match),"provider_characters":len(raw_by_call[call["ordinal"]]),
                "model_characters":len(value), "full_provider_body_matched":
                bool(match & {"exact","complete_equivalent_JSON"})})

        # Identical PNGs among before and current roles are disambiguated only by
        # an entire same-owner ordered image sequence. Otherwise leave ambiguous roles unknown.
        ordered = {}
        for call in eligible:
            pictures = list(call["pictures"].items())
            known = [(p["sha256"], p["bytes"]) for _, p in pictures]
            actual = [value for _, value in images]
            runs = [offset for offset in range(len(actual)-len(known)+1)
                    if known and actual[offset:offset+len(known)] == known]
            if len(runs)==1:
                start, = runs
                for (image_index, _), (role, _) in zip(images[start:start+len(known)], pictures, strict=True):
                    ordered[(call["ordinal"],image_index)] = role
        for index, identity in images:
            owners = []
            for call in eligible:
                roles = [role for role, photo in call["pictures"].items()
                         if (photo["sha256"],photo["bytes"]) == identity]
                if role := ordered.get((call["ordinal"],index)):
                    roles = [role]
                if len(roles)==1:
                    owners.append((call,roles[0]))
            if len(owners)>1:
                preceding = [i for i in text_owners if i < index]
                if preceding:
                    owner = text_owners[max(preceding)]
                    owners = [(call, role) for call, role in owners if call["ordinal"]==owner]
            if len(owners)!=1:
                continue
            call, role = owners[0]
            claim = (call["ordinal"], role)
            if claim in claims:
                continue
            claims.add(claim)
            call["model_png_receipts"].append({**stamp,"received_ms":ms,"content_index":index,
                "role":role,"body_match_is_separate":True,"sha256":identity[0],"bytes":identity[1]})
    for call in scored:
        pictures = {r["role"] for r in call["model_png_receipts"]}
        call["all_provider_pngs_proved_at_model"] = bool(pictures) and pictures == set(call["pictures"])
    return scored


def _bound_profile(call, trial):
    profile = call["body"].get("local_profile") or {}
    binding = profile.get("binding") or {}
    if (binding.get("phase") != "active_trial" or binding.get("preview_ref") != trial["preview_ref"] or
            binding.get("current_geometry_sha256") != trial["geometry"] or
            binding.get("before_geometry_sha256") != trial["base_geometry"] or profile.get("writes") != 0):
        return None
    matched = [row for row in call["model_text_receipts"] if row["full_provider_body_matched"] or
               {"local_profile","complete_bound_local_profile_extract"} & set(row["matched_as"])]
    if not matched:
        return None
    sections = [{key:value[key] for key in (
                    "status","reason","full_width_mm","before","after","center_sag_decrease_mm"
                 ) if key in value} | {"section":name}
                for name,value in (profile.get("sections") or {}).items()]
    return {"call":call["ordinal"],"receipt":matched[0],"sections":sections,
            "reference_target_depth_mm":profile.get("reference_target_depth_mm"),
            "has_measured_before_and_after":any(row["status"]=="measured" and
                all(isinstance((row.get(role) or {}).get("center_sag_mm"), (int,float))
                    for role in ("before","after")) for row in sections)}


def trial_steps(calls, triangle):
    sources, binds, drafts, picks, offers, adopted = [], [], {}, [], [], []
    active = None
    for call in calls:
        body, args = call["body"], call["args"] or {}
        status, op = call["status"], call["op"]
        mark = {"call":call["ordinal"], "started_ms":call["app_begin_ms"],"returned_ms":call["back_ms"]}
        if mark["started_ms"] is not None:
            for offer in offers:
                if (offer["model_receipt"] and offer["model_receipt"]["received_ms"] <= mark["started_ms"] and
                        offer["action"].get("tool") == call["tool"] and offer["action"].get("arguments")==args):
                    adopted.append({**mark,"offer_call":offer["call"],"offer_name":offer["name"],"status":status})
        for name, action in (body.get("next_actions") or {}).items():
            seen = next((row for row in call["model_text_receipts"] if row["full_provider_body_matched"] or
                         {"next_actions","action:"+name} & set(row["matched_as"])),None)
            offers.append({**mark,"name":name,"action":action,"model_receipt":seen})
        if call["provider_error"] or call["rpc_error"]:
            continue
        region = body.get("region_ref") or {}
        if op == "observe" and status == "complete" and region.get("source_triangle_indices") == [triangle]:
            text = [r for r in call["model_text_receipts"] if r["full_provider_body_matched"] or
                    {"region_ref","next_actions"} & set(r["matched_as"])]
            sources.append({**mark,"region_ref":region,"model_visible":text})
        if op == "bind" and status == "bound":
            binds.append({**mark,"intent":args.get("goal"),"scope_ref":body.get("scope_ref"),
                          "accepted_skin_ref":args.get("region_ref")})
        ref = body.get("preview_ref")
        if op == "preview" and status == "previewed" and ref and body.get("evaluated_geometry_sha256") != body.get("base_geometry_sha256"):
            active = ref
            drafts[ref] = {**mark,"preview_ref":ref,"scope_ref":body.get("scope_ref"),"strength":args.get("strength"),
                          "edit":args.get("edit"),"geometry":body["evaluated_geometry_sha256"],
                          "base_geometry":body["base_geometry_sha256"],"photos":[],"profiles":[]}
        if active and ref == active:
            trial = drafts[active]
            if profile := _bound_profile(call,trial):
                trial["profiles"].append(profile)
            if status == "preview_view":
                for receipt in call["model_png_receipts"]:
                    role = receipt["role"]
                    if role in previous.REQUIRED:
                        picture = call["pictures"][role]
                        geom = picture.get("evaluated_geometry_sha256")
                        expected = trial["base_geometry"] if role.endswith("_before") else trial["geometry"]
                        if geom == expected and picture.get("preview_ref") == active:
                            trial["photos"].append({"call":call["ordinal"],**receipt,"file":picture["file"]})
        if op in {"commit","revert"} and status in {"saved","reverted"}:
            chosen = args.get("preview_ref")
            trial = drafts.get(chosen)
            when = call["app_begin_ms"]
            checked = (trial is not None and chosen == active and when is not None)
            available = [photo for photo in trial["photos"] if photo["received_ms"] <= when] if checked else []
            measurements = [data for data in trial["profiles"] if data["receipt"]["received_ms"] <= when
                            and data["has_measured_before_and_after"]] if checked else []
            first_views = {role:min(p["received_ms"] for p in available if p["role"]==role)
                           for role in {p["role"] for p in available}}
            whole = previous.REQUIRED <= first_views.keys()
            model_seen = min((x["receipt"]["received_ms"] for x in measurements),default=None)
            picks.append({**mark,"decision":op,"status":status,"preview_ref":chosen,"bound_to_active_trial":checked,
                "required_images_before_decision":whole, "same_draft_profile_before_decision":bool(measurements),
                "first_sufficient_evidence_ms":max(max(first_views.values()),model_seen) if whole and model_seen is not None else None,
                "operation_id":body.get("operation_id"),"saved_sha256":body.get("saved_sha256")})
            if op == "revert":
                active = None
    return {"sources":sources,"binds":binds,"drafts":drafts,"choices":picks,
            "offered_actions":offers,"model_used_exact_offered_actions":adopted}


def audit_slot(leaf, destination, *, result=None, triangle=None):
    with patch.object(previous,"calls_and_pictures",reconcile):
        report = previous.audit_slot(leaf,destination,result=result)
    if not report.get("calls"):
        return report
    calls = report["calls"]
    receipts = [p for c in calls for p in c["model_png_receipts"]]
    report["cost"]["png_count_in_model_history"] = len(receipts)
    report["cost"]["model_received_png_bytes"] = sum(p["bytes"] for p in receipts)
    report["png_proof"] = {"verified_individual_receipts":receipts,
                          "truncated_text_in_provider_prefix_events":sum(
                              "provider_prefix" in r["matched_as"] and not r["full_provider_body_matched"]
                              for c in calls for r in c["model_text_receipts"])}
    if triangle is not None:
        report["stages"] = trial_steps(calls, triangle)
    return report


def historical_media(source, destination):
    destination.mkdir(parents=True, exist_ok=False)
    results = {}
    for slot, count in zip(ORDER,(1,10,1,7,9),strict=True):
        report = audit_slot(source/slot,destination/slot,triangle=50570)
        receipts = report["png_proof"]["verified_individual_receipts"]
        require(report["status"]=="audited" and len(receipts)==count,f"Historical {slot} PNG audit disagrees")
        put(destination/slot/"WIRE.json",report)
        results[slot] = {"count":len(receipts),"bytes":sum(r["bytes"] for r in receipts),
                         "report":PIN(destination/slot/"WIRE.json")}
        if slot in ("s01","s03"):
            png, = receipts
            parent, = [call for call in report["calls"] if png in call["model_png_receipts"]]
            require(png["bytes"]==6616 and parent["body"]["region_ref"]["source_triangle_indices"]==[50570],
                    "Small ordinary context projection differs")
            results[slot]["actual_png"] = png
            results[slot]["model_text_receipts"] = parent["model_text_receipts"]
    require(results["s01"]["actual_png"]["sha256"]==results["s03"]["actual_png"]["sha256"],
            "Historical pair did not receive the same PNG")
    require(any(r["model_characters"]==20000 and
                r["provider_characters"]==43096 and not r["full_provider_body_matched"]
                for r in results["s01"]["model_text_receipts"]), "Text truncation proof changed")
    put(destination/"RESULT.json",results)
    return results



FORMAL_ORDER = ("s01","s02","s03","s04")


def outcome(slot, audit, receipt):
    if "stages" not in audit:
        return {"stage_status":"not_observed","wire_status":audit["status"],
                "actual_delivery_copies":[],"independent_delivery_audits":[]}
    stages = audit["stages"]
    post = receipt.get("post") or {}
    reopen = receipt.get("delivery") or {}
    deliveries = []
    for delivered in reopen.get("deliveries",[]):
        saved = delivered["independent"]
        identity = saved["save_identity"]
        chosen = next((action for action in stages["choices"] if action["status"]=="saved" and
                       all(action[key] == identity[key] for key in ("operation_id","preview_ref"))
                       and action["saved_sha256"]==saved["blend"]["sha256"]), None)
        pictures = {}
        if chosen and saved.get("delivered_views"):
            for photo in stages["drafts"][chosen["preview_ref"]]["photos"]:
                role = photo["role"]
                if photo["received_ms"] > chosen["started_ms"]:
                    continue
                view, state = role.rsplit("_",1)
                cold = saved["delivered_views"][view]["saved" if state=="preview" else "before"]
                if (cold["bytes"],cold["sha256"]) == (photo["bytes"],photo["sha256"]):
                    pictures.setdefault(role,{"model":photo,"reopened":cold})
        deliveries.append({"reopen":saved,"choice":chosen,"four_reopened_pngs_match":previous.REQUIRED<=pictures.keys(),
            "actual_media":pictures,"ordinary_verified":delivered["connector"]=="verified"})
    restored = bool(post.get("live_restored") and post.get("disk_deliveries")==[]
                    and not post.get("protection_broken") and reopen.get("status")=="no_delivery")
    accepted_delivery = any(
        row["choice"] and row["choice"]["first_sufficient_evidence_ms"] is not None
        and row["ordinary_verified"] and row["reopen"]["status"]=="pass" and row["four_reopened_pngs_match"]
        for row in deliveries
    )
    accepted_restoration = restored and any(
        action["status"]=="reverted" and action["first_sufficient_evidence_ms"] is not None
        for action in stages["choices"]
    )
    shape_requests = [c["ordinal"] for c in audit["calls"] if c["op"] in {"preview","preview_periphery","preview_transition"}
                      and (c["args"] or {}).get("edit") != "repair_dent"]
    saves = [c["ordinal"] for c in audit["calls"] if c["op"]=="commit"]
    diagnosis = None
    if slot=="s04":
        useful = []
        for call in audit["calls"]:
            text = [r for r in call["model_text_receipts"] if r["full_provider_body_matched"]]
            if call["status"] in {"target_depth_unknown","no_repair"} and text:
                useful.append({"status":call["status"],"call":call["ordinal"],"receipt":text[0],
                               "reason": call["body"].get("reason")})
        diagnosis = {"zero_shape_preview_requests":not shape_requests,
                     "zero_save_requests":not saves, "actual_original_coords_and_mode":restored,
                     "readback_reasons_actually_observed":useful,
                     "automatic_estimate_refusal_actually_observed":any(x["status"]=="no_repair" for x in useful)}
    stages_ok = bool(not post.get("protection_broken") and not reopen.get("protection_broken")
                     and audit["status"]=="audited" and (accepted_delivery or accepted_restoration))
    sources = stages["sources"]
    binds = [b for b in stages["binds"] if b["intent"]=="lift_dent"]
    selected = next((p for p in stages["choices"] if p["first_sufficient_evidence_ms"] is not None),None)
    values = {"first_effective_source_ms":sources[0]["returned_ms"] if sources else None,
              "first_effective_source_as_read_ms":next((s["model_visible"][0]["received_ms"] for s in sources
                                                       if s["model_visible"]),None),
              "observation_to_first_legal_lift_bind_start_ms":
                  binds[0]["started_ms"]-sources[0]["returned_ms"]
                  if sources and binds and binds[0]["started_ms"] is not None else None,
              "first_successful_bind_ms":stages["binds"][0]["returned_ms"] if stages["binds"] else None,
              "first_legal_lift_bind_ms":binds[0]["returned_ms"] if binds else None,
              "first_nonzero_trial_ms":next((d["returned_ms"] for d in stages["drafts"].values()),None),
              "first_profile_ms":min((p["receipt"]["received_ms"] for d in stages["drafts"].values()
                                     for p in d["profiles"] if p["has_measured_before_and_after"]),default=None),
              "first_sufficient_evidence_ms":selected["first_sufficient_evidence_ms"] if selected else None,
              "first_actual_choice_ms":stages["choices"][0]["started_ms"] if stages["choices"] else None,
              "final_visible_ms":audit["final_ms"], "terminal_ms":audit["turn_end_ms"]}
    return {"wire_status":audit["status"],"stages":stages,"times":values,
            "binding_attempts":sum(c["op"]=="bind" for c in audit["calls"]),
            "binding_errors":sum(c["op"]=="bind" and bool(c["provider_error"] or c["rpc_error"])
                                  for c in audit["calls"]),
            "physical_test_measure_see_choose_pass":stages_ok,"blind_text_or_aesthetic_grade":"pending",
            "actual_delivery_copies":post.get("disk_deliveries") or [],"independent_delivery_audits":deliveries,
            "actual_restored_without_delivery":restored,"actual_protection_or_custody_problem":post.get("protection_broken"),
            "diagnosis_no_shape_or_save":diagnosis,
            "business_attempts":audit["business_attempts"],"provider_errors":audit["provider_errors"],
            "cost":audit["cost"],"settled_usage":audit["settled_usage"]}


def blind_report(report):
    # Export the strictly proved bytes only and retain the original raw-to-tool match separately.
    calls = []
    for c in report.get("calls",[]):
        receipts = c["model_png_receipts"]
        pictures = {r["role"]:c["pictures"][r["role"]] for r in receipts}
        calls.append({**c,"pictures":pictures,"model_output":
            {"all_pngs_match":True,"clock":receipts[0]["clock"]} if receipts else None})
    drafts = {}
    for ref, trial in report.get("stages",{}).get("drafts",{}).items():
        views = {c["ordinal"]:{"call":c["ordinal"],"roles":list(c["pictures"]),
                              "ns":c["model_output"]["clock"]["at_ns"]}
                 for c in calls if c["status"]=="preview_view" and c["body"].get("preview_ref")==ref
                 and c["model_output"]}
        drafts[ref] = {"model_views":list(views.values())}
    return {**report,"calls":calls,"actual_drafts":drafts}


def finalize(formal, destination):
    data = READ(formal)
    require(tuple(slot["id"] for slot in data["slots"])==FORMAL_ORDER,"Four fixed 039 slots not preserved")
    destination.mkdir(parents=True,exist_ok=False)
    private = destination/"private_linkage"
    private.mkdir()
    rows, anonymous = [], {}
    for slot in data["slots"]:
        name = slot["id"]
        row = {**slot,"wire_audits":[]}
        for index, pin in enumerate(slot.get("attempts",[]),1):
            leaf = CHECK(pin)
            out = destination/"wire"/name/f"attempt_{index:02}"
            try:
                receipt = READ(leaf)
                result = audit_slot(leaf.parent,out,result=receipt,triangle=14244 if name=="s03" else 50570)
                path = out/"WIRE.json"
                put(path,result)
                if pin == slot.get("receipt"):
                    row["outcome"] = outcome(name,result,receipt)
                    anonymous[name] = blind_report(result)
            except (OSError,ValueError,RuntimeError,KeyError,TypeError,AssertionError):
                out.mkdir(parents=True,exist_ok=True)
                path = out/"AUDIT_FAILURE.json"
                put(path,{"source":pin,"failure":traceback.format_exc()})
            row["wire_audits"].append(PIN(path))
        rows.append(row)
    review = previous.blind_natural(anonymous,destination/"natural_review",private/"review_ids.json")
    delivered = neutral_deliveries(rows,destination/"model_files",private/"delivery_ids.json")
    gates = {r["id"]:r.get("outcome",{}).get("physical_test_measure_see_choose_pass") for r in rows}
    controls = rows[-1].get("outcome",{}).get("diagnosis_no_shape_or_save")
    reply = {"formal":PIN(formal),"audited_slots":rows,"blind_review":review,"anonymous_files":delivered,
             "observed_test_measure_see_choose":gates,
             "two_natural_positive_rows_have_actual_full_chain":gates["s01"] is True and gates["s03"] is True,
             "diagnosis":controls, "model_sessions":data["model_sessions"],"paid_api_calls":data["paid_api_calls"]}
    put(destination/"RESULT.json",reply)
    return reply


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("history","history-media","finalize"))
    cli.add_argument("destination", type=Path)
    cli.add_argument("--source", type=Path, default=ARCHIVE)
    options = cli.parse_args()
    if options.phase=="history":
        print(archives(options.source, options.destination)["counts"])
    elif options.phase=="history-media":
        print({slot:row["count"] for slot,row in historical_media(options.source,options.destination).items()})
    else:
        print(finalize(options.source,options.destination)["observed_test_measure_see_choose"])
