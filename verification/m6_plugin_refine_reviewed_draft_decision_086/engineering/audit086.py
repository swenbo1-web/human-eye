"""Verify native geometry, actual delivered images and decisions without another GUI."""
from argparse import ArgumentParser
from pathlib import Path

import numpy as np
from PIL import Image

from prepare086 import A_COMMIT,BOOK,ROOT,ensure,pin,put,read
from audit079 import calls
from audit080 import received_images,same_native_arrays

B_COMMIT="bcf6abc0360972b949574ecc69249d5f4e737985"
ENGINEERING=ROOT/"engineering"


def receipts():
    rows={}
    for p in sorted(ENGINEERING.glob("*/*/RESULT.json")):
        value=read(p)
        closed=value["closed"]
        ensure(value["source_unchanged"] and closed["status"]=="pass" and closed["process_reaped"] and
               not closed["released_port"]["any_listener"],closed)
        stdio=p.parent/"stdio/CLOSED.json"
        rows[p.parent.relative_to(ENGINEERING).as_posix()]={
            "result":pin(p),"status":value["status"],"product":value["product"],"owned_gui_exit":closed,
            "stdio_close":pin(stdio) if stdio.exists() else None,
            "wall_ns":value["wall_ns"],"host_ready_ns":value.get("host_ready_ns"),"stdio_ready_ns":value.get("stdio_ready_ns"),
            "business":calls(p.parent),"failure":value.get("error"),
        }
    return rows


def verify_slot(leaf,commit):
    value=read(leaf/"RESULT.json")
    ensure(value["status"]=="passed" and read(value["product"]["path"])["product"]["commit"]==commit,value)
    return value["engineering"]


def photos(leaf,needs_old_portrait):
    picture=read(leaf/"SAME_DRAFT_NEUTRAL_ORIGINALS.json")["value"]
    receipt=received_images(leaf,"SAME_DRAFT_NEUTRAL_ORIGINALS",picture["images"])
    ensure(len(receipt["images"])==8 and len({img["sha256"] for img in receipt["images"]})==6,receipt)
    stamps={row["role"]:row for row in receipt["images"]}
    required=set(read(BOOK)["requested_picture_roles"])
    openable={}
    for original in picture["originals_delivery"]["files"]:
        role=original["role"]
        path=pin(original["path"])
        ensure(path["sha256"]==stamps[role]["sha256"]==original["sha256"] and path["bytes"]==stamps[role]["bytes"],
               original)
        with Image.open(path["path"]) as opened:
            opened.load()
            ensure(opened.format=="PNG" and opened.size==(1440,1440),original)
        openable[role]=path
    expected=(required if needs_old_portrait else required-{"portrait_before"})|{"target_angle_preview"}
    ensure(set(openable)==expected,(openable,expected))
    return {**receipt,"ordinary_openable":openable,"preview":picture["preview_ref"],
            "opening_originals_verified_after_owned_exit":True}


def verify_cold(leaf,outcome):
    file=outcome["delivery"]
    cold=outcome["independent_native"]
    ensure(file==pin(file["path"]) and cold["keys"]["toggle_restored_exact"],cold)
    with np.load(cold["native"]["path"],allow_pickle=False) as seen,np.load(leaf/"ACTUAL_NATIVE_PAIR.npz",allow_pickle=False) as live:
        factor=cold["units_m"]*1000.
        ensure(np.array_equal(seen["world"]*factor,live["world_mm"]) and
               np.array_equal(seen["off_world"]*factor,live["zero_mm"]) and
               np.array_equal(seen["faces"],live["faces"]),"Independent saved layers do not match native host snapshots")
    return {"file":file,"cold":cold,"process":outcome["independent_native_process"]}


