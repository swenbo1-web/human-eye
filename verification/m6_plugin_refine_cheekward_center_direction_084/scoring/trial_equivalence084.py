"""Verify same selected point, same real trial geometry, and independent native cold readback."""
from argparse import ArgumentParser
import json
from pathlib import Path

import numpy as np

from ordinary084 import raw_engineering_calls
from section084 import ROOT,pin,read,save,wire


def one(calls,operation,status):
    actual=[row for row in calls if row["op"]==operation and row["body"].get("status")==status and not row["error"]]
    if len(actual)!=1:
        raise ValueError(f"One actual ordinary {operation}/{status} needed, got {len(actual)}")
    return actual[0]


def public_roles(call):
    body=call["body"]
    role=["closeup_before","closeup_preview","portrait_before","portrait_preview"]
    by_role={item["role"]:item for item in body["images"] if item["role"] in role}
    if len(by_role)!=len(role) or any(item["preview_ref"]!=body["preview_ref"] for item in by_role.values()):
        raise ValueError("One or more actual preview photograph roles mismatched the selected draft")
    return {key:{"sha256":value["sha256"],"content_index":value["content_index"],"camera":value["camera"],
                "world_digest":value["evaluated_geometry_sha256"],"image_bytes":value["bytes"]}
            for key,value in by_role.items()}


def compare(a,b):
    seen=[raw_engineering_calls(slot) for slot in (a,b)]
    initial=[one(calls,"prepare_reference_trial","prepared") for calls in seen]
    trials=[one(calls,"preview","previewed") for calls in seen]
    photographs=[one(calls,"view_preview","preview_view") for calls in seen]
    checks=[one(calls,"review","reviewed") for calls in seen]
    rollback,commit=one(seen[0],"revert","reverted"),one(seen[1],"commit","saved")
    verify=one(seen[1],"verify_delivery","verified")
    for point,draft,photo,review,final in zip(initial,trials,photographs,checks,(rollback,commit),strict=True):
        if (point["body"]["scope_ref"]!=draft["body"]["scope_ref"] or len({row["body"]["preview_ref"]
                for row in (draft,photo,review,final)})!=1):
            raise ValueError("Actual preparation, preview, review and selection do not share one scope/draft")
    arguments_match=initial[0]["request"]==initial[1]["request"]
    selected_match=initial[0]["body"]["selection"]==initial[1]["body"]["selection"]
    if not arguments_match or not selected_match:
        raise ValueError("The two actual engineering drafts did not use the same source point, reference, and stroke")
    captures=[slot/"ACTUAL_NATIVE_PAIR.npz" for slot in (a,b)]
    evaluation=b / "native_evaluation"
    opened=read(evaluation / "NATIVE.json")
    process=read(evaluation / "PROCESS.json")
    if not process["profile_removed"] or process["exit_code"]!=0 or opened["pid"]!=process["child_pid"]:
        raise ValueError("Cold source does not match the actual closed Blender process")
    source=wire.checked(opened["source"])
    if (opened["source"]["sha256"]!=commit["body"]["saved_sha256"] or Path(commit["body"]["path"]).resolve()!=source or
            verify["body"]["operation_id"]!=commit["body"]["operation_id"] or not opened["keys"]["toggle_restored_exact"]):
        raise ValueError("Ordinary saved identity and independently opened reversible shape differ")
    cold=wire.checked(opened["native"])
    with np.load(captures[0],allow_pickle=False) as left,np.load(captures[1],allow_pickle=False) as right,np.load(cold,allow_pickle=False) as saved:
        arrays={key:bool(np.array_equal(left[key],right[key])) for key in ("zero_mm","world_mm","faces")}
        exact_cold={"on":bool(np.array_equal(right["world_mm"],saved["world"]*1000.)),
                    "off":bool(np.array_equal(right["zero_mm"],saved["off_world"]*1000.)),
                    "native_faces":bool(np.array_equal(right["faces"],saved["faces"]))}
        if not all(arrays.values()) or not all(exact_cold.values()):
            raise ValueError("Whole-array A/B comparison or cold readback did not agree")
        largest=float(np.linalg.norm(left["world_mm"]-right["world_mm"],axis=1).max())
        native_rows=int(left["world_mm"].shape[0])
    with np.load(a/"ACTUAL_NATIVE_BEFORE.npz",allow_pickle=False) as before,np.load(a/"ACTUAL_NATIVE_RESTORED.npz",allow_pickle=False) as after:
        rolled=all(np.array_equal(before[key],after[key]) for key in ("world_mm","faces"))
        if not rolled:
            raise ValueError("A's actual rollback did not restore the native shape exactly")
    roles=[public_roles(photo) for photo in photographs]
    return {"same_exact_ordinary_preparation_arguments":arguments_match,"same_exact_selected_points_and_strength":selected_match,
            "actual_selected":initial[0]["body"]["selection"],"active_world_and_topology_across_arms":arrays,"native_vertex_rows":native_rows,
            "largest_difference_mm":largest,"exact_A_revert_full_native_arrays":rolled,"B_independent_named_shape_layer":opened["keys"],
            "B_independent_exact_enabled_disabled_and_topology":exact_cold,"verified_B_blend":pin(source),"same_frame_image_roles_by_arm":roles,
            "same_bytes_by_role_between_drafts":{role:roles[0][role]["sha256"]==roles[1][role]["sha256"] for role in roles[0]},
            "actual_trial_arrays":[pin(path) for path in captures],"revert_receipt":rollback["detailed_receipt"],
            "ordinary_save_receipt":commit["detailed_receipt"],"ordinary_verify_receipt":verify["detailed_receipt"],
            "cold_native":pin(cold),"cold_process_receipt":pin(evaluation/"PROCESS.json")}


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--rollback-slot",type=Path,required=True)
    cli.add_argument("--save-slot",type=Path,required=True)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    for slot in (args.rollback_slot,args.save_slot):
        if not slot.resolve(strict=True).is_relative_to(ROOT.resolve()):
            raise ValueError("Only this isolated batch's actual engineering files may be joined")
    save(args.out,compare(args.rollback_slot,args.save_slot))
