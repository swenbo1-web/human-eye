"""Reconcile 102 raw service requests, App executions, wait output and final links offline."""
import importlib.util
import json
from pathlib import Path
import re
import zlib

HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-DENSE-SKIN-COLOUR-102")
OLD = ROOT.parent / "M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101/consumer/m001"
MODULE = HERE.parent / "m6_colour_protection_choice_101_review/model.py"
spec = importlib.util.spec_from_file_location("review101", MODULE)
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
read, digest, images = base.read, base.digest, base.images
PRODUCT = "d7d28cba91a62028533f7d145571360552fa2724"


def continuation(folder, thread, turn):
    """Match each wait by its cell in the same thread, then by tool call ID."""
    channel = folder / "app_protocol"
    started, completed = {}, {}
    with (channel / "RX.jsonl").open("rb") as rx, (channel / "RX_TIMES.jsonl").open("rb") as times:
        for line, stamp in zip(rx, map(json.loads, times), strict=True):
            packet = json.loads(line)
            if packet.get("method") != "rawResponseItem/completed":
                continue
            p = packet["params"]
            item = p["item"]
            assert (p["threadId"], p["turnId"]) == (thread, turn)
            if item["type"] == "function_call":
                assert item["name"] == "wait" and item["call_id"] not in started
                started[item["call_id"]] = (stamp["at_ns"], json.loads(item["arguments"]))
            if item["type"] == "function_call_output":
                call = item["call_id"]
                at, args = started.pop(call)
                cell = args["cell_id"]
                assert cell not in completed and at < stamp["at_ns"] and args["max_tokens"] == 5000
                completed[cell] = (at, call, stamp["at_ns"], stamp["offset"], item["output"])
    assert not started
    return completed


def chunks(item):
    data = Path(item["path"]).read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n" and digest(data) == item["sha256"]
    end = 8
    records, compressed, text = [], bytearray(), []
    while end < len(data):
        size = int.from_bytes(data[end:end+4], "big")
        nxt = end + 12 + size
        name = data[end+4:end+8]
        assert zlib.crc32(data[end+4:nxt-4]) == int.from_bytes(data[nxt-4:nxt], "big")
        if name == b"tEXt":
            text.append(data[end+8:nxt-4].split(b"\0", 1)[0].decode("latin1"))
        else:
            records.append(data[end:nxt])
        if name == b"IDAT":
            compressed.extend(data[end+8:nxt-4])
        end = nxt
    assert end == len(data) and name == b"IEND" and compressed
    return dict(file_bytes=len(data), text_fields=text, idat_sha256=digest(compressed),
                non_text_chunks_sha256=digest(b"".join(records)))


def snapshots(folder, strict, faces):
    for name in ("NATIVE", "TEXTURE"):
        a, b = [json.loads(read(folder / f"{name}_{when}_APP.json")["response"]["result"]["result"].split("=", 1)[1])
                for when in ("BEFORE", "AFTER")]
        if strict:
            assert a == b
        elif name == "NATIVE":
            assert {k for k in a if a[k] != b[k]} == {"state_sha256", "static_sha256"}
        else:
            assert a["lights"] == b["lights"]
            x, y = [s["meshes"]["Registered surface"] for s in (a,b)]
            assert {k for k in x if x[k] != y[k]} == {"material_indices", "materials"}
            assert x["materials"][0] == y["materials"][0]
            pairs = zip(x["material_indices"], y["material_indices"], strict=True)
            assert len(x["material_indices"]) == 300000 and len(faces) == 17
            assert [i for i, (m,n) in enumerate(pairs) if m != n] == faces


