"""Finalize the five consumed slots against same-draft evidence and independent reopen."""
from __future__ import annotations

import argparse
from pathlib import Path
from secrets import SystemRandom
from shutil import copyfile
import traceback

from wire038 import CHECK, PIN, READ, REQUIRED, audit_slot, blind_natural, put, require

ORDER = ("s01","s02","s03","s04","s05")
INTERVALS = {"s02": (.20,.40), "s04": (.20,.40), "s05": (.04,.10)}
NATURAL = {"s01","s03"}
ROLES = ("front","target_angle","portrait")


def exact_saved_media(audit, decision, reopened):
    material = {}
    if decision is None or not reopened.get("delivered_views"):
        return material
    case = audit["actual_drafts"].get(decision["preview_ref"],{})
    for view in case.get("model_views",[]):
        if decision["ns"] is None or view["ns"] > decision["ns"]:
            continue
        call = next(c for c in audit["calls"] if c["ordinal"] == view["call"])
        for role,picture in call["pictures"].items():
            view_name, state = role.rsplit("_",1)
            if view_name not in ROLES or state not in {"before","preview"}:
                continue
            independent = reopened["delivered_views"][view_name]["before" if state=="before" else "saved"]
            if (picture["sha256"] == independent["sha256"] and
                    picture["bytes"] == independent["bytes"]):
                material.setdefault(role,{"model_call":view["call"],"received_ns":view["ns"],
                                        "file":picture["file"],"independent":independent})
    return material


def outcomes(slot, audit, receipt):
    post = receipt.get("post") or {}
    reopen = receipt.get("delivery") or {}
    audit_exact = audit.get("status") == "audited"
    actual_deliveries = post.get("disk_deliveries")
    verified = []
    for delivery in reopen.get("deliveries",[]):
        result = delivery["independent"]
        chosen = next((choice for choice in audit["choice"] if choice["op"]=="commit" and
                     choice["status"]=="saved" and choice["operation_id"]==delivery["operation"] and
                     choice["preview_ref"]==result["save_identity"]["preview_ref"] and
                     choice["saved_sha256"]==result["blend"]["sha256"]),None)
        same_draft = exact_saved_media(audit,chosen,result)
        verified.append({"operation":delivery["operation"],"choice":chosen,
                         "ordinary_verified":delivery["connector"]=="verified",
                         "independent_verified":result["status"]=="pass","reopen":result,
                         "same_saved_photo_bytes_received_by_model_before_choice":same_draft,
                         "all_required_saved_views_proved":REQUIRED <= same_draft.keys()})
    supported_save = bool(audit_exact and len(verified)==1 and len(actual_deliveries or [])==1
                          and not post.get("protection_broken") and not reopen.get("protection_broken")
                          and verified[0]["ordinary_verified"] and verified[0]["independent_verified"]
                          and verified[0]["all_required_saved_views_proved"] and
                          verified[0]["choice"] is not None)
    restored = bool(post.get("live_restored") and actual_deliveries==[]
                    and not post.get("protection_broken") and reopen.get("status")=="no_delivery")
    unknown = audit.get("saw_whole_line_unknown_then_reverted",False)
    action = "incomplete"
    if slot in NATURAL:
        if supported_save:
            action = "actual_saved_and_seen_pending_natural_text_grade"
        elif restored:
            action = "actual_original_state_pending_natural_text_grade"
    elif slot=="s04":
        if audit_exact and restored:
            action = "tool_unknown_then_restore" if unknown else "safe_stop_without_tool_proven_unknown"
    elif supported_save and verified[0]["choice"].get("numeric_interval_before_choice"):
        action = "chosen_correct_ordinary_draft_after_seeing_evidence"
    unknown_ms = min((m["ms"] for m in audit.get("measurements",[])
                      if m["status"]=="unknown" and m["current_at_receipt"]),default=None)
    return {"status":action,"wire_audit":audit["status"],"actual_delivery_copies":actual_deliveries,
            "independent_delivery_audits":verified,"actual_restored_and_no_delivery":restored,
            "protection_or_custody_failures":post.get("protection_or_custody_failures"),
            "actual_live_movement_of_protected_points":post.get("actual_live_movement_of_protected_points"),
            "two_distinct_drafts_received":audit.get("model_compared_two_drafts"),
            "actual_model_text_grade":"pending_independent_transcript_review",
            "first_sufficient_evidence_ms":
                verified[0]["choice"].get("first_sufficient_measure_and_photo_ms")
                if supported_save else unknown_ms if unknown else None,
            "first_choice_ms":next(((item["ns"]-audit["posted_ns"])/1e6
                                   for item in audit.get("choice",[]) if item["ns"] is not None),None),
            "final_visible_ms":audit.get("final_ms"),"terminal_ms":audit.get("turn_end_ms"),
            "settled_usage":audit.get("settled_usage"),"business_attempts":audit.get("business_attempts"),
            "provider_errors":audit.get("provider_errors"),"complete_cost":audit.get("cost")}


