"""019 wire, actual App receipt, source PNG and purpose-switch audit without answer grading."""
from __future__ import annotations

import argparse
from base64 import b64decode
from collections import Counter, defaultdict
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from io import BytesIO
import json
from pathlib import Path
import sys
from time import perf_counter_ns
import traceback

from PIL import Image, ImageStat

HERE=Path(__file__).resolve().parent
OBSERVE=HERE.parent/"observe"
PRIOR=HERE.parents[1]/"m6_plugin_eye_cause_018"/"observe"
sys.path[:0]=[str(HERE),str(PRIOR)]
from archived import archived_frame_roles, business_sections, identity, read, stamp, write

loader=spec_from_file_location("audited_018_wire_reader_for_019",PRIOR/"audit_formal_wire.py")
wire=module_from_spec(loader)
loader.loader.exec_module(wire)
wire.HERE=OBSERVE

RUNTIME=Path("D:/HumanEye/runs/M6-PLUGIN-EYE-FIRST-REPLY-019/runtime")
REQUIRED_LIGHT_ROLES=(("current","current"),("current","reference"))


def png(raw):
    assert raw.startswith(b"\x89PNG\r\n\x1a\n")
    return sha256(raw).hexdigest()


def receive(chunks):
    images=[]
    for picture in chunks:
        if picture["type"]=="image":
            assert picture["mimeType"]=="image/png"
            images.append(b64decode(picture["data"],validate=True))
    return images


def content(result):
    return (result or {}).get("content") or []


def native_snapshot(job,clock,pid,config):
    current=Path(config["input_blend"]).resolve(strict=True)
    approved=Path(config["reference_blend"]).resolve(strict=True)
    req=read(job/"COMMAND.json")
    assert Path(req["input_blend"]).resolve(strict=True)==current and Path(req["reference_blend"]).resolve(strict=True)==approved
    assert req["registration"]==config["registration"] and req["blender_pid"]==pid
    native=read(job/"NATIVE.json")
    state=read(job/"STATE_019.json")
    assert native["pid"]==pid and native["read_case_owned"] and native["current_scene_restored"]
    assert native["camera"]==config["registration"]["camera"]
    assert state["native_capture_count"]==2 and len(bytes.fromhex(state["key"]))==32
    raw_tx,raw_rx=[(job/k).read_bytes() for k in ("NATIVE_TX.bin","NATIVE_RX.bin")]
    timing=read(job/"NATIVE_CLOCK.json")
    assert timing["request_bytes"]==len(raw_tx) and timing["reply_bytes"]==len(raw_rx)
    tx,rx=json.loads(raw_tx),json.loads(raw_rx)
    assert tx["type"]=="execute_code" and repr(str(OBSERVE/"native.py")) in tx["params"]["code"]
    assert repr(str(job/"COMMAND.json")) in tx["params"]["code"]
    assert rx["status"]=="success" and rx["result"]["executed"]
    assert clock["wire_sent_ns"]<=timing["begin_ns"]<=timing["end_ns"]<=clock["wire_returned_ns"]
    assert native["render_count"]==len(native["frames"])
    if native["approved_reference_image_withheld_for_visibility"]:
        assert not any(entry["geometry"]=="reference" for entry in native["frames"].values())
    return native,state,{"current":stamp(current),"reference":stamp(approved)}


def photos(origin,roles,camera):
    native=origin["raw_native"]
    if not roles:
        return []
    result=[]
    for row in roles:
        name=f'{row["geometry"]}_{row["lighting"]}'
        item=native["frames"][name]
        assert item["geometry"]==row["geometry"] and item["lighting"]==row["lighting"]
        raw=origin["path"]/item["file"]
        file=origin["path"]/f"CROP_{name.upper()}.png"
        data=file.read_bytes()
        window=row["crop_xyxy"]
        with Image.open(file) as actual,Image.open(raw) as full:
            assert list(full.size)==camera["resolution"] and actual.format=="PNG" and actual.mode=="RGB" and not actual.info
            visual=full.convert("RGB").crop(tuple(window))
            assert visual.size==actual.size and visual.tobytes()==actual.tobytes()
            rgb=sha256(actual.tobytes()).hexdigest()
        result.append({**row,"source_full":stamp(raw),"source_crop":stamp(file),
                       "sha256":png(data),"rgb_sha256":rgb,"bytes":len(data),"raw":data})
    return result


