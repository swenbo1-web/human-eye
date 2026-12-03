"""Follow the 055 Fengchi measurements and original photographs through the ordinary client."""
import argparse
import base64
import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
for sibling in ("m6_readonly_model_review_054_review", "m6_bilateral_change_evidence_053_review"):
    sys.path.insert(0, str(HERE.parent / sibling))
import review053 as geometry
import review054 as wire

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-PAIRED-REVIEW-ENTRY-055")
PHOTOS = ROOT.with_name("M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052") / "presentation/verified_001/balanced"
PIN = "fab88a9af11258b67b72ddb8246dfb10445b712583a7657656cfc7eaf8e22300"
PRODUCTS = {"A": wire.PRODUCT, "B": "76c2894303c2310f8b74ea17767dd0e8b69d5fed"}
STAGES = {"numeric": "subtle", "mixed": "light", "photos": "balanced"}
WANTED = {"target_angle_preview": (896, 784), "portrait_preview": (1440, 1440)}
read = wire.read


def inventory():
    path = ROOT / "RAW_INVENTORY.json"
    assert wire.digest(path) == PIN
    rows = read(path)["files"]
    assert len(rows) == len({r["relative"] for r in rows}) == 2342
    for row in rows:
        source = (ROOT / row["relative"]).resolve(strict=True)
        assert source.is_relative_to(ROOT.resolve()) and source.stat().st_size == row["bytes"]
        assert wire.digest(source) == row["sha256"], source
    size = sum(r["bytes"] for r in rows)
    assert size == 1299592445
    return {"files": len(rows), "bytes": size, "sha256": PIN}


def client_and_custody(leaf, frames, arm):
    visible = read(leaf / "VISIBLE_CATALOG.json")["human_eye"]
    listings = [s["tools"] for _,e in frames for s in e.get("result", {}).get("data", [])
                if isinstance(s, dict) and s.get("name") == "human_eye"]
    tools, = listings
    assert set(visible) == set(tools) and len(tools) == 7
    assert all(all(tools[k][f] == v for f,v in row.items()) for k,row in visible.items())
    res = read(leaf / "RESULT.json")
    assert res["product"]["commit"] == PRODUCTS[arm]
    assert all(c["pids_absent"] for c in res["relay_shutdown"].values())
    close = res["app_close"]
    assert close["exit_code"] == 0 and close["readers_joined"] and not close["pids"] and not close["forced"]
    owner = read(leaf / "OWNER_EXIT.json")
    assert owner["process_reaped"] and owner["exit_code"] == 0 and not owner["released_port"]["any_listener"]
    before, after = [read(leaf / ("READBACK_" + s + ".json")) for s in ("BEFORE", "AFTER")]
    assert before["probe"] == after["probe"] and before["scope"] == after["scope"]
    wire.same_native_bytes(leaf / "NATIVE_BEFORE.npz", leaf / "NATIVE_AFTER.npz")
    assert not list((leaf / "delivery").glob("*.blend"))
    return visible


def preflight():
    result = {}
    for case in ("numeric","mixed","same","foreground","editable","unregistered","photos"):
        signatures, pictures, counts = [], [], []
        for arm in PRODUCTS:
            leaf = ROOT / "preflight" / ("images_001" if case == "photos" else "app_001") / arm / case
            tx, frames = wire.app(leaf)
            catalog = client_and_custody(leaf, frames, arm)
            assert not any(q["method"] == "turn/start" for q in tx)
            props = catalog["human_eye_local_refine"]["inputSchema"]["properties"]
            requests = [q for q in tx if q["method"] == "mcpServer/tool/call"]
            output = {e["id"]: e["result"] for _,e in frames if "result" in e}
            pngs = []
            for q in requests:
                args = q["params"]["arguments"]
                content = output[q["id"]]["content"]
                body = json.loads(content[0]["text"])
                if args.get("profile_detail") == "opposite_eye_change":
                    assert props["reference_ref"]["const"] == args["reference_ref"]
                    pair = body["bilateral_change"]
                    if case == "foreground":
                        assert pair["reason"] == "historical_live_reopen_does_not_match_pinned_draft"
                    elif case == "same":
                        assert pair["patch"]["nominal"]["within_numeric_resolution"] == 251
                pngs.extend(wire.png_key(item["data"]) for item in content if item["type"] == "image")
            if case not in ("editable", "unregistered"):
                for row in (catalog["human_eye_local_refine"],props["profile_detail"],props["reference_ref"]):
                    del row["description"]
                del props["reference_ref"]["const"]
            signatures.append(catalog)
            pictures.append(pngs)
            counts.append(len(requests))
        assert signatures[0] == signatures[1] and pictures[0] == pictures[1] and counts[0] == counts[1]
        result[case] = {"calls_per_arm": counts[0], "png_per_arm": len(pictures[0])}
    return result


