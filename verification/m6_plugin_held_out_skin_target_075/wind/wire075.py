"""Match archived true ordinary wire and lifecycle to the new independent native readings."""
import json
from time import perf_counter_ns

from wind075 import RAW, RUNS, SOURCE, load, receipt, write


def decoded(directory):
    io = directory/"production"
    return ({row["id"]:row for row in (json.loads(line) for line in (io/"TX.jsonl").read_bytes().splitlines())
             if "id" in row}, {row["id"]:row for row in (json.loads(line) for line in (io/"RX.jsonl").read_bytes().splitlines())
                              if "id" in row})


def packets(directory, name):
    record = load(directory/(name+".json"))
    sent, received = decoded(directory)
    matches = []
    for request_id, request in sent.items():
        if request.get("params",{}).get("arguments") != record["args"]:
            continue
        reply = received[request_id]["result"]
        first = next(row for row in reply["content"] if row["type"]=="text")
        if json.loads(first["text"])==record["body"] and reply["isError"]==record["is_error"]:
            matches.append(request_id)
    if len(matches)!=1:
        raise ValueError(f"Archived ordinary request/receipt is not unique: {name}")
    return {"id":matches[0],"record":receipt(directory/(name+".json")),"actual_body":record["body"],
            "error":record["is_error"],"clock":record["clock"]}


def main():
    start=perf_counter_ns()
    parent=RUNS/"M6-PLUGIN-REFINE-BILATERAL-CHANGE-EVIDENCE-053"/"ordinary/candidate_001"
    summary=load(RAW/"reading_001/SUMMARY.json")["stage"]
    seen=packets(parent/"balanced","CHANGE_EVIDENCE")
    original=packets(parent/"balanced","DEFAULT_BILATERAL")
    missing=packets(parent/"balanced","MISSING_REFERENCE")
    conflict=packets(parent/"foreground","CHANGE_EVIDENCE")
    repeated=packets(parent/"same","CHANGE_EVIDENCE")
    fixed = load(RAW/"FROZEN.json")["cases"]
    positive=seen["actual_body"]["bilateral_change"]
    center=positive["representatives"]["center"]["nominal"]
    comparisons={"before":center["before_absolute_difference_mm"],"052":center["current_absolute_difference_mm"]}
    checks={"source_and_current_ordinary_identity":positive["binding"]["before_file_sha256"]==fixed["before"]["sha256"] and
        positive["binding"]["current_file_sha256"]==fixed["052"]["sha256"],
        "new_native_to_actual_ordinary_center_mm_agrees_under_1e_8":all(abs(value-summary[key]["lines"]["registered_horizontal"]["difference"]["center_mm"])<1e-8 for key,value in comparisons.items()),
        "original_patch_denominator_exact":positive["patch"]["denominator"]==377 and positive["patch"]["common"]["valid"]==251 and positive["patch"]["status"]=="unknown",
        "ordinary_default_and_detail_zero_writes":all(row["actual_body"]["read_only"] and row["actual_body"]["writes"]==0 for row in (seen,original,missing,conflict,repeated)),
        "real_foreground_unknown":conflict["actual_body"]["bilateral_change"]["status"]=="unknown",
        "missing_reference_unknown":missing["actual_body"]["bilateral_change"]["status"]=="unknown",
        "same_saved_draft_zero_change":abs(repeated["actual_body"]["bilateral_change"]["representatives"]["center"]["nominal"]["change_toward_reference_mm"])<1e-10}
    sources={"production_wire_received":receipt(parent/"balanced/production/RX.jsonl"),
             "production_wire_sent":receipt(parent/"balanced/production/TX.jsonl"),
             "physical_foreground":receipt(parent/"foreground/ACTUAL_OCCLUSION_053.json"),
             "original_068_ordinary_save":receipt(SOURCE/"ordinary/physical_002/wind/RESULT.json")}
    outcome={"previous_ordinary_scope":"Wind before and existing 052, actual production stdio, checked again from immutable JSON-RPC",
        "current_closed_mesh_scope":"The 068 three newer lines are independently rerayed from true cold .blend; archival ordinary review does not claim to have supplied them.",
        "sources":sources,"checks":checks,"all_pass":all(checks.values()),"positive_gaps_mm":comparisons,
        "receipts":{key:{k:v for k,v in outcome.items() if k!="actual_body"} for key,outcome in
                    {"positive":seen,"default":original,"no_reference":missing,"foreground":conflict,"same":repeated}.items()},
        "wall_ns":perf_counter_ns()-start}
    write(RAW/"ORDINARY_REPLAY_AUDIT.json",outcome)


if __name__=="__main__":
    main()
