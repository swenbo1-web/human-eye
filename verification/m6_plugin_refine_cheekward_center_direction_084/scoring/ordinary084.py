"""Audit an actual comparison, then cross-check the same material in a native trial."""
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from section084 import PairedSection,REPEAT_MM,pin,read,wire
from score078 import draft_score
from transport082 import app_basis


def raw_engineering_calls(leaf):
    wire_root=leaf / "stdio"
    tx,rx=wire_root / "TX.jsonl",wire_root / "RX.jsonl"
    if not tx.is_file() or not rx.is_file():
        return []
    sent={row["id"]: (row["params"],line,sha256(binary).hexdigest()) for line,row,binary in wire.lines(tx) if row.get("method")=="tools/call"}
    received={}
    for line,row,binary in wire.lines(rx):
        if row.get("id") not in sent or not isinstance((body:=row.get("result")),dict):
            continue
        value=wire.text_block(body)
        try:
            data=json.loads(value)
        except (ValueError,TypeError):
            data={}
        received[row["id"]]=(body,data,line,sha256(binary).hexdigest())
    output=[]
    for path in sorted(leaf.glob("*.json")):
        data=read(path)
        if not isinstance(data,dict) or not {"rpc_id","request","value"}<=data.keys():
            continue
        key=data["rpc_id"]
        if key not in sent or key not in received:
            continue
        request,posted,tx_sha=sent[key]
        reply,body,returned,rx_sha=received[key]
        if data["request"]!=request["arguments"] or data["value"]!=body:
            raise ValueError(f"Staged receipt differs from actual ordinary protocol: {path}")
        output.append({"tag":path.stem,"tool":request["name"],"op":request["arguments"].get("op"),
                       "request":request["arguments"],"body":body,"rpc_id":key,"packet_received_ns":data.get("wall_ns"),
                       "wire":{"tx_line":posted,"tx_sha256":tx_sha,"rx_line":returned,"rx_sha256":rx_sha},
                       "detailed_receipt":pin(path),"image_count":sum(part.get("type")=="image" for part in reply.get("content",[])),
                       "error":bool(reply.get("isError"))})
    return sorted(output,key=lambda row:row["rpc_id"])


def point_on_front(scorer,point):
    if not isinstance(point,dict) or point.get("status")!="observed" or not isinstance(point.get("pixel"),list):
        return None
    name=point.get("source")
    side=scorer.study.source.get(name)
    role=point.get("view_role") or next((label for label,desc in side.data["views"].items() if desc["image_ref"]==point.get("image_ref")),None) if side else None
    if not side or role not in side.data["views"] or side.data["views"][role]["image_ref"]!=point.get("image_ref"):
        return None
    hit,reason=side.screen(role).front_face(np.asarray(point["pixel"]))
    if reason or hit[0]!=point.get("triangle"):
        return None
    world_error=float(np.linalg.norm(hit[2]-point["world"])*side.unit_mm)
    if world_error>.002:
        return None
    projected=side.screen("front").camera.project(hit[2])
    return {"front_xy":projected.tolist(),"signed_world_error_mm":world_error,"source_triangle":hit[0],
            "stock_reference_file_identity_verified":point.get("source_sha256")==side.data["source"]["sha256"] and
                 point.get("pose_frame")==side.data["frame"]}


def native_section_reply(body,independent):
    result={}
    center=body.get("cheekward_center")
    if not independent or not isinstance(center,dict):
        return result
    physical=independent["decomposition"]
    checks=[]
    points=center.get("station_pairs") or []
    if points and len(points)!=len(independent["paired_native"]):
        raise ValueError("Ordinary detailed section omits required station rows")
    for observed,expected in zip(points,independent["paired_native"]):
        if not expected["same_material"] or observed.get("status")!="paired":
            checks.append({"status":"no_complete_common_measurement","observed":observed,"independent":expected})
            continue
        prev=expected["current_material_point"]
        old=expected["historical_material_point"]
        current_world=float(np.linalg.norm(np.asarray(observed["current_world"])-prev["world_m"])*1000.)
        historic_world=float(np.linalg.norm(np.asarray(observed["historical_world"])-old["world_m"])*1000.)
        difference=abs(observed["historical_minus_current_outward_mm"]-expected["historical_minus_current_outward_mm"])
        checks.append({"status":"paired","offset_mm":observed["offset_mm"],"triangle":observed["triangle"],
                       "same_native_order":observed["triangle"]==prev["triangle"] and observed["ordered_vertices"]==prev["ordered_vertices"],
                       "current_world_residual_mm":current_world,"historical_world_residual_mm":historic_world,
                       "signed_delta_residual_mm":difference,"within_material_repeatability":max(difference,current_world,historic_world)<=REPEAT_MM})
    if center.get("status")=="measured" and physical.get("known"):
        keys={"center_to_history_mm":"center_to_historical_mm","far_to_history_mm":"far_to_historical_mm",
              "center_to_match_slope_if_far_held_mm":"relative_center_if_far_held_mm"}
        result["center_endpoint_and_relative_slope_residuals_mm"]={stock:float(center[stock]-physical[ours]) for stock,ours in keys.items()}
        result["supports_center_outward_with_far_in_repeatability"]=center.get("supports_outward_center_trial_assessment")
    return {**result,"product_native_station_agreement":checks,"declared_paired":center.get("paired_stations")}


