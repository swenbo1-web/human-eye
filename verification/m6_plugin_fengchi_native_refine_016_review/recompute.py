"""Review Fengchi 016 from the received frames, native data and independently reopened fixtures."""

import argparse
import base64
from collections import Counter
import hashlib
import importlib.util
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location(
    "evidence_review", HERE.parent/"m6_plugin_contour_evidence_013_review/recompute.py")
archive = importlib.util.module_from_spec(spec)
spec.loader.exec_module(archive)
read, pinned = archive.read, archive.pinned


def arrays(path):
    with np.load(path, allow_pickle=False) as pack:
        return dict(pack)


def bit_equal(a, b):
    return a.dtype == b.dtype and a.shape == b.shape and a.tobytes() == b.tobytes()


def compare_arrays(first, second):
    assert first.keys() == second.keys()
    assert all(bit_equal(first[k], second[k]) for k in first)
    return len(first)


def rgb(source):
    with Image.open(source) as image:
        return np.array(image.convert("RGB"))


def changed(a, b):
    mask = a != b
    return int(np.count_nonzero(mask.reshape((len(mask), -1)).any(axis=1)))


def preflight(root):
    base = root/"runtime/preflight_002"
    pre = read(base/"RESULT.json")
    catalogs = {k:read(pinned(v)) for k,v in pre["catalogs"].items()}
    assert catalogs["A"]["blender_native"] == catalogs["B"]["blender_native"]
    assert set(catalogs["A"]) == {"blender_native"} and set(catalogs["B"]["human_eye_observe"]) == {"observe_eye_region"}
    results = {}
    for arm in ("A","B"):
        folder = base/arm
        receipt = read(pinned(pre["arms"][arm]))
        assert receipt["status"] == "pass" and receipt["model_submissions"] == 0
        initial = arrays(folder/"audit/initial/NATIVE.npz")
        saved, = folder.glob("connector/*/audit_007/snapshot/NATIVE.npz")
        restored, = folder.glob("connector/*/audit_008/snapshot/NATIVE.npz")
        snapshot, restore = arrays(saved), arrays(restored)
        reopen = read(root/f"fixtures/private/preflight_reopen_002/{arm}/RECEIPT.json")
        pinned(reopen["input"])
        assert reopen["pid"] != receipt["owned_blender_pid"]
        remote = arrays(pinned(reopen["survey"]["native"]))
        for a,b in (("local","vertices_local"),("corner_normal","corner_normals"),
                    ("attr_7","packed_corner_normals"),("edges","edges"),("loop_vertex","loop_vertex_indices")):
            assert np.array_equal(snapshot["m000_"+a], remote[b]), a
        assert changed(initial["m000_local"], snapshot["m000_local"]) > 0
        assert bit_equal(initial["m000_local"], restore["m000_local"])
        normals = initial["m000_corner_normal"].astype(float)
        after = restore["m000_corner_normal"].astype(float)
        assert np.min(np.linalg.norm(normals,axis=1)) > 0 and np.min(np.linalg.norm(after,axis=1)) > 0
        angles = np.degrees(np.arctan2(np.linalg.norm(np.cross(normals,after),axis=1), (normals*after).sum(axis=1)))
        results[arm] = dict(verified_saved_reopen=True, restored_changed_coordinates=0,
                            decoded_corner_normals_changed=changed(normals,after),
                            stored_normal_rows_changed=changed(initial["m000_attr_7"],restore["m000_attr_7"]),
                            sharp_edge_flags_changed=changed(initial["m000_attr_18"],restore["m000_attr_18"]),
                            restored_max_normal_angle_deg=float(angles.max()),
                            restored_normal_angles_over_0_01_deg=int((angles > .01).sum()))
    observer = read(base/"OBSERVER_PIXELS.json")["actual_B"]
    responses = [read(pinned(ref)) for ref in read(base/"B/RESULT.json")["calls"]]
    replies = [c["reply"] for c in responses if c["tool"] == "observe_eye_region"]
    pixels, crops = 0, 0
    for row, reply in zip(observer, replies, strict=True):
        image, = [c for c in reply["content"] if c["type"] == "image"]
        blob = base64.b64decode(image["data"], validate=True)
        assert blob == pinned(row["image"]).read_bytes()
        board = rgb(io.BytesIO(blob))
        for cut in row["exact_source_crops"]:
            x,y,w,h = cut["window_px"]
            x0,y0,x1,y1 = cut["board_window_px"]
            source = rgb(pinned(cut["full_image"]))[y:h,x:w]
            assert np.array_equal(source,board[y0:y1,x0:x1])
            pixels += source.size
            crops += 1
    assert observer[0]["version"] != observer[1]["version"]
    for before,after in (("before_observer","after_observer"),("before_compare","after_compare")):
        compare_arrays(arrays(base/"B/audit"/before/"NATIVE.npz"),arrays(base/"B/audit"/after/"NATIVE.npz"))
    return dict(arms=results, common_tools=sorted(catalogs["A"]["blender_native"]), crops=crops, rgb_components=pixels)


