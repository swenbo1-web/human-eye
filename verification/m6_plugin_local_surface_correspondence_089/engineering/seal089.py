"""Freeze ordinary 089 receipts while keeping correspondence and trial gates separate."""
from pathlib import Path

from PIL import Image

from fixture089 import BOOK, ROOT, STOCK, ensure, exact, pin, put, read
from ordinary089 import PAIR_INDEX


def review_slot(leaf, expected):
    header=read(leaf/"RESULT.json")
    native=read(leaf/"native/TERMINAL_OWNERSHIP.json")
    stdio=read(leaf/"stdio/CLOSED.json")
    ensure(header["status"]==expected and header["source_unchanged"] and
           native["process_reaped"] and native["exit_code"]==0 and not native["released_port"]["any_listener"] and
           stdio["exit_code"]==0 and stdio["reader_closed"] and not stdio["forced"],(leaf,header["status"]))
    return {"result":pin(leaf/"RESULT.json"),"owned_blender_closed":pin(leaf/"native/TERMINAL_OWNERSHIP.json"),
            "ordinary_stdio_closed":pin(leaf/"stdio/CLOSED.json"),"ordinary_wire":pin(leaf/"stdio/RX.jsonl")}


def metric(leaf,label):
    file=leaf/f"ORDINARY_{label.upper()}.json"
    receipt=read(file)
    data=receipt["value"]
    ims=receipt["images"]
    clock=leaf/"stdio"/f"{receipt['rpc_id']:03}_CLOCK.json"
    return {"ordinary":pin(file),"clock":pin(clock),"request_bytes":read(clock)["tx_bytes"],
            "response_wire_bytes":read(clock)["rx_bytes"],"text_bytes":receipt["text_utf8_bytes"],
            "elapsed_ns":receipt["wall_ns"],
            "actual_images_count":len(ims),"actual_png_bytes":sum(row["bytes"] for row in ims),
            "captured_geometry_work":data["regional_work"],"material_index_work":data.get("material_index_work")}


def material_images(leaf,trial):
    actual=read(leaf/"SAME_DRAFT_NEUTRAL_ORIGINALS.json")
    blocks={part["content_index"]:part for part in actual["images"]}
    used={row["role"]:row for row in actual["value"]["images"]}
    published={row["role"]:row for row in actual["value"]["originals_delivery"]["files"]}
    extra={}
    for role in ("target_angle_before","target_angle_preview"):
        content=blocks[used[role]["content_index"]]
        path=None
        if role in published:
            path=Path(published[role]["path"])
        else:
            backups=list((leaf/"delivery/.local_refine_views").rglob("target_angle.png"))
            exact=[node for node in backups if pin(node)["sha256"]==content["sha256"]]
            ensure(len(exact)==1,"Missing distinct actual angle PNG")
            path=exact[0]
        full=pin(path)
        ensure(full["sha256"]==content["sha256"] and full["bytes"]==content["bytes"],full)
        extra[role]=full
    for artifact in (*trial["images"].values(),*extra.values()):
        ensure(pin(artifact["path"])==artifact,"Restored trial image changed")
        with Image.open(artifact["path"]) as decoded:
            decoded.load()
            ensure(decoded.format=="PNG" and decoded.size==(1440,1440),artifact)
    ensure({item["sha256"] for item in blocks.values()} ==
           {item["sha256"] for item in (*trial["images"].values(),*extra.values())}, "Missing distinct true frame")
    return {"four_trial_originals":trial["images"],"other_distinct_actual_trial_angles":extra,
            "picture_and_role_receipt":pin(leaf/"SAME_DRAFT_NEUTRAL_ORIGINALS.json")}