def audit(out,keep,rollback,failed_cold,wind):
    locations={"A_save":ENGINEERING/"a01/A_save","A_revert":ENGINEERING/"a02/A_revert",
               "B_save":ENGINEERING/keep/"B_save","B_revert":ENGINEERING/rollback/"B_revert"}
    measured,media={},{}
    base=locations["A_save"]
    for role,leaf in locations.items():
        newer=role.startswith("B")
        measured[role]=verify_slot(leaf,B_COMMIT if newer else A_COMMIT)
        media[role]=photos(leaf,newer)
        for mode in ("BEFORE","PREVIEW"):
            ensure(same_native_arrays(base/f"ACTUAL_NATIVE_{mode}.npz",leaf/f"ACTUAL_NATIVE_{mode}.npz",("world_mm","faces")),
                   "Trial geometry or original identity differed")
        ensure(media[role]["images"]==media["A_save"]["images"],"Eight ordered PNGs differ across equal geometry")
        scoring=measured[role]["score"]
        ensure(scoring["scored_faces"]==524 and scoring["rms_gain_mm"]>0 and scoring["unlicensed_vertices_moved"]==0 and
               scoring["original_normal_vertices_moved"]==0 and all(v==0 for row in scoring["hard_protected_moves"].values()
               for v in row.values()) and scoring["adjacent_edge_evidence"]["status"]=="passed",scoring)
    closes={role:verify_cold(locations[role],measured[role]) for role in ("A_save","B_save")}
    for role in ("A_revert","B_revert"):
        leaf=locations[role]
        ensure(same_native_arrays(leaf/"ACTUAL_NATIVE_BEFORE.npz",leaf/"ACTUAL_NATIVE_RESTORED.npz",("world_mm","faces")) and
               not list((leaf/"delivery").glob("*.blend")),role)
    retained=read(locations["B_save"]/"ACTUAL_RETAIN_AND_VERIFY.json")["value"]
    checks=retained["review"]["checks"]["contact_and_face_orientation"]
    ensure(checks["status"]=="pass" and checks["flips"]["fail_count"]==0 and checks["contacts"]["new_penetration_count"]==0,checks)
    recent=measured["B_save"]["ordinary_replay"]
    ensure(recent["decision_stages"]["native_host_requests"]==0 and recent["verification_cache_hit"] and
           retained["operation_id"]==recent["operation_id"] and retained["preview_ref"]==recent["preview_ref"],recent)
    controls=verify_slot(ENGINEERING/failed_cold/"B_reopen_failed",B_COMMIT)
    wind_result=verify_slot(ENGINEERING/wind/"B_wind",B_COMMIT)
    stale=ENGINEERING/"b03/B_revert"
    external=read(stale/"ACTUAL_DECISION_REFUSED_WITH_EXTERNAL_CHANGE.json")["value"]
    after=read(stale/"ACTUAL_REVERT_AND_VERIFY.json")["value"]
    ensure("external_edit_reobserve_or_revert" in external.get("error","") and
           "external_edit_reobserve_or_revert" in after.get("error","") and
           not external.get("host_mutation_started",False) and not list((stale/"delivery").glob("*.blend")),
           "External edit/refusal no longer evidenced")
    native_history=measured["B_save"]["reviewed_draft"]["measured_effect"]["historic_point_remaining"]
    with np.load(locations["B_save"]/"ACTUAL_NATIVE_PAIR.npz",allow_pickle=False) as arrays:
        prepared=measured["B_save"]["preparation"]["selection"]
        bary=np.asarray(prepared["target"]["barycentric"],dtype=float)
        history=np.asarray(prepared["reference"]["world"],dtype=float)*1000.
        face=arrays["faces"][73271]
        before=bary@arrays["zero_mm"][face]
        preview=bary@arrays["world_mm"][face]
        physical={"before_outward_gap_mm":float(history[2]-before[2]),"remaining_outward_gap_mm":float(history[2]-preview[2]),
                  "actual_point_outward_move_mm":float(preview[2]-before[2]),"repeatability_mm":.021}
    ensure(abs(physical["remaining_outward_gap_mm"]-native_history["remaining_mm"])<.0001 and
           abs(physical["before_outward_gap_mm"]-native_history["before_mm"])<.0001,physical)
    put(out,{
        "status":"passed","casebook":pin(BOOK),"A_commit":A_COMMIT,"B_commit":B_COMMIT,"all_lanes":receipts(),
        "exact_geometry_and_ordered_png_payload_equal":True,
        "actual_media":media,"actual_save_and_independent_cold":closes,"chosen_and_reverted":measured,
        "real_private_cold_failure":controls,"wind_no_cross_draft_authority":wind_result,
        "real_external_transform_refusal":{"before_restore":external,"old_choice_after_restore":after,
                                           "native_scope":pin(stale/"RESULT.json")},
        "independent_center_from_native_snapshots":physical,

    })


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--save",default="b02")
    parser.add_argument("--revert",default="b05")
    parser.add_argument("--failed",default="b03")
    parser.add_argument("--wind",default="b03")
    args=parser.parse_args()
    audit(args.output,args.save,args.revert,args.failed,args.wind)
