"""Read immutable 101/102 service wires, model frames, delivery pins and actual final links."""
from base64 import b64decode
from hashlib import sha256, file_digest
from io import BytesIO
import json
from pathlib import Path
import re
import struct
import sys
import time
from urllib.parse import unquote

import numpy as np
from PIL import Image


sys.dont_write_bytecode = True
RUNS = Path("D:/HumanEye/runs")
RAW = RUNS/"M6-PLUGIN-COLOUR-FILE-DELIVERY-103/history"
SLOTS = (RUNS/"M6-PLUGIN-DENSE-SKIN-COLOUR-102/consumer/m001/1357e946",
         RUNS/"M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/consumer/m001/061283f9",
         RUNS/"M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/consumer/m001/3b853ceb")
A = "d7d28cba91a62028533f7d145571360552fa2724"
LEE = "144c8cc57dbdebe6d6ad38fcdd9634f6c7308291"
VIEWS = {"front":"front", "oblique":"target_angle"}
ROLES = ("front", "oblique", "front_source", "front_candidate", "front_registered_reference",
         "oblique_source", "oblique_candidate", "oblique_registered_reference",
         "front_before", "front_preview", "target_angle_before", "target_angle_preview")
STATUS = ("appearance_gallery", "appearance_assessed", "previewed", "preview_view", "reviewed", "saved")


def read(path):
    return json.loads(Path(path).read_bytes())


def dump(path, value):
    with path.open("x",encoding="utf-8",newline="\n") as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)


def digest(data):
    return sha256(data).hexdigest()


def pin(path):
    path = Path(path)
    with path.open("rb") as stream:
        return dict(path=str(path.resolve()), bytes=path.stat().st_size, sha256=file_digest(stream,"sha256").hexdigest())


def checked(row):
    path = Path(row["path"])
    assert path.resolve(strict=True) == path
    for field, value in pin(path).items():
        if field != "path" and field in row:
            assert row[field] == value, (field, path)
    return path


def records(path):
    with path.open("rb") as stream:
        for raw in stream:
            yield json.loads(raw)


def wire(path):
    with path.open("rb") as stream:
        offset = 0
        for raw in stream:
            yield json.loads(raw), dict(offset=offset, bytes=len(raw), sha256=digest(raw))
            offset += len(raw)


def block_image(block):
    data = b64decode(block["data"] if "data" in block else block["image_url"].split(",",1)[1],validate=True)
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    return dict(sha256=digest(data), bytes=len(data))


def original_data(blob):
    """Check complete compressed image and non-text blocks without constructing an original."""
    kept, dropped, pos = [], [], 8
    while pos < len(blob):
        length, kind = struct.unpack_from(">I4s",blob,pos)
        end = pos + length + 12
        if kind in (b"tEXt",b"zTXt",b"iTXt",b"tIME"):
            dropped.append(dict(kind=kind.decode("ascii"), bytes=end-pos))
        else:
            kept.append(blob[pos:end])
        pos = end
    assert kind == b"IEND" and pos == len(blob)
    return digest(blob[:8]+b"".join(kept)), dropped


def image(path):
    data = path.read_bytes()
    stripped, dropped = original_data(data)
    with Image.open(BytesIO(data)) as png:
        assert png.size == (1440,1440) and png.format == "PNG"
        rgb = np.array(png.convert("RGB"))
    return dict(path=str(path), bytes=len(data), sha256=digest(data), rgb_sha256=digest(rgb.tobytes()),
                nonmetadata_sha256=stripped, metadata=dropped), rgb


