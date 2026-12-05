"""Independently audit ordinary model evidence, the signed point, and actual trial outcomes."""
from argparse import ArgumentParser
from collections import defaultdict
import json
from pathlib import Path
import re
from unittest.mock import patch

import numpy as np

from ordinary084 import observed_sections,two_post_trial_bases
from section084 import ROOT,PairedSection,frozen,pin,read,save,wire
import audit_app083 as previous
import transport082 as transport


ORDER=("artec_A","artec_B")


def input084():
    config=frozen("CASEBOOK.json")
    old=transport.casebook()
    return {**config,"natural_questions":{"artec":config["user_input"]["questions"]},
            "m6_first_user_image_artec_both_arms":old["m6_first_user_image_artec_both_arms"]}


MODEL_INPUT=input084()


def actual_calls(leaf):
    with patch.object(wire,"pictures",previous.pictures):
        return transport.combined_service(leaf,wire.gallery("artec"))


def ordinary_actions(body):
    """Collect only already executable request envelopes from an actual receipt."""
    def nested(record,path):
        if isinstance(record,dict):
            if isinstance(record.get("tool"),str) and isinstance(record.get("arguments"),dict):
                yield {"ordinary_path":path,"tool":record["tool"],"arguments":record["arguments"]}
            for key,value in record.items():
                yield from nested(value,[*path,key])
        elif isinstance(record,list):
            for index,value in enumerate(record):
                yield from nested(value,[*path,index])
    for field in ("next_actions","point_workflow","selected_reference_actions","workflow"):
        if field in body:
            yield from nested(body[field],[field])


def evidence_in_actual_model(call,events):
    return [row for row in events["model_text"] if row["execution_id"]==call["execution_id"]]


def exposed_continuations(calls,events):
    results=[]
    decoder=json.JSONDecoder()
    start_pattern=re.compile(r'\{\s*"(?:tool|arguments)"\s*:')
    for source in calls:
        if not source["execution_id"]:
            continue
        raw=evidence_in_actual_model(source,events)
        for action in ordinary_actions(source["body"]):
            body_hits=[]
            for row in raw:
                if row["kind"] in {"exact","json_equivalent","complete_native_json_inside_model_projection"}:
                    body_hits.append(row)
                    continue
                for match in start_pattern.finditer(row["text"]):
                    try:
                        projected,_=decoder.raw_decode(row["text"],match.start())
                    except ValueError:
                        continue
                    if projected.get("tool")==action["tool"] and projected.get("arguments")==action["arguments"]:
                        body_hits.append(row)
                        break
            exposed=min((row["at_ns"] for row in body_hits),default=None)
            follow=[]
            for later in calls:
                identity=later["execution_id"]
                start=events["execution_starts"].get(identity,{}).get("at_ns")
                if (exposed is None or start is None or start<exposed or identity==source["execution_id"] or
                        later["tool"]!=action["tool"] or later["arguments"]!=action["arguments"]):
                    continue
                follow.append({"execution_id":identity,"actual_model_start_ns":start,"status":later["status"],"is_error":later["is_error"]})
            results.append({"offered_by_actual_ordinary_execution":source["execution_id"],"path":action["ordinary_path"],
                "request":{key:action[key] for key in ("tool","arguments")},"first_proven_model_receipt_ns":exposed,
                "same_exact_request later actually sent":follow})
    return results


def point_evidence(calls,events,scorer):
    entries=[]
    by_relation=defaultdict(list)
    for call in calls:
        if call["operation"]!="compare_reference" or call["status"]!="reference_compared":
            continue
        value=call["body"]
        impact=observed_sections(value,scorer)
        if value.get("relation_ref"):
            by_relation[value["relation_ref"]].append(call)
        section=impact.get("independent_original_sections") or {}
        full=section.get("paired_stations",0)==section.get("stations_per_surface")
        signed=impact.get("ordinary_proposed_gap_mm")
        supported=value.get("transfer")=="supported" and signed is not None and signed>scorer.study.repeat
        current=value.get("target") or {}
        old=value.get("reference") or {}
        records=evidence_in_actual_model(call,events)
        at=min((row["at_ns"] for row in records),default=None)
        entries.append({"actual_execution":call["execution_id"],"question":events["execution_starts"].get(call["execution_id"],{}).get("question"),
                        "recorded_relative_selected_point":call["arguments"],"center_and_far_surface_evidence":impact,
                        "known_current_and_historical_same_triangle":current.get("triangle") is not None and current.get("triangle")==old.get("triangle"),
                        "full_native_section_cross_check":full and bool(section),"ordinary_supports_outward_next_assessment":supported,
                        "first_matching_model_caption_ns":at,"model_caption_receipts":records})
    return entries,by_relation


