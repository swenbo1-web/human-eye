"""Pin actual 091 delivery files and scoped read-only references before cleanup."""
from argparse import ArgumentParser
import json
from pathlib import Path

from score091 import A, B, FORMAL_MAIN, HISTORY_FALLBACK, LOCK, PRIVATE, ROOT, checked, pin, read, save


SMILE=ROOT.parent/"M6-PLUGIN-CONTINUOUS-SURFACE-STROKE-074"


def image_source(gallery,case):
    return {label:{"asset":pin(checked(row["source"])),
                   "images":{view:pin(checked(facts["file"])) for view,facts in row["views"].items()}}
            for label,row in read(checked(gallery))["cases"][case]["sources"].items()}


def own_case(label,arm):
    entry=read(PRIVATE/(label+"_"+arm+"_NATIVE_091.json"))
    raw=read(checked(entry["slot"]))
    return {"real_choice":entry["actual_disposition"],"exact_geometry":entry["physical"],
            "terminal":entry["slot"],"originals":entry["actual_same_draft_four_originals"]["required_openable_originals"],
            "enrolled_gallery":image_source(raw["gallery"],"artec")}


def process(formal):
    state=read(LOCK)
    sources={case:row["sources"] for case,row in state["scoring_cases"].items()}
    prior=read(FORMAL_MAIN)["slots"]["holdout"]
    formal_pre={"editable_and_geometry":state["historical_current_and_saved_73362"],
                "originals":prior["actual_four_roles_resolved_by_final_links"][0]["ordinary_openable_links_by_role"]}
    fallback=read(HISTORY_FALLBACK)
    prior_fallback={"editable":fallback["geometry_outcome"]["saved"],"originals":fallback["four_real_draft_photos"]["required_openable_originals"]}
    smile=SMILE/"ordinary_geometry/live_004/smile/continuous_total"
    old_receipt=read(smile/"RESULT.json")
    source=read(checked(old_receipt["approved"]))["asset"]
    saved=read(smile/"SAVE_SELECTED.json")["value"]
    old_074={"previous_actual_ordinary":pin(smile/"ACTUAL_TRIAL.json"),"previous_actual_input":pin(checked(source)),
             "previous_actual_retained":pin(checked({"path":saved["path"],"sha256":saved["saved_sha256"],"bytes":saved["bytes"]}))}
    cold=PRIVATE/"cold_render/main/RERENDER_AUDIT.json"
    cases={"73362_actual_B":own_case("main","B"),"73214_actual_A":own_case("second","A"),"73214_actual_B":own_case("second","B")}
    if (PRIVATE/"fallback_B_NATIVE_091.json").is_file():
        cases["73260_actual_B_revert"]=own_case("fallback","B")
    rootish={"scope":"091 retained issued originals, physical files, earlier comparison evidence and exact registration inputs",
             "frozen_scores":pin(LOCK),"arms":{"A":A,"B":B},"registered_sources":sources,"actual_trials":cases,
             "older_real_main":formal_pre,"older_real_fallback":prior_fallback,"first_full_scale_old":old_074,
             "cold_rerender":pin(cold) if cold.is_file() else None}
    if formal:
        isolated_formal=formal.resolve(strict=True)
        assert isolated_formal.is_relative_to(ROOT/"consumer")
        audited=read(isolated_formal)["slots"]["holdout"]
        first=audited["original_attached_photo"]
        first_images=read(checked(first))["images"] if first else []
        rootish["actual_model"]={"audit":pin(isolated_formal),"actual_pre_tool_user_photo":first_images,
                                  "receiver_images":audited["received_original_bytes_reopened"],
                                  "published_links":audited["actual_original_links_in_final"],
                                  "actual_save_or_revert":audited["actual_save_or_revert"]}
    return rootish


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--formal-audit",type=Path)
    args=cli.parse_args()
    path=PRIVATE/"RETAINED_SOURCES.json"
    save(path,process(args.formal_audit))
    print(json.dumps(pin(path)))
