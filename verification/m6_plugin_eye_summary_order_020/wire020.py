"""Independent replay and actual App/worker byte checks for the 020 field order."""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from time import perf_counter_ns
import traceback

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent / "m6_plugin_eye_first_reply_019"
sys.path.insert(0, str(PREVIOUS / "replay"))
import formal_wire as prior
from archived import emit, identity, read, stamp, write

RAW = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-SUMMARY-ORDER-020")
HISTORY = RAW.parent / "M6-PLUGIN-EYE-FIRST-REPLY-019/runtime/formal_001/RESULT.json"
SERVER = "eye_observation"
TOOL = "observe_eye_region"
SUMMARY = "decision_evidence"
BASE_FIELDS = ("status", "intent", "sections", "limits", "reading", SUMMARY, "observation_snapshot")
PICTURE_FIELDS = ("image_delivery", "image_delivery_note")
BUILTIN = {"list_mcp_resources": "resources", "list_mcp_resource_templates": "resourceTemplates"}
OPAQUE = re.compile(r"eye-(?:state-)?[0-9a-f]+\Z")


def unique(pairs):
    result = dict(pairs)
    assert len(result) == len(pairs), "Repeated JSON keys cannot support a reversible order proof"
    return result


def as_object(raw):
    return json.loads(raw, object_pairs_hook=unique)


def text(chunks):
    assert chunks and chunks[0]["type"] == "text"
    assert set(chunks[0]) == {"type", "text"}
    return chunks[0]["text"].encode("utf8")


def replace_token(frame, previous, updated):
    """Replace only the proven embedded result string. All framing stays on its original bytes."""
    old, new = (emit(token.decode("utf8")) for token in (previous, updated))
    assert frame.count(old) == 1, "Embedded body token is not uniquely bound to the raw frame"
    after = frame.replace(old, new, 1)
    assert len(after) == len(frame)
    return after


def permutations(body):
    keys = set(body)
    scope = BASE_FIELDS if not set(PICTURE_FIELDS) & keys else BASE_FIELDS + PICTURE_FIELDS
    assert keys == set(scope), "An integrated response has unexpected fields"
    fronted = scope[:2] + (SUMMARY,) + tuple(key for key in scope[2:] if key != SUMMARY)
    return emit({key: body[key] for key in scope}), emit({key: body[key] for key in fronted})


def frame_evidence(actual, chunks, app_frame, relay_frame, expected_changed):
    reported = as_object(actual)
    code = reported["status"]
    assert emit(reported) == actual
    if code == "organized_observation":
        old, shifted = permutations(reported)
        assert old != shifted and len(old) == len(shifted)
        assert as_object(old) == as_object(shifted)
    else:
        assert SUMMARY not in reported
        old = shifted = actual
    assert actual == (shifted if expected_changed else old), "Observed App key order differs from frozen arm"
    for frame in (app_frame, relay_frame):
        revision = replace_token(frame, actual, old)
        assert replace_token(revision, old, actual) == frame
    virtual = replace_token(app_frame, actual, shifted)
    assert replace_token(virtual, shifted, actual) == app_frame
    img = prior.receive(chunks)
    return {"reply_status": code, "first_order_applied": expected_changed,
            "ordered_keys": list(reported), "canonical_prior_keys": list(as_object(old)),
            "body_sha256": sha256(actual).hexdigest(), "inverse_body_sha256": sha256(old).hexdigest(),
            "client_frame_sha256": sha256(app_frame).hexdigest(), "client_frame_bytes": len(app_frame),
            "client_inverse_frame_sha256": sha256(replace_token(app_frame, actual, old)).hexdigest(),
            "client_virtual_first_frame_sha256": sha256(virtual).hexdigest(),
            "relay_frame_sha256": sha256(relay_frame).hexdigest(), "relay_frame_bytes": len(relay_frame),
            "relay_inverse_frame_sha256": sha256(replace_token(relay_frame, actual, old)).hexdigest(),
            "summary_offset": actual.find(b'"decision_evidence"') if code == "organized_observation" else None,
            "prior_summary_offset": old.find(b'"decision_evidence"') if code == "organized_observation" else None,
            "png_sha256_ordered": [sha256(png).hexdigest() for png in img], "png_bytes": sum(map(len,img)),
            "response_text_bytes": len(actual), "whole_frame_inversions_exact": True}, reported


