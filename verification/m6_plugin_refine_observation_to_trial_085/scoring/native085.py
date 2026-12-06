"""Join actual 085 ordinary geometry, source witnesses, and independent draft arrays."""
from argparse import ArgumentParser
from pathlib import Path

import numpy as np

from replay084_085 import ROOT,fixed_book
from ordinary084 import observed_sections,raw_engineering_calls,two_post_trial_bases
from score078 import draft_score
from section084 import PairedSection,pin,read,save,wire
from trial_equivalence084 import one
from view_payloads084 import actual_review_files,measure_png_difference


def alternatives(calls,method,status):
    return [row for row in calls if row["op"]==method and row["body"].get("status")==status and not row["error"]]


def nominated(body):
    observation=body.get("observation_to_trial") or {}
    for candidate in observation.get("candidates",[]):
        action=candidate.get("next_request") or {}
        arguments=action.get("arguments") or {}
        if action.get("tool")=="human_eye_local_refine" and arguments.get("op")=="prepare_reference_trial" and arguments.get("observation_ref"):
            yield candidate,arguments["observation_ref"]


def resolved_preparation(earlier,arguments,selected):
    if "observation_ref" not in arguments:
        return {"kind":"full_arguments","feature":arguments.get("feature")}
    matches=[(row,candidate) for row in earlier for candidate,token in nominated(row["body"]) if token==arguments["observation_ref"]]
    comparisons=[]
    for row,candidate in matches:
        original=candidate["selection"]
        same=all(all(original[side].get(key)==selected[side].get(key) for key in ("image_ref","pixel"))
                 for side in ("target","reference"))
        strength=arguments.get("strength")
        if (same and strength in candidate["next_request"]["choose_strength"] and strength==selected["strength"] and
            original["preserve"]==selected["preserve"] and candidate["target_triangle"]==selected["target"]["triangle"]):
            comparisons.append({"source":row,"selection":candidate,"feature":original["feature"]})
    options={part["feature"] for part in comparisons}
    if len(options)!=1 or len(comparisons)!=len(matches):
        raise ValueError("The chosen observation credential does not resolve to the same native target, old surface and explicit strength")
    return {"kind":"selected_observation_credential","feature":options.pop(),"original_matches":comparisons}


def verify_cold(slot,selected,pair):
    holder=slot / "native_evaluation"
    process=read(holder / "PROCESS.json")
    reopened=read(holder / "NATIVE.json")
    source=wire.checked(reopened["source"])
    if (not process["profile_removed"] or process["exit_code"]!=0 or process["child_pid"]!=reopened["pid"] or
            not reopened["keys"]["toggle_restored_exact"] or reopened["source"]["sha256"]!=selected["body"]["saved_sha256"] or
            source!=Path(selected["body"]["path"]).resolve() or not source.is_relative_to((slot/"delivery").resolve())):
        raise ValueError("An independent native file reopen did not carry the last selected draft")
    detached=wire.checked(reopened["native"])
    with np.load(pair,allow_pickle=False) as live,np.load(detached,allow_pickle=False) as cold:
        checks={"physical_on":bool(np.array_equal(live["world_mm"],cold["world"]*1000.)),
                "physical_off":bool(np.array_equal(live["zero_mm"],cold["off_world"]*1000.)),
                "native_faces":bool(np.array_equal(live["faces"],cold["faces"]))}
    if not all(checks.values()):
        raise ValueError("Saved file differs from the actual reversible 085 drawing")
    return {"file":pin(source),"actual_additive_layer":reopened["keys"],"process":pin(holder/"PROCESS.json"),
            "detached_native_arrays":pin(detached),"exact_native_on_off_and_faces":checks}


def verify_reverted(slot):
    target=slot/"ACTUAL_NATIVE_RESTORED.npz"
    with np.load(slot/"ACTUAL_NATIVE_BEFORE.npz",allow_pickle=False) as before,np.load(target,allow_pickle=False) as after:
        same={key:bool(np.array_equal(before[key],after[key])) for key in ("world_mm","faces")}
    if not all(same.values()):
        raise ValueError("Actual 085 revert did not restore every native point and material face")
    return {"restored_native":pin(target),"before_matches_active_restored":same}


