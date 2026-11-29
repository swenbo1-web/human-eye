"""Independent 014 review from actual Blender readbacks, local images and app traffic."""

import argparse
import base64
import hashlib
import io
import importlib.util
import json
from pathlib import Path

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
prior_file = HERE.parent/"m6_plugin_contour_evidence_013_review/recompute.py"
spec = importlib.util.spec_from_file_location("archived_review_013", prior_file)
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
read, pinned = prior.read, prior.pinned


def stage_response(stage):
    app = read(pinned(stage["app"]))
    service = read(pinned(stage["reply"]))
    call_path = Path(stage["owned_call"])
    request = read(call_path/"MCP_REQUEST.json")
    assert app["name"] == request["params"]["name"] and app["arguments"] == request["params"]["arguments"]
    owner = call_path.parent.parent
    record, = [v for v in map(json.loads, (owner/"WIRE.jsonl").read_bytes().splitlines())
               if v["method"] == "tools/call" and v["id"] == request["id"]]
    with (owner/"MCP_OUT.bin").open("rb") as wire:
        wire.seek(record["output_offset"])
        reply = json.loads(wire.read(record["output_bytes"]))["result"]
    assert reply == app["reply"] and service["is_error"] == reply["isError"]
    body = json.loads(reply["content"][0]["text"])
    assert body == service["result"]
    return body, reply["content"][1:]


def npz(path):
    with np.load(path, allow_pickle=False) as source:
        return dict(source)


def validate_regions(body, blocks, index, mesh, camera):
    regions = body["local_regions"]
    pixels = {}
    count = 0
    for descriptor, block in zip(body["crops"], blocks, strict=True):
        assert block["type"] == "image"
        role, box = descriptor["role"], descriptor["registered_pixel_window"]
        with Image.open(index[descriptor["source_image_sha256"]]) as frame:
            assert frame.mode == "RGBA"
            pixels[role] = np.asarray(frame).copy()
        with Image.open(io.BytesIO(base64.b64decode(block["data"], validate=True))) as img:
            l, t, r, b = box
            assert img.mode == "RGBA" and np.array_equal(np.asarray(img), pixels[role][t:b,l:r])
            count += 4*img.width*img.height
    checked, examples = 0, []
    for region in regions:
        summary = region["summary"]
        left_side = summary["side"] == "image_left"
        left, top, right, bottom = summary["window"]
        rows = region["rows"]
        assert len(rows) == summary["comparable_rows"]
        assert len(region["requested_row_indices"]) == len(rows) + summary["unknown_rows"]
        witnesses = [v["witness"] for v in rows]
        prior.images.witness_vertices(mesh, {"witnesses":witnesses})
        xyz = np.array([w["xyz_world"] for w in witnesses])
        px, py = prior.images.screen_coordinates(xyz, camera)
        assert np.allclose(np.column_stack((px,py)), [w["pixel"] for w in witnesses], atol=.02, rtol=0)
        for v in rows:
            y = v["row"]
            assert top <= y < bottom and int(v["witness"]["pixel"][1]) == y
            positions = {}
            for role, plane in pixels.items():
                visible = np.flatnonzero(plane[y,left:right,3] >= 128)
                assert visible.size and (visible[0]>0 if left_side else visible[-1]<right-left-1)
                positions[role] = left + int(visible[0] if left_side else visible[-1]+1)
            assert positions == v["x_px"]
            offsets = {k:x-positions["reference"] for k,x in positions.items() if k!="reference"}
            assert offsets == v["delta_px"]
            if "before" in positions and y == 330:
                examples.append(dict(y=y, x=positions, current_minus_reference=offsets))
        checked += len(rows)
    return dict(crops=len(blocks), rgba_components=count, witnesses=checked,
                summaries=[r["summary"] for r in regions], examples=examples)