class Receiver:
    def __init__(self,variant,pid):
        self.variant=variant
        self.pid=pid
        self.refs={}
        self.active_key=None
        self.active_public=None
        self.public_ids=set()
        self.received=defaultdict(dict)
        self.history=[]

    def receive(self,record,actual,actor_ns):
        job=record["job"]
        config=record["config"]
        body=record["reply_body"]
        args=record["args"]
        assert config["variant"]==self.variant and config["blender_pid"]==self.pid
        provider=content(record["provider_reply"])
        exact=actual==provider
        assert provider[0]["type"]=="text"
        assert json.loads(provider[0]["text"])==body
        if record["provider_reply"].get("isError"):
            assert body["status"]=="observation_unavailable" and len(provider)==1
            assert not (job/"STATE_019.json").exists()
            return {"status":"error_returned","exact_app_blocks":exact,"error":stamp(job/"ERROR.json"),
                    "visible_reason":body.get("reason") if exact else None,"roles":[]}
        assert body["status"] in ("organized_observation","observation","snapshot_detail")
        detail=body["status"]=="snapshot_detail"
        measured=read(job/"MEASURED_PROCESSING.json")
        if detail:
            ref=body["evidence_ref"]
            assert args["evidence_ref"]==measured["reused"]==ref and not measured["new_capture"]
            assert measured["native_render_count"]==0 and not any((job/f).exists() for f in ("NATIVE_TX.bin","STATE_019.json"))
            origin=self.refs[ref]
            raw_state=origin["raw_state"]
        else:
            assert measured["new_capture"] and "evidence_ref" not in args
            native,state,assets=native_snapshot(job,record["clock"],self.pid,config)
            assert measured["native_render_count"]==native["render_count"]
            origin={"raw_native":native,"raw_state":state["key"],"state_proof":state,"assets":assets,
                    "path":job,"native_camera":native["camera"]}
            raw_state=state["key"]
        baseline=photos(origin,archived_frame_roles(body),origin["native_camera"])
        allowed=args.get("include_images",not detail)
        expected_photos=baseline if allowed else []
        visible=receive(actual)
        orig=receive(provider)
        if self.variant=="B":
            meta=read(job/"PRESENTATION_019.json")
            observed=body["observation_snapshot"]
            assert meta["snapshot"]==observed and meta["actual_image_count"]==len(orig)
            assert meta["native_state_key"]==(None if detail else raw_state)
            assert meta["baseline_image_count"]==len(expected_photos)
            assert observed["camera"]==origin["native_camera"]
            assert observed["scope"]==("archived_reference_snapshot" if detail else "fresh_observation")
            public=observed["id"]
            if detail:
                assert public==origin["public_snapshot"]
            elif raw_state!=self.active_key:
                assert public not in self.public_ids
                self.public_ids.add(public)
                self.active_key,self.active_public=raw_state,public
            else:
                assert public==self.active_public
            mapping=body.get("image_delivery",[])
            assert len(mapping)==len(expected_photos)
        else:
            assert "decision_evidence" not in body and "observation_snapshot" not in body and "image_delivery" not in body
            assert not (job/"PRESENTATION_019.json").exists()
            meta=None
            public="native-"+raw_state
            if not detail:
                self.active_key=raw_state
            mapping=[{"delivery":"attached","attachment_index":i} for i in range(len(expected_photos))]
        # Compare real attached bytes and note which roles the App actually received.
        transfer=[]
        used=set()
        sent=self.received[public]
        in_reply={}
        snapshot_before=set(sent)
        for image,mark in zip(expected_photos,mapping,strict=True):
            if self.variant=="B":
                assert mark["evidence_ref"]==image["evidence_ref"]
                assert mark["surface"]==image["geometry"] and mark["lighting"]==image["lighting"]
                assert mark["crop_xyxy"]==image["crop_xyxy"] and mark["png_bytes"]==image["bytes"]
                assert mark["png_sha256"]==image["sha256"]
            state,idx=mark["delivery"],mark["attachment_index"]
            snap=sent.get(image["sha256"])
            if state=="earlier_reply":
                assert idx is None and image["sha256"] in snapshot_before and image["sha256"] not in in_reply
                assert snap and snap["raw"]==image["raw"]
            else:
                assert isinstance(idx,int) and orig[idx]==image["raw"]
                if state=="attached":
                    assert idx not in used
                    used.add(idx)
                    in_reply[image["sha256"]]=idx
                else:
                    assert state=="same_reply" and in_reply[image["sha256"]]==idx
                if exact:
                    assert visible[idx]==image["raw"]
                    snap={"raw":visible[idx],"app_received_ns":actor_ns}
                    sent.setdefault(image["sha256"],snap)
            if detail and allowed:
                assert state=="attached"
            transfer.append({**{k:v for k,v in image.items() if k!="raw"},
                             "snapshot":public,"snapshot_native_key":raw_state,"snapshot_is_archived":detail,
                             "matches_current_native_state":raw_state==self.active_key,
                             "delivery":state,"reported_by_exact_app_reply":exact,"kept_prior_app_bytes":snap is not None,
                             "app_visible_at_ns":actor_ns if exact else None,
                             "app_pixels_this_reply":exact and state!="earlier_reply",
                             "first_actual_png_for_this_snapshot_ns":sent.get(image["sha256"],{}).get("app_received_ns")})
        assert used==set(range(len(orig)))
        if not detail:
            for part in business_sections(body):
                ref=part["evidence_ref"]
                assert ref not in self.refs
                self.refs[ref]={**origin,"public_snapshot":public}
        report={"status":body["status"],"exact_app_blocks":exact,"archived_reference":detail,
                "body_sections":[r["evidence"] for r in business_sections(body)],
                "snapshot":public,"current_native_state":self.active_key,
                "observation_native_state":raw_state,"purpose":args.get("intent"),
                "explicit_reread_requested":detail and allowed,"native_acquisition":not detail,
                "native_render_count":measured["native_render_count"],
                "app_text_bytes":sum(len(x["text"].encode("utf8")) for x in actual if x["type"]=="text"),
                "app_typed_png_count":len(visible),"app_typed_png_bytes":sum(map(len,visible)),
                "source_images_available":len(baseline),"original_requested_image_roles":len(expected_photos),
                "original_requested_png_bytes_before_presentation":sum(p["bytes"] for p in expected_photos),
                "decision_summary_arrived":exact and "decision_evidence" in body,
                "provider_png_count":len(orig),"native_receipt":stamp(origin["path"]/"NATIVE.json"),"public_reply":stamp(job/"PUBLIC_RESULT.json"),
                "observed_assets":origin["assets"],"roles":transfer}
        if meta:
            report["presentation_ns"]=meta["wall_ns"]
        if not detail:
            timings=origin["state_proof"]
            report["state_ns"]={"snapshot_inside_native_ns":sum(timings["state_stamp_snapshot_ns"]),
                                "finalize_after_legacy_native_ns":timings["state_stamp_finalize_ns"]}
        self.history.append(report)
        return report