def audit(slot, strict):
    folder = ROOT / "consumer/m001" / slot
    setup, = read(folder / "OWNED_INPUT.json")["cases"].values()
    ops = read(folder / "SERVICE_WIRE.json")["read_only_operations"]
    assert ops == setup["operations"] and ("commit" in ops) == (not strict)
    assert setup["editable"] and setup["new_strokes"] == 1
    assert read(Path(setup["product"]["path"]))["product"]["commit"] == PRODUCT
    win, turn = read(folder / "MODEL_WINDOW.json"), read(folder / "turn_1/TURN.json")
    t0, end = turn["posted_ns"], turn["final_ns"]
    assert win["absolute_deadline_ns"] - win["begin_ns"] == 480_000_000_000
    assert win["begin_ns"] <= t0 <= end < turn["turn_terminal_ns"] <= win["absolute_deadline_ns"]
    seconds = lambda t: round((t - t0) / 1e9, 6)
    ask = base.posted(folder)
    assert dict(ask, input=ask["input"][:1]) == read(folder / "turn_1/PROMPT.json")
    thread, turn_id = ask["threadId"], turn["turn_id"]
    assert (thread, ask["model"], ask["effort"]) == (win["thread_id"], "gpt-5.6-sol", "medium")
    prompt = ask["input"][0]["text"]
    assert prompt == base.posted(OLD / ("3f180c07" if strict else "061283f9"))["input"][0]["text"]
    calls, outputs, done, messages, visible, total = base.app_events(folder, turn, thread)
    waits = continuation(folder, thread, turn_id)
    user, = [(t,m) for t,m in messages if m["role"] == "user" and m["content"][0].get("text") == prompt]
    originals = images(user[1]["content"])
    assert originals == [digest(Path(i["path"]).read_bytes()) for i in ask["input"][1:]]
    final = (folder / "turn_1/FINAL.txt").read_text(encoding="utf-8").strip()
    last, = [m for _,m in messages if m.get("phase") == "final_answer"]
    assert visible[last["id"]] == (end, final) and last["content"][0]["text"] == final
    assert turn["terminal"]["items"][0]["text"] == final
    evidence, requests, bodies, files, received_text = [], [], [], {}, []
    prior = user[0]
    for req, reply, times in base.wire(folder):
        meta, args = [req["params"][k] for k in ("_meta", "arguments")]
        ids = meta["x-codex-turn-metadata"]
        assert (ids["thread_id"], ids["turn_id"], ids["sandbox_mode"]) == (thread, turn_id, "read-only")
        assert args["session_id"] == setup["session"]
        generated, call = calls[meta["itemId"]]
        received, content = outputs[call]
        executed, actual = done.pop(meta["callId"])
        sent, returned = times["wire_sent_ns"], times["wire_returned_ns"]
        assert args == actual and prior < generated <= sent <= returned <= executed
        continuation_info = None
        if isinstance(content, str):
            cell = re.match(r"Script running with cell ID (\d+)\n", content).group(1)
            assert sent < received < returned
            first = received
            at, wait_id, received, offset, content = waits.pop(cell)
            assert first <= at <= received
            continuation_info = dict(cell=cell, first_frame=seconds(first), wait_started=seconds(at),
                                     wait_id=wait_id, output_offset=offset)
        assert executed <= received < end
        prior = received
        text = reply[0]["text"]
        shown, = [x["text"] for x in content if x.get("text","").startswith('{"status"')]
        body = json.loads(text)
        truncated = text != shown
        if truncated:
            assert req["id"] == 3
            assert re.fullmatch(r"…\d+ tokens truncated…", shown[10000:-10000])
            assert (text[:10000],text[-10000:]) == (shown[:10000],shown[-10000:])
            assert json.dumps(body["surround_reference"]) in shown[:10000]
            assert json.dumps(body["layers"]) in shown[:10000]
            assert body["reason"] in shown[:10000]
            if not strict:
                assert json.dumps(body["next_requests"]) in shown[:10000]
                assert shown[:10000].endswith('"exact_photo": {')
        received_text.append(shown)
        photos = body.get("images", [])
        assert images(reply) == images(content) == [row["sha256"] for row in photos]
        if photos:
            base.publish(body, folder, files)
            assert all(files[row["role"]]["sha256"] == row["sha256"] for row in photos)
        requests.append(args)
        bodies.append(body)
        evidence.append(dict(rpc=req["id"], execution=meta["callId"], call=call, op=args["op"],
                             generated=seconds(generated), sent=seconds(sent), returned=seconds(returned),
                             wait=continuation_info, received=seconds(received), status=body["status"],
                             full_characters=len(text), received_characters=len(shown), truncated=truncated,
                             request=args, images=[row["role"] for row in photos]))
    assert not waits and not done and len(evidence) == (2 if strict else 6) <= win["both_questions_share_limit"] == 18
    gallery, check = bodies[:2]
    assert originals == [files[v]["sha256"] for v in ("front","oblique")]
    assert gallery["read_only"] and not gallery["strict_photo_constraint"]
    assert requests[1]["picture_ref"] == gallery["photos"]["front"]["picture_ref"]
    assert requests[1]["compare_surround_reference"] and check["classification"] == "base_colour"
    assert check["read_only"] and check["trial_unused"] and check["writes"] == 0
    assert check["strict_photo_constraint"] == strict
    surround = check["surround_reference"]
    assert requests[1]["box"] == surround["selected_photo_box"]
    effect = surround["views"]["front"]["regions"]["outside_box"]
    assert effect["changed_pixels"] == effect["closer_only"] == (24 if strict else 29)
    assert effect["max_channel_delta_8bit"] == 12
    for view, measurements in surround["views"].items():
        for state_name, h in measurements["rgb_sha256"].items():
            assert h == files[view + "_" + state_name]["rgb"]
        assert files[view + "_source"]["rgb"] == files[view]["rgb"]
    if strict:
        assert check["reason"] == "original_light_pixels_changed_outside_box"
        assert requests[1]["preserve_outside_photo_pixels"] and not check.get("next_requests")
        assert not list((folder / "delivery").glob("*.blend"))
        assert all(x in final for x in ("24", "12/255", "911,608"))
        assert surround["views"]["front"]["witness"]["xy_top_left"] == [911,608]
    else:
        assert "preserve_outside_photo_pixels" not in requests[1] and "protection" not in requests[1]
        assert check["protection_choice"]["selected"] is None
        assert requests[2] == check["next_requests"]["try_colour"]
        trial, view, review, save = bodies[2:]
        assert trial["protection"] == requests[2]["protection"] == "material_and_improvement"
        assert [x["status"] for x in bodies[2:]] == ["previewed", "preview_view", "reviewed", "saved"]
        assert all(req["preview_ref"] == trial["preview_ref"] for req in requests[3:] + bodies[3:])
        assert all(x["changed_texels"] == 194 for x in bodies[2:])
        assert evidence[3]["images"] == ["front_before", "front_preview", "target_angle_before", "target_angle_preview"]
        for name, old in (("front", "front"), ("target_angle", "oblique")):
            for phase, predicted in (("before", "source"), ("preview", "candidate")):
                assert files[f"{name}_{phase}"]["rgb"] == files[f"{old}_{predicted}"]["rgb"]
        assert requests[-1] == review["next_requests"]["save"] and save["review_ref"] == review["review_ref"]
        files["saved"] = base.save_check(save, folder)
    snapshots(folder, strict, [] if strict else save["colour_delivery"]["faces"])
    labels = {x["path"]: k for k,x in files.items()}
    links = [{"label": label, "role": labels[path]} for label, path in re.findall(r"\[([^\]]+)\]\(([^)]+)\)", final)]
    assert len(links) == 5
    for k, f in files.items():
        f["path_seen_in_rpc"] = [i+2 for i,text in enumerate(received_text) if f["path"] in text]
    assert all(files[row["role"]]["path_seen_in_rpc"] for row in links)
    exact = 0
    for role, preview in (("front","front_before"),("oblique","target_angle_before")):
        assert files[role]["path_seen_in_rpc"] == [2]
        roles = [role, role+"_source"] + ([] if strict else [preview])
        for key in roles:
            files[key]["chunks"] = chunks(files[key])
        for field in ("idat_sha256","non_text_chunks_sha256"):
            assert len({files[k]["chunks"][field] for k in roles}) == 1
        assert files[role]["chunks"]["text_fields"] and not files[role+"_source"]["chunks"]["text_fields"]
        if not strict:
            assert files[preview]["sha256"] == files[role+"_source"]["sha256"] != files[role]["sha256"]
            assert files[preview]["path_seen_in_rpc"] == [5]
        assert (role if strict else preview) in [r["role"] for r in links]
        exact += any(files[r["role"]]["sha256"] == files[role]["sha256"] for r in links)
    assert exact == (2 if strict else 0)
    costs = read(folder / "COSTS.json")
    assert all(total[k] == v for k,v in costs["turns"][0]["account_usage_delta"].items())
    assert not costs["closed_app"]["exit_code"] and not costs["released_port"]["any_listener"]
    comments = [dict(seconds=seconds(t),text=msg) for t,msg in visible.values() if t < end]
    if not strict:
        assert any(evidence[1]["received"] < x["seconds"] < evidence[2]["generated"] and "29" in x["text"] for x in comments)
        assert any(evidence[3]["received"] < x["seconds"] < evidence[4]["generated"] and "保留" in x["text"] for x in comments)
    return dict(slot=slot, thread=thread, turn=turn_id, start_ns=t0, terminal_ns=turn["turn_terminal_ns"],
                prompt=prompt, initial_images=originals, user_input_s=seconds(user[0]), operations=ops,
                calls=evidence, reason=check["reason"], layer_measurements=check["layers"],
                immediate_strict=strict, preview_count=int(not strict), views=surround["views"],
                public_comments=comments, final_seconds=seconds(end), slot_seconds=costs["slot_wall_ns"]/1e9,
                usage=total, literal_links=links, original_png_files=exact, original_rgb=2, published=files)


if __name__ == "__main__":
    ordinary, strict = audit("1357e946", False), audit("e3a6f2fb", True)
    assert ordinary["initial_images"] == strict["initial_images"] and ordinary["thread"] != strict["thread"]
    assert ordinary["terminal_ns"] < strict["start_ns"]
    totals = {k: v+strict["usage"][k] for k,v in ordinary["usage"].items()}
    data = dict(ordinary=ordinary, strict=strict, total_usage=totals)
    (HERE / "WIRE.json").write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")
    print(totals)
