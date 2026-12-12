"""Replay original 104 App and production frames offline. All inputs are read-only."""
import importlib.util
import json
from pathlib import Path
import re
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
MODULE = HERE.parent / "m6_dense_skin_colour_102_review/wire.py"
spec = importlib.util.spec_from_file_location("review102", MODULE)
old = importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)
base, read, images, digest = old.base, old.read, old.images, old.digest
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104")
HISTORY = ROOT.parent / "M6-PLUGIN-COLOUR-FILE-DELIVERY-103/consumer/m001"
PRODUCT = "709826eadde712f6d6e927b5d9ac8aee2675c096"


def continuation(folder, thread, turn):
    """Match each wait by its cell in the same thread, then by tool call ID."""
    channel = folder / "app_protocol"
    started, completed, business = {}, {}, {}
    with (channel / "RX.jsonl").open("rb") as rx, (channel / "RX_TIMES.jsonl").open("rb") as times:
        for line, stamp in zip(rx, map(json.loads, times), strict=True):
            packet = json.loads(line)
            if packet.get("method") == "item/started":
                p = packet["params"]
                item = p["item"]
                if item["type"] == "mcpToolCall":
                    assert (p["threadId"], p["turnId"]) == (thread, turn)
                    assert item["id"] not in business and item["tool"] == "human_eye_local_refine"
                    business[item["id"]] = (stamp["at_ns"], item["arguments"])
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
                assert cell not in completed and at < stamp["at_ns"]
                assert args["max_tokens"] == {"3": 10000, "4": 5000}[cell]
                completed[cell] = (at, call, stamp["at_ns"], stamp["offset"], item["output"])
    assert not started
    return completed, business


