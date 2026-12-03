"""Reconcile the 056 final Markdown, model input, production PNGs and independently opened files."""
import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "m6_paired_review_entry_055_review"))
import review055 as prior

wire, read = prior.wire, prior.read
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-OPENABLE-ORIGINALS-056")
RENDERS = ROOT.parent / "M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052/presentation/verified_001"
PRODUCT = "d97baaebf2398c9a0d1c40da42271f50a811ce0e"
INVENTORY = "7af2960e3eea568544b9c47fb76f3d2e4bc2f8e3b08bdc0a08d9e5a671fe326d"
ROLES = {"target_angle_preview": "target_angle.png", "portrait_preview": "portrait.png"}


def inventory():
    path = ROOT / "RAW_INVENTORY.json"
    assert wire.digest(path) == INVENTORY
    record = read(path)
    files = record["files"]
    total = 0
    assert len({row["relative"] for row in files}) == len(files) == record["entries"] == 1814
    for row in files:
        item = (ROOT / row["relative"]).resolve()
        assert item.is_relative_to(ROOT.resolve()) and item == Path(row["path"]).resolve()
        assert item.stat().st_size == row["bytes"] and wire.digest(item) == row["sha256"], item
        total += row["bytes"]
    assert total == record["file_bytes"] == 1107164007
    return {"files": len(files), "bytes": total, "sha256": INVENTORY}


def preflight():
    replies = {}
    for batch, cases in [("base_001", ("photos","mixed")), ("candidate_002", ("photos","mixed","invalid","missing"))]:
        for case in cases:
            leaf = ROOT / "preflight" / batch / case
            tx, frames = wire.app(leaf)
            assert not any(x["method"] == "turn/start" for x in tx)
            result = read(leaf / "RESULT.json")
            assert result["product"]["commit"] == (prior.PRODUCTS["A"] if batch == "base_001" else PRODUCT)
            assert read(leaf / "OWNER_EXIT.json")["process_reaped"] and result["native_unchanged"]
            out = {e["id"]: e["result"] for _, e in frames if "result" in e}
            data = [out[q["id"]]["content"] for q in tx if q["method"] == "mcpServer/tool/call"]
            bodies = [json.loads(parts[0]["text"]) for parts in data]
            for parts, body in zip(data, bodies):
                wanted = [(i["sha256"], i["bytes"]) for i in body.get("images", [])]
                assert [wire.png_key(p["data"]) for p in parts if p["type"] == "image"] == wanted
            replies[batch,case] = bodies
    for case in ("photos","mixed"):
        old, = replies["base_001",case]
        assert "originals_delivery" not in old
        new = replies["candidate_002",case][-1]
        assert [x["sha256"] for x in old["images"]] == [x["sha256"] for x in new["images"]]
    first, repeat = replies["candidate_002","photos"]
    pubs = [b["originals_delivery"] for b in (first,repeat)]
    assert [p["new_files"] for p in pubs] == [2,0] and pubs[1]["reused_files"] == 2
    assert [f["path"] for f in pubs[0]["files"]] == [f["path"] for f in pubs[1]["files"]]
    assert all(repeat["work"][k] == 0 for k in ("baseline_renders_this_request","preview_renders_this_request"))
    assert all("originals_delivery" not in b for b in replies["candidate_002","mixed"][:2])
    invalid = replies["candidate_002","invalid"] + replies["candidate_002","missing"][-1:]
    assert len(invalid) == 4 and all(b["error"] and "originals_delivery" not in b for b in invalid)
    for ver, works in (("001",False),("002",True)):
        routes = read(ROOT / f"client/CANDIDATE_DESKTOP_SYNTAX_{ver}.json")["opened"]
        literal = [row for row in routes if row["syntax"] == "product_exact"]
        assert literal and all(row["bytesMatch"] is works for row in literal)
    return {"direct_calls": {"/".join(k): len(v) for k,v in replies.items()}, "reuse_new_files": 0,
            "first_literal_format_resolved": False, "final_literal_format_resolved": True,
            "negative_cases_without_links": [b["error"].split(":")[0] for b in invalid]}