def replay_rpc(slot):
    packets, sources = [], []
    for lane in sorted((slot/"service_wire").iterdir()):
        tx, rx = lane/"IN.jsonl", lane/"OUT.jsonl"
        sources.extend([pin(tx),pin(rx)])
        ins = {row["id"]:(row["params"],stamp) for row,stamp in wire(tx) if row.get("method")=="tools/call"}
        for row, record in wire(rx):
            if row.get("id") not in ins:
                continue
            params, request = ins.pop(row["id"])
            result = row["result"]
            assert params["name"] == "human_eye_local_refine" and not result.get("isError")
            text = result["content"][0]["text"]
            blocks = [block_image(x) for x in result["content"][1:]]
            packet = json.loads(text)
            assert [b["sha256"] for b in blocks] == [q["sha256"] for q in packet.get("images",[])]
            packets.append((dict(lane=lane.name,rpc=row['id'],request=request,response=record,
                                 op=params["arguments"],status=packet["status"],text_chars=len(text),
                                 text_utf8=len(text.encode()), images=blocks, image_bytes=sum(b["bytes"] for b in blocks)),
                            params["_meta"],packet,text))
        assert not ins
    assert tuple(k[0]["status"] for k in packets) == STATUS
    assert len({p[1]['callId'] for p in packets}) == len(packets)
    return packets,sources


def received(slot, cost, packets):
    frames = slot/"app_protocol"
    send, = (q["params"] for q in records(frames/"TX.jsonl") if q.get("method")=="turn/start")
    question = send["input"][0]["text"]
    delivered = [pin(a["path"]) for a in send["input"] if a["type"]=="localImage"]
    attachments = read(slot/"ACTUAL_MODEL_USER_IMAGES.json")
    assert delivered == attachments["attachments"]
    assert pin(frames/"RX.jsonl") == cost["raw_rx"] == attachments["actual_app_rx"]
    turn, = cost["turns"]
    start = turn["posted_ns"]
    calls, completed, seen, pending, users, final = {}, {}, {}, {}, [], []
    for (line, stamp), timing in zip(wire(frames/"RX.jsonl"), records(frames/"RX_TIMES.jsonl"), strict=True):
        assert timing["offset"] == stamp["offset"] and timing["bytes"] == stamp["bytes"]
        p = line.get("params") or {}
        item = p.get("item") or {}
        kind = item.get("type")
        elapsed = timing["at_ns"] - start
        if line.get("method") == "item/completed" and kind=="mcpToolCall":
            assert item["status"]=="completed"
            completed[item["id"]] = (elapsed,item["durationMs"],item["arguments"])
        if line.get("method") != "rawResponseItem/completed":
            continue
        group = (p["threadId"], p["turnId"])
        if kind=="message":
            if item.get("role")=="user" and any(b.get("text")==question for b in item["content"]):
                imgs = [block_image(b) for b in item["content"] if b["type"]=="input_image"]
                assert imgs == [dict(bytes=a["bytes"],sha256=a["sha256"]) for a in delivered]
                users.append((group,stamp,elapsed))
            elif item.get("role")=="assistant":
                final.extend((group,b["text"].strip(),elapsed) for b in item["content"] if "text" in b)
        if kind not in ("custom_tool_call","function_call","custom_tool_call_output","function_call_output"):
            continue
        key = group+(item["call_id"],)
        if kind=="custom_tool_call":
            calls[item["id"]] = key
            seen[key] = dict(issued_ns=elapsed,call_id=item["call_id"],frames=[],text=[],images=[])
        elif kind=="function_call" and item["name"]=="wait":
            parent = pending.pop(group+(str(json.loads(item["arguments"])["cell_id"]),))
            seen[key] = seen[parent]
        elif kind.endswith("_output") and key in seen:
            out = item["output"]
            part = seen[key]
            part["frames"].append(dict(stamp, after_post_ns=elapsed, kind=kind, call_id=item["call_id"]))
            part["arrived_ns"] = elapsed
            if type(out) is str:
                notice = re.search(r"Script running with cell ID (\d+)",out)
                if notice:
                    pending[group+(notice[1],)] = key
                    part["frames"][-1]["cell"] = notice[1]
                else:
                    part["text"].append(out)
            else:
                part["text"].extend(q['text'] for q in out if q.get("text"))
                part["images"].extend(block_image(q) for q in out if q["type"]=="input_image")
    (pair,user_frame,user_time), = users
    assert not pending and pair[0] == send["threadId"]
    final_text = (slot/"turn_1/FINAL.txt").read_text(encoding="utf-8").strip()
    assert any(g==pair and t==final_text for g,t,_ in final)
    for row,meta,body,text in packets:
        actual = calls[meta['itemId']]
        assert pair == actual[:2] == (meta['threadId'],meta["x-codex-turn-metadata"]["turn_id"])
        done,wall,arguments = completed[meta["callId"]]
        assert row["op"] == arguments
        stitched = seen[actual]
        assert stitched["images"] == row["images"] and stitched["arrived_ns"] >= done
        parts = stitched.pop("text")
        body_text, = [chunk for chunk in parts if chunk.startswith(text[:30])]
        visible = body_text==text
        if not visible:
            assert (body_text[:10000]==text[:10000] and body_text[-10000:]==text[-10000:]
                    and "tokens truncated" in body_text[10000:-10000])
        details = dict(model_body_chars=len(body_text),model_body_utf8=len(body_text.encode()),
                       model_body_sha256=digest(body_text.encode()),full=visible)
        if not visible:
            details.update(last_before_cut=body_text[9880:10000],cut_marker=body_text[10000:-10000],
                           first_after_cut=body_text[-10000:-9880])
        if body["status"]=="appearance_assessed":
            fields = {k:json.dumps(body["protection_choice"][k],ensure_ascii=False)
                      for k in ("conditions","unverified_texels_kept","original_lighting_outside_box")}
            details["visible_choice_fields"] = {k:('"'+k+'": '+v in body_text) for k,v in fields.items()}
            details["choice_offset"] = text.index('"protection_choice":')
            details["choice_end"] = details["choice_offset"]+len('"protection_choice": ')+len(
                json.dumps(body['protection_choice'],ensure_ascii=False))
        row.update(execution=meta['callId'],item_id=meta['itemId'],mcp_elapsed_ms=wall,
                   mcp_after_post_ns=done,received=stitched,text_delivery=details)
    return dict(thread=pair[0],turn=pair[1],question=question,attachments=delivered,
                actual_raw_user_frame=user_frame,arrived_ns=user_time,final=final_text,
                total_ns=turn["final_ns"]-start,terminal_ns=turn["terminal_ns"]-start,
                slot_wall_ns=cost["slot_wall_ns"],account=turn["account_usage_delta"],
                cost_visible=cost["panel_currency_cost_visible"],business=turn["business_disposition"])