def pane(role,box):
    if not box:
        return None
    x0,y0,x1,y1=box
    a,b,c,d=role["crop_xyxy"]
    assert x0<x1 and y0<y1
    inside=a<=x0 and b<=y0 and c>=x1 and d>=y1
    if not inside:
        return {"within_actual_crop":False,"location_full_xyxy":box}
    frame=identity(role["source_crop"])
    local=[x0-a,y0-b,x1-a,y1-b]
    with Image.open(frame) as picture:
        means=ImageStat.Stat(picture.crop(tuple(local))).mean
    luminance=sum(x*c for x,c in zip(means,(.2126,.7152,.0722),strict=True))
    return {"within_actual_crop":True,"location_full_xyxy":box,"location_crop_xyxy":local,
            "mean_rgb_from_actual_cropped_pixels":means,"luma_0_to_255":luminance}


def followup_photos(previous,current,details,posted,latest):
    results={}
    box=details.get("pixel_bbox_full_xyxy") if details else None
    known_live=next((r["current_native_state"] for r in reversed(previous+current) if r.get("current_native_state")),None)
    for role in REQUIRED_LIGHT_ROLES:
        base=[r for entry in previous for r in entry.get("roles",[]) if (r["geometry"],r["lighting"])==role
              and r["reported_by_exact_app_reply"] and r["kept_prior_app_bytes"] and r["snapshot_native_key"]==known_live]
        follow=[r for entry in current for r in entry.get("roles",[]) if (r["geometry"],r["lighting"])==role
                and r["reported_by_exact_app_reply"] and r["app_visible_at_ns"]<=latest and r["snapshot_native_key"]==known_live]
        shown=[r for r in follow if r["app_pixels_this_reply"]]
        latest_seen=(shown or follow or base or [None])[-1]
        unique_sources={x["sha256"] for x in (*base,*follow)}
        status=("actual_png_in_followup" if shown else "followup_refers_to_prior_png"
                if follow else "prior_turn_only" if base else "absent")
        results["_".join(role)]={"delivery_state":status,"prior_matching_occurrences":len(base),
                                 "followup_matching_occurrences":len(follow),"followup_actual_png_occurrences":len(shown),
                                 "consistent_byte_hashes_for_this_role":len(unique_sources)<=1,
                                 "compared_latest_observed_native_state":known_live,
                                 "reply_snapshots":sorted({r["snapshot"] for r in follow}),
                                 "first_matching_followup_role_after_prompt_ns":min((r["app_visible_at_ns"]-posted for r in follow),default=None),
                                 "actual_source":latest_seen,"asked_subwindow":pane(latest_seen,box) if latest_seen else None}
    return results