def seal():
    raw=ROOT/"engineering"
    stock=ROOT/"product_089_ready/PRODUCT.json"
    ensure(read(stock)["product"]["commit"]=="4f43289e6c5f8857ce336810498f405643462ff3",stock)
    ensure(read(STOCK)["product"]["commit"]=="569f81357e1c92fd18b3001d179c3bf8389e43af",STOCK)
    cases=("same_index","reordered","retessellated","wind","plane")
    attempts={}
    timing={}
    for case in cases:
        groups={arm:raw/generation/(arm+"_"+case) for arm,generation in (("A","a01"),("B","b02"))}
        for arm,leaf in groups.items():
            attempts[arm+"_"+case]=review_slot(leaf,"passed")
            ensure(read(leaf/"RESULT.json")["product"]==pin(STOCK if arm=="A" else stock),leaf)
        timing[case]={arm:{label:metric(leaf,label)
                     for label in read(leaf/"RESULT.json")["ordinary"]} for arm,leaf in groups.items()}
        a,b=(read(groups[k]/"RESULT.json")["ordinary"] for k in ("A","B"))
        if case in ("reordered","retessellated"):
            ensure(all(a[label]["coverage"][role]["paired_same_material_location"]==0 and
                       b[label]["coverage"][role]["paired_same_material_location"]==81
                       for label in ("changed","normal") for role in ("target","reference")), case)
        else:
            ensure(all(a[label]["coverage"]==b[label]["coverage"] for label in a),case)
    earlier=raw/"r01/B_retessellated"
    legacy=raw/"r02/B_retessellated"
    control=raw/"n02/B_retessellated"
    holdout=raw/"h01/B_holdout"
    failed=read(earlier/"AUTHENTIC_REGISTERED_POINT_PREPARATION.json")["value"]
    ensure(failed["status"]=="rejected" and failed["failed_stage"]=="assess" and
           failed["reason"]=="native_continuous_fold_cap_unverified" and
           failed["moved_vertex_count"]==failed["writes"]==0 and failed["trial_attempts_remaining"]==1,
           failed)
    images=read(legacy/"RESULT.json")["trial_or_controls"]
    scores=images["score"]
    ensure(not scores["axial_gain_exceeds_repeatability"] and images["exact_original_restored"] and
           images["revert"]["current_state"]["trial_attempts_used"]==1 and not list((legacy/"delivery").rglob("lift-*.blend")),
           (legacy,scores))
    final_midpoints=read(holdout/"ACTUAL_128_MIDPOINT_CALLS.json")
    ensure(all(len(rows)==64 and all(row["status"]=="matched" for row in rows) for rows in final_midpoints.values()),
           "Frozen holdout coverage summary changed")
    put(ROOT/"ENGINEERING_FINAL.json",{"status":"completed_correspondence_and_controls_trial_gate_failed",
        "cycle_id":ROOT.name,"models_authorized_by_engineering":False,"products":{"baseline":pin(STOCK),"candidate":pin(stock)},
        "contract_casebook":pin(BOOK),"true_dev_gallery_index":pin(PAIR_INDEX),
        "actual_ordinary_matrix":attempts,"ordinary_case_timing_and_work":timing,
        "untuned_private_holdout_ordinary":{
            **review_slot(holdout,"passed"),"actual_128_requests":pin(holdout/"ACTUAL_128_MIDPOINT_CALLS.json"),
            "public_fixture":pin(ROOT/"holdout_public/h01/HOLDOUT_PAIR.json"),
            "product_marked_matched":{name:sum(item["status"]=="matched" for item in rows)
                                     for name,rows in final_midpoints.items()},
            "accuracy_authority":"independent scoring only"},
        "actual_scope_guards":{**review_slot(control,"passed"),
            "group_controls":pin(control/"CONTROLS_LEFT_NATIVE_BASE_EXACT.json"),
            "ambiguous_planar_public_equivalence":pin(ROOT/"gallery/dev_002/plane/PUBLIC_EQUIVALENCE.json")},
        "first_preparation_genuine_refusal":{**review_slot(earlier,"failed"),
            "selection_receipt":pin(earlier/"ACTUAL_TARGET_POINT.json"),
            "real_failed_assessment":pin(earlier/"AUTHENTIC_REGISTERED_POINT_PREPARATION.json"),
            "writes":0,"confirmed_trial":False,"original_method":"native continuous-stroke fold verification refused"},
        "sole_legacy_material_point_control":{
            **review_slot(legacy,"physics_or_effect_gate_failed"),
            "fixed_same_original_point":pin(ROOT/"engineering_inputs/LEGACY_FIXED_73260.json"),
            "active_draft":pin(legacy/"ACTUAL_MATCHED_MATERIAL_MODERATE_TRIAL.json"),
            "actual_native_original":pin(legacy/"ACTUAL_NATIVE_BEFORE.npz"),
            "actual_native_active":pin(legacy/"ACTUAL_NATIVE_PREVIEW.npz"),
            "actual_native_restored":pin(legacy/"ACTUAL_NATIVE_RESTORED.npz"),
            "actual_fixed_524_faces_score":pin(legacy/"ACTUAL_FIXED_524_FACE_SCORE.json"),
            "actual_physical_review":pin(legacy/"ACTUAL_REVIEW_CONTACT_ORIENTATION_AND_PROTECTION.json"),
            "actual_revert":pin(legacy/"ACTUAL_REVERT_AND_VERIFY.json"),
            "actual_readable_preview_originals":material_images(legacy,images),
            "axial_gain_mm":scores["axial_gain_mm"],"required_axial_gain_mm":.021,"new_editable_file":None},
        "not_run":{"save_and_independent_cold_open":"No trial met the pre-fixed axial improvement gate.",
                   "model_uses":0},
        "preserved_earlier_failures":{
            "dev_import":pin(ROOT/"gallery/dev_001/native_inputs/CLOSED.json"),
            "candidate_first_resident_import_failure":{case:review_slot(raw/"b01"/("B_"+case),"failed") for case in cases},
            "first_negative_assertion":review_slot(raw/"n01/B_retessellated","failed")}})
    print(ROOT/"ENGINEERING_FINAL.json")


if __name__=="__main__":
    seal()
