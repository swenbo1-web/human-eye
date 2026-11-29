"""Recheck frozen 013 geometry, actual consumer tool traffic, text clocks, and usage."""

import argparse
import base64
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import re
import sys

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_contour_edge_012_review"))
from intersections import common_scale, scan

image_source = HERE.parent / "m6_plugin_reference_contour_011_review/recompute.py"
spec = importlib.util.spec_from_file_location("sleeve_images", image_source)
images = importlib.util.module_from_spec(spec)
spec.loader.exec_module(images)
read = images.read

# Actual successful return that establishes the finding, and text milestone used in 013.
# Numbers refer to observed service receipts. They are not input to a model or solver.
MILESTONES = {
    "s01": (4, "无需修改"), "s02": (2, "目前不应改动"), "s03": (3, "向外偏出"),
    "s04": (5, "向外鼓出"), "s05": (3, "我不改动顶点"), "s06": (1, "我将保留模型不改"),
    "s07": (1, "持续向外偏"), "s08": (3, "局部外鼓"),
}


def pinned(ref):
    path = Path(ref["path"])
    assert path.stat().st_size == ref["bytes"] and images.digest(path) == ref["sha256"], path
    return path


def check_inventory(root):
    index = root / "RAW_INVENTORY.json"
    entries = read(index)["files"]
    assert len(entries) == len({r["relative"] for r in entries})
    for row in entries:
        assert pinned(row).resolve() == (root / row["relative"]).resolve()
    return dict(files=len(entries), bytes=sum(r["bytes"] for r in entries), sha256=images.digest(index))


def alpha_error(path, truth):
    rows = np.asarray(truth["visible_deviation_rows"])
    box, side = truth["evaluation_clip"], truth["plotting_side_column"]
    ref = images.outer_pixels(images.alpha(pinned(truth["reference"])), rows, box, side)
    observed = images.outer_pixels(images.alpha(path), rows, box, side)
    return int(np.abs(observed - ref).sum())


def geometry(truth, name, reopened, contact_cache):
    case = truth["slots"][name]
    with np.load(pinned(case["fixture_native"])) as fp, np.load(pinned(reopened["geometry"])) as fq:
        before, after = dict(fp), dict(fq)
    changed = np.flatnonzero(np.any(before["local"].view(np.uint32) != after["local"].view(np.uint32), axis=1))
    topology = {key: np.array_equal(before[key], after[key]) for key in
                ("edges", "loops", "polys", "triangles", "polygon_ids")}
    with np.load(pinned(truth["domain"])) as mask:
        leaked = changed[~mask["permitted"][changed]]
    rows = np.flatnonzero(np.any(before["triangles"] != after["triangles"], axis=1))
    additions = []
    if changed.size and not rows.size:
        key = tuple(hashlib.sha256(arr.tobytes()).digest() for arr in
                    (before["world"], after["world"], after["triangles"], changed))
        if key not in contact_cache:
            scale = common_scale((before["world"], after["world"]))
            old = set(scan(before["world"], before["triangles"], changed, scale)[0])
            new = set(scan(after["world"], after["triangles"], changed, scale)[0])
            contact_cache[key] = sorted(new-old)
        additions = contact_cache[key]
    elif rows.size:
        additions = None
    losses = [alpha_error(pinned(x), truth) for x in (case["fixture_png"], reopened["front"])]
    return dict(changed_vertices=len(changed), outside=leaked.tolist(), same_native_topology=topology,
                triangle_rows_changed=rows.tolist(), polygons_for_changed_rows=sorted(set(before["polygon_ids"][rows].tolist())),
                new_proper_crossings=additions, rendered_row_error_px=losses)