def fixture(root):
    private = root/"fixtures/private"
    old = read(private/"original_survey/RECEIPT.json")
    old_copy = read(private/"reopened/RECEIPT.json")
    corrected = read(private/"reopened_003/RECEIPT.json")
    original, revised = pinned(old["input"]), pinned(corrected["input"])
    public = read(root/"fixtures/PUBLIC.json")
    public3 = read(root/"fixtures/PUBLIC_003.json")
    assert revised == pinned(public3["current_blend"])
    assert pinned(public["guide"]).read_bytes() == pinned(public3["guide"]).read_bytes()
    assert read(pinned(public["view_config"])) == read(pinned(public3["view_config"]))
    assert public["prompt"] == public3["prompt"]
    count = compare_arrays(arrays(pinned(old["survey"]["native"])),arrays(pinned(corrected["survey"]["native"])))
    compare_arrays(arrays(pinned(old_copy["survey"]["native"])),arrays(pinned(corrected["survey"]["native"])))
    def packs(receipt):
        return Counter(p["sha256"] for i in receipt["survey"]["images"] for p in i["packed"])
    assert packs(old_copy) == packs(corrected) and not (packs(corrected) - packs(old))
    backing = [value for image in corrected["survey"]["images"] if image["packed"]
               for value in [image["file"],*image["packed_file_hints"]]]
    assert all(v.replace("\\","/").startswith("//textures/") and ".." not in v for v in backing)
    assert len(backing) == 8
    n_rgb = 0
    for first,last,key in (("original_frames","reopened_003","frames"),
                           ("studio_original","studio_reopened_003","studio_frames")):
        a = read(private/first/"RECEIPT.json")[key]
        b = read(private/last/"RECEIPT.json")[key]
        assert a.keys() == b.keys()
        for view in a:
            assert np.array_equal(rgb(pinned(a[view]["image"])),rgb(pinned(b[view]["image"])))
            n_rgb += 1
    labels = ("Face_EyeSymmetry_v18", "OrbitSkin_SeamMatched_v21")
    old_handlers = read(private/"names_before_003/RECEIPT.json")["ordinary_offline_handlers"]
    for name in labels:
        assert name in old_handlers["native_python"]["result"]
        assert name not in json.dumps(corrected["ordinary_offline_handlers"],ensure_ascii=False)
    return dict(source_sha256=hashlib.sha256(original.read_bytes()).hexdigest(), revision_sha256=public3["current_blend"]["sha256"],
                equal_native_arrays=count, equal_RGB_views=n_rgb, identical_used_packed_textures=sum(packs(corrected).values()),
                private_relative_texture_paths=backing, previous_material_display_hints=labels,
                functional_uv_names=corrected["graph_and_uv_selectors"]["uv_layers"])