def open_image(slot, leaf, stage, literal, item, route, after_exit):
    role = item["role"]
    path = Path(literal.group(2))
    assert path == Path(item["path"]) and path.parent == leaf / "review-originals" / wire.digest(leaf / "native/input.blend")
    assert role in ROLES and item["state"] == "current" and path.is_file()
    assert literal.group(0) == route["markdown"] and route["local"] and route["bytesMatch"] and not route["error"]
    assert path == Path(route["extracted_path"]) == Path(route["resolved"])
    native_file = RENDERS / stage / ROLES[role]
    opened = read(ROOT / "audit" / f"{slot}_exact_open" / (role + "_OPEN.json"))
    os_data = opened["actual_win_native_decoding"]
    assert opened["terminal"] == 0 and opened["opened_ended_ns"] > after_exit
    assert not os_data["administrator_token"] and os_data["windows_session"] == 1 and Path(os_data["path"]) == path
    assert wire.digest(path) == wire.digest(native_file) == item["sha256"] == os_data["sha256"]
    assert path.stat().st_size == item["bytes"] == os_data["bytes"]
    with Image.open(path) as image:
        assert image.format == "PNG" and image.size == prior.WANTED[role] == (os_data["width"],os_data["height"])
        pixel_hash = hashlib.sha256(image.convert("RGB").tobytes()).hexdigest()
    assert pixel_hash == os_data["rgb_sha256"]
    return {"role": role, "url": path.as_posix(), "dimensions": prior.WANTED[role], "bytes": item["bytes"],
            "sha256": item["sha256"], "rgb_sha256": pixel_hash, "opened_after_exit": True}