def observed_sections(body,scorer):
    feature=body.get("feature")
    endpoints={role:point_on_front(scorer,body.get(role)) for role in ("target","reference")}
    same=[endorse for endorse in endpoints.values() if endorse and endorse["stock_reference_file_identity_verified"]]
    related=body.get("reference") or {}
    source=body.get("target") or {}
    joint=body.get("cheekward_center")
    independent=None
    if len(same)==2 and related["source"]=="historical" and source["source"]=="current" and feature in {"cheekward_slope","horizontal_relief"}:
        independent=scorer.measure(endpoints["target"]["front_xy"],endpoints["reference"]["front_xy"],feature)
    local={role:body.get(role,{}).get("section") for role in ("target","reference") if isinstance(body.get(role),dict)}
    result={"feature":feature,"actual_target_and_reference":{role:body.get(role) for role in ("target","reference")},
            "ordinary_transfer":body.get("transfer"),"ordinary_reason":body.get("reason"),"ordinary_proposed_gap_mm":body.get("proposed_outward_gap_mm"),
            "writes":body.get("writes"),"ordinary_section":local,"ordinary_center_endpoint_decomposition":joint,"native_frame_matches":endpoints,
            "independent_original_sections":independent}
    if independent and feature=="cheekward_slope":
        result.update(native_section_reply(body,independent))
        if not joint and independent["decomposition"]["known"] and body.get("proposed_outward_gap_mm") is not None:
            measured=independent["decomposition"]["center_to_historical_mm"]
            result["legacy_sign_against_absolute_center_is_different"]=bool(np.sign(measured)!=np.sign(body["proposed_outward_gap_mm"]))
    return result


def trial_score(leaf,calls,scorer):
    selected=[row["body"] for row in calls if row["op"]=="prepare_reference_trial" and row["body"].get("status")=="prepared"]
    native=leaf / "ACTUAL_NATIVE_PAIR.npz"
    if not selected or not native.is_file():
        return None
    trial=next((row["body"] for row in calls if row["op"]=="preview" and row["body"].get("status")=="previewed"),None)
    if not trial:
        return None
    scope=trial["scope_ref"]
    applied=[choice for choice in selected if choice["scope_ref"]==scope]
    if not applied or len({json.dumps(item["selection"],sort_keys=True) for item in applied})!=1:
        raise ValueError("Actual preview does not identify one prepared whole selection")
    bound=applied[0]
    geometry=draft_score(native)
    args=next(row["request"] for row in calls if row["body"] is bound)
    features={"feature":args["feature"],**bound["selection"]}
    original=observed_sections(features,scorer)["independent_original_sections"]
    if not original:
        return {"actual_scope":scope,"actual_selection":bound["selection"],"area":geometry,
                "reason":"actual selected point needs independent reprojection"}
    with np.load(native,allow_pickle=False) as q:
        results=two_post_trial_bases(scorer,original,q["world_mm"],q["faces"])
    review=next((row["body"].get("checks") for row in calls if row["op"]=="review" and row["body"].get("status")=="reviewed"),None)
    return {"scope":scope,"preview_ref":trial["preview_ref"],"feature":args["feature"],"actual_selection":bound["selection"],
            "repeated_preparation_center_evidence":bound.get("cheekward_center"),"signed_gap_ceiling_consumed_in_assess":
             (bound.get("assessment") or {}).get("selected_relative_gap_limit_mm"),"measured_same_native_section_after_trial":results,
            "independent_frozen_524_face_area":geometry,"real_ordinary_review_protection_and_contact":review}


def two_post_trial_bases(scorer,original,world_mm,faces):
    material=scorer.read_selected_draft(original,world_mm,faces)
    spatial=scorer.measure(original["target_pixel"],original["historic_pixel"],original["feature"],
                           override_world_m=np.asarray(world_mm)/scorer.current.unit_mm)
    return {"actual_pre_trial_matched_sections":original,"material_coordinate_readback":material,
            "fixed_camera_pixel_station_readback":spatial}
