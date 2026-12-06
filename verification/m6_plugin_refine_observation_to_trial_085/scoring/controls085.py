"""Replay the actual ordinary 085 refusal reasons and retained native state."""
from argparse import ArgumentParser
import json
from pathlib import Path

from replay084_085 import ROOT
from native085 import nominated
from ordinary084 import raw_engineering_calls
from section084 import pin,read,save


REFUSALS={
    "NO_DEFAULT_STRENGTH":"guided_reference_preparation_requires_explicit_authorized_strength",
    "UNAUTHORIZED_STRENGTH":"guided_reference_preparation_requires_explicit_authorized_strength",
    "NO_MIXED_SHORT_AND_INLINE_SELECTION":"guided_reference_observation_use_only_one_selected_reference",
    "UNRELATED_SESSION_CANNOT_REUSE_SELECTION":"guided_reference_session_mismatch",
    "UNKNOWN_TOKEN_DOES_NOT_SELECT_LAST_CANDIDATE":"guided_reference_observation_unknown_or_expired_select_current_evidence",
    "REJECT_SHORT_REF_AFTER_ACTUAL_FOREGROUND":"guided_reference_observation_scene_changed_repeat_current_observation",
    "REFUSED_OLD_CHOICE_ON_ACTUALLY_TRANSFORMED_MESH":"guided_reference_observation_scene_changed_repeat_current_observation",
    "OLD_GALLERY_PHOTO_REFUSED_ON_TRANSFORMED_MESH":"guided_reference_original_image_expired_after_geometry_change",
    "PREPARE_WITH_EXISTING_UNREVIEWED_DRAFT":"guided_reference_preparation_review_existing_preview",
    "PREPARE_WITH_REVIEWED_DRAFT_AWAITING_SELECTION":"guided_reference_preparation_review_existing_preview",
    "PREPARATION_REFUSED_AFTER_ATTEMPT_SPENT":"local_refine_trial_attempt_limit_reached",
}


def actual_refusal(calls,tag,expected):
    found=calls[tag]
    body=found["body"]
    reason=body.get("error") or body.get("reason")
    if body.get("status") not in {"rejected","error"} or not reason or expected not in reason or body.get("writes",0)!=0:
        raise ValueError(f"Actual {tag} refusal differs: {tag}, {reason}")
    return found


def no_offer(row):
    value=row["body"]
    policy=value.get("observation_to_trial") or {}
    if list(nominated(value)) or policy.get("writes")!=0 or policy.get("geometry_edit_authorized") is not False:
        raise ValueError("A read-only exclusion could authorize or propose a trial")
    return policy


def proven_same(leaf,names):
    readings=[(leaf/(tag+".json")) for tag in names]
    values=[]
    for path in readings:
        reply=read(path)["response"]
        value,=[row.removeprefix("QA021=") for row in reply["result"]["result"].splitlines() if row.startswith("QA021=")]
        values.append(json.loads(value))
    if any(value!=values[0] for value in values[1:]):
        raise ValueError("Read-only or refusal changed the actual geometry or named layer")
    return [pin(path) for path in readings]


def main_controls(leaf):
    calls={row["tag"]:row for row in raw_engineering_calls(leaf)}
    rejected={tag:actual_refusal(calls,tag,reason) for tag,reason in REFUSALS.items()}
    enclosure=calls["LIVE_READ_WITH_ACTUAL_FOREGROUND"]
    protected=calls["ACTUAL_OLD_PROTECTED_SOURCE_POINT"]
    after_second=calls["SECOND_VERIFIED_BUT_DISTINCT_MATERIAL_CHOICE"]
    first=calls["ORIGINAL_REGION_6"]
    for row in (enclosure,protected,calls["ORIGINAL_REGION_7"]):
        no_offer(row)
    candidate=calls["EXPLICIT_SELECTED_OBSERVATION_SHORT_PREPARATION"]
    chosen=candidate["request"]["observation_ref"]
    first_tokens={token for data,token in nominated(first["body"]) if data["target_triangle"]==73271}
    latest_tokens={token for data,token in nominated(after_second["body"]) if data["target_triangle"]==73358}
    if not (chosen in first_tokens and latest_tokens and latest_tokens.isdisjoint(first_tokens) and
            candidate["body"]["selected_observation_ref"]==chosen and candidate["body"]["writes"]==0 and candidate["body"]["moved_vertex_count"]==0 and
            first["rpc_id"]<after_second["rpc_id"]<candidate["rpc_id"]):
        raise ValueError("B did not actually return to the specifically selected first observation")
    if not (enclosure["body"]["target"]["reason"]=="other_object_is_first_in_view" and protected["body"]["target"]["triangle"]==120923):
        raise ValueError("Actual foreground and hard-protected native point changed")
    baseline=read(leaf/"RESULT.json")["current"]
    native_proofs=[pin(leaf/(tag+".json")) for tag in ("ACTUAL_SELECTED_POINT_OCCLUDER","ACTUAL_PRIVATE_SCENE_TRANSFORM", "ACTUAL_PROTECTED_FACE_INDEPENDENT_DOMAIN")]
    same=proven_same(leaf,("SOURCE_BEFORE","UNCHANGED_CURRENT_AFTER_TWO_BOXES_AND_ALTERNATE","RETURNED_EXACT_AFTER_ACTUAL_STALE_CONTROLS",
                           "ACTUAL_READ_NEGATIVES_PRESERVED_PRISTINE","PREPARATION_HAS_ZERO_NATIVE_MOVEMENT","SOURCE_AFTER"))
    return {"ordinary_refusals":rejected,"actual_wrong_first_layer_read":enclosure,"actual_hard_protected_native_read":protected,
            "no_supported_opposite_box":calls["ORIGINAL_REGION_7"],"earlier_73271":first,"later_valid_73358":after_second,
            "first_chosen_after_later_valid_73358":candidate,"actual_negative_geometry_evidence":native_proofs,
            "actual_identical_native_readonly_or_rolled_back_states":same,"registered_current_copy":baseline}