def session(slot, stage, historical_task):
    leaf = ROOT / "formal/formal_001" / slot
    tx, frames = wire.app(leaf)
    turn = read(leaf / "turn_1/TURN.json")
    params, = [q["params"] for q in tx if q["method"] == "turn/start"]
    old_tx = wire.packets(prior.ROOT / "formal/formal_001" / historical_task / "app_protocol/TX.jsonl")
    original, = [q["params"]["input"] for q in old_tx if q["method"] == "turn/start"]
    assert original == params["input"] and not any(q["method"] == "turn/interrupt" for q in tx)
    result = read(leaf / "RESULT.json")
    assert result["product"]["commit"] == PRODUCT and result["status"] == "answered"
    cfg = read(leaf / "EFFECTIVE_READONLY.json")
    assert (cfg["model"],cfg["reasoning_effort"],cfg["sandbox"]) == ("gpt-5.6-sol","medium","read-only")
    visible = read(leaf / "VISIBLE_CATALOG.json")["human_eye"]
    schema = visible["human_eye_local_refine"]["inputSchema"]["properties"]
    assert len(visible) == 7 and set(schema["op"]["enum"]) == {"measure","review","view_preview"}
    stages = read(prior.ROOT / "geometry/INPUTS.json")["stages"]
    for key, file in [(stage,"native/input.blend"),("base","comparative.blend")]:
        assert wire.digest(leaf/file) == stages[key]["source"]["sha256"]
    before, after = [read(leaf/f"READBACK_{state}.json") for state in ("BEFORE","AFTER")]
    assert before["probe"] == after["probe"] and before["scope"] == after["scope"]
    wire.same_native_bytes(leaf/"NATIVE_BEFORE.npz",leaf/"NATIVE_AFTER.npz")
    close, owner = result["app_close"], read(leaf/"OWNER_EXIT.json")
    assert not close["forced"] and close["readers_joined"] and not close["pids"] and close["exit_code"] == 0
    assert owner["process_reaped"] and owner["exit_code"] == 0 and not owner["released_port"]["any_listener"]
    assert all(z["pids_absent"] for z in result["relay_shutdown"].values()) and not list((leaf/"delivery").glob("*.blend"))
    after_exit = max(owner["released_port"]["observed_ns"], close["closed_ns"])
    calls, cap = wire.business(leaf,params["threadId"],turn["turn_id"])
    assert cap == 12 and all(c["ledger"]["wire_returned_ns"] for c in calls)
    actual = {c["id"]: c["name"] for c in calls}
    groups, receipts, started, ended, fragments, pictures = {}, {}, {}, {}, defaultdict(str), []
    final = (leaf / "turn_1/FINAL.txt").read_text("utf-8").strip()
    links = list(re.finditer(r"\[([^\]\n]+)\]\(([^)\n]+)\)", final))
    assert len(links) == 2
    linked_at, final_at, usage, terminal = {}, None, None, None
    for at, event in frames:
        kind, p = event.get("method"), event.get("params",{})
        if p.get("threadId") != params["threadId"]:
            continue
        if kind == "turn/completed" and p["turn"]["id"] == turn["turn_id"]:
            terminal = p["turn"]["status"]
        if p.get("turnId") != turn["turn_id"]:
            continue
        item = p.get("item",{})
        if item.get("type") == "mcpToolCall" and item["server"] == "human_eye":
            if kind == "item/started":
                started[item["id"]] = item["tool"]
            elif kind == "item/completed":
                ended[item["id"]] = item["tool"]
        if kind == "rawResponseItem/completed" and item.get("type") == "custom_tool_call":
            groups[item["id"]] = item["call_id"]
        if kind == "rawResponseItem/completed" and item.get("type") == "custom_tool_call_output":
            receipts[item["call_id"]] = (at,item["output"])
            if isinstance(item["output"],list):
                pictures.extend((at,wire.png_key(z["image_url"].split(",",1)[1])) for z in item["output"]
                                if z["type"] == "input_image")
        if kind == "item/agentMessage/delta":
            i = p["itemId"]
            fragments[i] += p["delta"]
            if all(m.group(0) in fragments[i] for m in links):
                linked_at.setdefault(i,at)
        if kind == "item/completed" and item.get("phase") == "final_answer":
            assert item["text"] == fragments[item["id"]] == final
            final_at, links_at = at, linked_at[item["id"]]
        if kind == "thread/tokenUsage/updated":
            usage = p["tokenUsage"]["total"]
    assert terminal == "completed" and final_at and usage and started == ended == actual
    emitted = {}
    for c in calls:
        for row, key in zip(c["body"].get("images",[]),c["pngs"],strict=True):
            assert (row["sha256"],row["bytes"]) == key
            emitted.setdefault(key,c["ledger"]["wire_returned_ns"])
    assert all(emitted[key] <= at for at,key in pictures)
    assert len(pictures) == sum(len(c["pngs"]) for c in calls) == (6 if stage == "balanced" else 10)
    published, = [c for c in calls if "originals_delivery" in c["body"]]
    data = published["body"]["originals_delivery"]
    assert data["status"] == "complete" and data["scene_writes"] == 0 and data["new_files"] == 2
    assert data["current_file_sha256"] == stages[stage]["source"]["sha256"]
    assert data["comparison_file_sha256"] == stages["base"]["source"]["sha256"]
    media_at, parts = receipts[groups[published["group"]]]
    assert any(all(f["markdown_link"] in z.get("text","") for f in data["files"]) for z in parts)
    assert all(any(t <= media_at and key == (f["sha256"],f["bytes"]) for t,key in pictures) for f in data["files"])
    assert published["ledger"]["wire_returned_ns"] <= media_at <= links_at <= final_at < after_exit
    routes = read(ROOT / f"audit/{slot}_DESKTOP_LITERAL_REPLAY.json")
    assert not routes["live_app_render_observed"] and not routes["user_click_observed"]
    exact_routes = [row for row in routes["opened"] if row["syntax"] == "product_exact"]
    decode = [open_image(slot,leaf,stage,m,f,k,after_exit)
              for m,f,k in zip(links,data["files"],exact_routes,strict=True)]
    assert {r["role"] for r in decode} == set(ROLES)
    pair, pair_at = None, None
    compares = [c for c in calls if "bilateral_change" in c["body"]]
    if stage == "light":
        comp, = compares
        pair_at, texts = receipts[groups[comp["group"]]]
        assert any(prior.contains_result(z.get("text",""),comp["body"]) for z in texts)
        pair = prior.native_gain(leaf,comp["body"]["bilateral_change"])
        assert all(x in final for x in ("0.458","0.75 mm","1.25 mm","66.6%","91 点","35 点","反转"))
    else:
        assert not compares
    def seconds(t):
        return round((t - turn["posted_ns"])/1e9,6) if t else None
    return {"slot":slot, "stage":stage, "calls":len(calls), "model_pngs":len(pictures), "opened":decode,
            "service_s":seconds(published["ledger"]["wire_returned_ns"]), "links_and_pngs_s":seconds(media_at),
            "both_visible_links_s":seconds(links_at), "final_s":seconds(final_at), "window_s":result["wall_ns"]/1e9,
            "paired_measurement_in_model_s":seconds(pair_at),"independent_native_comparison":pair,"tokens":usage}