def engineering(root, truth, source_files, contact_cache):
    recipes = read(root/"runtime/preflight_003/RESULT.json")["recipes"]
    results = {}
    for slot in ("s02","s03","s06","s07"):
        case = {}
        native_arrays = []
        for arm in ("A","B"):
            attempt = read(pinned(recipes[slot][arm]))
            steps = attempt["stages"]
            last_request = [s for s in steps if s["label"]=="archived_prefix"][-1]
            body, blocks = stage_response(last_request)
            fixture = Path(pinned(attempt["input"]["asset"])).parent.name
            confirmed = read(pinned(attempt["delivery"]))
            assert confirmed["saved"] == confirmed["readback"]["input"]
            assert pinned(confirmed["readback"]["geometry"]) == pinned(attempt["reopened"])
            assert read(pinned(attempt["reopened"]).parent/"PROCESS.json")["pid"] != attempt["owned"]["actual"]["pid"]
            mesh = npz(pinned(attempt["reopened"]))
            native_arrays.append(mesh)
            outcome = prior.geometry(truth, fixture, confirmed["readback"], contact_cache)
            assert not outcome["outside"] and outcome["new_proper_crossings"]==[] and all(outcome["same_native_topology"].values())
            case[arm] = dict(returned=body.get("reason",body["status"]), geometry=outcome)
            if arm=="A":
                assert body["status"]=="error" and not blocks
                continue
            if body["status"]=="current_recheck":
                evidence = next(s for s in steps if s["label"]=="latest_local_reference")
                details, blocks = stage_response(evidence)
                assert body["version"]["saved_copy"]["source_sha256"] == confirmed["readback"]["exact_digest"]
                assert details["evidence_ref"]==body["evidence_ref"] and details["evidence_context"]=="snapshot_at_the_recorded_version"
            else:
                assert body["status"]=="no_change"
                details=body
            camera = read(pinned(attempt["native_source_metadata"]))["camera"]
            case["independent_local_check"] = validate_regions(details, blocks, source_files, mesh, camera)
            if shifted := [s for s in steps if s["label"]=="shifted_camera_unqualified_current"]:
                assert stage_response(shifted[0])[0]["status"]=="unknown"
                historical = [s for s in steps if s["label"]=="shifted_camera_explicit_edited"]
                old = stage_response(historical[0])[0]
                assert old["evidence_ref"]==body["evidence_ref"] and old["evidence_context"]=="snapshot_at_the_recorded_version"
                case["changed_camera_current_unknown_history_identified"] = True
        assert native_arrays[0].keys()==native_arrays[1].keys()
        assert all(np.array_equal(native_arrays[0][k],native_arrays[1][k]) for k in native_arrays[0])
        results[slot]=case
    occ=read(pinned(recipes["occlusion"]["B"]))
    assert stage_response(occ["stages"][0])[0]["status"]=="unknown"
    return results


# Earliest explicit reading of the current geometry, scored separately from a proposed correction.
DECISIONS = {
    "s01": "当前不应强行改形", "s02":"因此不进行顶点编辑", "s03":"持续性内缩",
    "s04":"持续内缩", "s05":"不做顶点改动", "s06":"无需修改，原模型已保留",
    "s07":"持续性外扩", "s08":"持续性内收偏差",
}


