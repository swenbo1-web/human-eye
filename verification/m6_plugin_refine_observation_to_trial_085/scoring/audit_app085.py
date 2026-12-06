"""Bind actual 085 model inputs and choices to ordinary observations, trial and file."""
from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from unittest.mock import patch

import numpy as np

from replay084_085 import ROOT,budget,fixed_book,image_digest
from native085 import nominated,resolved_preparation
from ordinary084 import observed_sections,two_post_trial_bases
from section084 import PairedSection,pin,read,save,wire
import audit_app084 as previous
import audit_app083 as carrier
import transport082 as transport


ORDER=("artec_B","artec_A","wind_B")
original_visual_casebook=transport.casebook
independent_cold_open=carrier.independent_geometry
VERBAL_CHOICE=re.compile(r"(?:我选择(?:保留|撤回)|我决定(?:保留|撤回)|我会(?:保留|撤回)|已选(?:保留|撤回))")


def inputs():
    frozen,_=fixed_book()
    archive=original_visual_casebook()
    return {**frozen,"natural_questions":{"artec":frozen["formal"]["artec_questions"],"wind":frozen["formal"]["wind_questions"]},
            "m6_first_user_image_artec_both_arms":archive["m6_first_user_image_artec_both_arms"]}


def typed_caption_at(choice,model_text):
    complete={"exact","json_equivalent","complete_native_json_inside_model_projection"}
    fields=tuple(choice)
    pattern=re.compile(r'\{\s*"(?:' + '|'.join(map(re.escape,fields)) + r')"\s*:')
    decoder=json.JSONDecoder()
    hits=[]
    for frame in model_text:
        if frame["kind"] in complete:
            hits.append(frame["at_ns"])
            continue
        for match in pattern.finditer(frame["text"]):
            try:
                projected,_=decoder.raw_decode(frame["text"],match.start())
            except ValueError:
                continue
            if projected==choice:
                hits.append(frame["at_ns"])
                break
    return min(hits,default=None)


def observation_timelines(calls,events):
    observation=[]
    for call in calls:
        if not call["execution_id"] or call["is_error"] or call["operation"]!="compare_reference":
            continue
        body=call["body"]
        snippets=[row for row in events["model_text"] if row["execution_id"]==call["execution_id"]]
        current=body.get("observation_to_trial") or {}
        candidates=[]
        for choice,token in nominated(body):
            request=choice["next_request"]
            versions=[{**request["arguments"],"strength":strength} for strength in request["choose_strength"]]
            selected=[other for other in calls if other["operation"]=="prepare_reference_trial" and other["arguments"] in versions and
                      other["wire_sent_ns"] is not None and call["wire_returned_ns"] is not None and other["wire_sent_ns"]>=call["wire_returned_ns"]]
            caption=typed_caption_at(choice,snippets)
            uses=[]
            for other in selected:
                later_start=events["execution_starts"].get(other["execution_id"],{}).get("at_ns")
                uses.append({"execution_id":other["execution_id"],"status":other["status"],"explicit_strength":other["arguments"].get("strength"),
                             "actual_call_start_ns":later_start,"after_proven_model_caption":caption is not None and later_start is not None and later_start>=caption})
            candidates.append({"form":"observation_ref","credential":token,"documented_selection":choice["selection"],
                 "actual_ready_caption_ns":caption,"candidate_target_native_triangle":choice["target_triangle"],"separate_actual_request":uses})
        if not current and (old:=(body.get("next_actions") or {}).get("inspect_changed_target_material_point")):
            candidate=old.get("prepare_trial_if_selected")
            if isinstance(candidate,dict) and candidate.get("tool")=="human_eye_local_refine":
                candidates.append({"form":"existing_A_explicit_point_pair","documented_selection":candidate["arguments"],
                                   "actual_ready_caption_ns":typed_caption_at(candidate,snippets),"allowed_strength":candidate.get("choose_strength")})
        observation.append({"actual_execution":call["execution_id"],"actual_request":call["arguments"],"status":call["status"],"writes":body.get("writes"),
                            "read_only_permission":body.get("geometry_edit_authorized") is False,"observed_candidates":candidates,
                            "actual_observation_summary":{key:value for key,value in current.items() if key!="candidates"},
                            "actual_model_source_transmissions":[{key:row.get(key) for key in ("at_ns","rx_offset","kind","text_sha256")} for row in snippets]})
    return observation


