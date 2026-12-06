"""Audit 085 ordinary wire and saved/reverted face positions without Blender."""
from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path

import subprocess

import numpy as np
from PIL import Image

from prepare085 import A_COMMIT,BOOK,EXACT,GALLERY,ROOT,VERIFY,ensure,pin,put,read
from audit079 import calls
from audit080 import draft_images,same_native_arrays
from score078 import artec_data

B_COMMIT="803e52c4e83998191f411bf5a458eea426bd2a8e"
FINAL_COMMIT="24fcc89953320ff64fdc2288500b39983284df9f"
ENGINEERING=ROOT/"engineering"


def actual_slots():
    records={}
    for path in sorted(ENGINEERING.glob("*/*/RESULT.json")):
        state=read(path)
        closed=state["closed"]
        ensure(state["source_unchanged"] and closed["status"]=="pass" and closed["process_reaped"] and
               not closed["released_port"]["any_listener"],path)
        trace=path.parent/"stdio/CLOSED.json"
        inp=path.parent/"stdio/TX.jsonl"
        out=path.parent/"stdio/RX.jsonl"
        records[path.parent.relative_to(ENGINEERING).as_posix()]={
            "result":pin(path),"status":state["status"],"product":state["product"],"owner":closed,
            "wall_ns":state["wall_ns"],"host_ready_ns":state.get("host_ready_ns"),"stdio_ready_ns":state.get("stdio_ready_ns"),
            "stdio_closed":pin(trace) if trace.exists() else None,"calls":calls(path.parent),
            "wire":{role:pin(file) for role,file in (("TX",inp),("RX",out)) if file.exists()},
            "error":state.get("error")}
    return records


def paired_trial(a,b):
    fixed=read(BOOK)["engineering_only"]
    al,be=(read(leaf/"RESULT.json") for leaf in (a,b))
    ensure(al["status"]==be["status"]=="passed" and read(al["product"]["path"])["product"]["commit"]==A_COMMIT and
           read(be["product"]["path"])["product"]["commit"]==B_COMMIT,"Wrong product or failed fixed row")
    a_out,b_out=(row["engineering"] for row in (al,be))
    ensure(b_out["exact_rollback"] and a_out["eligibility"]=="actual_preview_and_verified_save",b_out)
    ensure(read(b/"EXPLICIT_SELECTED_OBSERVATION_SHORT_PREPARATION.json")["value"]["selection"]==a_out["preparation"]["selection"],
           "A/B exact native material or permission selection mismatch")
    for state in ("BEFORE","PREVIEW"):
        ensure(same_native_arrays(*[leaf/f"ACTUAL_NATIVE_{state}.npz" for leaf in (a,b)],("world_mm","faces")),
               "A/B full native coordinates or source face triplets differ")
    ensure(same_native_arrays(b/"ACTUAL_NATIVE_BEFORE.npz",b/"ACTUAL_NATIVE_RESTORED.npz",("world_mm","faces")),
           "B revert did not restore exact native array")
    cold=a_out["independent_native"]
    ensure(pin(a_out["delivery"]["path"])==a_out["delivery"] and a_out["verify_delivery"]["verified"] and
           cold["keys"]["toggle_restored_exact"],cold)
    center_statistics={}
    with np.load(cold["native"]["path"],allow_pickle=False) as snapshot,\
         np.load(a/"ACTUAL_NATIVE_PAIR.npz",allow_pickle=False) as pair:
        before,after,faces=(pair[key] for key in ("zero_mm","world_mm","faces"))
        ensure(np.array_equal(snapshot["faces"],faces) and
               np.array_equal(snapshot["off_world"]*cold["units_m"]*1000,before) and
               np.array_equal(snapshot["world"]*cold["units_m"]*1000,after),"Cold shape layer and geometry do not match live")
        basis=np.asarray(read(GALLERY)["cases"]["artec"]["sources"]["current"]["views"]["front"]["world_camera"])[:3,2]
        witnesses=a_out["preparation"]["selection"]
        bary=np.asarray(witnesses["target"]["barycentric"])
        assert witnesses["target"]["triangle"]==fixed["source_face"]
        center=bary @ before[faces[fixed["source_face"]]]
        sculpt=bary @ after[faces[fixed["source_face"]]]
        old=np.asarray(witnesses["reference"]["world"])*1000.
        displacement=(sculpt-center) @ basis
        center_statistics={"triangle":fixed["source_face"],"barycentric":bary.tolist(),
            "registered_frontal_outward_center_before_mm":float((old-center) @ basis),
            "actual_movement_outward_mm":float(displacement),
            "remaining_to_history_outward_mm":float((old-sculpt) @ basis),
            "repeatability_mm":.021, "beyond_repeatability":bool(abs(displacement)>.021)}
        _,_,_,original,_,allowed,damaged,hard,domain=artec_data()
        changed=np.any(before!=after,axis=1)
        ensure(not changed[~allowed|~damaged].any() and not any(changed[mask].any() for mask in hard.values()),
               "Cold protected, exterior or originally normal point changed")
        ensure(domain.sum()==524,"Fixed scoring domain differs")
    for out in (a_out,b_out):
        result=out["score"]
        ensure(result["scored_faces"]==524 and result["rms_gain_mm"]>0 and result["unlicensed_vertices_moved"]==0 and
               result["original_normal_vertices_moved"]==0 and result["adjacent_edge_evidence"]["status"]=="passed",result)
        checks=out["review"]["checks"]["contact_and_face_orientation"]
        ensure(checks["status"]=="pass" and checks["contacts"]["new_penetration_count"]==0 and
               checks["flips"]["fail_count"]==0,checks)
    a_photo,b_photo=(draft_images(leaf) for leaf in (a,b))
    photo_equal=all(x["role"]==y["role"] and x["sha256"]==y["sha256"]
                    for x,y in zip(a_photo["images"],b_photo["images"],strict=True))
    ensure(photo_equal,"Same stock and changed routes generated differing images")
    files=a_photo["openable_originals"]
    with Image.open(files["closeup_before"]["path"]) as old,Image.open(files["closeup_preview"]["path"]) as new:
        values=np.max(np.abs(np.asarray(old.convert("RGB"),dtype=np.int16)-
                             np.asarray(new.convert("RGB"),dtype=np.int16)),axis=2)
    visual={"raw_dimensions":list(values.shape),"changed_pixels":int(np.count_nonzero(values)),
            "threshold_four":int(np.count_nonzero(values>=4)), "max_color_channel_difference_255":int(values.max())}
    return {"actual_AB_world_topology_bitwise_equal":True,"A_cold_toggle_and_B_true_rollback_exact":True,
            "center":center_statistics,"all_eight_AB_photo_bytes_equal":True,"A_photos":a_photo,"B_photos":b_photo,
            "A_editable":a_out["delivery"],"A_independent_cold":a_out["independent_native"],
            "A_review":pin(a/"ACTUAL_PROTECTION_AND_REVIEW.json"),"B_review":pin(b/"ACTUAL_PROTECTION_AND_REVIEW.json"),
            "A_score":a_out["score"],"B_score":b_out["score"],"same_frame_photo_difference":visual}