def native_gain(leaf, pair):
    mask, centers, _, offsets = geometry.registration()
    axes = read(leaf / "OPPOSITE_EYE_DOSSIER.json")["angle_world"]
    meshes = []
    for role, name in (("before","comparative.blend"),("current","native/input.blend")):
        path = leaf / "profile_endpoints" / (role + ".npz")
        assert wire.digest(path) == pair["binding"][role + "_native_sha256"]
        assert wire.digest(leaf / name) == pair["binding"][role + "_file_sha256"]
        meshes.append(geometry.Native(path, axes))
    def heights(u,v):
        target = [m.height(centers["target"], u, v, 1) for m in meshes]
        refs = [m.height(centers["reference"], u, v, -1) for m in meshes]
        assert abs(refs[0]-refs[1]) < 1e-7
        return target, refs[1]
    changes = {}
    for i,j in np.argwhere(mask):
        u,v = (j-14)*.25, (i-6)*.25
        (before, current), ref = heights(u,v)
        changes[u,v] = abs(before-ref) - abs(current-ref)
    values = np.array(list(changes.values()))
    assert len(values) == pair["patch"]["common"]["valid"] == 251 and pair["patch"]["denominator"] == 377
    counts = [int(x.sum()) for x in (values > .008, values < -.008, abs(values) <= .008)]
    assert counts == [pair["patch"]["nominal"][k] for k in ("closer","farther","within_numeric_resolution")]
    candidates = [k for k in changes if abs(k[0]) < 3.5 and k != (0,0)]
    worst = min(candidates, key=changes.get)
    assert worst == (.75, -1.25) and pair["patch"]["status"] == "unknown"
    for role,(u,v) in (("center",(0.,0.)),("largest_nominal_decline",worst)):
        p = pair["representatives"][role]
        assert (p["toward_temple_mm"],p["up_mm"]) == (u,v)
        (before,current), _ = heights(u,v)
        refs = np.array([meshes[0].height(pos,u,v,-1) for pos in offsets])
        delta = abs(before-refs) - abs(current-refs)
        assert len(delta) == p["perturbations"]["qualified"] == 281
        np.testing.assert_allclose([delta.min(),delta.max()],p["perturbations"]["raw_sampled_change_mm"],atol=5e-5,rtol=0)
        assert delta.min() > .016 if role == "center" else delta.min() < -.016 and delta.max() > .016
        assert abs(p["nominal"]["change_toward_reference_mm"]-changes[u,v]) < 5e-5
    return {"comparable": len(changes), "nominal_counts": counts, "center_gain_mm": changes[0.,0.],
            "recheck_temple_up_mm": list(worst), "nominal_at_recheck_mm": changes[worst]}


def contains_result(text, body):
    try:
        obj = json.loads(text)
    except ValueError:
        return False
    return obj == body or isinstance(obj, list) and any(
        isinstance(p,dict) and p.get("type") == "text" and wire.is_same_json(p["text"],body) for p in obj)


def preview_summary(item, call):
    # The App's completed-tool summary and its raw model-input event have different payloads.
    block, = item["result"]["content"]
    assert block["type"] == "text"
    summary = block["text"]
    inner = json.loads(summary)["content"]
    matched = []
    requested = {r["sha256"]:r["role"] for r in call["body"]["images"] if r["role"] in WANTED}
    for row in inner:
        if row["type"] != "image":
            continue
        try:
            raw = base64.b64decode(row["data"], validate=True)
        except ValueError:
            continue
        digest = hashlib.sha256(raw).hexdigest()
        if digest in requested:
            matched.append(requested[digest])
    return {"seq":call["seq"],"text_bytes":len(summary.encode()),"requested_originals_found":matched,
            "ellipsis_in_encoded_image":any("…" in r.get("data","") for r in inner)}


