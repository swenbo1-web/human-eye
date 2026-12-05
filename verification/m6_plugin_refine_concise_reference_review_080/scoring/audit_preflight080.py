"""Verify direct App receipt equivalence for actual zero-model engineering calls."""
from argparse import ArgumentParser
import json
from pathlib import Path

from audit_app080 import legacy
from wire080 import ROOT, FIXED_WIRE_BUDGET, gallery, lines, pictures, pin, read, save, text_block


def inspect(leaf):
    status = read(leaf/"RESULT.json")
    protocol = leaf/"app_protocol"
    pngs = gallery(status["case"])
    exchanged = [(request,body,raw) for request,body,raw in legacy.old.native_calls(leaf)]
    wire_tx = {row["id"]:(index,row,payload) for index,row,payload in lines(protocol/"TX.jsonl")
               if row.get("method") == "mcpServer/tool/call"}
    retained = []
    for rx, row, wire in lines(protocol/"RX.jsonl"):
        if row.get("id") not in wire_tx:
            continue
        tx, outgoing, sent = wire_tx[row["id"]]
        args = outgoing["params"]
        response = row.get("result") or {}
        text = text_block(response)
        try:
            body = json.loads(text) if text is not None else {}
        except ValueError:
            body = {}
        pictures_by_id = pictures(args,body,response,pngs)
        native_agrees = [index for index, (request,_body,raw) in enumerate(exchanged,1)
                         if request["arguments"] == args["arguments"] and request["name"] == args["tool"]
                         and raw.get("content") == response.get("content") and bool(raw.get("isError")) == bool(response.get("isError"))]
        retained.append({"id":row["id"],"tx_line":tx,"rx_line":rx,"tx_utf8_bytes":len(sent),"rx_utf8_bytes":len(wire),
                         "proof_native_reply_indices":native_agrees,"request":args,"body":body,
                         "app_reply_text_bytes":len(text.encode("utf8")) if text else 0,"app_received_png":pictures_by_id,
                         "png_bytes":sum(png["bytes"] for png in pictures_by_id),
                         "is_error":bool(response.get("isError") or row.get("error"))})
    first = retained[0] if retained else None
    return {"slot":status["slot"],"status":status["status"],"slot_receipt":pin(leaf/"RESULT.json"),
            "model_turns":status["count_actual_turns"],"calls":retained,"direct_native_calls":len(exchanged),
            "actual_cold_first_body_under_limit":first["app_reply_text_bytes"] <= FIXED_WIRE_BUDGET[status["case"]]
               and bool(first["app_received_png"]) and not first["is_error"] if first else None}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("roots",nargs="+",type=Path)
    cli.add_argument("--out",type=Path,required=True)
    args = cli.parse_args()
    rows = [inspect(receipt.parent) for run in args.roots for receipt in sorted(run.glob("*/RESULT.json"))]
    save(args.out,{"zero_model_app_only":True,"slots":rows})
    print({"slots":len(rows),"direct_app_calls":sum(len(row["calls"]) for row in rows)})
