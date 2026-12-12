"""Offline replay of the original App and service traffic for 101. No server calls."""
import json
import re
from base64 import b64decode
from hashlib import sha256
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101")
OLD = ROOT.parent / "M6-PLUGIN-COLOUR-SURROUND-REFERENCE-100/consumer/formal005"
COMMIT = "144c8cc57dbdebe6d6ad38fcdd9634f6c7308291"
EXTRA = "请保持周围皮肤本身的底色和形状。原灯光下如果周围画面有变化，只要更接近这份同部位参照、原来正常的地方没有变差，我可以接受。"


def read(path):
    return json.loads(path.read_bytes())


def digest(data):
    return sha256(data).hexdigest()


def posted(folder):
    tx = list(map(json.loads, (folder / "app_protocol/TX.jsonl").read_bytes().splitlines()))
    req, = [x for x in tx if x.get("method") == "turn/start"]
    return req["params"]


def images(blocks):
    return [digest(b64decode(b["data"] if "data" in b else b["image_url"].split(",", 1)[1], validate=True))
            for b in blocks if b["type"] in ("input_image", "image")]


def app_events(folder, turn, thread):
    channel = folder / "app_protocol"
    calls, outputs, done, messages, visible = {}, {}, {}, [], {}
    offset, usages, terminals = 0, [], []
    with (channel / "RX.jsonl").open("rb") as rx, (channel / "RX_TIMES.jsonl").open("rb") as timestamps:
        for line, stamp in zip(rx, map(json.loads, timestamps), strict=True):
            assert stamp["offset"] == offset and stamp["bytes"] == len(line)
            offset += len(line)
            t, packet = stamp["at_ns"], json.loads(line)
            method, p = packet.get("method"), packet.get("params") or {}
            item = p.get("item") or {}
            if method in ("item/completed", "rawResponseItem/completed", "thread/tokenUsage/updated"):
                assert (p["threadId"], p["turnId"]) == (thread, turn["turn_id"])
            if method == "rawResponseItem/completed":
                if item["type"] == "custom_tool_call":
                    calls[item["id"]] = (t, item["call_id"])
                if item["type"] == "custom_tool_call_output":
                    assert item["call_id"] not in outputs
                    outputs[item["call_id"]] = (t, item["output"])
                if item["type"] == "message" and item["role"] in ("user", "assistant"):
                    messages.append((t, item))
            if method == "item/completed":
                if item["type"] == "mcpToolCall":
                    done[item["id"]] = (t, item["arguments"])
                if item["type"] == "agentMessage":
                    visible[item["id"]] = (t, item["text"])
            if method == "thread/tokenUsage/updated":
                usages.append(p["tokenUsage"])
            if method == "turn/completed":
                terminals.append((t, p["turn"]))
    assert terminals == [(turn["turn_terminal_ns"], turn["terminal"])]
    assert turn["terminal"]["status"] == "completed" and turn["turn_id"] == turn["terminal"]["id"]
    total = usages[-1]["total"]
    assert all(sum(x["last"][k] for x in usages) == n for k, n in total.items())
    return calls, outputs, done, messages, visible, total


def wire(folder):
    rows = []
    for port in sorted((folder / "service_wire").iterdir()):
        ins = (port / "IN.jsonl").read_bytes()
        requests = [x for x in ins.splitlines(keepends=True) if json.loads(x).get("method") == "tools/call"]
        replies = {}
        for x in (port / "OUT.jsonl").read_bytes().splitlines(keepends=True):
            row = json.loads(x)
            if "content" in (row.get("result") or {}):
                assert row["id"] not in replies
                replies[row["id"]] = x
        routes = map(json.loads, (port / "ROUTE.jsonl").read_bytes().splitlines())
        for raw, route in zip(requests, routes, strict=True):
            assert route["routing"] == "admitted" and route["tool"] == "human_eye_local_refine"
            assert raw == ins[route["offset"]:route["offset"] + route["bytes"]]
            req = json.loads(raw)
            rows.append((req, replies.pop(req["id"]), digest(raw), int(port.name)))
        assert not replies
    clocks = read(folder / "PHASE_AND_BUDGET.json")["all"]
    stamps = read(folder / "FORMAL_STOCK_AND_CLOCKS.json")["formal_requests"]
    for (req, rx, sha, pid), times, fields in zip(rows, clocks, stamps, strict=True):
        assert times["admitted"] and times["wrapper_pid"] == pid and times["request_id"] == str(req["id"])
        assert sha == times["sha256"] == fields["request_sha256"] and digest(rx) == fields["response_sha256"]
        yield req, json.loads(rx)["result"]["content"], times