def authored(leaf,lane):
    calls={row["tag"]:row for row in raw_engineering_calls(leaf)}
    current=calls["READ_VALID_AUTHORED_SOURCE_NOT_A_CENTER_TARGET"]
    no_offer(current)
    proof=current["body"]["cheekward_center"]
    if not (proof["paired_stations"]==8 and proof["center_to_history_mm"]==0 and
            (proof["far_to_history_mm"]>.19 if lane=="far_only" else proof["far_to_history_mm"]==0)):
        raise ValueError("Actual valid authored source did not demonstrate the required far-only or normal control")
    return {"actual_read_only":current,"actual_no_trial":actual_refusal(calls,"ACTUAL_EXPLICIT_NO_TRIAL_FOR_NORMAL_CENTER","cheekward_center_within_repeatability"),
            "preserved_current":proven_same(leaf,("SOURCE_BEFORE","AFTER_NO_CENTER_TRIAL","SOURCE_AFTER"))}


def ordinary_wind(leaf):
    found=[]
    for row in raw_engineering_calls(leaf):
        if row["op"]!="compare_reference" or row["error"]:
            continue
        no_offer(row)
        value=row["body"]
        if value.get("status")=="regional_reference_compared" and (value.get("repair_direction") or {}).get("status")!="unknown":
            raise ValueError("No common registered tissue cannot authorize directional advice")
        found.append(row)
    if not found:
        raise ValueError("Actual held Wind ordinary comparison did not execute")
    return found


def reselected_other_point(leaf):
    calls={row["tag"]:row for row in raw_engineering_calls(leaf)}
    earlier=calls["ORIGINAL_REGION_6"]
    later=calls["SECOND_VERIFIED_BUT_DISTINCT_MATERIAL_CHOICE"]
    selected=calls["ACTUAL_EXPLICITLY_RESELECTED_73358_PREPARATION"]
    now=selected["body"]
    first={token for item,token in nominated(earlier["body"]) if item["target_triangle"]==73271}
    second={token for item,token in nominated(later["body"]) if item["target_triangle"]==73358}
    if not (earlier["rpc_id"]<later["rpc_id"]<selected["rpc_id"] and second.isdisjoint(first) and first and second and
            selected["request"]["observation_ref"]==now["selected_observation_ref"] and now["selected_observation_ref"] in second and
            now["selection"]["target"]["triangle"]==73358 and now["trial_attempts_remaining"]==1 and now["moved_vertex_count"]==now["writes"]==0 and
            not any(row["op"] in {"preview","commit"} for row in calls.values())):
        raise ValueError("Actual second selection did not demonstrate a distinct explicit native point without a draft")
    return {"initial":earlier,"alternate":later,"actual_selected_second":selected,
            "actual_same_native":proven_same(leaf,("SOURCE_BEFORE","NO_DRAFT_AFTER_SECOND_SELECTION_PREP","SOURCE_AFTER"))}


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--main",type=Path,required=True)
    cli.add_argument("--normal",type=Path)
    cli.add_argument("--far-only",type=Path)
    cli.add_argument("--wind",type=Path)
    cli.add_argument("--reselected",type=Path)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    for supplied in (args.main,args.normal,args.far_only,args.wind,args.reselected,args.out.parent):
        if supplied is not None and not supplied.resolve(strict=True).is_relative_to(ROOT.resolve()):
            raise ValueError("Controls may only be audited in the 085 private evidence root")
    report={"main":main_controls(args.main)}
    if args.normal:
        report["normal"]=authored(args.normal,"normal")
    if args.far_only:
        report["far_only"]=authored(args.far_only,"far_only")
    if args.wind:
        report["wind"]=ordinary_wind(args.wind)
    if args.reselected:
        report["second_candidate_explicitly_selected_without_trial"]=reselected_other_point(args.reselected)
    save(args.out,report)
