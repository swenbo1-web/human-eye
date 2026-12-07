"""Independently join the two actual zero-model Wind App qualification lanes."""
from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

from intake088 import ROOT, actual_calls, marked_frames, pin, read, require, save, wire
from engineering088 import verify_intent


def same_stock_and_client(leaf):
    host = read(leaf/"RESULT.json")
    require(host["status"]=="client_preflight_pass" and host["count_actual_turns"]==0 and not host["turns"] and
            host["native_before"]==host["native_after"], "App qualification issued a model turn or did not retain the exact base geometry")
    tx, rx = [leaf/"app_protocol"/(d+".jsonl") for d in ("TX","RX")]
    sent = list(wire.lines(tx))
    replies = {row["id"]:(offset,at,raw,row["result"]) for offset,at,raw,row in marked_frames(rx) if "id" in row and isinstance(row.get("result"),dict)}
    require(not any(row.get("method") in {"turn/start","turn/steer","thread/inject_items"} for _,row,_ in sent),
            "Qualification includes an actual user turn or engineered history")
    ordinary = actual_calls(leaf,"wind")
    proof = {}
    for item in leaf.glob("ORDINARY_*.json"):
        receipt = read(item)
        if not (isinstance(receipt,dict) and {"request","reply","body"}<=receipt.keys()):
            continue
        if receipt["request"].get("op")!="compare_reference":
            continue
        req = receipt["request"]
        before, = [(n,event,raw) for n,event,raw in sent if event.get("method")=="mcpServer/tool/call" and event["params"]["arguments"]==req]
        line, msg, raw_out = before
        offset, at, raw, replayed = replies[msg["id"]]
        require(replayed==receipt["reply"] and not replayed["isError"], "The ordinary product result did not actually arrive in the App")
        owner, = [call for call in ordinary if call["arguments"]==req and call["body"]==receipt["body"] and not call["is_error"]]
        images = [b64decode(row["data"],validate=True) for row in replayed["content"] if row["type"]=="image"]
        digests = [sha256(blob).hexdigest() for blob in images]
        require(digests==[image["sha256"] for image in owner["images"]], "Actual ordinary+App PNG CRC identity changed")
        intent = verify_intent(owner["body"]) if host["arm"]=="B" else None
        shape = owner["body"]["shape_evidence"]
        summary = {key:value for key,value in shape.items() if key!="shape_intent"}
        proof[item.stem] = {"app_tx_line":line,"app_tx_frame_sha256":sha256(raw_out).hexdigest(),
                            "app_rx_offset":offset,"app_rx_frame_sha256":sha256(raw).hexdigest(),"app_rx_ns":at,
                            "actual_reply_utf8_bytes":len(wire.text_block(replayed).encode("utf-8")),
                            "same_ordinary_pngs_and_App_blocks":digests,"ordinary_body_at_actual_App":pin(item),
                            "unchanged_shape_basis":summary,"product_structured_shape_at_actual_App":intent}
    return {"app_tx":pin(tx),"app_rx":pin(rx),"proof":proof,"model_turns":0,"actual_result":pin(leaf/"RESULT.json")}


def paired(a,b):
    stock, candidate = [same_stock_and_client(leaf) for leaf in (a,b)]
    require(set(stock["proof"])==set(candidate["proof"]) and stock["proof"], "App arm comparison has missing or unmatched quality gates")
    for key in stock["proof"]:
        before, after = stock["proof"][key], candidate["proof"][key]
        for field in ("same_ordinary_pngs_and_App_blocks","unchanged_shape_basis"):
            require(before[field]==after[field],f"Actual App arms differ at inherited output {key}/{field}")
        require(before["product_structured_shape_at_actual_App"] is None and after["product_structured_shape_at_actual_App"] is not None,
                "Changed response did not physically reach the App")
    return [stock,candidate]


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--main-a",type=Path,required=True)
    cli.add_argument("--main-b",type=Path,required=True)
    cli.add_argument("--full-a",type=Path,required=True)
    cli.add_argument("--full-b",type=Path,required=True)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    require(all(path.resolve().is_relative_to(ROOT.resolve()) for path in (args.main_a,args.main_b,args.full_a,args.full_b,args.out)),
            "Only current isolated qualification artifacts")
    with patch.object(wire,"ROOT",ROOT):
        save(args.out,{"same_087_axes":paired(args.main_a,args.main_b),"complete_profile_control":paired(args.full_a,args.full_b)})