def actual_trial_sections(calls,section_relations,core,scorer):
    cold=core.get("actual_geometry") or {}
    native=(cold.get("full_score") or {}).get("input_npz")
    receipts=[]
    for call in calls:
        draft=call["body"]
        if call["operation"]!="preview" or call["status"]!="previewed":
            continue
        scope=draft["scope_ref"]
        prefix=calls[:calls.index(call)]
        matches=[candidate for candidate in prefix if candidate["operation"]=="prepare_reference_trial" and candidate["status"]=="prepared"
                 and candidate["body"].get("scope_ref")==scope]
        types={json.dumps(item["body"]["selection"],sort_keys=True) for item in matches}
        if matches and len(types)==1:
            bound=matches[0]
            point={"feature":bound["arguments"]["feature"],**bound["body"]["selection"]}
            selected=observed_sections(point,scorer)
            source={"type":"prepared_with_actual_target_reference_and_strength","execution_id":bound["execution_id"],"selection":bound["body"]["selection"],
                    "before_after_binding_direction":bound["body"].get("cheekward_center"),
                    "signed_gap_ceiling_in_actual_assessment":(bound["body"].get("assessment") or {}).get("selected_relative_gap_limit_mm")}
        else:
            evidence=[candidate for candidate in prefix if candidate["operation"] in {"bind","assess_eye_damage"} and
                     (candidate["body"].get("scope_ref") or candidate["arguments"].get("scope_ref"))==scope]
            relation=call["arguments"].get("relation_ref")
            actual_comparisons=[candidate for candidate in section_relations.get(relation,()) if candidate in prefix and
                                candidate["body"].get("transfer")=="supported"]
            independent_comparisons={json.dumps(candidate["body"]["target"],sort_keys=True)+json.dumps(candidate["body"]["reference"],sort_keys=True):
                                     candidate for candidate in actual_comparisons}
            assessed=[candidate for candidate in evidence if candidate["operation"]=="assess_eye_damage" and
                      candidate["arguments"].get("relation_ref")==relation and not candidate["is_error"]]
            source={"type":"original_scope_route","actual_bound_or_assess":[
                {"execution_id":candidate["execution_id"],"action":candidate["operation"],"status":candidate["status"],
                 "has_actual_relation":candidate["arguments"].get("relation_ref") in section_relations,
                 "relation_ref":candidate["arguments"].get("relation_ref")} for candidate in evidence]}
            selected=None
            if relation and len(independent_comparisons)==1 and assessed:
                chosen=next(iter(independent_comparisons.values()))
                source.update(type="ordinary_same_native_relation_with_explicit_bound_assessment",relation_ref=relation,
                              comparison_execution=chosen["execution_id"],
                              assessment_executions=[item["execution_id"] for item in assessed])
                selected=observed_sections(chosen["body"],scorer)
        result={"actual_visible_preview_ref":draft["preview_ref"],"actual_preview_execution":call["execution_id"],"actual_bound_scope_ref":scope,
                "actual_target_source_proof":source,"independent_selected_section":selected,"actual_proved_moved_vertices":draft.get("affected_control_vertices")}
        if native and selected and cold.get("actual_preview_ref")==draft["preview_ref"] and selected.get("independent_original_sections"):
            with np.load(wire.checked(native),allow_pickle=False) as arrays:
                result["cold_actual_trial_same_material_sections"]=two_post_trial_bases(scorer,selected["independent_original_sections"],
                      arrays["world_mm"],arrays["faces"])
        receipts.append(result)
    return receipts


def inspect(leaf,plan,cold,scorer):
    with patch.object(previous,"input083",lambda:MODEL_INPUT):
        old=previous.inspect(leaf,plan,cold)
    calls,_,ledger=actual_calls(leaf)
    events=old["actual_client_events"]
    sections,relations=point_evidence(calls,events,scorer)
    supported=[item for item in sections if item["ordinary_supports_outward_next_assessment"] and item["first_matching_model_caption_ns"] is not None]
    timings=sorted((item["first_matching_model_caption_ns"],item["actual_execution"]) for item in supported)
    model_advanced=actual_trial_sections(calls,relations,old,scorer)
    return {**old,"actual_signed_point_comparisons":sections,"actual_first_ordinary_supported_outward_caption":timings[0] if timings else None,
            "ordinary_executable_action_reuse":exposed_continuations(calls,events),"actual_shape_changing_trials":model_advanced,
            "model_received_comparisons_using_cheekward":sum(item["center_and_far_surface_evidence"]["feature"]=="cheekward_slope" and
                item["first_matching_model_caption_ns"] is not None for item in sections)}


def run(generation,out,cold):
    summary=generation/"SUMMARY.json"
    declaration=read(summary)
    plan=read(wire.checked(declaration["plan"]))
    scorer=PairedSection()
    with patch.object(wire,"ROOT",ROOT):
        values={slot:inspect(wire.checked(declaration["slots"][slot]).parent,plan,cold,scorer) for slot in ORDER if slot in declaration["slots"]}
    save(out,{"actual_summary":pin(summary),"formal_slots":values,"not_issued_slots":[slot for slot in ORDER if slot not in values]})


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("generation",type=Path)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--cold",action="store_true")
    args=cli.parse_args()
    run(args.generation,args.out,args.cold)