def identity(setup, config, packets):
    g,m,p,v,rv,s = [p[2] for p in packets]
    q = [p[0]["op"] for p in packets]
    assert config["session_id"] == setup["session"] and all(row["session_id"] == setup["session"] for row in q)
    assert (q[1]["picture_ref"]==m["selection"]["picture_ref"]==g["photos"]["front"]["picture_ref"]
            and q[1]["box"]==m["selection"]["box"]==m["surround_reference"]["selected_photo_box"])
    assert q[2:] == [m["next_requests"]["try_colour"],p["next_requests"]["look"],
                     v["next_requests"]["review"],rv["next_requests"]["save"]]
    assert m["assessment_ref"] == q[2]["assessment_ref"]
    assert p["preview_ref"] == v["preview_ref"] == rv["preview_ref"] == s["preview_ref"]
    assert v["image_binding"] == v["preview_render_state_sha256"]
    assert rv["review_ref"] == s["review_ref"] and s["operation_id"] == q[-1]["operation_id"]
    assert s["changed_texels"]==p["changed_texels"]==m["footprint"]["proposed_texels"]==rv['changed_texels']
    parts = m["surround_reference"]
    reference = config['skin_appearance']['reference']
    assert reference['trusted_for_restoration'] and reference['id']==parts['reference']['id']==q[1]['reference_id']
    assert reference["texture"]["sha256"]==parts["reference"]["texture_sha256"]
    fields = [g['image_binding'],m['selection'],parts['reference'],
              [(x['role'],x['sha256']) for x in parts['originals_delivery']['files']]]
    assert digest(json.dumps(fields,sort_keys=True,separators=(",",":"),default=str).encode())==m["surround_image_binding"]
    return dict(session=setup["session"],gallery=g["image_binding"],comparison=m["surround_image_binding"],
                render=v["image_binding"],draft=p["preview_ref"],assessment=m["assessment_ref"],
                review=s["review_ref"],operation=s["operation_id"],texels=s["changed_texels"],
                current=m["identity"]["current_texture_sha256"],reference=reference["texture"]["sha256"])


