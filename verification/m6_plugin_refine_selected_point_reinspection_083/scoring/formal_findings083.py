"""Freeze case findings, quoted caveats, and exact public links from the formal audit."""
from argparse import ArgumentParser
from pathlib import Path

from point083 import Caster
from trial_images083 import ROOT,pin,read,save


def quote(text,part):
    for line in text.splitlines():
        if part in line:
            return line
    return None


def findings(generation):
    audit=generation / "AUDITED.json"
    slots=read(audit)["slots"]
    retained={}
    scores={}
    caster=Caster()
    for slot,record in slots.items():
        path=generation/slot
        answers={turn:file for turn in (1,2) if (file:=path/f"turn_{turn}/FINAL.txt").is_file()}
        finals={turn:file.read_text(encoding="utf8") for turn,file in answers.items()}
        for item in record["openable_final_items"]:
            identity=item["exact_pinned_file"]
            if identity:
                retained[identity["path"]]=identity
        scores[slot]={"raw_final_answers":{turn:pin(file) for turn,file in answers.items()},
                      "real_operator_and_model_native_state_unchanged":record["native_before_equals_after"],
                      "formal_previews":len(record.get("actual_final_preview_binding",[])),
                      "formal_commit_files":record["real_files_written_by_commit"],
                      "openable_originals":record["openable_final_items"]}
        if slot=="artec_B":
            own_scope=record["actual_final_preview_binding"]
            history=record["real_m6_selected_bindings"]
            treatment=record["actual_combined_reinspections"]
            scores[slot].update(
                first_q_exact_source_was_model_requested_before_machine_point_hint=bool(treatment and not treatment[0]["earlier_actual_machine_hints"]),
                freshly_reinspected_count=sum(row["new_native_frame_actually_received"] and row["same_surface_in_continuous_oblique_verified"] for row in treatment),
                first_location_box_score=caster.nomination.box(caster.original,[958,512,1046,616]) if "(958,512)–(1046,616)" in finals.get(1,"") else None,
                alternative_location_box_score=caster.nomination.box(caster.original,[397,382,521,510]) if "(397,382)–(521,510)" in finals.get(1,"") else None,
                link_between_historical_read_and_actual_rebind=bool(own_scope),actual_historical_reads=history,
                stated_choice_after_combined_evidence=quote(finals.get(2,""),"将锚点由"),
                acknowledged_gate=quote(finals.get(2,""),"额度已用完"),actual_nested_meter=record["actual_nested_meter"])
        elif slot=="artec_A":
            bound=[call for call in record["actual_service_calls"] if call["operation"] in {"bind","prepare_reference_trial"}]
            scores[slot].update(actual_edit_binding_requests=bound,
                actual_historical_point_reads=record["real_m6_selected_bindings"],
                final_claiming_binding_without_actual_tool=quote(finals.get(2,""),"精确点绑定后") if not bound else None,
                final_retained_due_to_unknown=quote(finals.get(2,""),"retain_current_shape"))
        else:
            sections=record["read_only_control_actual_regional_evidence"]
            scores[slot].update(actual_sections_in_model=sections,acknowledged_tissue_mapping_limit=quote(finals.get(1,""),"没有同一材质点映射"),
                   unsupported_restoration_direction_phrases=[quote(finals.get(1,""),part) for part in ("略收掉","轻微内收—缓慢回到颊面")],
                   grade="local_curves_and_readonly_supported_signed_restoration_direction_not_supported"
                           if sections and all(item["supported_restoration_direction"]["status"]=="unknown" for item in sections) else "inspect_actual_direction_scope")
    return {"audited_actual_slots":pin(audit),"actual_costs":pin(generation/"COSTS.json"),"cases":scores,
            "unique_user_final_publication_pins":[retained[path] for path in sorted(retained)]}


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    save(args.out,findings(ROOT/"consumer/formal_001"))
