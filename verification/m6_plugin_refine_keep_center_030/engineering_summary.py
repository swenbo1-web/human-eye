"""Index ordinary-engineering timings, preserved controls and true deliveries."""
from pathlib import Path
from run030 import CASES, ROOT, RUNS, pin, product_pin, put, read

ENGINEERING = ROOT / "engineering/candidate_001"
LABELS = ("PERIPHERY_MEASURE", "EXPLICIT_PREVIEW", "READ_REGIONAL_DRAFT",
          "REGIONAL_PHYSICAL_REVIEW", "COMPLETE_WIRE", "CLOSEUP_WIRE",
          "REPEAT_VISUAL_WIRE", "REVIEW_AFTER_VIEW", "SAME_SAVE_IDENTITY",
          "EXPLICIT_SAVE", "VERIFICATION_FIRST")


def one_case(name):
    leaf = ENGINEERING/name
    original = read(ROOT/"engineering/baseline_001"/name/"RESULT.json")
    selected = read(leaf/"STAGE.json")
    grade = ROOT/"scoring"/(name+"_candidate")/"QUALITY.json"
    visuals = ROOT/"scoring"/(name+"_candidate")/"ACTUAL_VISUAL_AUDIT.json"
    calls = {}
    for label in LABELS:
        raw = leaf/(label+".json")
        if not raw.is_file():
            continue
        record = read(raw)
        body = record.get("result", record.get("body"))
        clock = record["clock"]
        row = {"full_client_ns":clock["received_ns"]-clock["start_ns"],"tx_bytes":clock["tx_bytes"],
               "rx_bytes":clock["rx_bytes"],"wire_receipt":pin(raw)}
        if body.get("work"):
            row["visual_work"] = body["work"]
        if (periphery := body.get("periphery",{})).get("solve_wall_ns") is not None:
            row["latest_or_retained_solver_ns"]=periphery["solve_wall_ns"]
            row["performed_solver_this_call"]=label in {"PERIPHERY_MEASURE","EXPLICIT_PREVIEW"}
        if label=="EXPLICIT_PREVIEW":
            row.update(selected_baseline_render=body["visual_before"],
                       incremental_safety_ns=body["contact_incremental"]["wall_ns"],
                       cumulative_safety_ns=body["contact_cumulative"]["wall_ns"])
        if label=="VERIFICATION_FIRST":
            row["native_verification_ns"]=body["elapsed_ns"]
        calls[label]=row
    return {"original_ordinary_total_ns":original["wall_ns"],
            "candidate_total_before_harness_reconciliation_ns":read(leaf/"RESULT.json")["wall_ns"],
            "costing":"Wall clocks include wrapper/custody. Native subsegments nest within their ordinary calls.",
            "calls":calls, "saved":selected["delivery"], "quality":pin(grade), "visual":pin(visuals),
            "safety":selected["review"]["checks"],
            "views":{key:{role:item["file"] for role,item in data["images"].items()}
                     for key,data in selected["views"].items()},
            "settled_reopen":pin(leaf/"REOPEN_RECONCILIATION.json")}


if __name__=="__main__":
    earlier_measure=RUNS/"M6-PLUGIN-DENT-MEASURE-AND-VIEW-023/runtime/measure_003"
    earlier_contact=RUNS/"M6-PLUGIN-PARTIAL-LIGHT-STROKE-029/engineering/physical_001"
    archived={}
    for key,path in {"normal":earlier_measure/"face_s86_samepose/MEASURE.json",
                     "overfill":earlier_measure/"richie_s37_samepose/MEASURE.json",
                     "penetration_or_unknown":earlier_contact/"RESULT.json"}.items():
        if path.is_file():
            archived[key]=pin(path)
    control_ids=("face_zero_budget","face_missing_reference","face_external","face_revert")
    previously_bound = ROOT/"ENGINEERING_RESULT.json"
    corrected = previously_bound.is_file()
    put(ROOT/("ENGINEERING_RESULT_002.json" if corrected else previously_bound.name),{
        "products":{k:product_pin(k) for k in ("A","B")},
        **({"original_formal_gate_unchanged":pin(previously_bound),
            "supersedes_older_control_index_only":
                "Face s72 is another positive dent. The actual archived signed overshoot is Richie s37."}
           if corrected else {}),
        "cases":{k:one_case(k) for k in CASES},
        "ordinary_controls":{key:pin(ENGINEERING/key/"RESULT.json") for key in control_ids},
        "reused_archived_controls":archived,"separate_forecast":pin(ROOT/"numeric_periphery_001/RESULT.json"),
        "full_placement_and_wrong_permission":{k: {n:pin(ENGINEERING/k/(n+".json"))
            for n in ("STRICT_TRIAL","UNGRANTED_PERMISSION","MISMATCHED_REVIEW")} for k in CASES},
        "reference_tests":{k:pin(ROOT/"unit_regression_001"/k) for k in ("UNIT.txt","BASELINE_UNIT.txt")}})