def session(slot, arm, task, plan, native):
    leaf = ROOT / "formal/formal_001" / slot
    tx, frames = wire.app(leaf)
    client_and_custody(leaf, frames, arm)
    params, = [q["params"] for q in tx if q["method"] == "turn/start"]
    assert not any(q["method"] == "turn/interrupt" for q in tx)
    assert params["input"] == [{"type":"text","text":plan["prompts"][task],"text_elements":[]}]
    cfg = read(leaf / "EFFECTIVE_READONLY.json")
    assert (cfg["model"],cfg["reasoning_effort"],cfg["sandbox"]) == ("gpt-5.6-sol","medium","read-only")
    stages = read(ROOT / "geometry/INPUTS.json")["stages"]
    for role,name in (("base","comparative.blend"),(STAGES[task],"native/input.blend")):
        assert wire.digest(leaf/name) == stages[role]["source"]["sha256"]
    turn = read(leaf / "turn_1/TURN.json")
    calls,cap = wire.business(leaf,params["threadId"],turn["turn_id"])
    assert cap == 12 and all(c["ledger"]["wire_returned_ns"] for c in calls)
    posted = turn["posted_ns"]
    groups, receipts, started, ended = {}, {}, {}, {}
    by_id = {c["id"]:c for c in calls}
    app_summaries = []
    fragments, visible = defaultdict(str), []
    model_pictures = []
    final = final_at = usage = terminal = None
    for at,e in frames:
        p,kind = e.get("params",{}),e.get("method")
        if p.get("threadId") != params["threadId"]:
            continue
        if kind == "turn/completed" and p["turn"]["id"] == turn["turn_id"]:
            terminal = p["turn"]["status"]
        if p.get("turnId") != turn["turn_id"]:
            continue
        it = p.get("item",{})
        if it.get("type") == "mcpToolCall" and it["server"] == "human_eye":
            if kind == "item/started":
                started[it["id"]] = it["tool"]
            if kind == "item/completed":
                ended[it["id"]] = it["tool"]
                call = by_id[it["id"]]
                if task != "numeric" and call["args"].get("op") == "view_preview":
                    app_summaries.append(preview_summary(it,call))
        if kind == "rawResponseItem/completed" and it.get("type") == "custom_tool_call":
            groups[it["id"]] = it["call_id"]
        if kind == "rawResponseItem/completed" and it.get("type") == "custom_tool_call_output":
            receipts[it["call_id"]] = (at,it["output"])
            if isinstance(it["output"],list):
                model_pictures.extend((at,*wire.png_key(z["image_url"].split(",",1)[1])) for z in it["output"]
                                      if z["type"] == "input_image")
        if kind == "item/agentMessage/delta":
            fragments[p["itemId"]] += p["delta"]
            visible.append((at,p["itemId"],fragments[p["itemId"]]))
        if kind == "item/completed" and it.get("phase") == "final_answer":
            assert it["text"] == fragments[it["id"]] and final_at is None
            assert it.get("delivery") is None
            final,final_at = it["text"],at
        if kind == "thread/tokenUsage/updated":
            usage = p["tokenUsage"]["total"]
    assert terminal == "completed" and started == ended == {c["id"]:c["name"] for c in calls}
    assert final == (leaf/"turn_1/FINAL.txt").read_text("utf-8").strip() and usage
    # Check each model-received PNG against a production result that existed at the time.
    published, wanted = {}, {}
    for c in calls:
        for row, png in zip(c["body"].get("images",[]),c["pngs"],strict=True):
            assert (row["sha256"],row["bytes"]) == png
            published[png] = min(published.get(png,float("inf")), c["ledger"]["wire_returned_ns"])
            if row["role"] in WANTED:
                assert (row["width"],row["height"]) == WANTED[row["role"]]
                wanted[row["role"]] = png
    assert all(published[h,b] <= at for at,h,b in model_pictures)
    picture_receipt = {}
    picture_delay = {}
    if task != "numeric":
        assert set(wanted) == set(WANTED)
        for role, key in wanted.items():
            at = min(t for t,h,b in model_pictures if (h,b) == key)
            picture_receipt[role] = (at-posted)/1e9
            picture_delay[role] = (at-published[key])/1e9
        assert not re.search(r"(?:\]\(|https?://|file://|[A-Z]:[\\/]|data:image|\.png\b)",final,re.I)
        if slot == "s05":
            assert "整脸原图：修改前原图" in final
    pair_at = qualified_text = None
    pair = [c for c in calls if "bilateral_change" in c["body"]]
    if task != "photos":
        c, = pair
        evidence = c["body"]["bilateral_change"]
        assert evidence["binding"]["before_stage"] == "base" and evidence["binding"]["current_stage"] == STAGES[task]
        if task not in native:
            native[task] = native_gain(leaf,evidence)
        assert abs(evidence["representatives"]["center"]["nominal"]["change_toward_reference_mm"]
                   -native[task]["center_gain_mm"]) < 5e-5
        pair_at, parts = receipts[groups[c["group"]]]
        assert any(contains_result(z.get("text",""),c["body"]) for z in parts)
        score = read(ROOT/"audit"/(slot.upper()+"_ASSOCIATED_001.json"))
        marks = read(Path(score["language_sealed"]["path"]))["independent_claims"]
        times = []
        for topic in ("basis","center","review_site","alignment_limit","coverage"):
            mark = marks[topic]
            at = next(t for t,i,msg in visible if i == mark["item"] and mark["whole_phrase_first_seen"] in msg)
            assert mark["final_quote"] in final
            times.append(at)
        qualified_text = max(times)
        assert pair_at <= qualified_text <= final_at
        if arm == "B":
            first = calls[0]
            assert first["args"] == {**c["args"],"measurement_detail":"points"}
            assert first["body"]["error"] == "local_refine_operation_arguments_invalid" and not first["pngs"]
        else:
            assert calls[0]["args"]["op"] == "view_preview"
    else:
        assert not pair
    def since(at):
        return None if at is None else round((at-posted)/1e9,6)
    return {"arm":arm,"task":task,"thread":params["threadId"],"total_calls":len(calls),
            "errors":sum(bool(c["body"].get("error")) for c in calls),"first_scene":calls[0]["args"],
            "first_paired_result":bool(calls[0] in pair),"paired_evidence_s":since(pair_at),
            "complete_numeric_text_s":since(qualified_text),"final_s":since(final_at),
            "model_current_photo_receipts_s":picture_receipt, "model_png_count":len(model_pictures),
            "first_service_image_to_model_s":picture_delay,"completed_tool_photo_summaries":app_summaries,
            "complete_user_task_s":since(qualified_text) if task=="numeric" else None,
            "usage":usage, "current_photo_hashes":{r:k[0] for r,k in wanted.items()}}