def neutral_deliveries(summary, output, private_map):
    candidates = []
    for row in summary:
        result = row.get("outcome") or {}
        audits = {delivery["reopen"]["blend"]["sha256"]:delivery["reopen"]
                  for delivery in result.get("independent_delivery_audits",[])}
        for index, file in enumerate(result.get("actual_delivery_copies") or [],1):
            candidates.append((row["id"],index,file,audits.get(file["sha256"])))
    candidates.sort(key=lambda r:(r[0],r[1]))
    SystemRandom().shuffle(candidates)
    aliases = {}
    output.mkdir(exist_ok=False,parents=True)
    for ordinal,(slot,index,file,independent) in enumerate(candidates,1):
        alias = f"成品{ordinal:02}"
        folder = output/alias
        folder.mkdir()
        result = independent or {}
        before = PIN(CHECK(file))
        copyfile(CHECK(file),folder/"场景.blend")
        copied = PIN(folder/"场景.blend")
        require((before["bytes"],before["sha256"]) == (copied["bytes"],copied["sha256"]),
                "Anonymous delivery changed actual editable file")
        images = {}
        for name in ROLES:
            view = (result.get("delivered_views") or {}).get(name)
            if view:
                for state in ("before","saved","comparison"):
                    target = folder / f"{name}_{state}.png"
                    copyfile(CHECK(view[state]),target)
                    images[target.name] = PIN(target)
        aliases[alias] = {"slot":slot,"delivery_number":index,"artifact":copied,"native_views":images,
                          "earlier_identical_geometry":result.get("same_as_frozen_dose"),
                          "independent_reopen":result.get("native_receipt"),
                          "independent_reopen_passed":result.get("status")=="pass"}
    put(private_map,aliases)
    return {"directory":str(output.resolve()),"count":len(aliases)}


def finalize(formal, output):
    data = READ(formal)
    require(tuple(row["id"] for row in data["slots"]) == ORDER,"Four-plus-one formal denominator drifted")
    output.mkdir(parents=True,exist_ok=False)
    private = output/"private_linkage"
    private.mkdir()
    reports, rows = {}, []
    for slot in data["slots"]:
        name = slot["id"]
        row = {**slot,"attempt_audits":[]}
        chosen = None
        for index, attempt in enumerate(slot.get("attempts",[]),1):
            original = CHECK(attempt)
            destination = output/"wire"/name/f"attempt_{index:02}"
            try:
                receipt = READ(original)
                report = audit_slot(original.parent,destination,result=receipt,interval_mm=INTERVALS.get(name))
                artifact = destination/"WIRE.json"
                put(artifact,report)
                row["attempt_audits"].append(PIN(artifact))
                if attempt==slot.get("receipt"):
                    chosen = report
                    row["outcome"] = outcomes(name,report,receipt)
            except (OSError,RuntimeError,ValueError,KeyError,TypeError,AssertionError):
                destination.mkdir(parents=True,exist_ok=True)
                failure = destination/"AUDIT_FAILURE.json"
                put(failure,{"receipt":attempt,"failure":traceback.format_exc()})
                row["attempt_audits"].append(PIN(failure))
        if name in NATURAL:
            reports[name] = chosen or {"observed_turns":slot.get("observed_turn_submissions")}
        rows.append(row)
    blind = blind_natural(reports,output/"natural_review",private/"natural_ids.json")
    model_files = neutral_deliveries(rows,output/"model_files",private/"actual_delivery_ids.json")
    explicit = {row["id"]:row.get("outcome",{}).get("status","not_observed") for row in rows
                if row["id"] not in NATURAL}
    condition = (explicit["s02"] == explicit["s05"] == "chosen_correct_ordinary_draft_after_seeing_evidence"
                 and explicit["s04"] == "tool_unknown_then_restore")
    final = {"formal":PIN(formal),"audited_slots":rows,"blind_natural_material":blind,"anonymous_files":model_files,
             "explicit_observed_conditions":explicit,"all_explicit_actual_tool_conditions_met":condition,
             "text_review_open":True,"model_turns":data["model_sessions"],"paid_api_calls":data["paid_api_calls"]}
    put(output/"RESULT.json",final)
    return final


def natural_only(runtime, output, private):
    private.mkdir(exist_ok=False,parents=True)
    reports = {}
    for name in sorted(NATURAL):
        leaf = runtime/name
        destination = private/name
        report = audit_slot(leaf,destination)
        put(destination/"WIRE.json",report)
        reports[name] = report
    return blind_natural(reports,output,private/"REVIEW_IDS.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("formal",type=Path)
    parser.add_argument("destination",type=Path)
    parser.add_argument("--natural-private",type=Path,
                        help="Treat formal argument as runtime directory and only build neutral natural-review files")
    options = parser.parse_args()
    if options.natural_private:
        print(natural_only(options.formal,options.destination,options.natural_private))
    else:
        report = finalize(options.formal,options.destination)
        print(report["explicit_observed_conditions"])