def check_engineering(root, contact_cache):
    sections = {}
    for group in ("development", "holdout"):
        base = root / "engineering" / group
        truth = read(pinned(read(base/"write_score/RESULT.json")["truth"]))
        results = {}
        for name, slot in truth["slots"].items():
            folder = base / "attempt_001" / name
            case = read(folder/"CASE.json")
            if (folder/"CASE_RECOVERED.json").exists():
                case = read(folder/"CASE_RECOVERED.json")
            info = read(pinned(case["live"]["analysis"]))
            action = "unknown" if slot["occlusion"] else ("local_deviation" if slot["changed"] else "no_change")
            assert info["status"] == action
            item = {"status": action}
            if slot["occlusion"]:
                assert not case.get("after") and not (folder/"analyze/result.blend").exists()
            else:
                item.update(geometry(truth, name, case["after"], contact_cache))
                assert not item["outside"] and all(item["same_native_topology"].values()) and item["new_proper_crossings"] == []
                if slot["changed"]:
                    left, top, right, bottom = info["focus"]["window"]
                    x, y = np.asarray(truth["deviation_points_xy"]).T
                    assert np.all((left <= x) & (x < right) & (top <= y) & (y < bottom))
                    with np.load(pinned(case["before"]["geometry"])) as before:
                        images.witness_vertices(before, info["focus"])
                    item.update(located_points=int(x.size), source_witnesses=len(info["focus"]["witnesses"]),
                                step=info["contact_summary"]["selected_fraction"],
                                full_preview_new_pairs=info["contact_summary"]["full_new_contacts"])
                    first, last = item["rendered_row_error_px"]
                    assert first > 0 and last < first/2 and item["changed_vertices"] > 0
                else:
                    assert item["changed_vertices"] == 0 and item["rendered_row_error_px"] == [0, 0]
            results[name] = item
        sections[group] = results
    return sections


def read_frames(folder, turn):
    data = (folder / "app_protocol/RX.jsonl").read_bytes()
    offsets = (folder / "app_protocol/RX_TIMES.jsonl").read_bytes().splitlines()
    previous, boundary = 0, 0
    for line in offsets:
        record = json.loads(line)
        assert record["offset"] == boundary and record["at_ns"] >= previous
        previous = record["at_ns"]
        end = boundary + record["bytes"]
        event = json.loads(data[boundary:end])
        boundary = end
        args = event.get("params", {})
        if args.get("turnId", args.get("turn", {}).get("id")) == turn:
            yield record["at_ns"], event.get("method"), args
    assert boundary == len(data)


def content_match(original, visible):
    blocks = original["content"]
    if blocks == visible:
        return "direct"
    assert len(visible) == 1 and visible[0]["type"] == "text"
    expected = json.dumps({"content": blocks, "isError": original.get("isError", False)},
                          ensure_ascii=False, separators=(",", ":"))
    text = visible[0]["text"]
    if text == expected:
        return "serialized"
    hit, = re.finditer(r"…(\d+) chars truncated…", text)
    assert expected.startswith(text[:hit.start()]) and expected.endswith(text[hit.end():])
    assert len(expected) == len(text) - len(hit[0]) + int(hit[1])
    return "truncated_display"


def service_calls(owner, completed):
    calls = []
    with (owner/"MCP_IN.bin").open("rb") as sent, (owner/"MCP_OUT.bin").open("rb") as received:
        for record in map(json.loads, (owner/"WIRE.jsonl").read_bytes().splitlines()):
            if record["method"] != "tools/call":
                continue
            sent.seek(record["input_offset"])
            request = json.loads(sent.read(record["input_bytes"]))
            received.seek(record["output_offset"])
            reply = json.loads(received.read(record["output_bytes"]))
            assert request["id"] == reply["id"] == record["id"]
            params = request["params"]
            call_id = params["_meta"]["callId"]
            when, item = completed[call_id]
            assert params["name"] == item["tool"] and params["arguments"] == item["arguments"]
            original = reply["result"]
            match = content_match(original, item["result"]["content"])
            source_text = [c["text"] for c in original["content"] if c["type"] == "text"]
            body = json.loads(source_text[0])
            sizes, pixel_digests = [], []
            for block in original["content"]:
                if block["type"] != "image":
                    continue
                raw = base64.b64decode(block["data"], validate=True)
                sizes.append(len(raw))
                with Image.open(io.BytesIO(raw)) as image:
                    assert image.mode == "RGBA"
                    pixel_digests.append(hashlib.sha256(image.tobytes()).hexdigest())
            calls.append(dict(id=call_id, name=item["tool"], args=item["arguments"], at=when, body=body,
                              display=match, text_bytes=sum(len(s.encode("utf-8")) for s in source_text),
                              png_sizes=sizes, rgba=pixel_digests, failed=original.get("isError", False)))
    assert len({r["id"] for r in calls}) == len(calls) == len(completed)
    return calls


