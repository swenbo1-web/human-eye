"""Separate ordinary preparation costs, recorded work steps, and actual native draft state."""
from argparse import ArgumentParser
from pathlib import Path

import numpy as np

from evidence081 import PREPARE, ROOT, Study, actions, checked_point, draft_score, operation, phase_timing, pin, read, save, wire


MANUAL = ("compare_reference","diagnose_coarse_eye","human_eye_scene_observe","bind","compare_reference","assess_eye_damage")
PREVIOUS = ROOT.parent/"M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080"
PREVIOUS_INVENTORY = "0ece730a7cca0ece0de31456a302c579d70e4e3c4f89859588589a12bf2c6d4d"


def read_calls(leaf,case):
    tagged = {data["rpc_id"]:(path,data) for path in sorted(leaf.glob("*.json"))
              if isinstance((data:=read(path)),dict) and "rpc_id" in data}
    actual = []
    for message in wire.framed_calls(leaf,case):
        location, record = tagged.get(message["rpc_id"],(None,{}))
        if record and record["request"] != message["request"].get("arguments"):
            raise ValueError(f"Extracted operation does not match actual ordinary TX at id {message['rpc_id']}")
        if record and (bool(record.get("is_error")) != message["is_error"] or
                       record.get("text_utf8_bytes") != message["text_utf8_bytes"]):
            raise ValueError(f"Extracted operation does not match actual ordinary RX at id {message['rpc_id']}")
        actual.append({**message,"operation":operation(message["request"]),"local_receipt":pin(location) if location else None,
                       "tag":location.stem if location else None,"ordinary_rtt_ns":record.get("wall_ns")})
    return actual


def first_trial(calls):
    return next((call for call in calls if call["operation"] == "preview" and call["returned"].get("status") == "previewed"),None)


def manual_preparation(calls):
    """Match six ordered accepted, concrete steps ending before the first actual trial."""
    preview = first_trial(calls)
    limit = preview["rx_line"] if preview else float("inf")
    end = [call for call in calls if call["rx_line"] < limit and not call["is_error"] and call["operation"] == MANUAL[-1]
           and list(actions(call["returned"],"preview"))]
    if not end:
        return {"complete":False,"observed_preparation_rpcs":[]}
    cursor = end[-1]["rx_line"]
    found = []
    for op in reversed(MANUAL[:-1]):
        earlier = [call for call in calls if not call["is_error"] and call["operation"] == op and call["rx_line"] < cursor]
        if not earlier:
            return {"complete":False,"missing":op,"observed_preparation_rpcs":[call["rpc_id"] for call in reversed(found)]}
        found.append(earlier[-1])
        cursor = earlier[-1]["rx_line"]
    sequence = list(reversed(found))+end[-1:]
    prior, bound = (sequence[index]["returned"] for index in (0,4))
    sources = [call["request"]["arguments"] for call in (sequence[0],sequence[4])]
    same_pair = all(sources[0].get(key) == sources[1].get(key) for key in ("target","reference","feature","preserve"))
    old_ref = prior.get("relation_ref",prior.get("comparison_ref"))
    scoped_ref = bound.get("relation_ref",bound.get("comparison_ref"))
    continuation = list(actions(sequence[-1]["returned"],"preview"))
    timings = [row["ordinary_rtt_ns"] for row in sequence]
    return {"complete":True,"steps":[{"op":row["operation"],"id":row["rpc_id"],"rtt_ns":row["ordinary_rtt_ns"],
                 "text_utf8_bytes":row["text_utf8_bytes"],"png_bytes":row["png_bytes"],"receipt":row["local_receipt"]} for row in sequence],
            "same_selected_points_in_both_comparisons":same_pair,"prebinding_relation":old_ref,"bound_relation":scoped_ref,
            "binding_minted_new_token":bool(old_ref and scoped_ref and old_ref != scoped_ref),
            "bound_scope_ref":sequence[3]["returned"].get("scope_ref"),"actual_offered_preview":continuation,
            "actual_assessment_request":sequence[-1]["request"]["arguments"],
            "preparation_call_count":len(sequence),"summed_actual_ordinary_rtt_ns":sum(timings) if all(isinstance(n,int) for n in timings) else None,
            "actual_text_utf8_bytes":sum(row["text_utf8_bytes"] for row in sequence)}