class AppArchive:
    def __init__(self, leaf):
        self.path = leaf / "app_protocol"
        self.raw = (self.path / "RX.jsonl").read_bytes()
        self.frames = prior.wire.app_frames(self.path)
        self.sent = [json.loads(row) for row in (self.path / "TX.jsonl").read_bytes().splitlines()]

    def raw_received(self, clock):
        offset, size = clock["offset"], clock["bytes"]
        return self.raw[offset:offset + size]


def relay_frame(leaf, row):
    marker = row["clock"]
    path = leaf / (row["server"] + "_wire") / str(marker["wrapper_pid"]) / "OUT.jsonl"
    original, = [block for block in path.read_bytes().splitlines(keepends=True)
                 if str(json.loads(block).get("id")) == marker["request_id"]]
    assert sha256(original).hexdigest() == row["relay_rx_sha256"]
    assert len(original) == row["relay_rx_bytes"]
    return original


class Sequence:
    def __init__(self, leaf, arm, pid, archive):
        self.leaf, self.arm, self.archive = leaf, arm, archive
        self.images = prior.Receiver("B", pid)
        self.integrated = 0

    def inspect(self, row, result, clock):
        provider = row["provider_reply"]
        own = provider["content"]
        actual = (result or {}).get("content")
        assert own == actual and row["server"] == SERVER and row["tool"] == TOOL
        assert text(actual) + b"\n" == (row["job"] / "PUBLIC_RESULT.json").read_bytes()
        assert result.get("isError", provider.get("isError")) == provider.get("isError")
        before = row["reply_body"]
        joined = before["status"] == "organized_observation" and not provider.get("isError")
        self.integrated += int(joined)
        moved = self.arm == "B" and joined and self.integrated == 1
        report, checked = frame_evidence(text(actual), actual, self.archive.raw_received(clock),
                                         relay_frame(self.leaf,row), moved)
        assert before == checked
        common = {**row, "config": {**row["config"],"variant":"B"}}
        receive = self.images.receive(common,actual,clock["at_ns"])
        assert receive["exact_app_blocks"]
        if not provider.get("isError"):
            assert receive["app_typed_png_count"] == len(report["png_sha256_ordered"])
            assert receive["app_typed_png_bytes"] == report["png_bytes"]
        return {**report,"at_ns":clock["at_ns"],"relay_sequence":row["clock"]["sequence"],
                "provider_order_byte_proven":True,"historical_019_native_and_png":receive,
                "first_successful_integrated":joined and self.integrated==1,
                "asset_receipt":stamp(row["job"] / "PUBLIC_RESULT.json"),"error":bool(provider.get("isError"))}, checked


def bound_sources(directory):
    prior.OBSERVE = directory
    prior.wire.HERE = directory


