"""Trace tool requests, model evidence, selection timing and exact user-facing image paths."""
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
import re

from PIL import Image

from custody import HERE, ROOT, PRODUCT, read
from native import checked, compare_views, rgb


def lines(path):
    with path.open("rb") as stream:
        yield from map(json.loads, stream)


def state(folder, name):
    packet = read(folder / (name + ".json"))
    assert packet["origin"] == "actual_unmodified_addon_TCP_queue"
    return packet["response"]["result"]["result"]


def transactions(channel, request_file, reply_file):
    tx = {r["id"]: r["params"] for r in lines(channel / request_file) if r.get("method") == "tools/call"}
    rx = {r["id"]: r["result"] for r in lines(channel / reply_file) if r.get("id") in tx}
    assert tx.keys() == rx.keys()
    for key, args in tx.items():
        yield key, args, rx[key]


def ordinary():
    table = read(ROOT / "engineering/ORDINARY_100.json")
    outcomes = {}
    for item in table["actual_ordinary_windows"]:
        folder = checked(item["result"]).parent
        key = folder.relative_to(ROOT / "engineering").as_posix()
        assert not item["native_close"]["any_listener"]
        checked(item["normal_stdio_close"])
        actual = transactions(folder / "production", "TX.jsonl", "RX.jsonl")
        sequence = []
        for entry, (rpc, params, response) in zip(item["wire"], actual, strict=True):
            packet = read(checked(entry["wire"]))
            request = params["arguments"]
            value = json.loads(response["content"][0]["text"])
            assert rpc == packet["rpc_id"] and request == packet["request"]
            assert value == packet["value"] and response.get("isError", False) == packet["is_error"]
            sequence.append(dict(
                id=rpc, op=request["op"], strict=request.get("preserve_outside_photo_pixels"),
                status=value.get("status"), reason=value.get("reason"),
                offered_trial="try_colour" in value.get("next_requests", {}),
                seconds=packet["wall_ns"] / 1e9,
            ))
        assert key not in outcomes
        outcomes[key] = sequence
    assert len(outcomes) == 30 and sum(map(len, outcomes.values())) == table["business_count"] == 166
    for folder in ("a_s1_001", "a_s2_001"):
        path = ROOT / "engineering" / folder / "texture"
        assert state(path, "NATIVE_BEFORE_STOCK") == state(path, "NATIVE_AFTER_STOCK")
        assert outcomes[folder + "/texture"][2]["status"] == "colour_preview_refused"
    for slot in ("b_f_005/texture", "b_t_005/holdout", "b_h_003/texture", "b_sh_003/shared"):
        path = ROOT / "engineering" / slot
        before = state(path, "NATIVE_BEFORE")
        assert before == state(path, "NATIVE_AFTER_FORECAST") == state(path, "NATIVE_AFTER_REPEAT")
        if (path / "AFTER_ACTUAL_REVERT.json").exists():
            assert before == state(path, "AFTER_ACTUAL_REVERT")
        first, second = [read(path / name)["value"]["surround_reference"]
                         for name in ("FORECAST.json", "FORECAST_REPEAT.json")]
        assert first["views"] == second["views"]
        assert first["renders_completed"] == 6 and second["cache_hit"] and second["renders_completed"] == 0
    for version, offered in (("004", True), ("005", False)):
        followup = outcomes[f"b_u_{version}/texture"][2:]
        assert [row["strict"] for row in followup] == [True, None, False]
        assert all(row["offered_trial"] == offered for row in followup)
    locked = outcomes["b_str_005/texture"]
    assert all(row["status"] == "error" for row in locked if row["op"] in ("preview_skin_colour", "commit"))
    return outcomes


def frame_hash(block):
    encoded = block["data"] if "data" in block else block["image_url"].split(",", 1)[1]
    data = b64decode(encoded, validate=True)
    assert data.startswith(b"\x89PNG\r\n\x1a\n")
    return sha256(data).hexdigest()


def app_transactions(folder):
    return [tr for path in (folder / "service_wire").iterdir()
            for tr in transactions(path, "IN.jsonl", "OUT.jsonl")]


def permissions(folder):
    setup, = read(folder / "OWNED_INPUT.json")["cases"].values()
    shell = read(folder / "THREAD_START.json")["sandbox"]["type"]
    allowed = sorted(read(folder / "SERVICE_WIRE.json")["read_only_operations"])
    assert shell == "readOnly" and allowed == sorted(setup["operations"])
    assert setup["editable"] and setup["new_strokes"] == 1 and setup["cap"] == 18
    assert read(checked(setup["product"]))["product"]["commit"] == PRODUCT
    for lane in ("NATIVE", "TEXTURE"):
        assert state(folder, lane + "_BEFORE_APP") == state(folder, lane + "_AFTER_APP")
    return dict(shell=shell, configured_operations=allowed, max_trials=setup["new_strokes"])