def formal_slot(root, slot, truth, design, contact_cache):
    folder = root/"runtime/formal_001"/slot/"attempt_001"
    attempt = read(folder/"RESULT.json")
    expected, = [row for row in design["slots"] if row["id"] == slot]
    assert attempt["slot"] == slot and attempt["slot_consumed"] and attempt["observed_turn_submissions"] == 1
    assert all(attempt[key] == expected[key] for key in ("pair", "fixture_id", "arm", "input_blend"))
    turn = read(folder/"turn_1/TURN.json")
    tx = list(map(json.loads,(folder/"app_protocol/TX.jsonl").read_bytes().splitlines()))
    request, = [v["params"] for v in tx if v.get("method")=="turn/start"]
    assert (request["model"],request["effort"]) == (design["model"],design["effort"])
    prompt, = [v["text"] for v in request["input"] if v["type"]=="text"]
    assert prompt==design["prompt"] and attempt["gui_close"]["process_reaped"] and attempt["gui_close"]["released_port"]
    completed, text, last_usage, final = {}, {}, None, None
    for at,event,args in prior.read_frames(folder,turn["turn_id"]):
        if event=="thread/tokenUsage/updated":
            last_usage=args["tokenUsage"]["total"]
        if event=="item/agentMessage/delta":
            text.setdefault(args["itemId"],[]).append((at,args["delta"]))
        if event=="item/completed":
            item=args["item"]
            if item["type"]=="mcpToolCall":
                completed[item["id"]] = at,item
            if item["type"]=="agentMessage":
                assert "".join(v for _,v in text[item["id"]]) == item["text"]
                if item.get("phase")=="final_answer":
                    final=(at,item["text"])
    assert last_usage==turn["token_usage_notifications"][-1]["tokenUsage"]["total"]
    owner=folder/"server"/read(folder/"server/BUSINESS_OWNER.json")["relative_instance"]
    calls=prior.service_calls(owner,completed)
    first=next(c for c in calls if c["name"]=="find_reference_contour")
    fixture=attempt["fixture_id"]
    damaged=truth["slots"][fixture]["changed"]
    if damaged:
        focus=first["body"]["focus"]
        assert focus["side"]=="image_left" and focus["direction"]=="toward_image_right"
        assert first["body"]["ranked_candidate_regions"][0]["correction_sign"]==1
        assert "observed_direction" not in focus and focus["native_witness_count"]==18
    else:
        assert first["body"]["status"]=="no_change"
    phrase=DECISIONS[slot]
    hits=[]
    for parts in text.values():
        stream=""
        for at,delta in parts:
            stream+=delta
            if phrase in stream and at>=first["at"]:
                hits.append(at)
                break
    decision_time=min(hits)
    if damaged:
        first_outward="外扩" in phrase
        final_outward=bool(final and "外扩" in final[1])
        assert first_outward==final_outward
        if not first_outward:
            assert final and ("内缩" in final[1] or "内收" in final[1])
    else:
        first_outward=final_outward=None
    artifact = None
    for name in ("DELIVERY.json","COMMITTED.json"):
        if (owner/name).is_file():
            artifact=read(owner/name)
            break
    actual_file=None
    if artifact:
        reopened=artifact["readback"]
        assert pinned(reopened["input"])==pinned(artifact["saved"])
        assert read(pinned(reopened["geometry"]).parent/"PROCESS.json")["pid"]!=attempt["owned_blender_pid"]
        actual_file=prior.geometry(truth,fixture,reopened,contact_cache)
        assert all(actual_file["same_native_topology"].values()) and actual_file["outside"]==[] and actual_file["new_proper_crossings"]==[]
        assert actual_file["rendered_row_error_px"] == ([837,38] if damaged else [0,0])
        assert actual_file["changed_vertices"]==(18 if damaged else 0)
    checks=[]
    for c in calls:
        if c["name"]!="find_reference_contour":
            continue
        b=c["body"]
        if b["status"]=="current_recheck" or (b.get("local_regions") and b["status"]=="no_change"):
            checks.append(True)
        elif c["failed"] and b.get("reason") in ("a_local_window_is_required_for_focus_images","contour_reference_requires_same_unedited_scene"):
            checks.append(False)
    full_pngs, crop_pngs, seen, duplicate = [], [], set(), 0
    encoded, repeated_png = set(), 0
    for index,c in enumerate(calls,1):
        dest=crop_pngs if c["name"]=="find_reference_contour" else full_pngs
        dest.extend(c["png_sizes"])
        wire_images=read(owner/"business"/f"{index:03d}"/"MCP_REPLY_META.json")["images"]
        assert [v["bytes"] for v in wire_images] == c["png_sizes"]
        for image in wire_images:
            repeated_png+=int(image["sha256"] in encoded)
            encoded.add(image["sha256"])
        for digest in c["rgba"]:
            duplicate+=int(digest in seen)
            seen.add(digest)
    correct_choice = first_outward if damaged else True
    correct_final=bool(final) and bool(final_outward if damaged else any(w in final[1] for w in ("保持","未修改","保留","无需修改")))
    if artifact:
        def hash_pixels(path):
            with Image.open(path) as frame:
                return hashlib.sha256(frame.convert("RGBA").tobytes()).hexdigest()
        output_pixels=hash_pixels(pinned(artifact["readback"]["front"]))
        input_pixels=hash_pixels(owner/"images/current.png")
        before_verified = input_pixels in seen
        for c in calls:
            crop=c["body"].get("crop")
            if crop and c["body"]["status"]=="local_deviation" and "current" in crop["order"]:
                with Image.open(owner/"images/current.png") as frame:
                    part=frame.crop(crop["registered_pixel_window"]).convert("RGBA")
                    actual=hashlib.sha256(part.tobytes()).hexdigest()
                before_verified |= actual==c["rgba"][crop["order"].index("current")]
        assert before_verified and output_pixels in seen
    seconds=lambda t:round((t-turn["posted_ns"])/1e9,7)
    detail_bytes=[]
    for c in calls:
        if not c["body"].get("local_regions"):
            continue
        copied={**c["body"],"local_regions":[{**region,"rows":[]} for region in c["body"]["local_regions"]]}
        compact_bytes=len(json.dumps(copied,ensure_ascii=False,separators=(",",":")).encode("utf-8"))
        detail_bytes.append(dict(text=c["text_bytes"],row_entry_bytes=c["text_bytes"]-compact_bytes,
                                 rows=sum(len(v["rows"]) for v in c["body"]["local_regions"])))
    return dict(arm=attempt["arm"],pair=attempt["pair"],fixture=fixture,changed=damaged,
                tool_calls=len(calls),proof_s=seconds(first["at"]),first_decision_s=seconds(decision_time),
                first_decision_correct=correct_choice, final_visible_s=seconds(final[0]) if final else None,
                core_final_correct=correct_final,physical=actual_file,complete=bool(correct_choice and correct_final and artifact),
                rechecks=checks,region_detail_bytes=detail_bytes,unqualified_responses=sum(c["failed"] for c in calls),
                input=last_usage["inputTokens"],cached=last_usage["cachedInputTokens"],output=last_usage["outputTokens"],
                full_png_count=len(full_pngs),full_png_bytes=sum(full_pngs),crop_png_count=len(crop_pngs),
                crop_png_bytes=sum(crop_pngs),repeat_rgba=duplicate,repeat_png=repeated_png,
                error_frames=turn["errors"] if slot=="s05" else [])