def replay():
    start = perf_counter_ns()
    bound_sources(PREVIOUS / "observe")
    sources = read(HISTORY)
    cases = []
    for row in (r for r in sources["slots"] if r["arm"] == "B"):
        leaf = identity(row["receipt"]).parent
        result = read(leaf / "RESULT.json")
        client = AppArchive(leaf)
        budget = read(identity(result["budget"]))
        packets = prior.wire.relay_receipts(leaf,budget)
        actor,_,_,_ = prior.wire.session_events(client.frames,result["opened"]["thread_id"])
        calls, orphan = prior.wire.match_app(actor, packets)
        assert not orphan
        sequence = Sequence(leaf,"A",result["gui_close"]["pid"],client)
        moved = False
        steps = []
        for call in sorted(calls,key=lambda q:(q["end"] or q["begin"])["at_ns"]):
            if call["server"] != SERVER or not call["end"]:
                continue
            record = call["upstream"]
            verdict,_ = sequence.inspect(record,call["result"],call["end"])
            if verdict["first_successful_integrated"]:
                assert verdict["client_virtual_first_frame_sha256"] != verdict["client_frame_sha256"]
                moved = True
            else:
                verdict["client_virtual_first_frame_sha256"] = verdict["client_frame_sha256"]
            steps.append(verdict)
        assert moved
        cases.append({"slot":row["id"],"actual_client":stamp(client.path / "RX.jsonl"),"replies":steps})
    all_replies = [r for case in cases for r in case["replies"]]
    counts = {"sessions":len(cases),"replies":len(all_replies),
              "moved":sum(q["first_successful_integrated"] for q in all_replies),
              "unchanged":sum(not q["first_successful_integrated"] for q in all_replies),
              "png_count":sum(len(r["png_sha256_ordered"]) for r in all_replies),
              "actual_decoded_png_bytes":sum(r["png_bytes"] for r in all_replies)}
    assert [counts[k] for k in ("sessions","replies","moved","unchanged","png_count")] == [12,52,12,40,36]
    return {"status":"pass","source_batch":stamp(HISTORY),"counts":counts,"slots":cases,
            "archived_fixed_source_only":True,"wall_ns":perf_counter_ns()-start,"model_turns":0}


def clean_owner(result):
    gui, app = result["gui_close"], result["app_close"]
    return (gui["process_reaped"] and gui["owned_copy_unchanged"] and gui["source_unchanged"]
            and gui["original_addon_unchanged"] and not gui["released_port"]["any_listener"]
            and gui["exit_code"]==0 and app["exit_code"]==0 and app["readers_joined"]
            and not app["pids"] and not app["forced"])


def qualify_cell(path, arm):
    result = read(path)
    leaf = path.parent
    app = AppArchive(leaf)
    budget = read(identity(result["budget"]))
    assert result["status"]=="pass" and clean_owner(result)
    assert result["observed_turn_submissions"]==0 and not any(q.get("method")=="turn/start" for q in app.sent)
    assert stamp(identity(result["owned_input"]))["sha256"]==stamp(identity(result["source"]))["sha256"]
    outgoing = [q for q in app.sent if q.get("method")=="mcpServer/tool/call"]
    inbound = {q["id"]: (c,q["result"]) for c,q in app.frames if "id" in q and "result" in q}
    records = prior.wire.relay_receipts(leaf,budget)
    assert len(outgoing)==len(result["calls"])==len(records)==budget["admitted"]==budget["forwarded"]==budget["returned"]
    assert not budget["budget_rejects"]
    engine = Sequence(leaf,arm,result["gui_close"]["pid"],app)
    verified = []
    for request, rp, record in zip(outgoing,result["calls"],records,strict=True):
        action = read(identity(rp))
        args=request["params"]["arguments"]
        clock, content = inbound[request["id"]]
        evidence=record["clock"]
        assert args==record["args"]==action["arguments"]
        assert record["server"]==request["params"]["server"]==action["server"]==SERVER
        assert record["tool"]==request["params"]["tool"]==action["tool"]==TOOL
        assert record["thread_id"]==request["params"]["threadId"]==result["opened"]["thread_id"]
        assert content==action["reply"] and record["config"]["variant"]==arm
        assert action["begin_ns"]<=evidence["wire_sent_ns"]<=evidence["wire_returned_ns"]<=clock["at_ns"]<=action["end_ns"]
        files,body=engine.inspect(record,content,clock)
        physical=None
        if files["historical_019_native_and_png"].get("native_acquisition"):
            nat=read(record["job"] / "NATIVE.json")
            physical={k:nat[k] for k in ("render_count","native_witnesses","camera","common_display","world_unit_to_m",
                                          "approved_reference_image_withheld_for_visibility")}
            physical["geometry_hashes"]=[a["geometry_sha256"] for a in nat["native_archives"]]
        verified.append({"args":args,"body":body,"verification":files,"physical":physical})
    return {"slot":leaf.name,"arm":arm,"client":stamp(app.path/"RX.jsonl"),"receipt":stamp(path),
            "real_catalog":result["opened"]["catalog"],"session":result["opened"]["thread_id"],"calls":verified,
            "slot_wall_ns":result["ended_ns"]-result["began_ns"],"native_and_app_clean":True}


