"""Independently join the actual ordinary App qualification exchanges to the saved proof."""
from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from PIL import Image

from section084 import ROOT,pin,read,save,wire


ROLES=("closeup_before","closeup_preview","portrait_before","portrait_preview")
KEYS=("q1_prepare_denied","signed_comparison","preparation","preview","decision_view","review","actual_save","ordinary_verification")


def exchanges(leaf,operations):
    index={}
    for line,packet,raw in wire.lines(leaf / "app_protocol/TX.jsonl"):
        params=packet.get("params") or {}
        args=params.get("arguments") or {}
        if packet.get("method")!="mcpServer/tool/call":
            continue
        candidates=[(key,value) for key,value in operations.items() if
                    args==value["request"] and params.get("threadId")==value["thread"]]
        if candidates:
            index[packet["id"]]=(line,sha256(raw).hexdigest(),candidates)
    matched={}
    for line,packet,raw in wire.lines(leaf / "app_protocol/RX.jsonl"):
        identity=packet.get("id")
        if identity not in index:
            continue
        tx,tx_hash,candidates=index[identity]
        found=[key for key,request in candidates if packet.get("result")==request["reply"]]
        if not found:
            continue
        if len(found)!=1 or found[0] in matched:
            raise ValueError(f"Ambiguous App response for {found}")
        matched[found[0]]={"rpc_id":identity,"tx_line":tx,"rx_line":line,"tx_sha256":tx_hash,"rx_sha256":sha256(raw).hexdigest()}
    if set(matched)!=set(operations):
        raise ValueError("One expected ordinary App exchange could not be joined")
    return matched


def operations(leaf):
    terminal=read(leaf / "RESULT.json")
    chain=terminal["actual_operator_chain"]
    selected={key:read(wire.checked(chain[key])) for key in KEYS}
    changes=[selected[key] for key in KEYS]
    if (terminal["count_actual_turns"]!=0 or len({item["thread"] for item in changes})!=1 or
        selected["q1_prepare_denied"]["phase"]!=1 or not selected["q1_prepare_denied"]["reply"]["isError"] or
        selected["q1_prepare_denied"]["before"]!=selected["q1_prepare_denied"]["after"] or
        any(item["phase"]!=2 or item["reply"]["isError"] for item in changes[1:]) or
        any(left["received_ns"]>=right["received_ns"] for left,right in zip(changes,changes[1:]))):
        raise ValueError("Ordinary App qualification phases or read-only denial could not be established")
    signed=selected["signed_comparison"]["body"]
    prepared=selected["preparation"]["body"]
    preview=selected["preview"]["body"]
    review=selected["review"]["body"]
    commit=selected["actual_save"]["body"]
    verified=selected["ordinary_verification"]["body"]
    picture=selected["decision_view"]
    scope=prepared["scope_ref"]
    preview_ref=preview["preview_ref"]
    geometry=preview["evaluated_geometry_sha256"]
    if not (signed["target"]["triangle"]==73260 and signed["writes"]==0 and prepared["writes"]==0 and prepared["moved_vertex_count"]==0
            and scope==preview["scope_ref"]==picture["body"]["scope_ref"] and picture["body"]["preview_ref"]==review["preview_ref"]==commit["preview_ref"]==preview_ref
            and picture["body"]["evaluated_geometry_sha256"]==commit["evaluated_geometry_sha256"]==geometry
            and review["checks"]["status"]=="pass" and verified["verified"] and verified["saved_file_unchanged"]
            and verified["save_reapplied"] is False):
        raise ValueError("Ordinary App output lost the signed point, preview, review or save identity")
    roles={item["role"]:item for item in picture["body"]["images"] if item["role"] in ROLES}
    if set(roles)!=set(ROLES):
        raise ValueError("App missing an actual inline review role")
    images=[]
    expected_bases={"before":picture["body"]["base_geometry_sha256"],"preview":geometry}
    for role,row in roles.items():
        part=picture["reply"]["content"][row["content_index"]]
        png=b64decode(part["data"],validate=True)
        digest=sha256(png).hexdigest()
        with Image.open(BytesIO(png)) as image:
            image.load()
            if image.format!="PNG" or image.size!=(1440,1440):
                raise ValueError("Actual appended review participant was not a full PNG")
        if not (digest==row["sha256"]==chain["four_actual_app_inline_images"][role]["sha256"] and len(png)==row["bytes"]
                and row["preview_ref"]==preview_ref and row["evaluated_geometry_sha256"]==expected_bases[row["state"]]):
            raise ValueError("Actual App PNG lost association with the signed native draft")
        images.append({"role":role,"sha256":digest,"bytes":len(png),"content_index":row["content_index"]})
    cold=verified["verification"]
    process=cold["process"]
    readback=read(wire.checked(chain["independent_actual_reopen"]["verification"]))
    if not (all(readback["checks"].values()) and process["pid"]==readback["pid"]!=commit["saved_host_pid"]
            and readback["evaluated_geometry_sha256"]==readback["restored_geometry_sha256"]==geometry
            and process["exit_code"]==0 and process["process_reaped"]):
        raise ValueError("Different real Blender process did not reopen this selected draft")
    counts=chain["total_actual_scene_requests"]
    if not 0<counts["combined"]==counts["ordinary_scene_business"]+counts["actual_nested_m4_business"]<=18:
        raise ValueError("Ordinary App qualification attempt exceeded or lost actual business")
    return {"terminal":pin(leaf / "RESULT.json"),"true_app_roles":images,"actual_app_rx":pin(leaf / "app_protocol/RX.jsonl"),
        "actual_app_tx":pin(leaf / "app_protocol/TX.jsonl"),"actual_app_join":exchanges(leaf,selected),
        "signed_source_actual_triangle":73260,"real_scope":scope,"real_preview_ref":preview_ref,"actual_evaluated_geometry_sha256":geometry,
        "real_file":pin(wire.checked(chain["independent_actual_reopen"]["saved"])),"actual_different_cold_pid":readback["pid"],
        "forbidden_q1_blender_write":False,"actual_q1_rejected_without_charging_scene":True,"real_q2_authorized_by_operator":True,"model_turns":0,"actual_counts":counts}


def main():
    args=ArgumentParser(description=__doc__)
    args.add_argument("--out",type=Path,required=True)
    output=args.parse_args().out
    gate=read(ROOT / "consumer/app_gate_001/SUMMARY.json")
    slots={slot:operations(wire.checked(path).parent) for slot,path in gate["slots"].items()}
    a,b=slots["artec_A"],slots["artec_B"]
    if a["actual_evaluated_geometry_sha256"]!=b["actual_evaluated_geometry_sha256"] or a["true_app_roles"]!=b["true_app_roles"]:
        raise ValueError("App qualification A and B did not use the same native draft in four roles")
    save(output,{"passed_operator_qualification":slots,"both_app_linear_sequences_have_identical_result_geometry_and_roles":True})


if __name__=="__main__":
    main()