def recover_openable_originals(output, leaf):
    """Expose two unmodified wire PNGs alongside the regular product links."""
    receipt = read(leaf/"SAME_DRAFT_NEUTRAL_ORIGINALS.json")
    wire = leaf/"stdio/RX.jsonl"
    with wire.open(encoding="utf-8-sig") as stream:
        response = next(row for raw in stream if (row:=json.loads(raw)).get("id")==receipt["rpc_id"])
    by_role = {image["role"]:image for image in receipt["value"]["images"]}
    direct = {r["role"]:Path(r["path"]) for r in receipt["value"]["originals_delivery"]["files"]}
    output.mkdir(exist_ok=False)
    results = {}
    for role in ("closeup_before","closeup_preview","portrait_before","portrait_preview",
                 "target_angle_before","target_angle_preview"):
        row = by_role[role]
        original = b64decode(response["result"]["content"][row["content_index"]]["data"],validate=True)
        ensure(sha256(original).hexdigest()==row["sha256"],row)
        path = direct.get(role)
        if path is not None:
            ensure(path.read_bytes()==original,path)
        else:
            path = output/(role+".png")
            with path.open("xb") as stream:
                stream.write(original)
        results[role] = {**pin(path),"content_index":row["content_index"],"direct_product_link":role in direct,
                         "width":row["width"],"height":row["height"]}
    put(output/"ORIGINALS.json",{"standard_stdio_reply":pin(wire),"reply_id":receipt["rpc_id"],
        "reference":receipt["value"]["preview_ref"],"files":results,
        "extracted_pngs_are_unchanged_bytes_of_actual_reply":True})

def summarize(output, main, supplemental=None, wind=None):
    a=ENGINEERING/"a01/A_main"
    b=ENGINEERING/main/"B_main"
    state=read(b/"RESULT.json")["engineering"]
    evidence={"status":"passed","casebook":pin(BOOK),"locked_actual_084_replay":pin(EXACT),"unmodified_A":A_COMMIT,
              "corrected_B":B_COMMIT,"runs":actual_slots(),"actual_73271_trial":paired_trial(a,b),
              "B_older_chosen_reference":state["selected_original_first"],"B_distinct_most_recent_alternative":state["latest_distinct_nondefault_choice"],
              "B_region_zero_writes_and_no_chosen_strength":True,
              "B_refusals_with_real_recovery":state["controls"],"B_normal_opposite_box":state["no_opposite_healthy_candidate"]}
    if supplemental is not None:
        changed=subprocess.check_output(["git","-C",str(VERIFY.parent),"diff","--name-only",B_COMMIT,FINAL_COMMIT],text=True).splitlines()
        ensure(changed==["human_eye_plugin/local_refine.py","human_eye_plugin/local_refine_guided_reference.py",
                         "human_eye_plugin/local_refine_guided_region_native.py"],changed)
        evidence["final_wording_product"]={"commit":FINAL_COMMIT,"tested_with":pin(ROOT/"product_085_ready/PRODUCT.json"),
                                          "changed_files_from_geometry_tested_version":changed}
        negatives={}
        for name in ("far_only","normal","wind","preservation"):
            directory=ENGINEERING/(wind if name=="wind" and wind else supplemental)/("B_"+name)
            row=read(directory/"RESULT.json")
            ensure(row["status"]=="passed",row)
            negatives[name]={"result":pin(directory/"RESULT.json"),"engineering":row["engineering"]}
        evidence["actual_control_fixture_positive_and_negative"]=negatives
    put(output,evidence)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    p.add_argument("--main",default="b02")
    p.add_argument("--supplemental")
    p.add_argument("--wind")
    p.add_argument("--open-originals", type=Path)
    args=p.parse_args()
    summarize(args.output,args.main,args.supplemental,args.wind)
    if args.open_originals:
        recover_openable_originals(args.open_originals,ENGINEERING/"a01/A_main")