def erase_session_ids(value, names):
    if isinstance(value,str) and OPAQUE.fullmatch(value):
        return names.setdefault(value,f"ref_{len(names)+1}")
    if isinstance(value,dict):
        return {key:erase_session_ids(part,names) for key,part in value.items()}
    if isinstance(value,list):
        return [erase_session_ids(part,names) for part in value]
    return value


def compare(c1,c2):
    def normalized(cell):
        names={}
        for call in cell["calls"]:
            args=erase_session_ids(call["args"],names)
            v=call["verification"]
            baseline={key:call["body"][key] for key in v["canonical_prior_keys"]}
            public=erase_session_ids(baseline,names)
            yield args, emit(public), v["png_sha256_ordered"], call["physical"]
    for a,b in zip(normalized(c1),normalized(c2),strict=True):
        assert a==b, "Independent actual arms differ beyond opaque reference IDs and first field ordering"


def qualification(batch):
    start=perf_counter_ns()
    bound_sources(HERE / "observe")
    index=read(batch)
    assert index["status"]=="captured" and index["model_turns"]==0
    rows={r["slot"]:qualify_cell(identity(r["receipt"]),r["arm"]) for r in index["slots"]}
    assert list(rows)==["q01","q02","q03","q04","q05"]
    assert [r["arm"] for r in rows.values()]==["A","B","B","A","B"]
    assert len({r["session"] for r in rows.values()})==5
    old=read(RAW.parent / "M6-PLUGIN-EYE-CAUSE-018/runtime/engineering_002/RESULT.json")
    known=read(identity(old["catalogs"]["B"]))
    assert all(read(identity(row["real_catalog"]))==known for row in rows.values()), "Actual tool catalog drifted"
    intended=["observation_unavailable","observation","organized_observation","organized_observation","snapshot_detail"]
    for key in ("q01","q02"):
        calls=rows[key]["calls"]
        assert [r["body"]["status"] for r in calls]==intended
        assert calls[0]["args"]=={"intent":"unregistered_purpose"} and calls[0]["verification"]["error"]
        assert calls[1]["args"]=={"evidence":"surface"}
        assert calls[2]["args"]==calls[3]["args"] and set(calls[2]["args"])=={"intent"}
        assert calls[4]["args"]["include_images"] is True
        assert calls[4]["verification"]["historical_019_native_and_png"]["explicit_reread_requested"]
        assert calls[4]["verification"]["png_sha256_ordered"], "Explicit reread did not actually deliver pixels"
    for key in ("q03","q04","q05"):
        calls=rows[key]["calls"]
        assert len(calls)==1 and calls[0]["body"]["status"]=="organized_observation"
        assert calls[0]["verification"]["png_sha256_ordered"]
    compare(rows["q01"],rows["q02"])
    compare(rows["q04"],rows["q05"])
    proof=[(r["slot"],n,c["verification"]["first_order_applied"])
           for r in rows.values() for n,c in enumerate(r["calls"],1)]
    assert [(key,n) for key,n,m in proof if m]==[("q02",3),("q03",1),("q05",1)]
    for row in rows.values():
        for call in row["calls"]:
            # Underlying measured business properties remain inspectable in the raw App receipt.
            del call["body"]
    return {"status":"pass","capture":stamp(batch),"slots":list(rows.values()),"calls":len(proof),
            "moved_calls":3,"untouched_calls":len(proof)-3,"exact_pairwise_native_and_png_arms":[["q01","q02"],["q04","q05"]],
            "actual_catalog_unchanged":True,"new_session_reset_verified":True,"real_model_turns":0,
            "wall_ns":perf_counter_ns()-start}