def direct_probes(cell,rows,frames):
    tx=[r for r in rows if r.get("method")=="mcpServer/tool/call"]
    ids={x["id"]:(clock,x) for clock,x in frames if "id" in x}
    result=[]
    for n,req in enumerate(tx,1):
        artifact=cell/f"CLIENT_ACTION_{n:02d}.json"
        invoke=read(artifact)
        clock,reply=ids[req["id"]]
        assert invoke["reply"]==reply["result"]
        params=req["params"]
        result.append({"id":f"probe-{n}","args":params["arguments"],"tool":params["tool"],"server":params["server"],
                       "begin":{"at_ns":invoke["begin_ns"]},"end":clock,"status":"completed",
                       "error":None,"result":reply["result"],"turn_id":None})
    return result


def slot(path,meta=None,details=None):
    result=read(path)
    cell=path.parent
    report={"receipt":stamp(path),"status":result["status"],"posted_turns":result.get("observed_turn_submissions")}
    if not (cell/"app_protocol/TX.jsonl").exists():
        return {**report,"without_app_capture":True}
    tx=wire.rows(cell/"app_protocol/TX.jsonl")
    frames=wire.app_frames(cell/"app_protocol")
    if not result.get("budget") or not result.get("opened"):
        assert not report["posted_turns"]
        return {**report,"without_live_business_binding":True}
    budget=read(identity(result["budget"]))
    thread=result["opened"]["thread_id"]
    if budget["gate"]["begin_ns"] is None:
        assert not budget["requests"] and not report["posted_turns"]
        return {**report,"without_armed_business_gate":True}
    assert budget["gate"]["cap"]==30 and budget["admitted"]<=30
    assert budget["gate"]["deadline_ns"]-budget["gate"]["begin_ns"]<=540_000_000_000
    raw=wire.relay_receipts(cell,budget)
    assert all(row["thread_id"]==thread for row in raw)
    events,turn_host,acks,unscoped=wire.session_events(frames,thread)
    if not report["posted_turns"]:
        app=direct_probes(cell,tx,frames)
        match={("probe",p["id"]):{"begin":(p["begin"],{"id":p["id"],"tool":p["tool"],"server":p["server"],"arguments":p["args"]}),
                                   "end":(p["end"],{"id":p["id"],"tool":p["tool"],"server":p["server"],"arguments":p["args"],
                                                     "status":p["status"],"result":p["result"]})} for p in app}
        matched,orphan=wire.match_app(match,raw)
    else:
        matched,orphan=wire.match_app(events,raw)
    gui=result.get("gui_close",{})
    app_close=result.get("app_close",{})
    closed=bool(gui.get("process_reaped") and gui.get("exit_code")==0 and not gui.get("forced") and
                gui.get("source_unchanged") and gui.get("owned_copy_unchanged")
                and not gui["released_port"]["any_listener"] and app_close.get("exit_code")==0 and
                app_close.get("readers_joined") and not app_close.get("pids") and not app_close.get("forced"))
    assert closed
    bound=read(identity(result["binding"]))
    official=bound["ordinary"]
    config=read(cell/"evidence/CONFIG.json")
    variant=config["variant"]
    assert config["blender_pid"]==gui["pid"] and Path(config["input_blend"]).resolve()==identity(result["owned_input"]).resolve()
    if meta:
        assert meta["arm"]==variant and meta["asset"]["sha256"]==result["owned_input"]["sha256"]
        assert Path(config["reference_blend"]).resolve()==identity(meta["public"]["reference_blend"]).resolve()
    client=Receiver(variant,gui["pid"])
    calls=[]
    for a in sorted(matched,key=lambda row:(row["end"] or row["begin"])["at_ns"]):
        record=a.get("upstream")
        call={k:a[k] for k in ("turn_id","item_id","server","tool","status","begin","end","error")}
        call["argument_fields"]=sorted(a["args"]) if isinstance(a["args"],dict) else None
        call["app_completion_frame_bytes"]=a["end"]["bytes"] if a["end"] else None
        blocks=content(a["result"])
        call["exact_visible_content"]=bool(record and a["end"] and record["provider_reply"] is not None and
                                           blocks==content(record["provider_reply"]))
        call["app_typed_png_bytes"]=sum(map(len,receive(blocks)))
        call["app_text_bytes"]=sum(len(x["text"].encode("utf8")) for x in blocks if x["type"]=="text")
        if record:
            call["budget_sequence"]=record["clock"]["sequence"]
            call["relay_original_tx_bytes"]=record["relay_tx_bytes"]
            call["relay_original_rx_bytes"]=record["relay_rx_bytes"]
            call["clocks"]=wire.path_times(a,record)
            if record["server"]=="eye_observation" and "job" in record:
                observed=client.receive(record,blocks,a["end"]["at_ns"] if a["end"] else None)
                call["eye"]=observed
                if call["exact_visible_content"]:
                    call["app_visible_common_sections"]=observed.get("body_sections",[])
        calls.append(call)
    starts=[q for q in tx if q.get("method")=="turn/start"]
    assert len(starts)==result.get("observed_turn_submissions")<=2
    histories=[]
    prior_usage=None
    for n,(pt,req) in enumerate(zip(result["turns"],starts,strict=True),1):
        turn=read(identity(pt))
        assert (cell/f"turn_{n}/PROMPT.json").is_file() and req["params"]==read(cell/f"turn_{n}/PROMPT.json")
        assert req["params"]["threadId"]==thread
        if turn.get("ack_ns"):
            clock,echo=acks[req["id"]]
            assert clock["at_ns"]==turn["ack_ns"]
            if turn.get("turn_id"):
                assert echo["result"]["turn"]["id"]==turn["turn_id"]
        calls_here=[c for c in calls if c["turn_id"]==turn["turn_id"]]
        record,new_usage=wire.turn_account(turn,turn_host[turn["turn_id"]],calls_here,req,prior_usage,result["ended_ns"])
        if new_usage is not None:
            prior_usage=new_usage
        reply_markers=[clock["at_ns"] for clock,item in frames if item.get("method")=="item/agentMessage/delta"
                       and (item.get("params") or {}).get("turnId")==turn["turn_id"]]
        first={pic["app_visible_at_ns"] for call in calls_here for pic in (call.get("eye") or {}).get("roles",[])
               if pic["app_pixels_this_reply"]}
        record["first_actual_attached_png_after_prompt_ns"]=min(first)-turn["posted_ns"] if first else None
        record["first_app_agent_text_after_prompt_ns"]=(min(reply_markers)-turn["posted_ns"]) if reply_markers else None
        summary_arrivals=[call["end"]["at_ns"] for call in calls_here if (call.get("eye") or {}).get("decision_summary_arrived")]
        record["first_decision_summary_arrived_after_prompt_ns"]=(min(summary_arrivals)-turn["posted_ns"]) if summary_arrivals else None
        record["final_answer_after_prompt_ns"]=turn["final_ns"]-turn["posted_ns"] if turn["final_ns"] is not None else None
        if n==2:
            photos1=[c["eye"] for c in calls if c["turn_id"]!=turn["turn_id"] and c.get("eye")]
            photos2=[c["eye"] for c in calls_here if c.get("eye")]
            last=turn.get("final_ns") or record["terminal_ns"]
            record["requested_light_pair_before_final_or_end"]=followup_photos(photos1,photos2,details,turn["posted_ns"],last)
        histories.append(record)
    statuses=Counter(call["status"] for call in calls)
    return {**report,"phase":"sealed_business_wire","exact_app_replies":sum(c["exact_visible_content"] for c in calls),
            "actor_item_count":len(calls),"unmatched_admitted_sequences":[r["clock"]["sequence"] for r in orphan],
            "raw_budget":{key:budget[key] for key in ("admitted","forwarded","returned","budget_rejects")},
            "closed_app_and_blender":closed,"namespace_status":dict(statuses),"calls":calls,"turns":histories,
            "ordinary_installed_version":official["version"],"opened_thread":thread,
            "stage_without_answer_grading":True,"unscoped_host_notices":unscoped,
            "full_wall_ns":result["ended_ns"]-result["began_ns"],
            "observed_cpu":{"app":read(cell/"APP_CPU.json") if (cell/"APP_CPU.json").exists() else None,
                            "blender":read(cell/"native/GUI_CPU.json") if (cell/"native/GUI_CPU.json").exists() else None}}