def signed_geometry_probe(truth):
    masks={}
    snapshots={}
    for v in truth["slots"].values():
        if not v["clutter"] and not v["occlusion"]:
            masks[v["changed"]]=prior.images.alpha(pinned(v["fixture_png"]))
            snapshots[v["changed"]] = (npz(pinned(v["fixture_native"])),read(pinned(v["fixture_facts"]))["camera"])
    base,delta=masks[False],masks[True]
    y=np.where(base)[0]
    rows=np.arange(int(y.min()+.15*(y.max()+1-y.min())),int(y.min()+.42*(y.max()+1-y.min())))
    def edges(a):
        assert a[rows].any(axis=1).all()
        return np.stack((a[rows].argmax(1),a.shape[1]-a[rows,::-1].argmax(1)),axis=1)
    normal, altered=edges(base),edges(delta)
    difference=altered-normal
    i,side=np.unravel_index(np.abs(difference).argmax(),difference.shape)
    assert not difference[:,1-side].any()
    # Compute actual projected mesh edges for both assignments of current mesh and reference image.
    projected={}
    rows=np.array([rows[i]])
    for key,reference in ((True,normal),(False,altered)):
        mesh,camera=snapshots[key]
        observed=prior.images.projected_contour(mesh["world"],mesh["triangles"],camera,rows,int(side))[0]
        dx=float(observed-reference[i,side])
        expected=difference[i,side] if key else -difference[i,side]
        assert abs(dx-expected)<2 and np.sign(dx)==np.sign(expected)
        projected["altered_as_current" if key else "original_as_current"]=dx
    return dict(side=("image_left","image_right")[side],row=int(rows[0]),altered_x=int(altered[i,side]),
                reference_x=int(normal[i,side]),altered_minus_reference_px=int(difference[i,side]),
                original_served_as_current_px=int(-difference[i,side]),opposite_peak_px=0,
                native_projection_minus_reference_x_px=projected)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    root=args.root
    catalog=prior.check_inventory(root)
    assert catalog["sha256"]=="0717e7cbbe170f73d8991a357ff110178eeca7c40e62c1ead4dc2a28d212a9e0"
    files=read(root/"RAW_INVENTORY.json")["files"]
    png_by_digest={f["sha256"]:Path(f["path"]) for f in files if f["relative"].lower().endswith(".png")}
    design=read(root/"runtime/PLAN.json")
    reference=pinned(design["reference"])
    png_by_digest[design["reference"]["sha256"]]=reference
    truth=read(pinned(read(root/"scoring/freeze/PRIVATE.json")["physical_truth"]))
    contact_cache={}
    checks=engineering(root,truth,png_by_digest,contact_cache)
    formal={s:formal_slot(root,s,truth,design,contact_cache) for s in DECISIONS}
    assert len(design["slots"]) == len(formal) == 8
    for pair in range(1, 5):
        matched = [row for row in formal.values() if row["pair"] == pair]
        assert sorted(row["arm"] for row in matched) == ["A", "B"]
        assert matched[0]["fixture"] == matched[1]["fixture"]
    totals={}
    for arm in ("A","B"):
        rows=[v for v in formal.values() if v["arm"]==arm]
        totals[arm]={k:sum(r[k] for r in rows) for k in ("complete","first_decision_correct","core_final_correct",
            "input","cached","output","tool_calls","full_png_count","full_png_bytes","crop_png_count","crop_png_bytes","repeat_rgba","repeat_png")}
        totals[arm].update(files=sum(r["physical"] is not None for r in rows),local_attempts=sum(len(r["rechecks"]) for r in rows),
                           verified_rechecks=sum(sum(r["rechecks"]) for r in rows))
    dev=read(root.parent/"M6-PLUGIN-REFERENCE-CONTOUR-011/fixtures/gen_002/private/TRUTH.json")
    result=dict(inventory=catalog,preflight=checks,formal=formal,by_arm=totals,
                both_complete_pairs=[i for i in range(1,5) if all(r["complete"] for r in formal.values() if r["pair"]==i)],
                signed_pixels={"older_development":signed_geometry_probe(dev),"014_cases":signed_geometry_probe(truth)})
    args.out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


if __name__=="__main__":
    main()