def audit(slot, history, artec):
    folder = ROOT / "consumer/m001" / slot
    setup, = read(folder / "OWNED_INPUT.json")["cases"].values()
    ops = read(folder / "SERVICE_WIRE.json")["read_only_operations"]
    assert ops == setup["operations"] and "commit" in ops and not setup["operator_m4"]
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
    assert prompt == base.posted(history)["input"][0]["text"]
    calls, outputs, done, messages, visible, total = base.app_events(folder, turn, thread)
    waits, business = continuation(folder, thread, turn_id)
    user, = [(t,m) for t,m in messages if m["role"] == "user" and m["content"][0].get("text") == prompt]
    originals = images(user[1]["content"])
    assert originals == [digest(Path(i["path"]).read_bytes()) for i in ask["input"][1:]]
    final = (folder / "turn_1/FINAL.txt").read_text(encoding="utf-8").strip()
    last, = [m for _,m in messages if m.get("phase") == "final_answer"]
    assert visible[last["id"]] == (end, final) and last["content"][0]["text"] == final
    assert turn["terminal"]["items"][0]["text"] == final
    evidence, requests, bodies, files, received_text = [], [], [], {}, []
    assert len(originals) == 2 and set(originals).isdisjoint(read(HERE.parent / "m6_colour_file_delivery_103_review/WIRE.json")["artec" if artec else "lee"]["initial_images"])
    count = 7 if artec else 6
    assert len(calls) == len(outputs) == count + 1 and len(done) == count
    assert set(waits) == ({"3", "4"} if artec else set())
    prior = user[0]
    for req, reply, times in base.wire(folder):
        meta, args = [req["params"][k] for k in ("_meta", "arguments")]
        ids = meta["x-codex-turn-metadata"]
        assert (ids["thread_id"], ids["turn_id"], ids["sandbox_mode"]) == (thread, turn_id, "read-only")
        assert args["session_id"] == setup["session"]
        generated, call = calls.pop(meta["itemId"])
        received, content = outputs.pop(call)
        executed, actual = done.pop(meta["callId"])
        sent, returned = times["wire_sent_ns"], times["wire_returned_ns"]
        started, initial = business.pop(meta["callId"])
        assert args == initial == actual and prior < generated <= started <= sent <= returned <= executed
        continuation_info = None
        if isinstance(content, str):
            cell = re.match(r"Script running with cell ID (\d+)\n", content).group(1)
            assert sent < received < returned
            assert cell == str(req["id"])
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
        assert text == shown
        truncated = False
        received_text.append(shown)
        photos = body.get("images", [])
        assert images(reply) == images(content) == [row["sha256"] for row in photos]
        if photos:
            base.publish(body, folder, files)
            assert all(files[row["role"]]["sha256"] == row["sha256"] for row in photos)
        requests.append(args)
        bodies.append(body)
        evidence.append(dict(rpc=req["id"], execution=meta["callId"], call=call, op=args["op"],
                             generated=seconds(generated), started=seconds(started), sent=seconds(sent), returned=seconds(returned),
                             wait=continuation_info, received=seconds(received), status=body["status"],
                             full_characters=len(text), received_characters=len(shown), truncated=truncated,
                             request=args, service_ns=returned-sent, native_ns=body.get("native_wall_ns"),
                             response_text_sha256=digest(text.encode()), images=[row["role"] for row in photos]))
    assert not waits and not done and not business and len(evidence) == count <= win["both_questions_share_limit"] == setup["cap"] == 18
    gallery, check = bodies[:2]
    assert originals == [files[v]["sha256"] for v in ("front","oblique")]
    assert gallery["read_only"] and not gallery["strict_photo_constraint"]
    assert requests[1]["picture_ref"] == gallery["photos"]["front"]["picture_ref"]
    assert requests[1]["compare_surround_reference"] and check["classification"] == "base_colour"
    assert check["read_only"] and check["trial_unused"] and check["writes"] == 0
    assert check["strict_photo_constraint"] is False
    surround = check["surround_reference"]
    assert requests[1]["box"] == surround["selected_photo_box"]
    effect = surround["views"]["front"]["regions"]["outside_box"]
    assert effect["changed_pixels"] == effect["closer_only"] == (23 if artec else 421)
    assert effect["max_channel_delta_8bit"] == (8 if artec else 13)
    for view, measurements in surround["views"].items():
        for state_name, h in measurements["rgb_sha256"].items():
            assert h == files[view + "_" + state_name]["rgb"]
        assert files[view + "_source"]["rgb"] == files[view]["rgb"]
    assert "preserve_outside_photo_pixels" not in requests[1] and "protection" not in requests[1]
    assert check["protection_choice"]["selected"] is None
    assert requests[2] == check["next_requests"]["try_colour"]
    trial, view, review, save = bodies[2:6]
    assert gallery["texel_interpolation"] == check["identity"]["texel_interpolation"] == "Linear"
    assert trial["texel_interpolation"] == save["colour_delivery"]["texel_interpolation"] == "Linear"
    linear = check["footprint"]["linear_sampling"]
    assert linear["filter"] == "Linear" and linear["half_width_texels"] == 1
    assert linear["owners"] == (484 if artec else 430) and linear["ray_hits"] == 2 * linear["owners"]
    assert linear["native_faces"] == len(save["colour_delivery"]["faces"]) == (19 if artec else 13)
    if artec:
        repeat = bodies[6]
        assert requests[6] == save["next_requests"]["verify_saved"]
        assert repeat["status"] == "verified" and repeat["verified"] and repeat["verification_cache_hit"]
        assert not repeat["save_reapplied"] and repeat["saved_file_unchanged"]
        assert repeat["user_delivery"]["links"] == save["user_delivery"]["links"]
        assert repeat["verification"]["readback"] == save["verification"]["verification"]["readback"]
        assert repeat["saved_file"]["sha256"] == save["saved_sha256"]
    assert trial["protection"] == requests[2]["protection"] == "material_and_improvement"
    assert [x["status"] for x in bodies[2:6]] == ["previewed", "preview_view", "reviewed", "saved"]
    assert all(req["preview_ref"] == trial["preview_ref"] for req in requests[3:6] + bodies[3:6])
    assert all(x["changed_texels"] == 197 for x in bodies[2:6])
    assert evidence[3]["images"] == ["front_before", "front_preview", "target_angle_before", "target_angle_preview"]
    for name, camera in (("front", "front"), ("target_angle", "oblique")):
        for phase, predicted in (("before", "source"), ("preview", "candidate")):
            assert files[f"{name}_{phase}"]["rgb"] == files[f"{camera}_{predicted}"]["rgb"]
    assert requests[5] == review["next_requests"]["save"] and save["review_ref"] == review["review_ref"]
    files["saved"] = base.save_check(save, folder)
    assert trial["atlas_difference_texels_preserved"] + save["changed_texels"] == 197
    assert requests[3] == trial["next_requests"]["look"] and requests[4] == view["next_requests"]["review"]
    assert save["colour_photos"]["review_sha256"] == [files[r]["sha256"] for r in evidence[3]["images"]]
    assert save["operation_id"] == requests[5]["operation_id"]
    assert save["user_delivery"]["status"] == "complete" and not view["retention_blocked"]
    assert [i["rpc"] for i in evidence] == list(range(2, 2+count))
    assert [len(i["images"]) for i in evidence] == [2, 3, 0, 4, 0, 0] + ([0] if artec else [])
    for name in ("NATIVE", "TEXTURE"):
        a,b = [json.loads(read(folder/f"{name}_{stage}_APP.json")["response"]["result"]["result"].split("=",1)[1])
               for stage in ("BEFORE", "AFTER")]
        if name == "NATIVE":
            assert {k for k in a if a[k] != b[k]} == {"state_sha256", "static_sha256"}
        else:
            assert a["lights"] == b["lights"]
            x,y = [s["meshes"]["Registered surface"] for s in (a,b)]
            assert {k for k in x if x[k] != y[k]} == {"material_indices", "materials"}
            assert x["materials"][0] == y["materials"][0]
            pairs = zip(x["material_indices"],y["material_indices"],strict=True)
            assert len(x["material_indices"]) == (300000 if artec else 17684)
            assert [i for i,(m,n) in enumerate(pairs) if m != n] == save["colour_delivery"]["faces"]

    linked = save["user_delivery"]["links"]
    roles = ["front", "oblique", "front_preview", "target_angle_preview", "saved"]
    role_keys = ["registered_front", "registered_oblique", "repaired_front", "repaired_oblique", "editable_blend"]
    assert linked == {key: files[role]["path"] for key,role in zip(role_keys, roles, strict=True)}
    labels = {x["path"]: k for k,x in files.items()}
    links = [{"label": label, "role": labels[path], "path": path}
             for label, path in re.findall(r"\[([^\]]+)\]\(([^)]+)\)", final)]
    assert [item["role"] for item in links] == roles
    for k, f in files.items():
        p = Path(f["path"])
        f["path_seen_in_rpc"] = [i+2 for i,text in enumerate(received_text) if f["path"] in text]
        f["bytes"], f["nlink"] = p.stat().st_size, p.stat().st_nlink
        assert f["nlink"] == 1
        if k in roles:
            assert 7 in f["path_seen_in_rpc"]
    for role, preview in (("front", "front_before"), ("oblique","target_angle_before")):
        source = setup["photos"][role]
        assert files[role]["sha256"] == source["sha256"] == digest(Path(source["path"]).read_bytes())
        assert Path(source["path"]).stat().st_nlink == 1
        same_view = [role, role+"_source", preview]
        for k in same_view:
            files[k]["chunks"] = old.chunks(files[k])
        for key in ("idat_sha256", "non_text_chunks_sha256"):
            assert len({files[k]["chunks"][key] for k in same_view}) == 1
        assert files[role]["sha256"] != files[preview]["sha256"] == files[role+"_source"]["sha256"]

    # Frame the changed region from this run's actual linked PNG pair.
    centers = {}
    for role, repaired in (("front", "front_preview"), ("oblique", "target_angle_preview")):
        metrics = surround["views"][role]["regions"]["whole"]
        assert metrics["remaining_off_reference"] == metrics["farther_only"] == metrics["mixed_channels"] == 0
        assert files[repaired]["rgb"] == files[role+"_registered_reference"]["rgb"]
        with Image.open(files[role]["path"]) as before, Image.open(files[repaired]["path"]) as after:
            y,x = np.nonzero(np.any(np.asarray(before.convert("RGB")) != np.asarray(after.convert("RGB")),axis=2))
        assert len(x) == metrics["changed_pixels"] == metrics["closer_only"]
        centers[role] = [int(np.median(x)), int(np.median(y))]
    # Separate full stream sizes, which include initialization, from admitted calls.
    wire_bytes = {}
    for direction in ("IN","OUT"):
        sizes = {"stream":0, "business":0}
        for stream in (folder/"service_wire").glob("*/"+direction+".jsonl"):
            with stream.open("rb") as data:
                for line in data:
                    row = json.loads(line)
                    sizes["stream"] += len(line)
                    if row.get("method") == "tools/call" or "content" in (row.get("result") or {}):
                        sizes["business"] += len(line)
        wire_bytes[direction] = sizes
    wire_bytes["service_png"] = sum(files[k]["bytes"] for evt in evidence for k in evt["images"])
    wire_bytes["published"] = sum(files[k]["bytes"] for k in roles)
    costs = read(folder / "COSTS.json")
    assert all(total[k] == v for k,v in costs["turns"][0]["account_usage_delta"].items())
    assert not costs["closed_app"]["exit_code"] and not costs["released_port"]["any_listener"]
    assert not costs["panel_currency_cost_visible"]
    assert total["inputTokens"] + total["outputTokens"] == total["totalTokens"]
    comments = [dict(seconds=seconds(t),text=msg) for t,msg in visible.values() if t < end]
    assert any(evidence[1]["received"] < x["seconds"] < evidence[2]["generated"] and "197" in x["text"] for x in comments)
    assert any(evidence[3]["received"] < x["seconds"] < evidence[5]["generated"] and "保留" in x["text"] for x in comments)
    assert all(x in final for x in ("保留", str(save["changed_texels"]), "基础颜色" if not artec else "底色"))
    # One catalog query per App run is not a production RPC. Keep its attribution separate.
    ((catalog_item, (catalog_generated, catalog_id)),) = calls.items()
    assert list(outputs) == [catalog_id] and catalog_generated <= outputs[catalog_id][0] < t0 + int(evidence[0]["sent"]*1e9)
    with (folder / "app_protocol/RX.jsonl").open("rb") as rx:
        query, = [row["params"]["item"]["input"] for row in map(json.loads, rx)
                  if row.get("method") == "rawResponseItem/completed" and row["params"]["item"].get("id") == catalog_item]
    assert "ALL_TOOLS" in query and not images(outputs[catalog_id][1])
    return dict(slot=slot, thread=thread, turn=turn_id, start_ns=t0, terminal_ns=turn["turn_terminal_ns"],
                prompt=prompt, prompt_matches=history.as_posix(), attachments_changed=True, initial_images=originals,
                user_input_s=seconds(user[0]), operations=ops, sandbox_mode="read-only", cap=setup["cap"],
                catalog_query=query, calls=evidence, reason=check["reason"], layer_measurements=check["layers"],
                preview_count=1, changed_texels=save["changed_texels"], views=surround["views"],
                public_comments=comments, centers=centers, linear=linear, wire_bytes=wire_bytes, final_seconds=seconds(end), slot_seconds=costs["slot_wall_ns"]/1e9,
                service_seconds=sum(i["service_ns"] for i in evidence)/1e9,
                usage=total, literal_links=links, original_png_files=2, published=files)


if __name__ == "__main__":
    artec = audit("5110a957", HISTORY/"7a724b82", True)
    lee = audit("5f24c257", HISTORY/"d7238815", False)
    assert artec["terminal_ns"] < lee["start_ns"] and artec["thread"] != lee["thread"]
    totals = {k: v + lee["usage"][k] for k,v in artec["usage"].items()}
    data = dict(product=PRODUCT, artec=artec, lee=lee, total_usage=totals, money=None)
    (HERE/"WIRE.json").write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n", encoding="utf8", newline="\n")
    print(totals)