def saved_record(slot, response):
    v = response["verification"]
    receipt = v["operation_binding"]
    receipt_path, signed = Path(receipt["receipt_file"]), Path(v["verification_receipt"])
    assert pin(receipt_path)["sha256"] == receipt["receipt_sha256"]
    entry, verified = read(receipt_path),read(signed)
    assert entry["result"] == v["save_receipt"] and entry["identity"] == receipt["identity"]
    assert verified["binding"]["receipt"] == receipt and verified["verification"] == v["verification"]
    assert v['verified'] and v['status']=='verified' and v['saved_file_unchanged'] and not v['save_reapplied']
    saved = checked(dict(v["saved_file"], path=response["path"]))
    assert saved.parent == slot/"delivery" and saved == Path(response["path"])
    assert verified['binding']['file_content_sha256']==response["saved_sha256"]==v['saved_file']['sha256']
    report = v["verification"]
    again = report["readback"]
    assert again == read(report["readback_record"]) and all(again["checks"].values())
    assert again["pid"] == report["process"]["pid"] != response["saved_host_pid"]
    assert report["process"]["process_reaped"] and report["process"]["exit_code"]==0
    assert saved == Path(again["path"]) and again['layer']==response['layer']
    assert again["texture_hash_by_switch"]=={"0":response["colour_delivery"]["initial_image_sha256"],
                                            "1":response["colour_delivery"]["new_image_sha256"]}
    return dict(file=pin(saved),cold_checks=again,operation_receipt=pin(receipt_path),verified=pin(signed),
                readback_file=pin(report["readback_record"]),host_pid=response["saved_host_pid"],
                verification_ns=v["elapsed_ns"],reap_ns=report['process']['duration_ns'])


def compare_files(slot, packets, config, attachments):
    root = slot/"delivery"
    g,m,p,v,rv,s = [p[2] for p in packets]
    inputs = config["skin_appearance"]["photos"]
    render_inputs = {}
    for result in (root/".local_refine_views").rglob("RENDER_RESULT.json"):
        run = read(result)
        assert run["geometry_sha256"] == s["base_geometry_sha256"]
        for view, prefix in VIEWS.items():
            shot = run["frames"][prefix]
            if "source" in shot:
                for name, row in shot.items():
                    render_inputs[view+"_"+name] = row
            else:
                assert result.parent.name in ("before","strict-after")
                render_inputs[prefix+("_before" if result.parent.name=="before" else "_preview")] = shot
    assert set(render_inputs) == set(ROLES[2:])
    offered, rgb = {}, {}
    for packet, binding in ((g,g["image_binding"]),(m["surround_reference"],m["surround_image_binding"]),
                            (v,v["image_binding"])):
        group = packet["originals_delivery"]
        assert group["status"]=="complete"
        for row in group["files"]:
            role = row["role"]
            path = checked(row)
            assert path.parent == root/"open_local_refine_colour_images"/binding and role not in offered
            details, rgb[role] = image(path)
            if role in VIEWS:
                source = checked(inputs[role]["file"])
                attachment = checked(attachments[list(VIEWS).index(role)])
                assert pin(attachment)["sha256"] == pin(source)["sha256"] == g["photos"][role]["sha256"] == details["sha256"]
                assert inputs[role]["camera"] == next(i['camera'] for i in g["images"] if i["role"]==role)
                details.update(registered=pin(source),registered_alias=path.samefile(source),
                               attachment_alias=path.samefile(attachment))
            else:
                source = render_inputs[role]
                full = checked(source["source_image"])
                stripped, removed = original_data(full.read_bytes())
                assert stripped == source["sha256"] == row["sha256"] and removed
                view = "front" if role.startswith("front") else "oblique"
                assert source["camera"] == dict(inputs[view]["camera"],crop=None)
                details.update(internal_full=pin(full),render_ns=source["render_ns"],
                               internal_clean_left=Path(source["path"]).exists())
            offered[role] = dict(details, publication=row['publication'],state=row['state'])
    assert tuple(offered)==ROLES
    pairs = {}
    for view,prefix in VIEWS.items():
        base,pre,post = offered[view],offered[prefix+"_before"],offered[prefix+"_preview"]
        assert base["nonmetadata_sha256"]==pre["sha256"]!=base["sha256"] and base["rgb_sha256"]==pre["rgb_sha256"]
        for state, sha in m["surround_reference"]["views"][view]["rgb_sha256"].items():
            assert sha == offered[view+"_"+state]["rgb_sha256"]
        assert pre["sha256"]==offered[view+"_source"]["sha256"]
        assert post["sha256"]==offered[view+"_candidate"]["sha256"]
        pairs[view] = dict(changed_pixels=int(np.count_nonzero((rgb[view]!=rgb[prefix+'_preview']).any(axis=2))),
                           bytes_stripped=base["bytes"]-pre["bytes"],full_sha=base["sha256"],
                           rerender_sha=pre["sha256"],rgb_equal=True)
    return offered, pairs