def prepared_calls(calls,study):
    rows = []
    for call in calls:
        if call["operation"] != PREPARE:
            continue
        value = call["returned"]
        args = call["request"]["arguments"]
        offered = list(actions(value,"preview"))
        preparation = value.get("preparation") or {}
        phases = preparation.get("stages",preparation) if isinstance(preparation,dict) and preparation else (
                 value.get("stages") or value.get("phase_timing") or value.get("steps") or [])
        if isinstance(phases,dict):
            phases = [{"name":name,**phase} if isinstance(phase,dict) else {"name":name,"wall_ns":phase}
                      for name,phase in phases.items() if name in {"point_compare","locate","source_region","bind","bound_compare","assess"}
                      and type(phase) in {dict,int}]
        duration = phase_timing(phases)
        duration["reported_stage_timers_from_this_execution"] = not bool(value.get("preparation_reused"))
        duration["revalidation_wall_ns"] = value.get("revalidation_wall_ns")
        duration["host_roundtrip_ns"] = preparation.get("connector_host_roundtrip_ns") if isinstance(preparation,dict) else None
        following = next((trial for trial in calls if trial["rx_line"] > call["rx_line"] and trial["operation"] == "preview" and
                          trial["request"]["arguments"] in offered),None)
        points = checked_point(study,args,value)
        native_faces_match = {}
        for role,fact in points.get("points",{}).items():
            actual_triangle = value.get("selection",{}).get(role,{}).get("triangle")
            expected_triangle = fact["independent"].get("native_triangle")
            native_faces_match[role] = None if actual_triangle is None else actual_triangle == expected_triangle
        bound = preparation.get("bound_relation_ref") if isinstance(preparation,dict) else None
        prebind = preparation.get("prebind_relation_ref") if isinstance(preparation,dict) else None
        rows.append({"tag":call["tag"],"rpc_id":call["rpc_id"],"is_error":call["is_error"],"real_png_blocks":len(call["images"]),
                     "text_utf8_bytes":call["text_utf8_bytes"],"rx_utf8_bytes":call["rx_utf8_bytes"],"ordinary_rtt_ns":call["ordinary_rtt_ns"],
                     "request":args,"actual_body":value,"independently_located_points":points,"native_selected_faces_match":native_faces_match,
                     "working_phases":duration,"actual_preview_request_offered":offered,
                     "preview_uses_distinct_bound_token":bool(prebind and bound and prebind != bound and offered and
                         all(action.get("relation_ref") == bound and action.get("scope_ref") == value.get("scope_ref") for action in offered)),
                     "ordinary_says_zero_writes_and_moves":value.get("writes") == value.get("moved_vertex_count") == 0,
                     "trial_attempts_remaining":value.get("trial_attempts_remaining"),
                     "later_exact_preview_rpc_id":following["rpc_id"] if following else None,
                     "source":call["local_receipt"]})
    return rows


def compare_native(a,b):
    with np.load(a,allow_pickle=False) as earlier,np.load(b,allow_pickle=False) as later:
        if not all("faces" in arrays and ("world_mm" in arrays or "world" in arrays) for arrays in (earlier,later)):
            raise ValueError("Actual native reports have no comparable topology and coordinates")
        before,after = [arrays["world_mm"] if "world_mm" in arrays else arrays["world"]*1000. for arrays in (earlier,later)]
        return {"earlier":pin(a),"later":pin(b),"exact_arrays":{"faces":np.array_equal(earlier["faces"],later["faces"]),
                                                                  "world_mm":np.array_equal(before,after)}}