def review():
    verified = inventory()
    controls = preflight()
    plan = read(ROOT / "intake/PLAN.json")
    native = {}
    slots = {s:session(s,a,t,plan,native) for s,a,t in plan["order"]}
    assert len({v["thread"] for v in slots.values()}) == 6
    assert sum(v["total_calls"] for v in slots.values()) == 26
    assert sum(v["model_png_count"] for v in slots.values()) == 36
    cards = [card for s in slots.values() for card in s["completed_tool_photo_summaries"]]
    assert len(cards) == 10 and all(card["text_bytes"] == 1048605 and not card["requested_originals_found"] for card in cards)
    assert 17.45 < slots["s03"]["first_service_image_to_model_s"]["portrait_preview"] < 17.46
    for field, value in (("inputTokens",498204),("cachedInputTokens",348288),
                         ("outputTokens",8886),("reasoningOutputTokens",3177)):
        assert sum(v["usage"][field] for v in slots.values()) == value
    originals = {}
    for role, size in WANTED.items():
        path = PHOTOS / (role.removesuffix("_preview")+".png")
        with Image.open(path) as im:
            im.load()
            assert im.size == size
        fingerprint = wire.digest(path)
        assert fingerprint == slots["s05"]["current_photo_hashes"][role] == slots["s06"]["current_photo_hashes"][role]
        originals[role] = {"path":path.as_posix(),"sha256":fingerprint,"pixels":size}
    return {"inventory":verified,"ordinary_preflights":controls,"native_geometry":native,
            "sessions":slots,"openable_archived_current_joint_draft_images":originals}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    dest = parser.parse_args().out
    data = json.dumps(review(),ensure_ascii=False,indent=2,allow_nan=False)+"\n"
    if dest:
        dest.write_text(data,encoding="utf-8",newline="\n")
    else:
        print(data)
