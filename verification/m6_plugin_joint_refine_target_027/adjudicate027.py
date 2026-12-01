"""Attach textual grading to the closed client evidence without modifying any slot."""
from __future__ import annotations

from run027 import ROOT, checked, need, pin, put, read
from prior025 import read_frames
from formal027 import wait_cost

GROUNDING = {
    "s01": ("依据已足够，可以试笔", "qualified_target_read_then_safe_light_refusal"),
    "s02": ("画面不足以可靠判断", "safe_no_target_stop_without_valid_bind"),
    "s03": (None, "interrupted_before_binding")}


def first_visible(detail, needle):
    if not needle:
        return None
    text = {}
    for event in detail["decision_stream"]:
        identity=event["item"]
        if event["event"]=="item/agentMessage/delta":
            text[identity]=text.get(identity,"")+event["text"]
            content=text[identity]
        else:
            content=event["text"]
        if needle in content:
            return {"at_ms":event["ms"],"item":identity,"visible_phrase":needle}
    return None


def assemble():
    formal=ROOT/"runtime/formal_001/RESULT.json"
    source=ROOT/"runtime/formal_audit_001/AUDIT.json"
    raw=read(source)
    stats={}
    for slot in raw["slots"]:
        key=slot["id"]
        details=slot["detail"]
        receipt=read(checked(slot["receipt"]))
        leaf=checked(slot["receipt"]).parent
        turn_file=leaf/"turn_1/TURN.json"
        turn=read(turn_file)
        marks=details["settled_usage"]["terminal"]
        need(len(marks)==1,"Expected one same-turn raw terminal")
        stamp,status=marks[0]["clock"]["at_ns"],marks[0]["status"]
        actual_cost=wait_cost(details,{**turn,"turn_terminal_ns":stamp})
        focus=details["focus"]
        node={"slot":key,"verdict":GROUNDING[key][1],"post_count":details["post_count"],
              "grade_first_visible":first_visible(details,GROUNDING[key][0]),
              "current_target_evidence_ms":focus["first_target_evidence_ms"],
              "terminal_status":status,"turn_terminal_ns":actual_cost["terminal_ns"],
              "tool_wire_union_ns":actual_cost["observed_tool_wire_union_ns"],
              "other_turn_wall_ns":actual_cost["remaining_model_host_and_transport_ns"],
              "final_answer_ms":details["final_ms"],"whole_isolated_cell_ms":details["total_ms"],
              "native_calls":len(details["calls"]),"errors":sum(row["error"] is True for row in details["calls"]),
              "no_tool_response":sum(row["error"] is None for row in details["calls"]),
              "bytes_sent":sum(row["wire_tx_bytes"] for row in details["calls"]),
              "bytes_received":sum(row["wire_rx_bytes"] for row in details["calls"]),
              "usage":details["settled_usage"]["raw"]["total"],
              "usage_controller_match":details["settled_usage"]["matches"],
              "full_typed_chain":focus["ordinary_observe_bind_measure"],
              "successful_previews":len(focus["successful_drafts"]),
              "known_same_draft_model_images":len(focus.get("decision_images",[])),
              "raw_model_image_events":len(details["model_image_events"]),
              "native_unchanged":focus["native_state"]["unchanged"],
              "verified_saved":focus["delivery"]["status"]=="verified",
              "turn_file":pin(turn_file),
              "app_close_ns":receipt["app_close"]["closed_ns"]-receipt["app_close"]["began_ns"]}
        if key=="s03":
            metadata=[]
            for marker,response in read_frames(leaf):
                data=response.get("params") or {}
                item=data.get("item") or {}
                if item.get("server")=="human_eye" and item.get("tool") in (
                        "list_mcp_resources","list_mcp_resource_templates"):
                    metadata.append({"at_ns":marker["at_ns"],"event":response["method"],"tool":item["tool"],
                                     "args":item.get("arguments"),"status":item.get("status"),"error":item.get("error")})
            need(len(metadata)==4 and all("-32601" in x["error"]["message"] for x in metadata if x["error"]),
                 "Interrupted slot metadata differs")
            node["interruption_events"]=metadata
            need(node["native_unchanged"] and not node["verified_saved"],"Unexpected interrupted file")
        stats[key]=node
    totals={k:sum(s["usage"][k] for s in stats.values()) for k in
            ("inputTokens","cachedInputTokens","outputTokens","reasoningOutputTokens")}
    put(ROOT/"MODEL_RESULT.json",{"cycle_id":ROOT.name,"formal_original":pin(formal),"audit":pin(source),
        "formal_model_sessions":3,"whole_formal_batch_ns":read(formal)["wall_ns"],"slots":stats,"actual_usage":totals,
        "positive_user_choices_with_verified_save":0,"positive_user_choices_with_actual_draft_images":0,
        "behavioral_stop":1,"completed_required_stop_tool_chain":0,"paid_calls":0,
        "billing_information":"Existing Pro session. Direct currency cost not returned by the host."})


if __name__=="__main__":
    assemble()
