"""Decide whether the frozen evidence supports attaching a product reminder."""
from repair035 import ROOT, checked, need, pin, read, write


def main():
    ordinary_path = ROOT/"scoring/ordinary_001/RESULT.json"
    independent_path = ROOT/"yunhex_001/score_001/RESULT.json"
    ordinary = read(ordinary_path)
    independent = read(independent_path)
    need(ordinary["screen_counts_reproduced"],"034 pixel-screening audit did not reproduce")
    real = ordinary["actual_cases"]
    screened = {family:{view:row["local_rule"]["qualifying_windows"] for view,row in item["three_views"].items()}
                for family,item in real.items()}
    need(len(real)==2 and all(len(views)==3 for views in screened.values()),"Real-case denominator changed")
    replicated_states = [row for case in real.values() for view in case["three_views"].values()
                         for row in view["repeat_visual_quality"]]
    need(len(replicated_states)==12 and all(row["byte_exact"] for row in replicated_states),
         "Ordinary endpoint repeat qualification differs")
    historical = ordinary["real_025_negative"]["run"]
    need(len(historical)==2 and not any(row["any_screened_pixel_at_four"] for row in historical.values()),
         "Historical same-geometry control crossed the frozen threshold")
    control = independent["case_results"]
    repeated = [view for state in independent["same_state_archive_replays"].values() for view in state.values()]
    need(len(repeated)==8 and all(row["decoded_rgb_exact"] for row in repeated),
         "Independent same-state PNG qualification differs")
    holdout = {case:{view:row["local_rule"]["qualifying_windows"] for view,row in views.items()}
               for case,views in control.items()}
    positives = holdout["normal_only"]
    need(len(positives)==2 and all(positives.values()),"Authored-normal positive lacks qualified windows")
    negatives = {case:views for case,views in holdout.items() if case!="normal_only"}
    need(len(negatives)==3 and not any(windows for views in negatives.values() for windows in views.values()),
         "Independent non-comparable or same-state control emitted a reminder")
    for row in control["occluded"].values():
        need(row["reads"]["roi_attributed_native_skin"]==0,"Detached foreground received skin qualification")
    candidate_case = any(count for views in screened.values() for count in views.values())
    decision = "additional_entry_qualification_required" if candidate_case else "no_product_change"
    output = ROOT/"scoring/FINAL.json"
    write(output,{"status":"pass","decision":decision,"reason":"controlled_positive_only" if not candidate_case else
                  "real_repair_contains_qualified_window",
                  "real_view_window_counts":screened,"controlled_view_window_counts":holdout,
                  "verified_same_state_frames":{"actual_034":12,"independent_019":8},
                  "ordinary_new_integration_calls":0,"model_sessions":0,"blender_file_writes":0,
                  "deployment_operations":0,"ordinary_report":pin(ordinary_path),"independent_report":pin(independent_path)})
    print(read(output)["decision"])


if __name__=="__main__":
    main()