def host_empty(actor, turn, records):
    """Check the completed host items directly against actual App events, never relay them."""
    wanted=read(identity(turn["host_metadata"]))
    host=[q for q in actor if q["server"]=="codex" and q["tool"] in BUILTIN]
    valid=[]
    for item in host:
        if not item["end"] or not item["begin"] or item["status"]!="completed" or item["error"] is not None:
            continue
        payload=item["result"]
        chunks=payload["content"]
        if (item["args"] != {} or len(chunks)!=1 or chunks[0]["type"]!="text" or
                as_object(chunks[0]["text"]) != {BUILTIN[item["tool"]]: []}):
            continue
        assert "upstream" not in item and not any(r["server"]=="codex" for r in records)
        valid.append(item)
    assert wanted["completed_items"]==len(valid)
    confirmed={(r["item_id"],r["at_ns"]) for r in wanted["events"] if r["method"]=="item/completed"}
    assert confirmed=={(r["item_id"],r["end"]["at_ns"]) for r in valid}
    return {"actual_host_completed":len(valid),"types":dict(Counter(r["tool"] for r in valid)),
            "actual_host_started_uncompleted":sum(q["end"] is None for q in host),
            "forwarded_host_calls":0,"receipt":turn["host_metadata"]}


def formal_cell(path, arm):
    result=read(path)
    report={"receipt":stamp(path),"status":result["status"],"posts":result["observed_turn_submissions"],
            "closed_app_and_blender":clean_owner(result) if result.get("opened") else None,
            "full_wall_ns":result["ended_ns"]-result["began_ns"]}
    if not result.get("opened"):
        return report
    leaf=path.parent
    client=AppArchive(leaf)
    bid=read(identity(result["budget"]))
    records=prior.wire.relay_receipts(leaf,bid)
    thread=result["opened"]["thread_id"]
    rows,raw_turn,ack,notices=prior.wire.session_events(client.frames,thread)
    actor,orphans=prior.wire.match_app(rows,records)
    start=[q for q in client.sent if q.get("method")=="turn/start"]
    assert len(start)==result["observed_turn_submissions"]<=1
    assert not any(q.get("method")=="mcpServer/tool/call" for q in client.sent)
    engine=Sequence(leaf,arm,result["gui_close"]["pid"],client)
    business=[]
    # Validate image delivery and first-order state in provider wire sequence.
    exact_calls=sorted((r for r in actor if r.get("upstream") and r["end"]),
                       key=lambda r:r["upstream"]["clock"]["sequence"])
    for pair in exact_calls:
        stage=pair["upstream"]
        pair["exact_visible_content"]=(pair["result"] or {}).get("content")== (stage["provider_reply"] or {}).get("content")
        if pair["server"]==SERVER and stage.get("job") and pair["exact_visible_content"]:
            assert stage["config"]["variant"]==arm
            info,_=engine.inspect(stage,pair["result"],pair["end"])
            pair["eye"]=info
            pair["app_visible_common_sections"]=info["historical_019_native_and_png"].get("body_sections",[])
    for pair in actor:
        if pair["server"]=="codex" and pair["tool"] in BUILTIN:
            continue
        stage=pair.get("upstream",{})
        business.append({k:pair[k] for k in ("turn_id","item_id","tool","server","args","begin","end","status","error")})
        business[-1].update(eye=pair.get("eye"),exact_visible_content=pair.get("exact_visible_content",False),
                            relay_sequence=stage.get("clock",{}).get("sequence"),relay_response_bytes=stage.get("relay_rx_bytes",0))
    turns=[]
    for p, posted in zip(result["turns"],start,strict=True):
        turn=read(identity(p))
        assert posted["params"]==read(leaf/"turn_1/PROMPT.json") and posted["params"]["threadId"]==thread
        if turn.get("ack_ns"):
            assert ack[posted["id"]][0]["at_ns"]==turn["ack_ns"]
        group=[row for row in business if row["turn_id"]==turn["turn_id"]]
        host=host_empty([q for q in actor if q["turn_id"]==turn["turn_id"]],turn,records)
        timing,_=prior.wire.turn_account(turn,raw_turn[turn["turn_id"]],group,posted,None,result["ended_ns"])
        first=next((c["eye"] for c in group if c.get("eye") and c["eye"]["first_successful_integrated"]),None)
        turns.append({**timing,"host_metadata":host,"first_integrated_after_prompt_ns":None if first is None else first["at_ns"]-turn["posted_ns"],
                      "first_reordered_text_visible":bool(first and first["first_order_applied"]),
                      "integrated_not_observed_at_client":first is None})
    return {**report,"app_frames":stamp(client.path/"RX.jsonl"),"turns":turns,"calls":business,
            "orphans":[r["clock"]["sequence"] for r in orphans],
            "budget":{k:bid[k] for k in ("admitted","forwarded","returned","budget_rejects")},
            "native_process_costs":{"app":read(leaf/"APP_CPU.json") if (leaf/"APP_CPU.json").exists() else None,
                                    "blender":read(leaf/"native/GUI_CPU.json") if (leaf/"native/GUI_CPU.json").exists() else None},
            "unscoped_app_notices":notices}


