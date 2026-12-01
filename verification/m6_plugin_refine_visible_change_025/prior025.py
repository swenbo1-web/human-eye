"""Freeze 025 read-only fixtures and independently replay the prior client images."""
from __future__ import annotations

import argparse
from base64 import b64decode
from hashlib import file_digest, sha256
from io import BytesIO
import json
from pathlib import Path
import shutil
from time import perf_counter_ns

import numpy as np
from PIL import Image


RAW = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-VISIBLE-CHANGE-025")
OLD23 = RAW.parent / "M6-PLUGIN-DENT-MEASURE-AND-VIEW-023"
OLD24 = RAW.parent / "M6-PLUGIN-MEASURED-REFINE-AND-REVIEW-024"
TASK = "069e34cfb26fbac5fdf9d28aab7e2f5f302a91c1:docs/M6_PLUGIN_REFINE_VISIBLE_CHANGE_025_TASK.md"
INPUT_FIELDS = {"asset": "state_1.blend", "before": "state_0.blend",
                "registration": "region.json", "visual": "camera.json"}
LOCAL_ROLES = ("front_before", "front_preview", "target_angle_before", "target_angle_preview")


def check(result, message):
    if not result:
        raise ValueError(message)


def read(path):
    return json.loads(Path(path).read_bytes())


