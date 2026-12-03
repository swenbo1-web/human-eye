"""Score actual model-returned draft pictures and verify save evidence."""
from argparse import ArgumentParser
from pathlib import Path
from time import perf_counter_ns

from app073 import TOOL,exchanges,model_receipts,need,original_sources,pin,put,read,shading


def score(leaf):
    started = perf_counter_ns()
    result = read(leaf/"RESULT.json")
    turn = read(leaf/"turn_1/TURN.json")
    ledger = read(leaf/"PHASE_AND_BUDGET.json")
    owner = read(leaf/"OWNER_EXIT.json")
    observed = model_receipts(leaf)
    photos,_ = original_sources(leaf)
    rows = exchanges(leaf)
    native = [(rq["arguments"].get("op"),body) for rq,body,_ in rows
              if rq["name"]==TOOL and isinstance(body,dict)]
    trial = next((body for op,body in native if op=="preview_shading" and body.get("status")=="previewed"),None)
    saves = [body for op,body in native if op=="commit" and body.get("status")=="saved"]
    generated = sorted((leaf/"delivery").glob("*.blend"))
    need(len(saves)==len(generated) and result["count_actual_turns"]==1,
         "Model's presentation and ordinary native saves disagree")
    out = {"trial_created":trial is not None,"save_observed":bool(saves),"save_files":[pin(file) for file in generated],
           "raw_outcome":pin(leaf/"RESULT.json"),"turn_terminal_status":turn["status"],"model_turns":result["count_actual_turns"],
           "model_visible_and_provenance":observed,
           "blender_closed_and_private_source_unchanged":owner["exit_code"]==0 and owner["process_reaped"]
           and owner["owned_copy_unchanged"] and owner["source_unchanged"] and not owner["released_port"]["any_listener"],
           "explicit_operator_revert":(leaf/"POST_WITHDRAW_UNSELECTED.json").is_file(),
           "turn_wall_ns":turn["turn_terminal_ns"]-turn["posted_ns"],"final_wall_ns":turn["final_ns"]-turn["posted_ns"],
           "formal_slot_wall_ns":result["wall_ns"],"owner_close_ns":owner["elapsed_ns"],
           "real_calls":sum(row["wire_sent_ns"] is not None for row in ledger["all"]),
           "transport_service_ns":sum(row["wire_returned_ns"]-row["wire_sent_ns"] for row in ledger["all"]
                                      if row["wire_returned_ns"] is not None),
           "denial_reasons":[row["reason"] for row in ledger["all"] if row["admitted"]==0]}
    if trial is None:
        return out
    ref = trial["preview_ref"]
    files = {}
    for op,body in native:
        if op=="view_preview" and body.get("preview_ref")==ref:
            for photo in body["images"]:
                entry = next(item for item in photos[photo["sha256"]]
                             if item["role"]==photo["role"] and item["preview_ref"]==ref)
                file = pin(Path(entry["path"]))
                files[photo["role"]] = {"file":file}
    out.update(amount=trial["amount"],actual_preview_ref=ref,actual_native_protection=trial["checks"],
               actual_shape_readout=trial["shape"]["chord_comparison"],rendered_attachments=files,
               model_withdraw_observed=any(op=="revert" and body.get("exact_baseline_restored") for op,body in native),
               review_observed=any(op=="review" and body.get("preview_ref")==ref for op,body in native),
               image_roles=sorted(files))
    key = ("front_before","front_preview","target_angle_before","target_angle_preview")
    if set(key)<=files.keys():
        out["paired_independent_render_gate"] = shading.score_pictures(files)
    reopened = result.get("model_selection_reopen")
    if reopened:
        out["save_reopened_verified"] = reopened.get("verified") is True and reopened.get("status")=="verified"
        out["candidate_file"] = result["model_saved"]
    out["offline_score_ns"] = perf_counter_ns()-started
    return out


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("slot",type=Path)
    args = cli.parse_args()
    print(put(args.slot/"INDEPENDENT_APP_SCORE.json",score(args.slot)))