def actual_choices(calls,core,scorer):
    events=core["actual_client_events"]
    cold=core.get("actual_geometry") or {}
    native=(cold.get("full_score") or {}).get("input_npz")
    picks=[]
    for j,call in enumerate(calls):
        if call["operation"]!="prepare_reference_trial":
            continue
        requested=call["arguments"]
        start=events["execution_starts"].get(call["execution_id"],{})
        proof={"actual_execution":call["execution_id"],"actual_posted_parameters":requested,"phase":start.get("question"),
               "actual_call_started_ns":start.get("at_ns"),"actual_prepare_status":call["status"]}
        if call["is_error"] or call["status"]!="prepared":
            picks.append({**proof,"actual_refusal_reason":call["body"].get("error") or call["body"].get("reason")})
            continue
        body=call["body"]
        selected=body["selection"]
        scope=body["scope_ref"]
        basis=resolved_preparation(calls[:j],requested,selected)
        chosen_feature=basis["feature"] or selected.get("feature")
        matching=observed_sections({"feature":chosen_feature,**selected},scorer)
        material=matching["independent_original_sections"]
        actual=[row for row in calls[j+1:] if row["operation"]=="preview" and row["status"]=="previewed" and row["body"].get("scope_ref")==scope]
        trials=[]
        for result in actual:
            live=result["body"]
            trial={"actual_execution":result["execution_id"],"actual_preview_ref":live["preview_ref"],"moved_control_points":live.get("affected_control_vertices"),
                   "actual_reported_peak_displacement_mm":live.get("maximum_displacement_mm"),
                   "actual_evaluated_geometry_sha256":live.get("evaluated_geometry_sha256"),
                   "actual_deformation_visibility_capture":live.get("deformation_visibility"),
                   "ordinary_protection_review_did_run":any(row["operation"]=="review" and row["status"]=="reviewed" and
                        row["body"].get("preview_ref")==live["preview_ref"] for row in calls[j+1:])}
            if native and material and live["preview_ref"]==cold.get("actual_preview_ref"):
                with np.load(wire.checked(native),allow_pickle=False) as raw:
                    trial["same_site_fixed_camera_and_material_readback"]=two_post_trial_bases(scorer,material,raw["world_mm"],raw["faces"])
            trials.append(trial)
        picks.append({**proof,"native_selected":selected,"actual_scope":scope,"associated_observation":basis,
                      "native_measured_pretrial":matching,"zero_motion_preparation":body.get("writes")==body.get("moved_vertex_count")==0,
                      "actual_following_previews":trials})
    return picks


def shared_timeline(leaf,core):
    boundaries={f"question_{row['number']}_{edge}":row[source] for row in core["actual_turn_counts"] for edge,source in
                (("start","posted_ns"),("terminal","terminal_ns")) if row[source] is not None}
    meter=budget(leaf,boundaries)
    closed=meter["gate"]["closed_ns"]
    if closed is not None:
        admitted=sum(row["admitted"]==1 and row["decided_ns"]<=closed for row in meter["outer_rows"])
        nested=sum(row["admitted"]==1 and row["checked_ns"]<=closed for row in meter["child_rows"])
        meter["timeline"]["owned_scene_scope_closed"]={"at_ns":closed,"after_window_start_ns":closed-meter["gate"]["begin_ns"],
             "outer_admitted":admitted,"nested_admitted":nested,"remaining":meter["gate"]["cap"]-admitted-nested}
    with sqlite3.connect((leaf/"BUDGET.sqlite").as_uri()+"?mode=ro&immutable=1",uri=True) as repo:
        repo.row_factory=sqlite3.Row
        attempts=[dict(row) for row in repo.execute("select * from attempts_r1 order by ordinal")]
    for row in meter["outer_rows"]:
        row["bound_execution"]=[item for item in attempts if item["relay_sequence"]==row["sequence"]]
    return meter


