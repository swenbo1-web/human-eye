"""Verify the actual zero-inference App handoff and explicit ordinary selection."""
from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch

from audit_app087 import ROLES, ROOT, actual_calls, book, pin, read, save, wire


def check(leaf):
    result=read(leaf/"RESULT.json")
    if result["status"]!="client_preflight_pass" or result["turns"] or result["count_actual_turns"]:
        raise ValueError("Expected independently opened ordinary App with zero model turns")
    txfile=leaf/"app_protocol/TX.jsonl"
    rxfile=leaf/"app_protocol/RX.jsonl"
    tx=list(wire.lines(txfile))
    rx={row["id"]:(line,row,raw) for line,row,raw in wire.lines(rxfile) if "id" in row and "result" in row}
    setup=read(wire.checked(result["prepared_handoff"]))
    bundle=read(wire.checked(setup["handoff_parts"]))
    received=read(wire.checked(result["preflight"]["genuine_app_receiver"]))
    injection,=[row for _,row,_ in tx if row.get("method")=="thread/inject_items"]
    message,=injection["params"]["items"]
    if injection["params"]["threadId"]!=result["opened"]["thread_id"] or any(row.get("method") in {"turn/start","turn/steer"} for _,row,_ in tx):
        raise ValueError("Wrong App recipient or a disallowed model turn")
    if message["role"]!="user" or message["content"][0]["text"]!=bundle["parts"][0]["text"] or rx[injection["id"]][1]["result"]!=received["ordinary_recipient_ack"]:
        raise ValueError("App did not acknowledge the actual engineering evidence")
    evidence=json.loads(message["content"][0]["text"])
    images={}
    for role,part in zip(ROLES,message["content"][1:],strict=True):
        mime,encoded=part["image_url"].split(",",1)
        raw=b64decode(encoded,validate=True)
        ordinary=bundle["originals"][role]["ordinary_published"]
        attached=bundle["originals"][role]["attached"]
        if part["type"]!="input_image" or mime!="data:image/png;base64" or wire.checked(ordinary).read_bytes()!=raw or wire.checked(attached).read_bytes()!=raw:
            raise ValueError("App not given the exact originally published PNGs in order")
        images[role]={"sha256":sha256(raw).hexdigest(),"bytes":len(raw),"file":ordinary}
    actual=actual_calls(leaf,"artec")
    photos=read(wire.checked(setup["ordinary_view"]))
    wrong=read(wire.checked(setup["ordinary_rejection"]))
    corrected=read(wire.checked(result["preflight"]["actual_corrected_receipt"]))
    for row in (photos,wrong,corrected):
        request,=[candidate for _,candidate,_ in tx if candidate.get("method")=="mcpServer/tool/call" and candidate["params"]["arguments"]==row["request"]]
        if (rx[request["id"]][1]["result"]!=row["reply"] or
                len([candidate for candidate in actual if candidate["body"]==row["body"] and candidate["arguments"]==row["request"] and candidate["is_error"]==row["reply"]["isError"]])!=1):
            raise ValueError("Could not join the actual connector response to the exact App tool response")
    draft=photos["body"]["reviewed_draft"]
    guided=wrong["body"].get("decision_argument_recovery")
    concrete=draft["choices"]["retain_and_verify"]
    if (evidence["rejection"]!=wrong["reply"] or evidence["attempted_request"]["arguments"]!=wrong["request"] or
            evidence["issued_actions"]!=draft["choices"] or evidence["originals"]!=draft["pictures"] or
            evidence["preview_ref"]!=draft["preview_ref"] or corrected["request"]!=concrete["arguments"] or corrected["body"]["status"]!="verified"):
        raise ValueError("Handoff evidence or explicitly executed choice differs from the actual draft")
    catalog=leaf/"VISIBLE_CATALOG.json"
    properties=read(catalog)["human_eye"]["human_eye_local_refine"]["inputSchema"]["properties"]
    if result["arm"]=="B":
        if "commit" not in properties["delivery"].get("description","") or not guided or guided["next_request"]!=concrete or guided["native_read_requests"]!=1:
            raise ValueError("B did not expose both the actual App field scope and emitted action")
    elif guided is not None or properties["delivery"].get("description") is not None:
        raise ValueError("A App unexpectedly displays the B correction")
    frozen,_=book()
    fixed=next(row for row in frozen["historical_requests_engineering_only"].values() if row["previous_face"]==setup["physical_source_triangle"])
    if {role:row["sha256"] for role,row in images.items()}!=fixed["required_originals"]:
        raise ValueError("Engineering recipient actually received images from another draft or camera")
    return {"slot":result["slot"],"face":setup["physical_source_triangle"],"actual_native_images_in_zero_model_recipient":images,
            "actual_app_transport":{"tx":pin(txfile),"rx":pin(rxfile),"recipient_message_id":injection["id"],"ack_rx_line":rx[injection["id"]][0]},
            "ordinary_app_visible_delivery_field":properties["delivery"],"guide":guided,"actual_explicit_selection":corrected["request"],
            "claimed_and_verified_file":result["preflight"]["verified"],"operator_only_count":setup["actual_total_operator_setup"],
            "timings":{"operator_setup_ns":setup["setup_elapsed_ns"],"operator_handoff_ns":setup["operator_handoff_elapsed_ns"],
                       "error_ns":setup["rejection_ordinary_roundtrip_ns"],"controlled_recipient_ns":received["wall_ns"],
                       "corrected_request_ns":result["preflight"]["actual_corrected_roundtrip_ns"]},"actual_model_turns":0}


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--slots",nargs="+",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    if not all(path.resolve(strict=True).is_relative_to(ROOT.resolve()) for path in (*args.slots,args.out.parent)):
        parser.error("The relevant real App tests must remain inside the isolated batch")
    with patch.object(wire,"ROOT",ROOT):
        save(args.out,{"zero_model_ordinary_app_qualification":[check(path) for path in args.slots]})