def fetch_events(folder, start):
    channel = folder / "app_protocol"
    events, calls, outputs, completed = [], {}, {}, {}
    offset = 0
    with (channel / "RX.jsonl").open("rb") as rx:
        for line, stamp in zip(rx, lines(channel / "RX_TIMES.jsonl"), strict=True):
            assert stamp["offset"] == offset and stamp["bytes"] == len(line)
            offset += len(line)
            entry = json.loads(line)
            params = entry.get("params") or {}
            item = params.get("item") or {}
            t = (stamp["at_ns"] - start) / 1e9
            kind = item.get("type")
            if entry.get("method") == "item/completed" and kind == "mcpToolCall":
                completed[item["id"]] = (t, item["arguments"])
            if entry.get("method") != "rawResponseItem/completed":
                continue
            if kind == "message" and item.get("role") in ("user", "assistant"):
                events.append((t, item))
            elif kind in ("custom_tool_call", "custom_tool_call_output"):
                pair = (params["threadId"], params["turnId"], item["call_id"])
                if kind == "custom_tool_call":
                    calls[item["id"]] = (t, pair)
                else:
                    assert pair not in outputs
                    outputs[pair] = (t, item["output"])
    return events, calls, outputs, completed


def verify_links(final, folder, offered):
    records = []
    for name in re.findall(r"\]\(([^\n)]+\.png)\)", final):
        path = Path(name[1:] if name.startswith("/D:/") else name)
        assert path.resolve().is_relative_to((folder / "delivery").resolve())
        available = path.is_file()
        if available:
            assert path in offered
            with Image.open(path) as photo:
                photo.load()
                assert photo.size == (1440, 1440)
        records.append(dict(path=name, opened=available, role=offered.get(path)))
    return records


def formal(label):
    folder = ROOT / "consumer/formal005" / label
    access = permissions(folder)
    cost, = read(folder / "COSTS.json")["turns"]
    posted, = [row for row in lines(folder / "app_protocol/TX.jsonl") if row.get("method") == "turn/start"]
    prompt = posted["params"]["input"][0]["text"]
    history = read(HERE.parent / "m6_selected_colour_footprint_099_review/RECEIPTS.json")["formal"][label]
    assert prompt == history["prompt"]
    events, calls, outputs, completed = fetch_events(folder, cost["posted_ns"])
    message, = [item for _, item in events if item["role"] == "user"
                and any(b.get("text") == prompt for b in item["content"])]
    originals = [frame_hash(b) for b in message["content"] if b["type"] == "input_image"]
    assert originals == history["initial_raw_user_images"]
    delivery = (folder / "turn_1/FINAL.txt").read_text("utf-8").strip()
    assert any(b.get("text", "").strip() == delivery for _, item in events
               if item["role"] == "assistant" for b in item["content"])
    commentary = [dict(seconds=t, text=b["text"]) for t, item in events
                  if item["role"] == "assistant" and item.get("phase") == "commentary"
                  for b in item["content"] if b.get("text")]
    catalog, = [row["description"] for _, output in outputs.values() for block in output
                if block.get("text", "").startswith("[{") for row in json.loads(block["text"])
                if row.get("name", "").endswith("human_eye_local_refine")]
    assert "if the user requires the full rendered image to stay pixel-identical" in catalog
    advertised = re.search(r"\bop: ([^;]+);", catalog).group(1)
    visible_operations = sorted(re.findall(r'"([^"]+)"', advertised))
    offered, scene, bodies = {}, [], []
    for rpc, params, response in app_transactions(folder):
        meta = params["_meta"]
        details = meta["x-codex-turn-metadata"]
        submitted, pair = calls[meta["itemId"]]
        assert pair[:2] == (details["thread_id"], details["turn_id"])
        executed, request = completed[meta["callId"]]
        assert request == params["arguments"]
        arrived, blocks = outputs[pair]
        assert submitted <= executed <= arrived
        content = response["content"]
        text = content[0]["text"]
        assert any(text in b.get("text", "") for b in blocks)
        body = json.loads(text)
        images = [frame_hash(b) for b in content if b["type"] == "image"]
        assert images == [frame_hash(b) for b in blocks if b["type"] == "input_image"]
        assert images == [row["sha256"] for row in body["images"]]
        artifact = body.get("surround_reference", body)["originals_delivery"]
        for row in artifact["files"]:
            offered[checked(row)] = row["role"]
        scene.append(dict(
            rpc=rpc, submitted_seconds=submitted, model_received_seconds=arrived, op=request["op"],
            comparison=request.get("compare_surround_reference"), strict=request.get("preserve_outside_photo_pixels"),
            box=request.get("box"), status=body["status"], reason=body.get("reason"),
            inline_roles=[row["role"] for row in body["images"]], text_bytes=len(text.encode("utf-8")),
        ))
        bodies.append(body)
    assert len(scene) == len(completed) == cost["business_attempts"] == 2
    gallery, assessment = bodies
    assert gallery["status"] == "appearance_gallery" and gallery["editable_region_registered"]
    assert assessment["strict_photo_constraint"] and assessment["writes"] == 0
    assert scene[-1]["comparison"] and scene[-1]["strict"]
    assert not assessment["colour_edit_authorized"] and not assessment.get("next_requests")
    assert not list((folder / "delivery").glob("*.blend"))
    views = compare_views(assessment)
    assert views["front"]["regions"]["outside_box"]["closer_only"] == 361
    links = verify_links(delivery, folder, offered)
    real_originals = {v: str(p) for p, v in offered.items() if v in ("front", "oblique")}
    assert set(real_originals) == {"front", "oblique"}
    for name, path in real_originals.items():
        assert sha256(rgb(Path(path)).tobytes()).hexdigest() == views[name]["rgb_sha256"]["source"]
    strict_user = "框外的成图像素逐个保持" in prompt
    assert strict_user == (label == "s02")
    return dict(
        prompt=prompt, explicitly_requires_identical_pixels=strict_user,
        shell_and_route=access, model_visible_operations=visible_operations,
        originals=originals, remarks_before_assessment=commentary, calls=scene,
        measures=views, geometry_material_and_pose_preserved=True, preview_count=0,
        user_links=links, published_originals=real_originals,
        literal_originals_open=sum(v["role"] in ("front", "oblique") for v in links),
        links_open=sum(v["opened"] for v in links), model_saves=0,
        final_s=(cost["final_ns"] - cost["posted_ns"]) / 1e9, usage=cost["account_usage_delta"],
    )