def geometry(leaf):
    paired = leaf / "ACTUAL_NATIVE_PAIR.npz"
    if not paired.is_file():
        return None
    original = leaf / "ACTUAL_NATIVE_BEFORE.npz"
    active = leaf / "ACTUAL_NATIVE_PREVIEW.npz"
    restored = leaf / "ACTUAL_NATIVE_RESTORED.npz"
    reopened = leaf / "native_evaluation/NATIVE.npz"
    fact = {"frozen_524_faces":draft_score(paired)}
    if original.is_file() and restored.is_file():
        fact["before_vs_after_rollback"] = compare_native(original,restored)
    if active.is_file() and reopened.is_file():
        fact["actual_live_trial_vs_independently_reopened"] = compare_native(active,reopened)
        fact["saved_edit_layer_score"] = draft_score(reopened)
    return fact


def previous_native_trial():
    inventory = PREVIOUS/"RAW_INVENTORY.json"
    if pin(inventory)["sha256"] != PREVIOUS_INVENTORY:
        raise ValueError("Sealed 080 native evidence inventory differs from the fixed contract")
    key = "engineering/b02/B_artec/ACTUAL_NATIVE_PREVIEW.npz"
    original = PREVIOUS/key
    record = next(row for row in read(inventory)["files"] if row["relative"] == key)
    identity = pin(original)
    if identity["sha256"] != record["sha256"] or identity["bytes"] != record["bytes"]:
        raise ValueError("Sealed 080 physical preview coordinates changed")
    return original


def inspect(root,out):
    slots = []
    studies = {}
    previews = {}
    for receipt in sorted(root.glob("*/*/RESULT.json")):
        result = read(receipt)
        case = result.get("case")
        leaf = receipt.parent
        if case not in ("artec","wind") or not (leaf/"stdio/RX.jsonl").is_file():
            continue
        if case not in studies:
            studies[case] = Study(case)
        calls = read_calls(leaf,case)
        positive = first_trial(calls)
        if positive and (leaf / "ACTUAL_NATIVE_PREVIEW.npz").is_file():
            previews[leaf.relative_to(root).as_posix()] = leaf / "ACTUAL_NATIVE_PREVIEW.npz"
        slots.append({"slot":leaf.relative_to(root).as_posix(),"case":case,"result":pin(receipt),"term":result["status"],
                      "observed_ordinary_calls":[{key:value for key,value in call.items() if key not in ("text","returned")} |
                          {"status":call["returned"].get("status"),"error":call["returned"].get("error")} for call in calls],
                      "manual":manual_preparation(calls),"prepared":prepared_calls(calls,studies[case]),
                      "actual_trial_view_review_disposition":[{"op":call["operation"],"wire_id":call["rpc_id"],
                          "ordinary_rtt_ns":call["ordinary_rtt_ns"],"wire_text_bytes":call["text_utf8_bytes"],
                          "png_bytes":call["png_bytes"],"actual_images":call["images"],"reply":call["returned"]}
                          for call in calls if call["operation"] in {"preview","view_preview","review","revert","commit","verify_delivery"}],
                      "native_posture":geometry(leaf) if case == "artec" else None})
    manual = [(slot,path) for slot,path in previews.items() if slot.split("/")[-1].startswith("A_")]
    comparisons = {slot:compare_native(manual[-1][1],path) for slot,path in previews.items() if
                   manual and slot.split("/")[-1].startswith("B_")}
    historical = previous_native_trial() if previews else None
    prior_physical = [{"slot":slot,**compare_native(historical,path)} for slot,path in previews.items()] if historical else []
    save(out,{"slots":slots,"native_preview_world_matches_A":[{"slot":slot,**facts} for slot,facts in comparisons.items()],
              "compared_against_fixed_080_physical_preview":prior_physical})
    print({"slots":len(slots),"actual_prepare_calls":sum(len(row["prepared"]) for row in slots),"compared_preview_pairs":len(comparisons)})


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--root",type=Path,default=ROOT/"engineering")
    cli.add_argument("--out",type=Path,required=True)
    args = cli.parse_args()
    inspect(args.root,args.out)