def audit_cold_once(leaf,calls,result,subject):
    existing=leaf/"independent_082_native/SCORE.json"
    if not existing.is_file():
        def with_actual_snapshot_path(path):
            body=read(path)
            views=(leaf/"delivery/.local_refine_views").resolve()
            if path.name=="RENDER_REQUEST.json" and path.resolve().is_relative_to(views) and isinstance(snapshot:=body.get("snapshot"),dict) and not snapshot.get("path"):
                original=path.with_name("render_snapshot.blend").resolve(strict=True)
                if not original.is_relative_to(views):
                    raise ValueError("Render snapshot points outside its own private original")
                bound={**snapshot,"path":str(original)}
                wire.checked(bound)
                return {**body,"snapshot":bound}
            return body
        with patch.dict(independent_cold_open.__globals__,{"read":with_actual_snapshot_path}):
            return independent_cold_open(leaf,calls,result,subject)
    archived=read(existing)
    source=wire.checked(archived["source"])
    readback=read(wire.checked(archived["cold_reopened"]))
    native=wire.checked(archived["full_score"]["input_npz"])
    closure=read(wire.checked(archived["cold_process"]))
    previews=[row for row in calls if row["operation"]=="preview" and row["status"]=="previewed" and row["preview_ref"]==archived["actual_preview_ref"]]
    if not (source.is_relative_to(leaf.resolve()) and native.is_relative_to(leaf.resolve()) and closure["owned_handle_waited"] is True and
            readback["pid"]==closure["pid"] and readback["restored_equal"] is True and closure["exit_code"]==0 and len(previews)==1 and
            pin(native)["sha256"]==readback["native_sha256"]):
        raise ValueError("Prior independent cold evidence no longer belongs to the actual formal draft")
    return archived


def immutable_formal_review_originals(leaf,core):
    rx=leaf/"app_protocol/RX.jsonl"
    records=[]
    delivered=leaf/"delivery/open_actual_model_same_draft_review"
    with rx.open("rb") as stream:
        decoded={}
        for group in core["actual_preview_image_roles"]:
            for role in group["roles"]:
                if not role["model_receipts"]:
                    continue
                receipt=role["model_receipts"][0]
                offset=receipt["rx_offset"]
                if offset not in decoded:
                    stream.seek(offset)
                    frame=stream.readline()
                    item=json.loads(frame)["params"]["item"]
                    images={}
                    for part in item["output"]:
                        if part.get("type")=="input_image" and (uri:=part.get("image_url","")).startswith("data:image/png;base64,"):
                            content=uri.removeprefix("data:image/png;base64,")
                            original=b64decode(content,validate=True)
                            images[sha256(original).hexdigest()]=(original,content)
                    decoded[offset]=(sha256(frame).hexdigest(),images)
                frame_hash,images=decoded[offset]
                original,encoded=images[role["sha256"]]
                if role["bytes"]!=len(original) or image_digest(encoded)!=role["sha256"]:
                    raise ValueError("The actual model input image digest or dimensions are inconsistent")
                published=role["published_same_role"]
                if published:
                    path=wire.checked(published)
                    kind="model_received_ordinary_published_original"
                else:
                    delivered.mkdir(parents=True,exist_ok=True)
                    path=delivered / f"{role['role']}-{role['sha256'][:20]}.png"
                    if not path.exists():
                        with path.open("xb") as created:
                            created.write(original)
                    kind="exact_png_extracted_from_actual_model_input"
                if path.read_bytes()!=original:
                    raise ValueError("Openable image differs from the model's actual input byte-for-byte")
                records.append({"actual_preview_ref":role["draft"],"role":role["role"],"draft_geometry_sha256":role["geometry_sha256"],
                                "from_actual_raw_model_frame_sha256":frame_hash,"rx_offset":offset,"file":pin(path),"source":kind})
    return records


