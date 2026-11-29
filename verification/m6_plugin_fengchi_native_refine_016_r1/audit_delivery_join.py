"""Join closed live stages to independent native-file qualification."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from audit_r1 import ROOT
from audit_capture import pin, read, save
from audit_versions import checked


def join(process_path, stage_path, inspection_path, supplemental):
    technical = read(process_path)
    stages = read(stage_path) if stage_path else None
    artifact = read(inspection_path) if inspection_path else None
    process = read(checked(technical["attempt"]))
    result = {"status":"joined","slot":process["slot"],"technical":pin(process_path),
              "voice_and_visual":pin(stage_path) if stages else None,
              "independent_reopen":pin(inspection_path) if artifact else None,
              "canonical_as_run_delivery":technical["observed_delivery"],"requires_user_appearance_rating":True}
    if not artifact or artifact["status"] != "independently_reopened":
        return {**result,"file_openable":False if artifact else None,"confirmed_effective_draft_at_ns":None,
                "artifact_status":artifact["status"] if artifact else "no_readback"}
    assert artifact["slot"] == process["slot"] and checked(artifact["attempt"]) == checked(technical["attempt"])
    chosen = checked(artifact["delivery"])
    assert chosen.is_relative_to(checked(technical["attempt"]).parent)
    custody = artifact["file_custody"]
    raw = read(checked(technical["objective"]["interaction"]))
    tool = custody.get("stock_save_tool_item")
    actual_save = None
    if tool:
        target, = [call for call in raw["calls"] if call["item_id"] == tool["item_id"]]
        assert target["tool"] == "execute_blender_code" and not target.get("actual_error")
        assert target["match"] == "exact_content_blocks" and target["app_received_ns"] == tool["watch_clock_ns"]
        assert tool["recorded_success_text"] in target["native_content_text"]
        assert str(chosen).lower() in tool["recorded_success_text"].lower()
        actual_save = target["app_received_ns"]
    value = {"file_openable":True,
             "actual_owned_file":artifact["delivery"],"archive_copy_kind":custody["kind"],
             "native_save_reply_from_prompt_ns":actual_save-raw["posted_ns"] if actual_save is not None else None,
             "same_result_will_be_user_anonymous":True,
             "anchored_to_exact_stock_wire_and_client":actual_save is not None,
             "blender_process_proof":artifact["process"],
             "confirmed_effective_draft_at_ns":None}
    if supplemental:
        proof = read(supplemental)
        value.update(deformation_row_reconciliation=pin(supplemental), exact_evaluated_nonzero=proof)
    return {**result,**value}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--technical", type=Path,required=True)
    p.add_argument("--marked", type=Path)
    p.add_argument("--inspection", type=Path)
    p.add_argument("--supplemental", type=Path)
    p.add_argument("--out", type=Path,required=True)
    a=p.parse_args()
    result=join(a.technical,a.marked,a.inspection,a.supplemental)
    save(a.out,{**result,"join_source":pin(__file__)})
    print(pin(a.out))


if __name__ == "__main__":
    main()