def publish(body, folder, files):
    for photo in body.get("surround_reference", body)["originals_delivery"]["files"]:
        path = Path(photo["path"])
        assert path.resolve().is_relative_to((folder / "delivery").resolve())
        assert path.stat().st_size == photo["bytes"] and digest(path.read_bytes()) == photo["sha256"]
        with Image.open(path) as im:
            assert im.format == "PNG" and im.size == (1440, 1440)
            rgb = digest(im.convert("RGB").tobytes())
        files[photo["role"]] = dict(path=path.as_posix(), sha256=photo["sha256"], rgb=rgb)


def save_check(saved, folder):
    v = saved["verification"]
    assert v["verified"] and not v["save_reapplied"] and v["saved_file_unchanged"]
    assert v["operation_id"] == saved["operation_id"] and v["save_receipt"]["preview_ref"] == saved["preview_ref"]
    path, cold = Path(saved["path"]), v["verification"]["readback"]
    assert path.parent == folder / "delivery" and path == Path(cold["path"])
    assert cold["pid"] != saved["saved_host_pid"] and len(cold["checks"]) == 7 and all(cold["checks"].values())
    assert digest(path.read_bytes()) == saved["saved_sha256"] == v["saved_file"]["sha256"]
    return dict(path=path.as_posix(), sha256=saved["saved_sha256"], cold_pid=cold["pid"])


def state(folder, strict, faces):
    for name in ("NATIVE", "TEXTURE"):
        before, after = [json.loads(read(folder / f"{name}_{stage}_APP.json")["response"]["result"]["result"]
                                    .split("=", 1)[1]) for stage in ("BEFORE", "AFTER")]
        if strict:
            assert before == after
        elif name == "NATIVE":
            assert {k for k in before if before[k] != after[k]} == {"state_sha256", "static_sha256"}
        else:
            a, b = [x["meshes"]["Registered surface"] for x in (before, after)]
            assert {k for k in a if a[k] != b[k]} == {"material_indices", "materials"}
            assert a["materials"][0] == b["materials"][0] and before["lights"] == after["lights"]
            pairs = zip(a["material_indices"], b["material_indices"], strict=True)
            assert len(faces) == 13 and [i for i, (x, y) in enumerate(pairs) if x != y] == faces