def app_control(label):
    folder = ROOT / "consumer/p005" / label
    assert not any(r.get("method") == "turn/start" for r in lines(folder / "app_protocol/TX.jsonl"))
    access = permissions(folder)
    records = []
    for _, params, reply in app_transactions(folder):
        body = json.loads(reply["content"][0]["text"])
        records.append(dict(op=params["arguments"]["op"], status=body["status"],
                            images=sum(b["type"] == "image" for b in reply["content"])))
    return dict(permissions=access, operations=records)


def verify_viewer(evidence):
    html = (ROOT / "VIEW.html").read_text("utf-8")
    scenes, _ = json.JSONDecoder().raw_decode(html.split("const data=", 1)[1])
    cold = read(HERE / "COLD.json")
    table = []
    for key, scene in zip(("s01", "s02", "full", "half", "holdout"), scenes, strict=True):
        if key in cold:
            views = cold[key]["views"]
            assert scene["actual"] and scene["box"] == cold[key]["box"]
            assert scene["count"] == cold[key]["changed_texels"]
        else:
            model = evidence[key]["formal"]
            views = model["measures"]
            assert not scene["actual"] and scene["box"] == model["calls"][1]["box"]
            assert scene["count"] == 195
        assert len(scene["images"]) == 6
        for role, view in views.items():
            region = view["regions"]["outside_box" if role == "front" else "whole"]
            assert scene["views"][role] == region
            for state, expected in view["rgb_sha256"].items():
                path = (ROOT / scene["images"][role + "_" + state]).resolve()
                assert path.is_relative_to(ROOT) and sha256(rgb(path).tobytes()).hexdigest() == expected
        table.append(dict(label=scene["name"], verified_images=6, actual_trial=scene["actual"]))
    return table


if __name__ == "__main__":
    evidence = {"ordinary": ordinary()}
    for label in ("s01", "s02"):
        qa = app_control(label)
        model = formal(label)
        assert qa["permissions"] == model["shell_and_route"]
        evidence[label] = dict(preflight=qa, formal=model)
    assert evidence["s01"]["preflight"]["operations"][-1]["status"] == "reverted"
    evidence["viewer"] = verify_viewer(evidence)
    (HERE / "RECEIPTS.json").write_text(json.dumps(evidence, indent=2, ensure_ascii=False) + "\n",
                                        encoding="utf-8", newline="\n")