def run(slot):
    t0 = time.perf_counter_ns()
    setup, = read(slot/"OWNED_INPUT.json")["cases"].values()
    config = read(slot/'ARMED_APP.json')
    manifest = read(checked(setup["product"]))
    product = manifest['product']
    assert product["commit"] == (A if slot==SLOTS[0] else LEE)
    assert config['expected_identity']['source_sha256']==product['identity']['source_sha256']
    cost = read(slot/'COSTS.json')
    assert not cost['released_port']['any_listener'] and cost["closed_app"]["exit_code"]==0
    packets, sources = replay_rpc(slot)
    app = received(slot,cost,packets)
    binding = identity(setup,config["local_refine"],packets)
    saved = saved_record(slot,packets[-1][2])
    offered, pairs = compare_files(slot,packets,config["local_refine"],app["attachments"])
    expected = {Path(x["path"]):k for k,x in offered.items()}
    expected[Path(saved['file']['path'])] = "saved"
    links = []
    for href in re.findall(r"\]\(([^)\n]+\.(?:png|blend))\)",app["final"],flags=re.I):
        path = Path(unquote(href.removeprefix("/") if href.startswith("/D:") else href))
        assert path.resolve(strict=True).is_relative_to(slot/"delivery")
        links.append(dict(literal=href,role=expected[path],file=pin(path)))
    names = {q["role"] for q in links}
    desired = {"front","oblique","front_preview","target_angle_preview","saved"}
    summary = dict(slot=slot.name, historical_product=product["commit"],app=app,binding=binding,
                   latest_six=[p[0] for p in packets],offered=offered,verification=saved,comparison=pairs,
                   links=links,missing=sorted(desired-names),required_links_open=len(desired & names),
                   gallery_aliases=sum(offered[x]["registered_alias"] for x in VIEWS),
                   request_bytes=sum(p[0]["request"]["bytes"] for p in packets),
                   response_bytes=sum(p[0]["response"]["bytes"] for p in packets),
                   scene_images=sum(len(p[0]["images"]) for p in packets),
                   scene_image_bytes=sum(p[0]["image_bytes"] for p in packets),
                   published_png_logical_bytes=sum(f["bytes"] for f in offered.values()))
    more = ["OWNED_INPUT.json","ARMED_APP.json","COSTS.json","ACTUAL_MODEL_USER_IMAGES.json",
            "turn_1/FINAL.txt","app_protocol/RX.jsonl","app_protocol/TX.jsonl","app_protocol/RX_TIMES.jsonl"]
    summary["sources"] = sources+[pin(slot/path) for path in more]+[setup["product"]]
    summary["history_read_ns"] = time.perf_counter_ns()-t0
    return summary, packets