def formal(root):
    matrix = read(root/"runtime/formal_001/RESULT.json")
    plan = read(pinned(matrix["plan"]))
    assert [(s["id"],s["arm"],s["pair"]) for s in plan["slots"]] == [
        ("s01","A",1),("s02","B",1),("s03","B",2),("s04","A",2)]
    assert [s["observed_turn_submissions"] for s in matrix["slots"]] == [1,0,0,0]
    folder = root/"runtime/formal_001/s01/attempt_001"
    receipt = read(folder/"RESULT.json")
    turn = read(pinned(receipt["turn"]))
    starts = [v["params"] for v in map(json.loads,(folder/"app_protocol/TX.jsonl").read_bytes().splitlines())
              if v.get("method") == "turn/start"]
    assert len(starts) == 1 and starts[0]["model"] == plan["model"] and starts[0]["effort"] == plan["effort"]
    assert [v["text"] for v in starts[0]["input"] if v["type"] == "text"] == [plan["prompt"]["text"]]
    launches, completed, messages, usage = {}, {}, [], None
    for at,method,params in archive.read_frames(folder,turn["turn_id"]):
        if method == "thread/tokenUsage/updated":
            usage = params["tokenUsage"]["total"]
        if method == "item/started" and params["item"]["type"] == "mcpToolCall":
            launches[params["item"]["id"]] = at
        if method == "item/completed":
            item = params["item"]
            if item["type"] == "mcpToolCall":
                completed[item["id"]] = (at,item)
            if item["type"] == "agentMessage":
                messages.append(item["phase"])
    assert "final_answer" not in messages and turn["final"] is None and receipt["delivery"] is None
    source_arrays = compare_arrays(arrays(folder/"audit/initial/NATIVE.npz"),arrays(folder/"audit/terminal/NATIVE.npz"))
    rows, hints, addon = [], [], None
    for launch in folder.glob("connector/*/SPAWN.json"):
        owner = launch.parent
        requests = {v["id"]:v["params"] for v in map(json.loads,(owner/"TX.jsonl").read_bytes().splitlines())
                    if v.get("method") == "tools/call"}
        for msg in map(json.loads,(owner/"RX.jsonl").read_bytes().splitlines()):
            if msg.get("id") not in requests:
                continue
            req = requests.pop(msg["id"])
            at,item = completed.pop(req["_meta"]["callId"])
            began = launches.pop(item["id"])
            assert turn["posted_ns"] <= began <= at
            assert item["tool"] == req["name"] and item["arguments"] == req["arguments"]
            contents = msg["result"]["content"]
            assert contents == item["result"]["content"]
            text = "\n".join(v["text"] for v in contents if v["type"] == "text")
            if req["name"] == "get_addon_status":
                addon = json.loads(text)
            assert not any(s in (json.dumps(req["arguments"],ensure_ascii=False)+text).lower()
                           for s in ("character_orbit_refined_v23","fps-blender-models","模型优化备忘"))
            which = [s for s in ("Face_EyeSymmetry_v18", "OrbitSkin_SeamMatched_v21") if s in text]
            if which:
                hints.append(dict(tool=req["name"],labels=which))
            row = dict(tool=req["name"],start_s=round((began-turn["posted_ns"])/1e9,7),
                       reply_s=round((at-turn["posted_ns"])/1e9,7),client_call_ms=(at-began)/1e6)
            if text.startswith("Error:"):
                row["validation_error"] = text
            if req["name"] == "look":
                block, = [v for v in contents if v["type"] == "image"]
                payload = base64.b64decode(block["data"],validate=True)
                row.update(mode=req["arguments"]["mode"],dimensions=list(Image.open(io.BytesIO(payload)).size),
                           bytes=len(payload),annotation=text)
            rows.append(row)
        assert not requests
    assert not completed and not launches and len(rows) == 6
    rows.sort(key=lambda row:row["reply_s"])
    assert len([v for v in rows if "validation_error" in v]) == 1
    assert "Through camera" in rows[-1]["annotation"] and len(hints) == 2
    assert receipt["app_close"]["readers_joined"] and not receipt["app_close"]["pids"]
    assert receipt["blender_close"]["process_reaped"] and receipt["blender_close"]["released_port"]
    assert read(root/"runtime/formal_001/OPERATOR_HALT_001.json")["current_slot"] == "s01"
    catalog = read(folder/"VISIBLE_CATALOG.json")["blender_native"]["get_scene_info"]
    assert "placement:" in catalog["description"] and "contents:" in catalog["description"]
    assert {"items":{"type":"string"},"type":"array"} in catalog["inputSchema"]["properties"]["fields"]["anyOf"]
    return dict(submitted=[1,0,0,0],completed=0,native_arrays_unchanged=source_arrays,tools=rows,
                interrupted_after_s=(turn["controller_end_ns"]-turn["posted_ns"])/1e9,
                final=None,artifacts=0,visible_material_hints=hints,last_nonterminal_usage=usage,
                addon_reported_protocol=addon["protocol_version"],server_expected_protocol=addon["expected_protocol_version"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("--output",type=Path)
    args = parser.parse_args()
    inventory = archive.check_inventory(args.root)
    assert inventory["sha256"] == "103aae6478a89b88db31d9756c898292c4dcb258169fc7e03c1130b8d7ac90d2"
    result = dict(inventory=inventory, preflight=preflight(args.root), formal=formal(args.root), revised_fixture=fixture(args.root))
    payload = json.dumps(result,ensure_ascii=False,indent=2)+"\n"
    if args.output:
        args.output.write_text(payload,encoding="utf-8",newline="\n")
    else:
        print(payload)