def previous_requests():
    found = []
    for slot in ("s01","s02","s03"):
        leaf = prior.ROOT / "formal/formal_001" / slot
        calls, _ = wire.business(leaf,read(leaf/"THREAD_START.json")["thread"]["id"],read(leaf/"turn_1/TURN.json")["turn_id"])
        denied, = [c for c in calls if c["args"].get("profile_detail") == "opposite_eye_change"
                   and c["args"].get("measurement_detail") == "points"]
        valid, = [c for c in calls if "bilateral_change" in c["body"]]
        assert denied["body"]["error"] == "local_refine_operation_arguments_invalid"
        assert denied["seq"] < valid["seq"] and denied["args"] == {**valid["args"],"measurement_detail":"points"}
        found.append({"slot":slot,"denied_call":denied["seq"],"valid_call":valid["seq"],
                      "stage":valid["body"]["bilateral_change"]["binding"]["current_stage"]})
    return found


def next_question_check():
    geometry = prior.geometry
    leaf = ROOT / "formal/formal_001/s02"
    mask, centers, _, _ = geometry.registration()
    axes = read(leaf/"OPPOSITE_EYE_DOSSIER.json")["angle_world"]
    before, current = [geometry.Native(leaf/"profile_endpoints"/(k+".npz"),axes) for k in ("before","current")]
    u, v = .5, -.5
    assert mask[4,16] and not mask[11,16]
    ref = before.height(centers["reference"],u,v,-1)
    assert abs(ref-current.height(centers["reference"],u,v,-1)) < 1e-7
    change = abs(before.height(centers["target"],u,v,1)-ref) - abs(current.height(centers["target"],u,v,1)-ref)
    return {"stage":"light","basis":"base","temple_offset_mm":u,
            "lower":{"up_mm":v,"nominal_closer_mm":float(change),"registration_sensitivity_measured_here":False},
            "upper":{"up_mm":1.25,"comparable":False}}


def review():
    sessions = [session("s01","balanced","s05"), session("s02","light","s03")]
    assert len({i["sha256"] for s in sessions for i in s["opened"]}) == 4
    cost = Counter()
    for s in sessions:
        cost.update(s["tokens"])
    return {"implementation":"37dce0a9bdd0f9fd602353f7258cf8ad8e906175","product":PRODUCT,
            "inventory":inventory(),"preflight":preflight(),"accepted_tasks":2,"sessions":sessions,"tokens":dict(cost),
            "historical_points_rejections":previous_requests(),"next_question_private_lookup":next_question_check(),
            "live_desktop_preview_or_user_click_observed":False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path)
    args = parser.parse_args()
    result = json.dumps(review(),indent=2,ensure_ascii=False,allow_nan=False) + "\n"
    if args.output:
        args.output.write_text(result,encoding="utf-8",newline="\n")
    else:
        print(result,end="")