def formal(batch):
    bound_sources(HERE / "observe")
    start=perf_counter_ns()
    rows=[]
    control=read(batch)
    for item in control["slots"]:
        attempts=[]
        for pin in item.get("attempts",[item["receipt"]] if item.get("receipt") else []):
            try:
                attempts.append(formal_cell(identity(pin),item["arm"]))
            except Exception:
                attempts.append({"status":"audit_exception","receipt":pin,"exception":traceback.format_exc()})
        rows.append({"id":item["id"],"arm":item["arm"],"case":item["case"],"runner_status":item["status"],"attempts":attempts})
    summary={}
    errors=sum(x["status"]=="audit_exception" for r in rows for x in r["attempts"])
    for arm in ("A","B"):
        attempts=[x for r in rows if r["arm"]==arm for x in r["attempts"]]
        calls=[c for a in attempts for c in a.get("calls",[])]
        turns=[t for a in attempts for t in a.get("turns",[])]
        actual=[c["eye"] for c in calls if c.get("eye")]
        native=[r["historical_019_native_and_png"] for r in actual]
        summary[arm]={"real_qualifying_integrated_seen":sum(not t["integrated_not_observed_at_client"] for t in turns),
                      "first_reordered_visible":sum(t["first_reordered_text_visible"] for t in turns),
                      "host_empty_metadata_completed":sum(t["host_metadata"]["actual_host_completed"] for t in turns),
                      "app_business_calls":len(calls),"exact_app_eye_replies":len(actual),
                      "pngs":sum(len(r["png_sha256_ordered"]) for r in actual),"png_bytes":sum(r["png_bytes"] for r in actual),
                      "eye_text_bytes":sum(r["response_text_bytes"] for r in actual),
                      "eye_frame_bytes":sum(r["client_frame_bytes"] for r in actual),
                      "native_captures":sum(bool(r.get("native_acquisition")) for r in native),
                      "native_renders":sum(r.get("native_render_count",0) for r in native),
                      "parameter_or_observation_errors":sum(r["error"] for r in actual),
                      "usage_unknown_turns":sum(t["usage"]["input_tokens"] is None for t in turns),
                      "usage":{k:sum(t["usage"].get(k) or 0 for t in turns) for k in
                               ("input_tokens","cached_input_tokens","uncached_input_tokens","output_tokens")},
                      "attempt_wall_total_ns":sum(a.get("full_wall_ns",0) for a in attempts)}
    return {"status":"partial" if errors else "pass","source_batch":stamp(batch),"slots":rows,"totals":summary,
            "audit_exceptions":errors,"formal_science_not_graded":True,"wall_ns":perf_counter_ns()-start}


def main():
    command=argparse.ArgumentParser(description=__doc__)
    command.add_argument("stage",choices=("archive","qualification","formal"))
    command.add_argument("--batch",type=Path)
    command.add_argument("--out",type=Path,required=True)
    args=command.parse_args()
    if args.stage=="archive":
        outcome=replay()
    else:
        if args.batch is None:
            command.error("--batch is required for a live transcript audit")
        outcome={"qualification":qualification,"formal":formal}[args.stage](args.batch)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    write(args.out,outcome)
    print(stamp(args.out))


if __name__=="__main__":
    main()