def actual_trial(slot,point_only=True):
    slot=slot.resolve(strict=True)
    result=read(slot/"RESULT.json")
    calls=raw_engineering_calls(slot)
    draft=one(calls,"preview","previewed")
    all_preparation=alternatives(calls,"prepare_reference_trial","prepared")
    preparation=[row for row in all_preparation if row["body"].get("scope_ref")==draft["body"]["scope_ref"] and row["rpc_id"]<draft["rpc_id"]]
    if not preparation:
        raise ValueError("No actual selected preparation with the actual trial's scope")
    prepared=preparation[-1]
    chosen=prepared["body"]["selection"]
    if prepared["body"]["writes"]!=0 or prepared["body"]["moved_vertex_count"]!=0:
        raise ValueError("Preparation was not read-only in the live editable mesh")
    selected=chosen["target"]["triangle"]
    book,_=fixed_book()
    expected=book["engineering_only"]["source_face"]
    if point_only and selected!=expected:
        raise ValueError("An optional fallback trial may not stand in for native face 73271")
    resolution=resolved_preparation([row for row in calls if row["rpc_id"]<prepared["rpc_id"]],prepared["request"],chosen)
    feature=resolution["feature"] or chosen.get("feature")
    if not feature:
        matches={row["body"]["feature"] for row in calls if row["op"]=="compare_reference" and
                 row["body"].get("target")==chosen["target"] and row["body"].get("reference")==chosen["reference"]}
        if len(matches)==1:
            feature=matches.pop()
    if not feature:
        raise ValueError("Actual preparation does not identify the selected physical feature")
    scorer=PairedSection()
    section=observed_sections({"feature":feature,**chosen},scorer)["independent_original_sections"]
    if not section or section["paired_stations"]!=section["stations_per_surface"]:
        raise ValueError("Actual 085 selected trial requires both original surfaces and material point correspondence")
    view=one(calls,"view_preview","preview_view")
    check=one(calls,"review","reviewed")
    final=alternatives(calls,"commit","saved")+alternatives(calls,"revert","reverted")
    if (len(final)!=1 or len({row["body"]["preview_ref"] for row in [draft,view,check,*final]})!=1 or
            view["body"]["evaluated_geometry_sha256"]!=draft["body"]["evaluated_geometry_sha256"] or
            check["body"]["checks"]["contact_and_face_orientation"]["status"]!="pass"):
        raise ValueError("Actual preview, four photos, protective review and final action diverge")
    final=final[0]
    pair=slot / "ACTUAL_NATIVE_PAIR.npz"
    if final["op"]=="commit":
        verify=one(calls,"verify_delivery","verified")
        if verify["body"]["operation_id"]!=final["body"]["operation_id"]:
            raise ValueError("Actual ordinary re-open read the wrong selection")
        closure=verify_cold(slot,final,pair)
    else:
        closure=verify_reverted(slot)
    with np.load(pair,allow_pickle=False) as trial:
        same=two_post_trial_bases(scorer,section,trial["world_mm"],trial["faces"])
    physical=draft_score(pair)
    actual_images=actual_review_files(slot,slot/"delivery/open_same_draft_review_originals")
    return {"terminal":pin(slot/"RESULT.json"),"actual_source_face":selected,"is_required_73271_trial":selected==expected,
            "actual_selected_relation":chosen,"explicit_feature":feature,"same_scope_preparation":prepared,
            "ordinary_preparation_provenance":resolution,
            "actual_draft":draft,"actual_protection_review":check,"actual_unaltered_524_faces_and_protection":physical,
            "same_material_and_fixed_image_readback":same,"final_operation":final["op"],"final_receipt":final,
            "native_trial_pair":pin(pair),"actual_saved_or_restored_proof":closure,"actual_four_user_openable_PNGs":actual_images,
            "same_camera_pixel_changes":measure_png_difference(actual_images),"actual_arm":result["arm"]}


def equivalent(a,b):
    if a["actual_arm"]==b["actual_arm"] or a["explicit_feature"]!=b["explicit_feature"] or a["actual_selected_relation"]!=b["actual_selected_relation"]:
        raise ValueError("A/B independent trial comparison needs the same point, reference, strength and protection")
    left,right=[wire.checked(item["native_trial_pair"]) for item in (a,b)]
    with np.load(left,allow_pickle=False) as first,np.load(right,allow_pickle=False) as second:
        same={key:bool(np.array_equal(first[key],second[key])) for key in ("world_mm","zero_mm","faces")}
        peak=float(np.linalg.norm(first["world_mm"]-second["world_mm"],axis=1).max())
    image_sets=[{row["role"]:row["physical_file"]["sha256"] for row in arm["actual_four_user_openable_PNGs"]["roles"]} for arm in (a,b)]
    return {"same_selected_material_point":True,"same_ordinary_request_form":a["same_scope_preparation"]["request"]==b["same_scope_preparation"]["request"],
            "native_exact_arrays":same,"largest_world_difference_mm":peak,"same_four_photo_bytes":image_sets[0]==image_sets[1],
            "ordinary_finish":{item["actual_arm"]:item["final_operation"] for item in (a,b)}}


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--slots",type=Path,nargs="+",required=True)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--allow-separately-labelled-fallback",action="store_true")
    args=cli.parse_args()
    exits=[item.resolve(strict=True) for item in args.slots]
    if len(exits)>2 or any(not item.is_relative_to(ROOT.resolve()) for item in exits) or not args.out.parent.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError("Only one or two qualified actual source slots inside isolated 085")
    observed=[actual_trial(item,not args.allow_separately_labelled_fallback) for item in exits]
    save(args.out,{"observed":observed,"pair":equivalent(*observed) if len(observed)==2 else None})
