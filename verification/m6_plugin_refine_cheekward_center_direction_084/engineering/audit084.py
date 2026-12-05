"""Compare native and ordinary receipts for the protected cheekward stroke."""
from pathlib import Path
import sys

import numpy as np
from PIL import Image

from check084 import ROOT, ensure, pin, put, read
from audit079 import calls
from audit080 import draft_images, same_native_arrays


A = "26849696b5f7ae34010952e3e2a0ffa0ff5827d3"
B = "d71f4fc3e023654ee33040899c4d673c82eff17a"
DIRECTORY = ROOT/"engineering"


def link(path):
    return pin(path) if path.is_file() else None


def record_slots():
    slots = {}
    for path in sorted(DIRECTORY.glob("*/*/RESULT.json")):
        record=read(path)
        owner=record.get("closed")
        ensure(record["source_unchanged"] and owner is not None and owner["status"]=="pass" and
               owner["process_reaped"] and not owner["released_port"]["any_listener"],path)
        terminal=link(path.parent/"stdio/CLOSED.json")
        slots[path.parent.relative_to(DIRECTORY).as_posix()]={
            "status":record["status"],"current":record["current"],"result":pin(path),
            "product":record["product"],"wall_ns":record["wall_ns"],
            "host_ready_ns":record.get("host_ready_ns"),"stdio_ready_ns":record.get("stdio_ready_ns"),
            "owner_pid":owner["pid"],"owned_process_reaped":True,"port":owner["released_port"],
            "stdio_closed":terminal,"calls":calls(path.parent),
            "retained_failure":record.get("error")}
    return slots


def outcome(leaf,commit):
    state=read(leaf/"RESULT.json")
    ensure(state["status"]=="passed" and read(state["product"]["path"])["product"]["commit"]==commit,state)
    return state["engineering"]


def geometry(rollback, delivered):
    first, second = [read(leaf/"RESULT.json")["engineering"] for leaf in (rollback,delivered)]
    ensure(first["exact_rollback"] and second["verify_delivery"]["verified"] and
           pin(second["delivery"]["path"])==second["delivery"], "Missing real rollback or delivery")
    for state in ("BEFORE","PREVIEW"):
        ensure(same_native_arrays(*[leaf/f"ACTUAL_NATIVE_{state}.npz" for leaf in (rollback,delivered)],
                                  ("world_mm","faces")), "A/B did not reach the same native state")
    ensure(same_native_arrays(rollback/"ACTUAL_NATIVE_BEFORE.npz",rollback/"ACTUAL_NATIVE_RESTORED.npz",
                              ("world_mm","faces")),"Rollback differs from original native state")
    cold=second["independent_native"]
    with np.load(cold["native"]["path"],allow_pickle=False) as reopened, \
         np.load(delivered/"ACTUAL_NATIVE_PAIR.npz",allow_pickle=False) as production:
        ensure(all(np.array_equal(reopened[column]*cold["units_m"]*1000.,production[snapshot])
                   for column,snapshot in (("world","world_mm"),("off_world","zero_mm"))) and
               np.array_equal(reopened["faces"],production["faces"]), "Cold layer or topology differs from ordinary preview state")
    for result in (first,second):
        score=result["score"]
        ensure(score["scored_faces"]==524 and score["rms_gain_mm"]>0. and score["unlicensed_vertices_moved"]==0 and
               score["original_normal_vertices_moved"]==0 and all(v==0 for layer in score["hard_protected_moves"].values()
               for v in layer.values()) and score["adjacent_edge_evidence"]["status"]=="passed" and
               result["review"]["checks"]["contact_and_face_orientation"]["status"]=="pass",score)
    stations=read(rollback/"ACTUAL_PREVIEW_NATIVE_STATIONS.json")
    ensure(stations==read(delivered/"ACTUAL_PREVIEW_NATIVE_STATIONS.json"),"A/B fixed material station reads differ")
    photo_a,photo_b=draft_images(rollback),draft_images(delivered)
    exact_pngs=all(a["role"]==b["role"] and a["sha256"]==b["sha256"]
                   for a,b in zip(photo_a["images"],photo_b["images"],strict=True))
    ensure(exact_pngs,"Ordinary A/B draft photos differ in encoded imagery")
    links=photo_b["openable_originals"]
    with Image.open(links["closeup_before"]["path"]) as pristine, Image.open(links["closeup_preview"]["path"]) as preview:
        before_pixels=np.asarray(pristine.convert("RGB"),dtype=np.int16)
        after_pixels=np.asarray(preview.convert("RGB"),dtype=np.int16)
    difference=np.max(np.abs(after_pixels-before_pixels),axis=2)
    pixel_evidence={"dimensions":list(difference.shape),"change_at_least_one":int((difference>=1).sum()),
                    "change_at_least_four":int((difference>=4).sum()),"max_channel_difference_of_255":int(difference.max())}
    return {"A_B_exact_world_and_topology":True,"original_rollback_exact":True,"cold_shape_key_on_off_world_matches_live":True,
            "A":first,"B":second,"A_same_draft_actual_photos":photo_a,"B_same_draft_actual_photos":photo_b,
            "A_B_all_eight_native_png_bytes_equal":exact_pngs,"actual_openable_closeup_pixel_difference":pixel_evidence,
            "material_station_receipts":{role:pin(leaf/"ACTUAL_PREVIEW_NATIVE_STATIONS.json") for role,leaf in (("A",rollback),("B",delivered))},
            "stations":stations}