def raw_verbal_choices(leaf,window_start):
    app=leaf/"app_protocol"
    when={item["offset"]:item["at_ns"] for line in (app/"RX_TIMES.jsonl").open("rb") if (item:=json.loads(line))}
    turns={body["turn_id"]:number for number,body in carrier.app_basis.legacy.turns(leaf)}
    pending={}
    exposed={}
    with (app/"RX.jsonl").open("rb") as stream:
        while True:
            offset=stream.tell()
            raw=stream.readline()
            if not raw:
                break
            row=json.loads(raw)
            params=row.get("params") or {}
            method=row.get("method")
            if params.get("turnId") not in turns:
                continue
            item=params.get("item") or {}
            if method=="item/agentMessage/delta":
                key=params["itemId"]
                pending[key]=pending.get(key,"")+params["delta"]
            elif method=="item/completed" and item.get("type")=="agentMessage":
                key=item["id"]
                pending[key]=item.get("text","")
            else:
                continue
            text=pending[key]
            for match in VERBAL_CHOICE.finditer(text):
                identity=(key,match.start(),match.group(0))
                at=when[offset]
                found=exposed.setdefault(identity,{"turn":turns[params["turnId"]],"actual_visible_phrase":match.group(0),
                    "first_phrase_ns_relative_to_gate_start":at-window_start,"raw_offset_at_phrase":offset,"frame_sha256":sha256(raw).hexdigest()})
                if "completed_sentence" in found:
                    continue
                end=re.search(r"[。！？!?\n]",text[match.end():])
                if end:
                    previous=max(text.rfind(char,0,match.start()) for char in "。！？!?\n")
                    found.update(completed_sentence=text[previous+1:match.end()+end.end()].strip(),
                                 completed_sentence_ns_relative_to_gate_start=at-window_start,raw_offset_at_sentence=offset)
    return list(exposed.values())


def inspect(leaf,plan,cold,scorer,publish=False):
    with patch.multiple(carrier,input083=inputs,independent_geometry=audit_cold_once):
        core=carrier.inspect(leaf,plan,cold)
    case=read(leaf/"RESULT.json")["case"]
    with patch.object(wire,"pictures",carrier.pictures):
        calls,_,_=transport.combined_service(leaf,wire.gallery(case))
    observation=observation_timelines(calls,core["actual_client_events"])
    selected=actual_choices(calls,core,scorer) if case=="artec" else []
    exact,relations=previous.point_evidence(calls,core["actual_client_events"],scorer) if case=="artec" else ([],{})
    # The legacy route may complete without a single consolidated prepare operation.
    legacy=[row for row in previous.actual_trial_sections(calls,relations,core,scorer)
            if not any(row["actual_visible_preview_ref"]==trial["actual_preview_ref"] for item in selected for trial in item.get("actual_following_previews",[]))] if case=="artec" and not selected else []
    starts=core["actual_client_events"]["execution_starts"]
    closing=[{"operation":item["operation"],"status":item["status"],"request":item["arguments"],"body":item["body"],
              "execution_id":item["execution_id"],"wire_sent_ns":item["wire_sent_ns"],"wire_returned_ns":item["wire_returned_ns"],
              "actual_model_initiated":item["execution_id"] in starts} for item in calls if item["operation"] in {"commit","revert","verify_delivery"}]
    meter=shared_timeline(leaf,core)
    return {**core,"formal_actual_shared_budget":meter,"actual_observation_candidates_and_model_arrival":observation,
            "actually_selected_preparations":selected,"exact_pair_comparisons_actual_native_check":exact,
            "actual_legacy_multistep_trials":legacy,
            "final_delivery_or_revert_each_actual_caller":closing,
            "verbal_choices_separate_from_writes":raw_verbal_choices(leaf,meter["gate"]["begin_ns"]),
            "exact_openable_actual_model_review_originals":immutable_formal_review_originals(leaf,core) if publish else []}


def main(generation,out,cold,publish):
    summary=generation / "SUMMARY.json"
    declared=read(summary)
    plan=read(wire.checked(declared["plan"]))
    scorer=PairedSection()
    with patch.object(wire,"ROOT",ROOT):
        slots={name:inspect(wire.checked(declared["slots"][name]).parent,plan,cold,scorer,publish) for name in ORDER if name in declared["slots"]}
    save(out,{"actual_summary":pin(summary),"formal_slots":slots,"not_issued_slots":[name for name in ORDER if name not in slots]})


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("generation",type=Path)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--cold",action="store_true")
    cli.add_argument("--materialize-actual-review-originals",action="store_true")
    args=cli.parse_args()
    if args.materialize_actual_review_originals and not args.generation.resolve(strict=True).is_relative_to(ROOT.resolve()):
        cli.error("New original files must be inside this isolated 085 evidence root")
    main(args.generation,args.out,args.cold,args.materialize_actual_review_originals)