def assess_proof(slot, call):
    assert not call["failed"]
    body = call["body"]
    if call["name"] == "find_reference_contour":
        assert body["source"]["source_sha256"] and body["evidence_ref"] and not call["png_sizes"]
        if slot in ("s03", "s07"):
            assert body["focus"]["side"] == "image_left" and body["focus"]["direction"] == "toward_image_right"
            assert body["focus"]["native_witness_count"] == 18
        else:
            assert body["status"] == "no_change" and not body.get("focus")
            assert all(side["observed_owned_rows"] == side["attempted_rows"] == 24 for side in body["visibility"].values())
    else:
        markers = {"s01": ("'mask_iou': 1.0", "'xor_pixels': 0"),
                   "s04": ("320 328 670 313 670 -15 0", "330 323 674 308 674 -15 0"),
                   "s05": ("'alpha_mismatch_pixels': 0", "'alpha_max_abs': 0.0"),
                   "s08": ("325 326 310 -16 672 672 0", "330 324 308 -16 674 674 0")}
        assert all(word in body["stdout"] for word in markers[slot])


def inspect_reopened_crop(owner, brief):
    """Use the model's original public window on the actual saved result; no private row labels."""
    receipt = read(owner/"COMMITTED.json")
    assert brief["source"]["source_sha256"] == receipt["public"]["before_sha256"]
    assert receipt["readback"]["exact_digest"] == receipt["public"]["after_sha256"]
    assert receipt["public"]["before_sha256"] != receipt["public"]["after_sha256"]
    box = brief["focus"]["window"]
    files = (owner/"images/reference.png", owner/"images/current.png", pinned(receipt["readback"]["front"]))
    hits, edges = [], []
    for path in files:
        with Image.open(path) as im:
            mask = np.asarray(im.crop(box))[:, :, 3] >= 128
        # A left edge on the crop border has unknown position in this view of the image.
        hits.append(mask.any(axis=1) & ~mask[:, 0])
        edges.append(np.argmax(mask, axis=1))
    valid = np.logical_and.reduce(hits)
    offsets = [np.abs(edge[valid]-edges[0][valid]) for edge in edges[1:]]
    return dict(window=box, total_rows=len(valid), comparable_rows=int(valid.sum()),
                edge_error_sum_px=[int(v.sum()) for v in offsets], peak_px=[int(v.max()) for v in offsets])