def controls():
    receipts={}
    for label in ("far_only","normal","common","higher","wind","replay"):
        directory=DIRECTORY/"c01"/("A_"+label)
        value=outcome(directory,A)
        receipts[label]={"result":pin(directory/"RESULT.json")}
        if label=="wind":
            receipts[label]["actual"]=value
        elif label!="replay":
            receipts[label].update(fixture=value["authored_fixture"],actual=value["actual_valid"],
                                   valid_no_prepare=value["no_prepare"])
    return receipts


def audit(output,external=None,corner=None):
    rollback= DIRECTORY/"a02/A_main"
    delivered= DIRECTORY/"b04/B_save"
    candidate=outcome(delivered,B)
    outcome(rollback,A)
    controls_ = controls()
    images=read(delivered/"READ_EXACT_MISSING_ORIGINALS_FROM_OWN_ACTION.json")
    ensure(images["image_count"]==2 and all(
            read(delivered/f"REAL_083_OBSERVATION_ERROR_{i}.json")["value"]["caller_selected_current"]
            for i in (5,6,9)), "Exact 083 refusal guidance was not delivered on all three requests")
    guide=read(delivered/"ORDINARY_GUIDANCE_REPLAY.json")
    ensure(candidate["preparation"]["writes"]==0 and candidate["preparation"]["moved_vertex_count"]==0, candidate)
    report={"status":"passed", "A_commit":A,"B_commit":B,"slots":record_slots(),"geometry":geometry(rollback,delivered),
            "genuine_native_controls":controls_,"B_three_exact_refusals_guided":True,"B_exact_original_and_retry":guide,
            "A_calibration":pin(rollback/"CORRECTED_ORDINARY_CALIBRATION.json"),
            "A_far_only_actual_first_occluder":pin(rollback/"ACTUAL_FAR_ONLY_OCCLUDED.json"),
            "A_foreground_prepare_refusal":pin(rollback/"ACTUAL_FAR_ONLY_OCCLUDED_PREPARE.json"),
            "A_wrong_material_pair":pin(rollback/"INDIVIDUALLY_VISIBLE_BUT_WRONG_MATERIAL_PAIR.json"),
            "external_native_control":link(external) if external else None,
            "independent_draft_corner_normals_rays":link(corner) if corner else None}
    put(output,report)


if __name__ == "__main__":
    audit(Path(sys.argv[1]), *(Path(a) if a!="-" else None for a in sys.argv[2:]))