def audit(slot, kind):
    folder = ROOT / "consumer/m001" / slot
    strict = kind == "strict"
    setup, = read(folder / "OWNED_INPUT.json")["cases"].values()
    ops = read(folder / "SERVICE_WIRE.json")["read_only_operations"]
    assert ops == setup["operations"] and ("commit" in ops) == (not strict)
    assert setup["editable"] and setup["new_strokes"] == 1
    assert read(Path(setup["product"]["path"]))["product"]["commit"] == COMMIT
    win, turn = read(folder / "MODEL_WINDOW.json"), read(folder / "turn_1/TURN.json")
    posted_ns = turn["posted_ns"]
    assert win["absolute_deadline_ns"] - win["begin_ns"] == 480_000_000_000
    assert win["begin_ns"] <= posted_ns <= turn["final_ns"] < turn["turn_terminal_ns"] <= win["absolute_deadline_ns"]

    def seconds(t):
        return round((t - posted_ns) / 1e9, 6)

    ask = posted(folder)
    assert dict(ask, input=ask["input"][:1]) == read(folder / "turn_1/PROMPT.json") and ask["threadId"] == win["thread_id"]
    assert (ask["model"], ask["effort"]) == ("gpt-5.6-sol", "medium")
    prompt = ask["input"][0]["text"]
    base = posted(OLD / ("s02" if strict else "s01"))["input"][0]["text"]
    assert prompt == base + (EXTRA if kind == "explicit" else "")
    calls, outputs, done, messages, visible, total = app_events(folder, turn, ask["threadId"])
    user, = [m for _, m in messages if m["role"] == "user" and m["content"][0].get("text") == prompt]
    originals = images(user["content"])
    assert originals == [digest(Path(x["path"]).read_bytes()) for x in ask["input"][1:]]
    history = read(HERE.parent / "m6_colour_surround_reference_100_review/RECEIPTS.json")
    assert originals == history["s01"]["formal"]["originals"] == history["s02"]["formal"]["originals"]
    final = (folder / "turn_1/FINAL.txt").read_text(encoding="utf-8").strip()
    last, = [m for _, m in messages if m.get("phase") == "final_answer"]
    assert visible[last["id"]] == (turn["final_ns"], final) and last["content"][0]["text"] == final
    assert turn["terminal"]["items"][0]["text"] == final
    catalog, = [entry["description"] for _, blocks in outputs.values() for b in blocks
                if b.get("text", "").startswith("[{") for entry in json.loads(b["text"])
                if entry.get("name", "").endswith("human_eye_local_refine")]
    assert "Leave protection undecided" in catalog and "one authorized reversible colour trial" in catalog
    advertised = sorted(re.findall(r'"([^"]+)"', re.search(r'\bop: ([^;]+);', catalog).group(1)))
    assert advertised == sorted(set(ops) | {"commit"})
    schema = digest(catalog.replace(setup["session"], "{session}").encode())

    evidence, requests, bodies, files = [], [], [], {}
    prior = posted_ns
    for req, reply, times in wire(folder):
        params = req["params"]
        meta, args = params["_meta"], params["arguments"]
        ids = meta["x-codex-turn-metadata"]
        assert ids["thread_id"] == ask["threadId"] and ids["turn_id"] == turn["turn_id"]
        assert ids["sandbox_mode"] == "read-only" and args["session_id"] == setup["session"]
        generated, call = calls[meta["itemId"]]
        received, content = outputs[call]
        executed, actual = done.pop(meta["callId"])
        sent, returned = times["wire_sent_ns"], times["wire_returned_ns"]
        assert prior < generated <= sent <= returned <= executed <= received < turn["final_ns"]
        prior = received
        text = reply[0]["text"]
        assert any(text in b.get("text", "") for b in content)
        body = json.loads(text)
        photos = body.get("images", [])
        assert images(reply) == images(content) == [row["sha256"] for row in photos]
        if photos:
            publish(body, folder, files)
            assert all(files[row["role"]]["sha256"] == row["sha256"] for row in photos)
        requests.append(args)
        bodies.append(body)
        evidence.append(dict(rpc=req["id"], execution=meta["callId"], call=call, op=args["op"],
                             generated=seconds(generated), sent=seconds(sent), returned=seconds(returned),
                             received=seconds(received), status=body["status"], bytes=len(text.encode()),
                             images=[row["role"] for row in photos]))
    assert not done and len(evidence) == (3 if strict else 6) <= win["both_questions_share_limit"] == 18
    gallery, check, trial = bodies[:3]
    assert originals == [files[v]["sha256"] for v in ("front", "oblique")]
    assert gallery["read_only"] and gallery["editable_region_registered"] and not gallery["strict_photo_constraint"]
    assert not any({"protection", "preserve_outside_photo_pixels"} & req.keys() for req in requests[:2])
    assert requests[1]["picture_ref"] == gallery["photos"]["front"]["picture_ref"]
    assert requests[1]["compare_surround_reference"] and check["classification"] == "base_colour"
    assert check["read_only"] and check["trial_unused"] and check["writes"] == 0 and not check["strict_photo_constraint"]
    choice, surround = check["protection_choice"], check["surround_reference"]
    assert requests[1]["box"] == surround["selected_photo_box"]
    assert choice["selected"] is None and not choice["trial_started"]
    assert choice["conditions"]["material_and_improvement"]["met"] and not choice["conditions"]["exact_photo"]["met"]
    effect = choice["original_lighting_outside_box"]
    assert effect["changed_pixels"] == effect["closer_only"] == 363 and effect["max_channel_delta_8bit"] == 14
    for view, measurements in surround["views"].items():
        for state_name, h in measurements["rgb_sha256"].items():
            assert h == files[view + "_" + state_name]["rgb"]
        assert files[view + "_source"]["rgb"] == files[view]["rgb"]
    assert requests[2] == check["next_requests"]["check_strict" if strict else "try_colour"]
    assert trial["protection"] == requests[2]["protection"]
    notice, = [dict(seconds=seconds(t), text=msg) for t, msg in visible.values()
               if evidence[1]["received"] < seconds(t) < evidence[2]["generated"]]
    if strict:
        assert trial["status"] == "colour_preview_refused" and trial["strict_photo_constraint"]
        assert trial["trial_unused"] and not trial["temporary_live_colour_write"] and not trial["writes"]
        assert trial["reason"] == "original_light_pixels_changed_outside_box"
        assert not list((folder / "delivery").glob("*.blend"))
        assert all(fragment in final for fragment in ("底色", "363", "14/255", "1054,406"))
        assert surround["views"]["front"]["witness"]["xy_top_left"] == [1054, 406]
    else:
        view, review, save = bodies[3:]
        assert [x["status"] for x in bodies[2:]] == ["previewed", "preview_view", "reviewed", "saved"]
        assert all(req["preview_ref"] == trial["preview_ref"] for req in requests[3:] + bodies[3:])
        assert all(x["changed_texels"] == 195 for x in bodies[2:])
        assert evidence[3]["images"] == ["front_before", "front_preview", "target_angle_before", "target_angle_preview"]
        for name, old in (("front", "front"), ("target_angle", "oblique")):
            for phase, predicted in (("before", "source"), ("preview", "candidate")):
                assert files[f"{name}_{phase}"]["rgb"] == files[f"{old}_{predicted}"]["rgb"]
        assert requests[-1] == review["next_requests"]["save"] and save["review_ref"] == review["review_ref"]
        files["saved"] = save_check(save, folder)
    state(folder, strict, [] if strict else save["colour_delivery"]["faces"])

    labels = {x["path"]: k for k, x in files.items()}
    links = [{"label": label, "role": labels[path]} for label, path in re.findall(r"\[([^\]]+)\]\(([^)]+)\)", final)]
    assert len(links) == {"ordinary": 7, "strict": 4, "explicit": 5}[kind]
    cited = [files[x["role"]] for x in links if x["label"] in ("正面原图", "斜侧原图", "原始正面图", "原始斜侧图")]
    assert [x["rgb"] for x in cited] == [files[v]["rgb"] for v in ("front", "oblique")]
    exact = sum(h == f["sha256"] for h, f in zip(originals, cited, strict=True))
    assert exact == (0 if kind == "explicit" else 2)
    costs = read(folder / "COSTS.json")
    assert all(total[k] == v for k, v in costs["turns"][0]["account_usage_delta"].items())
    assert not costs["closed_app"]["exit_code"] and not costs["released_port"]["any_listener"]
    return dict(slot=slot, thread=ask["threadId"], turn=turn["turn_id"], start_ns=posted_ns,
                terminal_ns=turn["turn_terminal_ns"], prompt=prompt, shell="read-only", operations=ops,
                advertised_operations=advertised, normalized_tool_description_sha256=schema,
                box=requests[1]["box"], calls=evidence, initial_protection=None, outside=effect,
                pretrial_message=notice, choice=trial["protection"], trial_count=int(not strict),
                final_seconds=seconds(turn["final_ns"]), slot_seconds=costs["slot_wall_ns"] / 1e9,
                business_seconds=round(sum(x["returned"] - x["sent"] for x in evidence), 5),
                usage=total, literal_links=links, original_png_files=exact, original_rgb=2, published=files)


if __name__ == "__main__":
    report = {k: audit(v, k) for k, v in (("ordinary", "061283f9"), ("strict", "3f180c07"), ("explicit", "3b853ceb"))}
    rows = list(report.values())
    assert len({row["normalized_tool_description_sha256"] for row in rows}) == 1
    assert len({row["thread"] for row in rows}) == 3 and report["ordinary"]["operations"] == report["explicit"]["operations"]
    assert all(x["terminal_ns"] < y["start_ns"] for x, y in zip(rows, rows[1:]))
    report["total_usage"] = {k: sum(x["usage"][k] for x in rows) for k in rows[0]["usage"]}
    (HERE / "MODEL.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf8", newline="\n")