def put(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": digest}


def checked(ref):
    path = Path(ref["path"])
    now = pin(path)
    check((now["bytes"], now["sha256"]) == (ref["bytes"], ref["sha256"]), f"Changed frozen file: {path}")
    return path


def inputs():
    p23, p24 = OLD23/"intake/FROZEN_VISUAL_PLAN.json", OLD24/"intake/FROZEN_PLAN.json"
    a, b = read(p23), read(p24)
    model23 = {r["id"]: r for r in a["rows"]}
    model24 = {r["id"]: r for r in b["formal"]}
    historical = {
        "023_q08": model23["q08"], "024_heldout": model24["heldout"],
        "024_zero": model24["zero"], "023_q07": model23["q07"],
        "024_overfill": model24["overfill"],
    }
    return pin(p23), pin(p24), historical


def freeze(output):
    output.mkdir(parents=True, exist_ok=False)
    p23, p24, historical = inputs()
    formal = {}
    for name, public in (("024_heldout", "sample_41"), ("024_zero", "sample_92")):
        old = historical[name]
        slot = output/public
        slot.mkdir()
        static = {}
        for field, filename in INPUT_FIELDS.items():
            known = old[field]
            target = slot/filename
            with checked(known).open("rb") as source, target.open("xb") as dest:
                shutil.copyfileobj(source, dest)
            current = pin(target)
            check(current["bytes"] == known["bytes"] and current["sha256"] == known["sha256"],
                  "Neutral experiment copy changed")
            static[field] = current
        static["independent"] = pin(checked(old["independent"]))
        formal[public] = static
    replay = {}
    for case, original in historical.items():
        replay[case] = {key: pin(checked(original[key])) for key in (*INPUT_FIELDS, "independent")}
        if ref := original.get("measurement"):
            replay[case]["measurement"] = pin(checked(ref))
    put(output/"REPLAY_INPUTS.json", {
        "contract": TASK, "formal_cases": formal, "historical_replays": replay,
        "case_key_private": {"sample_41": "024_heldout", "sample_92": "024_zero"},
        "formal_asset_rule": "byte-for-byte reuse of both 024 endpoints; no case-specific model hint",
        "source_plans": [p23, p24],
    })
    print(pin(output/"REPLAY_INPUTS.json"))


def read_frames(leaf):
    """Join every raw App frame to its actual archived byte bounds and timestamp."""
    rx = leaf / "app_protocol" / "RX.jsonl"
    clocks = leaf / "app_protocol" / "RX_TIMES.jsonl"
    with rx.open("rb") as source, clocks.open("rb") as stamps:
        for line in stamps:
            clock = json.loads(line)
            check(source.tell() == clock["offset"], "Client frame clock offset is not contiguous")
            raw = source.read(clock["bytes"])
            check(len(raw) == clock["bytes"], "Truncated native client record")
            yield clock, json.loads(raw)
        check(not source.read(1), "Raw client log contains missing clock rows")


def last_turn_usage(leaf, receipt, turn):
    """The scorer may stop before the last matching usage update in the real log."""
    thread = receipt["opened"]["thread_id"]
    ids = thread, turn["turn_id"]
    rows, terminal = [], []
    for clock, frame in read_frames(leaf):
        params = frame.get("params", {})
        if (params.get("threadId"), params.get("turnId")) == ids and frame.get("method") == "thread/tokenUsage/updated":
            rows.append({"clock": clock, "tokenUsage": params["tokenUsage"]})
        if (params.get("threadId"), params.get("turn", {}).get("id")) == ids and frame.get("method") == "turn/completed":
            terminal.append({"clock": clock, "status": params["turn"]["status"], "error": params["turn"].get("error")})
    scored = turn["token_usage"][-1]["tokenUsage"] if turn.get("token_usage") else None
    actual = rows[-1]["tokenUsage"] if rows else None
    return {"raw": actual, "scorer": scored, "matches": scored == actual,
            "same_turn_raw_rows": len(rows), "raw_last_clock": rows[-1]["clock"] if rows else None,
            "after_terminal": bool(rows and terminal and rows[-1]["clock"]["at_ns"] > terminal[-1]["clock"]["at_ns"]),
            "terminal": terminal}


def relay_views(leaf, receipt):
    requests = read(checked(receipt["budget"]))["requests"]
    by_wrapper, views = {}, []
    for log in requests:
        pid = log["wrapper_pid"]
        root = leaf/"service_wire"/str(pid)
        if pid not in by_wrapper:
            by_wrapper[pid] = [
                {str(entry["id"]): (entry, line) for line in (root/name).read_bytes().splitlines(keepends=True)
                 if "id" in (entry := json.loads(line))}
                for name in ("IN.jsonl", "OUT.jsonl")]
        incoming, outgoing = by_wrapper[pid]
        ident = log["request_id"]
        request, raw = incoming[ident]
        check(sha256(raw).hexdigest() == log["sha256"], "Inbound tool-call bytes disagree with budget ledger")
        check(request["method"] == "tools/call" and log["tool"] == request["params"]["name"],
              "Tool method and budget identity disagree")
        arguments = request["params"]["arguments"]
        if arguments.get("op") != "view_preview" or ident not in outgoing:
            continue
        response = outgoing[ident][0]["result"]
        if response.get("isError"):
            continue
        content = response["content"]
        envelope = json.loads(content[0]["text"])
        check(envelope["preview_ref"] == arguments["preview_ref"], "Relay image targets a different draft")
        raw = [b64decode(p["data"], validate=True) for p in content if p["type"] == "image"]
        views.append({"args": arguments, "wire": pin(root/"OUT.jsonl"), "request_id": ident,
                      "returned_ns": log["wire_returned_ns"], "text": envelope,
                      "png": raw, "ordered_sha256": [sha256(image).hexdigest() for image in raw]})
    return views


def app_images(leaf, receipt, turn):
    thread = receipt["opened"]["thread_id"]
    batches = []
    for clock, frame in read_frames(leaf):
        if frame.get("method") != "rawResponseItem/completed":
            continue
        params = frame["params"]
        if params["threadId"] != thread or params["turnId"] != turn["turn_id"]:
            continue
        item = params["item"]
        if item.get("type") not in {"custom_tool_call_output", "function_call_output"}:
            continue
        images = []
        for content in item.get("output", []):
            if content.get("type") != "input_image":
                continue
            header, value = content["image_url"].split(",", 1)
            check(header == "data:image/png;base64", "Actual model image is not the pinned PNG form")
            raw = b64decode(value, validate=True)
            images.append((sha256(raw).hexdigest(), raw))
        if images:
            batches.append({"clock": clock, "call_id": item.get("call_id"), "images": images})
    return batches


def locate_render(leaf):
    renders = {}
    for path in (leaf/"delivery"/".local_refine_views").rglob("*_full.png"):
        stamp = pin(path)
        renders[stamp["sha256"]] = stamp
    check(renders, "No native original renders found for the actual model case")
    return renders


def color_chunks(raw):
    offset, entries = 8, []
    while offset + 12 <= len(raw):
        length = int.from_bytes(raw[offset:offset+4], "big")
        tag = raw[offset+4:offset+8]
        end = offset + 12 + length
        check(end <= len(raw), "Truncated PNG color chunk container")
        if tag in {b"sRGB", b"gAMA", b"cHRM", b"iCCP", b"tRNS"}:
            entries.append([tag.decode("ascii"), sha256(raw[offset:end]).hexdigest()])
        offset = end
        if tag == b"IEND":
            break
    check(offset == len(raw), "Unexpected bytes after PNG data")
    return entries


def image_record(blob, img, envelope, renders):
    role = img["role"]
    state_key = "base_geometry_sha256" if img["state"] == "before" else "evaluated_geometry_sha256"
    check(img["evaluated_geometry_sha256"] == envelope[state_key] and
          img["preview_ref"] == envelope["preview_ref"], "Ordered image's source geometry or draft changed")
    check(sha256(blob).hexdigest() == img["sha256"] and len(blob) == img["bytes"], "PNG receipt bytes differ")
    origin = img["native_full_render"]
    original = renders[origin["sha256"]]
    check(original["bytes"] == origin["bytes"], "Native PNG byte count changed")
    raw = checked(original).read_bytes()
    box = img["camera"].get("crop")
    with Image.open(BytesIO(blob)) as received, Image.open(BytesIO(raw)) as full:
        check(received.format == full.format == "PNG" and list(received.size) == [img["width"], img["height"]]
              and list(full.size) == img["camera"]["full_resolution"], "Actual source or crop dimensions changed")
        pixels = received.convert("RGB").tobytes()
        reference = full.crop(box) if box else full
        check(pixels == reference.convert("RGB").tobytes(), "Model PNG pixels do not match the corresponding original render crop")
    return {"role": role, "state": img["state"], "camera": img["camera"], "dimensions": [img["width"], img["height"]],
            "png_sha256": img["sha256"], "rgb_sha256": sha256(pixels).hexdigest(), "bytes": len(blob),
            "source_geometry_sha256": img["evaluated_geometry_sha256"], "native_full": original,
            "ordered_content_index": img["content_index"], "rgb_exact_same_window": True,
            "png_color_chunks": color_chunks(blob), "native_full_color_chunks": color_chunks(raw)}


def actual_history(case, leaf):
    receipt = read(leaf/"RESULT.json")
    turn = read(checked(receipt["turns"][0]))
    expected = relay_views(leaf, receipt)
    obtained = app_images(leaf, receipt, turn)
    renders = locate_render(leaf)
    associated, used = [], set()
    for view in expected:
        wants = view["ordered_sha256"]
        if not wants:
            continue
        options = []
        for n, event in enumerate(obtained):
            if event["clock"]["at_ns"] < view["returned_ns"]:
                continue
            digests = [value[0] for value in event["images"]]
            for offset in range(len(digests) - len(wants) + 1):
                indexes = {(n, j) for j in range(offset, offset+len(wants))}
                if indexes.isdisjoint(used) and digests[offset:offset+len(wants)] == wants:
                    options.append((n, offset, indexes))
        check(options, "Actual base64 PNGs did not arrive in the source order")
        n, offset, indexes = min(options, key=lambda group: group[:2])
        used.update(indexes)
        received = obtained[n]
        meta = view["text"]["images"]
        check([p["content_index"] for p in meta] == list(range(1, len(meta)+1)),
              "Published PNG metadata does not bind the same ordered content")
        check([p["sha256"] for p in meta] == wants, "Provider image-role order changed")
        images = [image_record(blob, p, view["text"], renders)
                  for (digest, blob), p in zip(received["images"][offset:offset+len(meta)], meta, strict=True)]
        roles = {o["role"]: o for o in images}
        identical = []
        for name, before in roles.items():
            if name.endswith("_before") and (current := roles.get(name.removesuffix("_before")+"_preview")):
                check(before["camera"] == current["camera"], "Historical pair's camera or alignment changed")
                if before["rgb_sha256"] == current["rgb_sha256"]:
                    identical.append(name.removesuffix("_before"))
        associated.append({
            "args": view["args"], "scope_ref": view["text"]["scope_ref"], "effective_view_set": view["text"]["view_set"],
            "mcp": view["wire"], "mcp_request_id": view["request_id"], "raw_app_png_event": received["clock"],
            "raw_app_call": received["call_id"], "images": images, "identical_per_camera_pair": identical,
            "typed_before_decision": None if turn.get("final_ns") is None else received["clock"]["at_ns"] < turn["final_ns"],
            "ms_after_user_post": (received["clock"]["at_ns"]-turn["posted_ns"])/1_000_000,
            "impact": view["text"].get("impact"),
        })
    check(len(used) == sum(len(p["images"]) for p in obtained), "Historical typed image has no unique provider source")
    return {
        "case": case, "turn": pin(checked(receipt["turns"][0])), "app_rx": pin(leaf/"app_protocol/RX.jsonl"),
        "app_rx_clock": pin(leaf/"app_protocol/RX_TIMES.jsonl"),
        "receipt": pin(leaf/"RESULT.json"), "host_case": receipt["status"], "views": associated,
        "last_use_through_exit": last_turn_usage(leaf, receipt, turn),
        "model_count": receipt["observed_turn_submissions"],
    }


def engineering_visibility():
    p = OLD24/"impact_runtime_002/RESULT.json"
    x = read(p)
    records = []
    for row in x["results"]:
        name = row["case"]
        proof = row["effect"]
        paths = {}
        for role, image in row["archived_receipts"].items():
            if not isinstance(image, dict) or "path" not in image:
                continue
            paths[role] = pin(checked(image))
        records.append({"case": name, "source": "024 ordinary independently reopened frames",
                        "full_receipt": pin(p), "effect": proof, "copied_pixel_receipts": paths})
    return records


def audit(output):
    started = perf_counter_ns()
    p23, p24 = OLD23/"runtime/formal_002", OLD24/"runtime/formal_001"
    cells = {"023_q08": p23/"q08", "024_heldout": p24/"heldout", "024_zero": p24/"zero",
             "023_q07": p23/"q07", "024_overfill": p24/"overfill"}
    rows = {case: actual_history(case, leaf) for case, leaf in cells.items()}
    failed = ("023_q08", "024_heldout", "024_zero")
    first = lambda key: rows[key]["views"][0]["images"]
    sums = lambda images: sum(i["bytes"] for i in images)
    expected = [x["png_sha256"] for x in first(failed[0])]
    check(len(expected) == len(LOCAL_ROLES) and len(set(expected)) == 2, "Frozen prefix changed")
    for case in failed:
        check([x["role"] for x in first(case)] == list(LOCAL_ROLES), "Failed shot uses other order")
        check([x["png_sha256"] for x in first(case)] == expected and rows[case]["host_case"] == "fail",
              "Failed quartet differs")
        term = rows[case]["last_use_through_exit"]["terminal"]
        check(term and term[-1]["error"].get("message") == '{"detail":"Bad Request"}',
              "Failed shots ended with another error")
    q07 = first("023_q07")
    check(len(q07) == 6 and [x["png_sha256"] for x in q07[:4]] == expected and rows["023_q07"]["host_case"]=="pass",
          "Successful larger q07 clue does not have the frozen four-image prefix")
    over = first("024_overfill")
    check(len(over) == 4 and sums(over) > sums(first("023_q08")) and rows["024_overfill"]["host_case"]=="pass",
          "Successful larger overfill quartet control changed")
    w = p24/"wind"
    wreceipt = read(w/"RESULT.json")
    wturn = read(checked(wreceipt["turns"][0]))
    put(output, {"contract": TASK, "raw_app_provider_render_binding": rows,
                 "frozen_identical_four_failures": list(failed), "first_four_png_bytes": sums(first("023_q08")),
                 "failed_four_unique_png": len(set(expected)),
                 "same_prefix_with_portrait_success_count": len(q07), "same_prefix_with_portrait_success_bytes": sums(q07),
                 "successful_overfill_four_png_bytes": sums(over),
                 "inference": "Failure sets share four ordered images. Larger successful replies and a successful identical prefix with two full-face images leave the provider failure cause undetermined.",
                 "independent_actual_visibility": engineering_visibility(),
                 "024_wind_usage_tail_regression": last_turn_usage(w, wreceipt, wturn),
                 "offline_wall_ns": perf_counter_ns() - started})
    print(pin(output))


def camera_space(points, camera):
    matrix = np.asarray(camera["world_camera"], dtype=np.float64)
    return (points - matrix[:3, 3]) @ matrix[:3, :3]


def screen_space(points, camera):
    projected = camera_space(points, camera)
    signed = projected[..., :2] * np.array([1., -1.])
    return (signed / camera["scale"] + .5) * camera["full_resolution"]


def centre_rays(native, rows, camera, error_world):
    """Independent orthographic intersections, using archived scene triangles."""
    local = camera_space(native["world"], camera)[native["faces"]]
    b, c = local[:, 1] - local[:, 0], local[:, 2] - local[:, 0]
    det = b[:, 0]*c[:, 1] - b[:, 1]*c[:, 0]
    area = np.abs(det) > 1e-18
    safe = np.where(area, det, 1.)
    normal = np.cross(b, c)
    normal_length = np.linalg.norm(normal, axis=1)
    selected = []
    for row in rows:
        point = local[row].mean(axis=0)
        q = point - local[:, 0, :]
        u = (q[:, 0]*c[:, 1] - q[:, 1]*c[:, 0]) / safe
        v = (b[:, 0]*q[:, 1] - b[:, 1]*q[:, 0]) / safe
        geometric = area & (u >= -1e-10) & (v >= -1e-10) & (u+v <= 1.+1e-10)
        depth = (local[:, 0, 2] + u*b[:, 2] + v*c[:, 2])
        candidates = np.where(geometric & (depth <= -.01) & (depth >= max(-8., point[2] - error_world)))[0]
        if not candidates.size:
            continue
        closest = int(candidates[np.argmax(depth[candidates])])
        if closest == row and abs(depth[closest]-point[2]) <= error_world and normal[closest, 2]/normal_length[closest] > .05:
            selected.append(int(row))
    return set(selected)


def heldout_native(output):
    began = perf_counter_ns()
    leaf = OLD24/"impact_runtime_002/heldout"
    target = read(leaf/"TARGETED.json")["business"]
    ordinary = read(leaf/"INITIAL_LOCAL.json")["business"]
    cited = read(OLD24/"impact_fixtures_001"/"VISUAL_INPUTS.json")["heldout"]
    strict = read(checked(cited["independent"]))
    registration = read(checked(cited["registration"]))
    check(target["impact"]["status"] == "review_visible_region"
          and target["impact"]["window"]["outside_both_local_frames"], "Earlier heldout claim is unavailable")
    state_keys = {"before": "base_geometry_sha256", "preview": "evaluated_geometry_sha256"}
    roots = {state: [] for state in state_keys}
    for path in (leaf/"delivery/.local_refine_views").rglob("RENDER_RESULT.json"):
        results = read(path)
        if "portrait" in results["frames"]:
            for state, key in state_keys.items():
                if results["geometry_sha256"] == target[key]:
                    roots[state].append(pin(path))
    snapshots, traces, portraits = {}, {}, {}
    for state, refs in roots.items():
        result, = refs
        portrait = read(checked(result))["frames"]["portrait"]
        side = portrait["impact_geometry"]
        path = checked({"path": side["path"], **side["pin"]})
        with np.load(path, allow_pickle=False) as disk:
            native = {k: disk[k] for k in disk.files}
        check(native["geometry_sha256"].item() == target[state_keys[state]], "Native ray frame bound another draft")
        independently_reopened = strict["before_reader" if state == "before" else "reopen"]
        with np.load(checked(independently_reopened["arrays"]), allow_pickle=False) as comp:
            check(np.array_equal(native["world"][:native["subject_vertices"].item()], comp["world"])
                  and np.array_equal(native["faces"][:native["subject_triangles"].item()], comp["triangles"]),
                  "Render snapshot differs from the independently reopened subject")
        snapshots[state] = native
        traces[state] = {"render": result, "snapshot": pin(path), "additional_reopen": independently_reopened["proof"]}
        portraits[state] = portrait["camera"]
    a, b = (snapshots[k] for k in state_keys)
    check(np.array_equal(a["faces"], b["faces"]) and np.array_equal(a["polygons"], b["polygons"]),
          "Heldout clipping topology changed")
    changed = np.any(a["world"] != b["world"], axis=1)
    indices = np.flatnonzero(changed)
    check(indices.tolist() == strict["physically_changed_vertices"], "Independent source change count differs")
    check(not set(indices.tolist()) & set(registration["transition_vertices"]), "Heldout moved a permitted local point")
    hard = set().union(*[set(v) for v in registration["hard_regions"].values()])
    check(not set(indices.tolist()) & hard, "Heldout moved a protected point")
    rows = np.flatnonzero(changed[a["faces"]].any(axis=1))
    check(rows.tolist() == strict["incident_triangles"], "Independent incident source faces differ")
    exact = {}
    for state, data in snapshots.items():
        exact[state] = centre_rays(data, rows, portraits[state], .002/1000/registration["units_m"])
    both = sorted(exact["before"] & exact["preview"])
    w = target["impact"]["window"]
    witnesses = w["witness_samples"]
    check(len(both) == w["visible_source_triangles"] == 36, "Independent orthographic first-hit count differs")
    check(all(x["source_triangle"] in both and a["polygons"][x["source_triangle"]] == x["source_polygon"]
              for x in witnesses), "Reported visible triangles are absent from independent result")
    whole = np.concatenate([data["world"][data["faces"][rows]].reshape(-1,3) for data in snapshots.values()])
    crop_evidence = {}
    for view in ("front", "target_angle"):
        camera, = [r["camera"] for r in ordinary["images"] if r["role"] == view+"_before"]
        projected = screen_space(whole, camera)
        low, high = projected.min(axis=0), projected.max(axis=0)
        x0, y0, x1, y1 = camera["crop"]
        check(not (low[0] < x1 and high[0] >= x0 and low[1] < y1 and high[1] >= y0), "Changed source face enters eye crop")
        crop_evidence[view] = {"projected_union_xyxy": [*low.tolist(), *high.tolist()], "eye_crop_xyxy": camera["crop"]}
    pil_pairs = []
    ordered = ("impact_before", "impact_preview")
    records = read(leaf/"TARGETED.json")["received_images"]
    for label, state in zip(ordered, state_keys, strict=True):
        native = leaf/f"FULL_FACE_portrait_{state}.png"
        with Image.open(native) as full, Image.open(checked(records[label])) as crop:
            rows_rgb = np.asarray(crop.convert("RGB"))
            check(np.array_equal(rows_rgb, np.asarray(full.crop(w["crop_xyxy"]).convert("RGB"))),
                  "Heldout original-pixel crop differs from the complete portrait")
            pil_pairs.append(rows_rgb)
    delta = np.abs(pil_pairs[0].astype(np.int16)-pil_pairs[1].astype(np.int16)).max(axis=2)
    put(output, {"case_key_private": "sample_41", "raw_024_typed": pin(leaf/"TARGETED.json"),
                 "independent_geometry": cited["independent"], "archived_snapshot_pins": traces,
                 "original_face_rgb_pixel_counts": {"different": int(np.count_nonzero(delta)),
                    "higher_or_equal_to_10": int(np.count_nonzero(delta >= 10)), "dimensions": list(delta.shape)},
                 "top_left_impact_crop_xyxy": w["crop_xyxy"], "frame_sides": target["side_guide"],
                 "subject_state_unchanged_outside_ten_vertices": indices.tolist(),
                 "exact_incident_source_triangles": rows.tolist(), "first_hit_both_source_triangles": both,
                 "outside_both_eye_crops": crop_evidence,
                 "no_hard_protection_moved": True, "elapsed_ns": perf_counter_ns()-began})
    print(pin(output))



if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    item = parser.add_mutually_exclusive_group(required=True)
    item.add_argument("--freeze", type=Path)
    item.add_argument("--audit", type=Path)
    item.add_argument("--native", type=Path)
    a = parser.parse_args()
    if a.freeze:
        freeze(a.freeze)
    elif a.audit:
        audit(a.audit)
    else:
        heldout_native(a.native)