def collect(path,qualification):
    started=perf_counter_ns()
    index=read(path)
    plan=read(identity(index["plan"])) if not qualification else None
    lookup={p["id"]:p for p in plan["slots"]} if plan else {}
    details={}
    if plan:
        for family,ref in plan["source_families"].items():
            data=read(identity(ref["light_detail"]))
            source=data.get("light_detail",data.get("lighting_followup_detail",{}).get("front",data))
            details[family]={key:source[key] for key in ("pixel_bbox_full_xyxy",) if key in source}
    records=[]
    for row in index["slots"]:
        key=row.get("id",row.get("slot"))
        pair=lookup.get(key)
        attempts=row.get("attempts",([row["receipt"]] if row.get("receipt") else []))
        captures=[]
        for ref in attempts:
            receipt=identity(ref)
            try:
                captures.append(slot(receipt,pair,details.get(pair["family"]) if pair else None))
            except Exception:
                captures.append({"status":"audit_exception","receipt":ref,"exception":traceback.format_exc()})
        records.append({"id":key,"arm":row["arm"],"case":row["case"],"original_status":row["status"],"attempts":captures})
    totals={}
    for arm in ("A","B"):
        actual=[attempt for row in records if row["arm"]==arm for attempt in row["attempts"] if "calls" in attempt]
        turns=[turn for attempt in actual for turn in attempt["turns"]]
        calls=[call for attempt in actual for call in attempt["calls"]]
        eye=[call["eye"] for call in calls if call.get("eye")]
        totals[arm]={"app_tool_items":len(calls),"exact_app_replies":sum(c["exact_visible_content"] for c in calls),
                     "actual_pngs":sum(e.get("app_typed_png_count",0) for e in eye),
                     "actual_png_bytes":sum(c["app_typed_png_bytes"] for c in calls),
                     "actual_text_bytes":sum(c["app_text_bytes"] for c in calls),
                     "actual_app_tool_completion_frame_bytes":sum(c["app_completion_frame_bytes"] or 0 for c in calls),
                     "actual_relay_response_bytes":sum(c.get("relay_original_rx_bytes",0) for c in calls),
                     "requested_png_bytes_before_presentation":sum(e.get("original_requested_png_bytes_before_presentation",0) for e in eye),
                     "payload_occurrences_by_class":dict(Counter(p["delivery"] for e in eye for p in e.get("roles",[]))),
                     "native_renders":sum(e.get("native_render_count",0) for e in eye),
                     "native_acquisitions":sum(bool(e.get("native_acquisition")) for e in eye),
                     "visible_usage_input":sum(t["usage"]["input_tokens"] or 0 for t in turns),
                     "visible_usage_cached":sum(t["usage"]["cached_input_tokens"] or 0 for t in turns),
                     "visible_usage_uncached":sum(t["usage"]["uncached_input_tokens"] or 0 for t in turns),
                     "visible_usage_missing_turns":sum(t["usage"]["input_tokens"] is None for t in turns),
                     "app_failures":sum(c["status"]=="failed" for c in calls)}
    audit_failures=sum(a["status"]=="audit_exception" for r in records for a in r["attempts"])
    return {"status":"pass" if not audit_failures else "partial","batch":stamp(path),"slots":records,"totals":totals,
            "audit_failures":audit_failures,"wall_ns":perf_counter_ns()-started,
            "no_answer_grading_or_blind_review_read":True}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch",type=Path,default=RUNTIME/"formal_001/RESULT.json")
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--qualification",action="store_true")
    args=parser.parse_args()
    report=collect(args.batch,args.qualification)
    write(args.out,report)
    print(stamp(args.out))


if __name__=="__main__":
    main()
