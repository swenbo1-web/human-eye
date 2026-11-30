"""Load the actual 018 App and service transcript without reviewer or fixture truth."""
from __future__ import annotations

import argparse
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from time import perf_counter_ns

from PIL import Image

HERE = Path(__file__).resolve().parent
OBS18 = HERE.parents[1] / "m6_plugin_eye_cause_018" / "observe"
sys.path.insert(0, str(OBS18))
from audit_formal_wire import app_frames, match_app, relay_receipts, session_events

BASE = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-CAUSE-018/runtime/formal_001")
OUTPUT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-FIRST-REPLY-019/replay")
COUNTS = (20, 137, 12, 111, 1_976_761)


def emit(body):
    return json.dumps(body, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf8")


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    with path.open("xb") as target:
        target.write(emit(value)+b"\n")


def stamp(path):
    payload=path.read_bytes()
    return {"path":str(path),"bytes":len(payload),"sha256":sha256(payload).hexdigest()}


def identity(pin):
    actual=stamp(Path(pin["path"]))
    assert all(pin[k]==actual[k] for k in ("sha256","bytes"))
    return Path(pin["path"])


def digest(value):
    return sha256(emit(value)).hexdigest()


def scoped_state(session, config, input_pin, ref_pin):
    camera=deep_public_camera(config["registration"]["camera"])
    render_scene={"actual_owned_blend_sha256":input_pin["sha256"],"approved_blend_sha256":ref_pin["sha256"],
                  "camera":camera,"registered_ocular_pixels":config["registration"]["pixels"],
                  "owned_process":config["blender_pid"]}
    return {"session":session,"state":digest(render_scene),"camera":camera}


def deep_public_camera(camera):
    role={key:camera[key] for key in ("matrix_world","ortho_scale","resolution")}
    assert set(role)=={"matrix_world","ortho_scale","resolution"}
    return role


def business_sections(body):
    if body["status"]=="organized_observation":
        return body["sections"]
    if body["status"] in ("observation","snapshot_detail"):
        return [body]
    assert body["status"]=="observation_unavailable"
    return []


def archived_frame_roles(body):
    frames=[]
    for part in business_sections(body):
        for frame in part["facts"].get("frames",[]):
            frames.append({"evidence":part["evidence"],"evidence_ref":part["evidence_ref"],"geometry":frame["surface"],
                           "lighting":frame["lighting"],"crop_xyxy":frame["crop_xyxy"]})
    return frames


def frozen_response(row, assigned, remembered):
    args=row["args"]
    observed=row["job"]
    reply=row["provider_reply"]
    assert reply["content"]==assigned["result"]["content"]
    text=reply["content"][0]
    assert text["type"]=="text" and text["text"].encode("utf8")+b"\n"==(observed/"PUBLIC_RESULT.json").read_bytes()
    body=json.loads(text["text"])
    frames=archived_frame_roles(body)
    reference_snapshot=None
    if "evidence_ref" in args and not reply.get("isError"):
        reference_snapshot=remembered[args["evidence_ref"]]
        assert body["evidence_ref"]==args["evidence_ref"]
        states=read(observed/"MEASURED_PROCESSING.json")
        assert states["reused"]==args["evidence_ref"] and not states["new_capture"] and states["native_render_count"]==0
    if reply.get("isError"):
        assert body["status"]=="observation_unavailable" and len(reply["content"])==1
    artifact_root=reference_snapshot["job"] if reference_snapshot else observed
    typed=reply["content"][1:]
    include=not reply.get("isError") and args.get("include_images",reference_snapshot is None)
    assert len(typed)==(len(frames) if include else 0)
    actual=[]
    render_info=None
    if (artifact_root/"NATIVE.json").is_file():
        native=read(artifact_root/"NATIVE.json")
        assert native["pid"]==row["config"]["blender_pid"]
        assert deep_public_camera(native["camera"])==deep_public_camera(row["config"]["registration"]["camera"])
        guard=native["approved_reference_image_withheld_for_visibility"]
        if guard:
            assert not any(fig["geometry"]=="reference" for fig in frames)
        render_info={"visible_reference_crop_withheld":guard,"scoped_render_count":native["render_count"],
                     "worker_native_receipt":stamp(artifact_root/"NATIVE.json"),
                     "actual_current_main_pairs":sum(s["status"]=="paired_visible_main_surface"
                                                     for s in native["native_witnesses"]),
                     "actual_unknown":sum(s["status"]=="unknown" for s in native["native_witnesses"])}
    for fig,block in zip(frames,typed) if include else []:
        content=b64decode(block["data"],validate=True)
        assert block["type"]=="image" and block["mimeType"]=="image/png"
        role=f'{fig["geometry"]}_{fig["lighting"]}'
        crop_path=artifact_root/f"CROP_{role.upper()}.png"
        assert content==crop_path.read_bytes()
        with Image.open(BytesIO(content)) as pic:
            assert pic.format=="PNG" and pic.mode=="RGB" and not pic.info
            sizes=[pic.width,pic.height]
            rgb_sha=sha256(pic.tobytes()).hexdigest()
        actual.append({**fig,"raw_crop":stamp(crop_path),"decoded_rgb_sha256":rgb_sha,"dimensions":sizes})
    if not reply.get("isError") and reference_snapshot is None:
        for part in business_sections(body):
            key=part["evidence_ref"]
            assert key not in remembered
            remembered[key]={"job":observed,"state":None,"evidence":part["evidence"]}
    return body,actual,render_info


def retransmittable(call, archive):
    """Reconstruct exactly from frozen App/worker source bytes on demand."""
    origin=Path(call["source"]["public_body"]["path"])
    body=read(identity(call["source"]["public_body"]))
    launcher=Path(call["source"]["relay"]["path"])
    raw=launcher.read_bytes()
    assert sha256(raw).hexdigest()==call["source"]["relay"]["sha256"]
    frame,=[portion for portion in raw.splitlines(keepends=True)
            if str(json.loads(portion).get("id"))==call["wire_request_id"]]
    result=json.loads(frame)["result"]
    assert len(frame)==call["original_service_frame_bytes"]
    assert sha256(frame).hexdigest()==call["source"]["original_frame_sha256"]
    public=result["content"][0]
    assert (public["text"]+"\n").encode("utf8")==origin.read_bytes()
    rgb_blocks=result["content"][1:]
    assert len(rgb_blocks)==len(call["images"])
    for proof,block in zip(call["images"],rgb_blocks,strict=True):
        assert b64decode(block["data"],validate=True)==identity(proof["raw_crop"]).read_bytes()
    return body,result,frame


def frozen_slot(row):
    leaf=identity(row["receipt"])
    result=read(leaf)
    cell=leaf.parent
    clock=identity(result["budget"])
    budget=read(clock)
    context=result["opened"]
    assert result["gui_close"]["owned_copy_unchanged"] and result["gui_close"]["source_unchanged"]
    assert result["gui_close"]["process_reaped"] and not result["gui_close"]["released_port"]["any_listener"]
    assert len(budget["requests"])==budget["admitted"]==budget["forwarded"]==budget["returned"]
    thread=context["thread_id"]
    session="archive-"+digest(thread)[:24]
    input_pin=result["owned_input"]
    identity(input_pin)
    packets=relay_receipts(cell,budget)
    events,_,_,_=session_events(app_frames(cell/"app_protocol"),thread)
    app,orphaned=match_app(events,packets)
    assert not orphaned and len(app)==len(packets)
    by_sequence={row["upstream"]["clock"]["sequence"]:row for row in app}
    observed_app=stamp(cell/"app_protocol/RX.jsonl")
    remembered={}
    stages=[]
    states=None
    source=None
    for record in packets:
        seq=record["clock"]["sequence"]
        actor=by_sequence[seq]
        assert actor["end"] is not None and record["server"]=="eye_observation"
        assert record["tool"]=="observe_eye_region" and record["provider_reply"] is not None
        config=record["config"]
        approved=stamp(Path(config["reference_blend"]))
        state=scoped_state(session,config,input_pin,approved)
        assert states in (None,state)
        states=state
        source=approved if source is None else source
        assert source==approved
        body,imgs,native=frozen_response(record,actor,remembered)
        rendered_in=states["state"]
        refs=[section["evidence_ref"] for section in business_sections(body)]
        for ref in refs:
            if remembered[ref]["state"] is None:
                remembered[ref]["state"]=states["state"]
        if body["status"]=="snapshot_detail":
            rendered_in=remembered[body["evidence_ref"]]["state"]
        wrapper=cell/(record["server"]+"_wire")/str(record["clock"]["wrapper_pid"])
        start=actor["begin"]["at_ns"]
        stop=actor["end"]["at_ns"]
        item={"sequence":seq,"tool":record["tool"],"args":record["args"],"status":actor["status"],
              "observation_status":body["status"],"snapshot_state":rendered_in,
              "wire_request_id":record["clock"]["request_id"],"client_visible_item":actor["item_id"],
              "attached_evidence_refs":refs,"is_error":bool(record["provider_reply"].get("isError")),
              "native":native,"images":imgs,
              "original_app_frame_bytes":actor["end"]["bytes"],"original_service_frame_bytes":record["relay_rx_bytes"],
              "original_tool_wait_ns":stop-start,"original_relay_roundtrip_ns":
              record["clock"]["wire_returned_ns"]-record["clock"]["wire_sent_ns"],
              "source":{"app":observed_app,"app_raw_frame":actor["end"],"relay":stamp(wrapper/"OUT.jsonl"),
                        "original_frame_sha256":record["relay_rx_sha256"],
                        "public_body":stamp(record["job"]/"PUBLIC_RESULT.json")}}
        tape_source,_r,_raw=retransmittable(item,cell)
        assert tape_source==body
        stages.append(item)
    return {"slot":row["id"],"receipt":stamp(leaf),"budget":stamp(clock),"as_run_arm":row["arm"],
            "current_asset":input_pin,"approved_asset":source,"scope":states,"events":stages}


def freeze(original, out):
    started=perf_counter_ns()
    original=original.resolve(strict=True)
    prior=read(original)
    official=[slot for slot in prior["slots"] if slot.get("receipt")]
    slots=[frozen_slot(row) for row in official]
    events=[r for cell in slots for r in cell["events"]]
    images=[image for event in events for image in event["images"]]
    measures=(len(slots),len(events),sum(e["is_error"] for e in events),len(images),
              sum(f["raw_crop"]["bytes"] for f in images))
    assert measures==COUNTS
    out.mkdir(parents=True,exist_ok=False)
    tokens=[]
    for cell in slots:
        file=out/f'{cell["slot"]}.json'
        write(file,cell)
        tokens.append(stamp(file))
    write(out/"RESULT.json",{"status":"frozen_original_transcript","source_formal":stamp(original),
                             "source_wire_checker":stamp(OBS18/"audit_formal_wire.py"),
                             "slots":tokens,"counts":{"slots":len(slots),"events":len(events),"actual_errors":measures[2],
                                                       "app_pngs":len(images),"app_png_decoded_bytes":measures[4]},
                             "wall_ns":perf_counter_ns()-started,"new_blender_or_model_launches":0})
    print(stamp(out/"RESULT.json"))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--original",type=Path,default=BASE/"RESULT.json")
    parser.add_argument("--out",type=Path,default=OUTPUT/"source_001")
    opts=parser.parse_args()
    freeze(opts.original,opts.out)