def review_slot(root, slot, truth, contact_cache):
    folder = root/"runtime/formal_recovery_001"/slot/"attempt_001"
    attempt = read(folder/"RESULT.json")
    owner = folder/"server"/read(folder/"server/BUSINESS_OWNER.json")["relative_instance"]
    turn = read(folder/"turn_1/TURN.json")
    posted = turn["posted_ns"]
    submissions = [v["params"] for v in map(json.loads, (folder/"app_protocol/TX.jsonl").read_bytes().splitlines())
                   if v.get("method") == "turn/start"]
    request, = submissions
    design = read(root/"runtime/PLAN.json")
    assert request["model"] == design["model"] and request["effort"] == design["effort"]
    assert [v["text"] for v in request["input"] if v["type"]=="text"] == [design["prompt"]]
    assert attempt["gui_close"]["process_reaped"] and attempt["gui_close"]["released_port"]
    completed, deltas, meters, final = {}, {}, [], None
    for at, event, params in read_frames(folder, turn["turn_id"]):
        if event == "item/completed":
            item = params["item"]
            if item["type"] == "mcpToolCall":
                completed[item["id"]] = at, item
            if item["type"] == "agentMessage":
                assert "".join(s for _, s in deltas[item["id"]]) == item["text"]
                if item.get("phase") == "final_answer":
                    final = at
        if event == "item/agentMessage/delta":
            deltas.setdefault(params["itemId"], []).append((at, params["delta"]))
        if event == "thread/tokenUsage/updated":
            meters.append((at, params["tokenUsage"]["total"]))
    assert meters[-1][1] == turn["token_usage_notifications"][-1]["tokenUsage"]["total"]
    calls = service_calls(owner, completed)
    ordinal, phrase = MILESTONES[slot]
    proof = calls[ordinal-1]
    assess_proof(slot, proof)
    moments = []
    for chunks in deltas.values():
        prefix = ""
        for at, piece in chunks:
            prefix += piece
            if at >= proof["at"] and phrase in prefix:
                moments.append(at)
                break
    decision = min(moments)
    delivered = (owner/"DELIVERY.json").exists()
    artifact = read(owner/("DELIVERY.json" if delivered else "COMMITTED.json"))
    reopened = artifact["readback"]
    assert pinned(artifact["saved"]) == pinned(reopened["input"])
    assert read(pinned(reopened["geometry"]).parent/"PROCESS.json")["pid"] != attempt["owned_blender_pid"]
    mesh = geometry(truth, attempt["fixture_id"], reopened, contact_cache)
    if delivered:
        call, = [c for c in calls if c["name"] == "blender_deliver" and c["body"]["saved_sha256"] == artifact["saved"]["sha256"]]
        assert call["png_sizes"] and len(call["rgba"]) == 2
    else:
        apply, = [c for c in calls if c["name"] == "blender_apply" and c["body"].get("saved_sha256") == artifact["saved"]["sha256"]]
        with Image.open(pinned(reopened["front"])) as im:
            after_digest = hashlib.sha256(im.convert("RGBA").tobytes()).hexdigest()
        call = next(c for c in calls if c["at"] >= apply["at"] and after_digest in c["rgba"])
    observed = [dict(order=i, args=c["args"], error=c["body"].get("reason")) for i,c in enumerate(calls,1)
                if c["name"] == "find_reference_contour" and c["failed"]]
    assert mesh["outside"] == []
    before, after = mesh["rendered_row_error_px"]
    geometry_ok = (all(mesh["same_native_topology"].values()) and mesh["new_proper_crossings"] == []
                   and (after < before / 2 if before else mesh["changed_vertices"] == 0))
    assert geometry_ok == (slot != "s08")
    assert (turn["terminal"]["status"] == "completed" and final is not None) == (slot != "s06")
    quality = geometry_ok and final is not None
    def seconds(t):
        return round((t-posted)/1e9, 7) if t is not None else None
    early = [c for c in calls if c["at"] <= proof["at"]]
    return dict(arm=attempt["arm"], fixture=attempt["fixture_id"], pair=attempt["pair"], decision_correct=True,
                geometry=mesh, final_present=final is not None, complete=quality, tool_calls=len(calls),
                proof_s=seconds(proof["at"]), decision_s=seconds(decision), final_s=seconds(final),
                file_and_proof_received_s=seconds(call["at"]), usage=meters[-1][1],
                local_ref_errors=observed, compact_first_reply_text_bytes=proof["text_bytes"] if attempt["arm"]=="B" else None,
                through_first_proof=dict(calls=len(early), body_text_bytes=sum(c["text_bytes"] for c in early),
                                         png_bytes=sum(sum(c["png_sizes"]) for c in early)),
                existing_verified_window=inspect_reopened_crop(owner, proof["body"]) if slot in ("s03","s07") else None,
                body_text_bytes=sum(c["text_bytes"] for c in calls), pngs=sum(len(c["png_sizes"]) for c in calls),
                png_bytes=sum(sum(c["png_sizes"]) for c in calls),
                truncated_app_events=sum(c["display"]=="truncated_display" for c in calls))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    inventory = check_inventory(args.root)
    assert inventory["sha256"] == "99cde2961cad77330f94a86656b28e9cad207fab9f97ba3d0c573dcc9c69455a"
    cache = {}
    engineering = check_engineering(args.root, cache)
    truth = read(pinned(read(args.root/"engineering/holdout/write_score/RESULT.json")["truth"]))
    slots = {s: review_slot(args.root, s, truth, cache) for s in MILESTONES}
    startup = [read(f) for f in (args.root/"runtime/formal_001").glob("s*/attempt_*/RESULT.json")]
    assert len(startup) == 16 and all(v["observed_turn_submissions"] == 0 for v in startup)
    pairs = []
    for number in range(1,5):
        a,b = sorted((s for s in slots.values() if s["pair"]==number), key=lambda s:s["arm"])
        assert a["fixture"] == b["fixture"]
        pairs.append(dict(pair=number, both_complete=a["complete"] and b["complete"],
                          evidence_earlier_s=a["proof_s"]-b["proof_s"], decision_earlier_s=a["decision_s"]-b["decision_s"],
                          artifact_earlier_s=a["file_and_proof_received_s"]-b["file_and_proof_received_s"] if a["complete"] and b["complete"] else None,
                          final_earlier_s=a["final_s"]-b["final_s"] if a["complete"] and b["complete"] else None))
    good = {p["pair"] for p in pairs if p["both_complete"]}
    same_quality = {}
    for arm in ("A", "B"):
        selected = [s for s in slots.values() if s["pair"] in good and s["arm"]==arm]
        totals = {k:sum(s["usage"][k] for s in selected) for k in ("inputTokens","cachedInputTokens","outputTokens")}
        totals["uncached_input"] = totals["inputTokens"]-totals["cachedInputTokens"]
        same_quality[arm] = totals
    result = dict(inventory=inventory, engineering=engineering, earlier_zero_submission_launches=len(startup),
                  formal=slots, pairs=pairs, same_quality=same_quality)
    args.out.write_text(json.dumps(result, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()
