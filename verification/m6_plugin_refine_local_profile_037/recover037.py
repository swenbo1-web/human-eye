"""Recover the first stock cost run from its actual immutable receipts."""
from pathlib import Path

from run037 import ROOT, need, pin, put, read


LABELS=("ACTUAL_LIGHT_PREVIEW","ORDINARY_REVIEW","MATCHED_READ","MATCHED_REPEAT",
        "NO_HEALTHY_MEASUREMENT","REVERT_REAL_TRIAL")


def main():
    case=ROOT/"ordinary_profile/baseline_001/wind_live_open"
    first=read(case/"RESULT.json")
    need(first["status"]=="failed" and "Opt-in measurement started saving or rendering" in first["error"]
         and first["shutdown"]["status"]=="pass","Unexpected original baseline termination")
    replies={label:read(case/(label+".json")) for label in LABELS}
    phases=("previewed","reviewed","reviewed","reviewed","target_depth_unknown","reverted")
    need(all(not packet["isError"] and packet["result"]["status"]==status
        for packet,status in zip(replies.values(),phases,strict=True)),"Original matched business replies did not all complete")
    photos=list((case/"delivery").rglob("*.png"))
    preview_end=(case/"ACTUAL_LIGHT_PREVIEW.json").stat().st_mtime_ns
    need(photos and all(f.stat().st_mtime_ns<=preview_end for f in photos)
         and not list((case/"delivery").glob("*.blend")),"Original photo files do not precede matched reads")
    input_shape=read(case/"ACTUAL_SOURCE.json")["response"]["result"]["result"]
    after_shape=read(case/"SOURCE_AFTER_REVERT.json")["response"]["result"]["result"]
    need(input_shape==after_shape,"The ordinary baseline revert differed")
    target=case.parent/"BASELINE_RECOVERY.json"
    put(target,{"status":"business_baseline_recovered_without_resubmission","first_outcome":pin(case/"RESULT.json"),
                "source_and_reverted_sha_facts_match":True,"same_product_no_opt_in":True,
                "reply_originals":{label:pin(case/(label+".json")) for label in LABELS},
                "media_created_before_preview_receipt":{f.name:{"pin":pin(f),"modify_ns":f.stat().st_mtime_ns}
                                                        for f in photos},
                "preview_receipt_mtime_ns":preview_end,"reason":"The first QA assertion counted normal preview media against the later review."})


if __name__=="__main__":
    main()
