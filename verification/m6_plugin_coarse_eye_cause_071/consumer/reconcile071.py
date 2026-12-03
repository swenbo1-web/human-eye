"""Verify the Wind model's chosen JSON projection against the actual detail receipts."""
import json

from consumer071 import ROOT, need, pin, provider, put, read, stream


def collect(leaf):
    analyses, _ = provider(leaf)
    details = {(ref, job["request"]["candidate_index"]): job["result"]
               for ref, jobs in analyses.items() for job in jobs if job["request"].get("pictures") == "detail"}
    turn = read(leaf/"turn_1/TURN.json")
    posted = turn["posted_ns"]
    app = leaf/"app_protocol"
    clocks = {row["offset"]:row["at_ns"] for _,row in stream(app/"RX_TIMES.jsonl")}
    allowed = ("status", "observation_ref", "candidate", "detail", "images", "originals_delivery",
               "current_cause_limitation", "writes")
    results, scripts = [], []
    for offset, event in stream(app/"RX.jsonl"):
        item = (event.get("params") or {}).get("item") or {}
        if event.get("method") != "rawResponseItem/completed":
            continue
        if item.get("type") == "custom_tool_call" and "candidate_index" in str(item.get("input","")):
            scripts.append({"offset":offset, "call_id":item.get("call_id"), "posted_to_start_s":(clocks[offset]-posted)/1e9})
        if item.get("type") not in {"custom_tool_call_output","function_call_output"}:
            continue
        parts = item.get("output") or item.get("content") or []
        for part in parts if isinstance(parts,list) else ():
            try:
                data = json.loads(part.get("text","")) if isinstance(part,dict) else None
            except ValueError:
                continue
            if not isinstance(data,dict):
                continue
            key = data.get("observation_ref"), data.get("candidate_index")
            if key not in details:
                continue
            provider_body = details[key]
            expected = {name:provider_body[name] for name in allowed if name in provider_body}
            need(data == {"candidate_index":key[1],**expected},"Model-selected detail projection changed identity or payload")
            results.append({"offset":offset,"call_id":item.get("call_id"),"posted_to_input_s":(clocks[offset]-posted)/1e9,
                            "projection":data,"same_as_complete_diagnosis":False})
    need(len(scripts) == 1 and len(results) == 3 and {row["projection"]["candidate_index"] for row in results} == {1,2,3},
         "The model's reduced-data execution did not bind the three expected detail replies")
    return {"status":"verified_model_selected_projection","model_generated_grouped_script":scripts,
            "received_projections":results,"raw_app_protocol":pin(app/"RX.jsonl"),
            "same_numeric_measure_read_separately_in_overview":True,
            "note":"The model chose to retain image/link/identity fields from details and omit duplicated numerical fields."}


if __name__ == "__main__":
    paired = ROOT/"app_formal_001"
    put(paired/"WIND_PROJECTED_DETAIL_RECEIPT.json",collect(paired/"s03"))
