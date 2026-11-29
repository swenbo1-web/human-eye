"""Offline audit of 017 App, relay, Blender and local image evidence."""
from __future__ import annotations

import argparse
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

import numpy as np
from PIL import Image


def read(path):
    return json.loads(path.read_bytes())


def lines(raw):
    return [json.loads(line) for line in raw.splitlines()]


def file_identity(path):
    raw = path.read_bytes()
    return {"bytes": len(raw), "sha256": sha256(raw).hexdigest()}


def inspect_pin(pin):
    path = Path(pin["path"])
    assert file_identity(path) == {"bytes": pin["bytes"], "sha256": pin["sha256"]}, path
    return path


def app_calls(cell, leaf):
    request_raw = (cell / "app_protocol" / "TX.jsonl").read_bytes()
    response_raw = (cell / "app_protocol" / "RX.jsonl").read_bytes()
    requests = lines(request_raw)
    requests = [row for row in requests if row["method"] == "mcpServer/tool/call"]
    timestamps = lines((cell / "app_protocol" / "RX_TIMES.jsonl").read_bytes())
    reply_lookup = {}
    for stamp in timestamps:
        frame = response_raw[stamp["offset"]:stamp["offset"] + stamp["bytes"]]
        response = json.loads(frame)
        if "id" in response:
            reply_lookup[response["id"]] = response["result"], stamp["bytes"], stamp["at_ns"]
    budget = read(inspect_pin(leaf["budget"]))
    assert len(requests) == len(leaf["calls"]) == budget["admitted"] == budget["forwarded"] == budget["returned"]
    assert budget["budget_rejects"] == leaf["observed_turn_submissions"] == 0
    out = []
    for request, action_pin, record in zip(requests, leaf["calls"], budget["requests"], strict=True):
        action = read(inspect_pin(action_pin))
        params = request["params"]
        assert all(action[key] == params[key] for key in ("server", "tool", "arguments"))
        wrapper = cell / record["namespace"] / str(record["wrapper_pid"])
        assert params["server"] == record["namespace"] and params["tool"] == record["tool"]
        wire_in = (wrapper / "IN.jsonl").read_bytes()
        wire_out = (wrapper / "OUT.jsonl").read_bytes()
        matching = [r for r in lines((wrapper / "ROUTE.jsonl").read_bytes())
                    if r["request"] == record["sequence"] and r["routing"] == "admitted"]
        assert len(matching) == 1
        route = matching[0]
        input_frame = wire_in[route["offset"]:route["offset"] + route["bytes"]]
        assert sha256(input_frame).hexdigest() == record["sha256"]
        relay_request = json.loads(input_frame)
        assert relay_request["method"] == "tools/call"
        assert relay_request["params"]["name"] == params["tool"]
        assert relay_request["params"]["arguments"] == params["arguments"]
        assert relay_request["params"]["_meta"]["threadId"] == params["threadId"]
        replies = [fragment for fragment in wire_out.splitlines(keepends=True)
                   if str(json.loads(fragment).get("id")) == record["request_id"]]
        assert len(replies) == 1
        relay_response = json.loads(replies[0])["result"]
        reply, app_bytes, at_ns = reply_lookup[request["id"]]
        assert all(relay_response[key] == reply[key] for key in reply)
        assert action["reply"] == reply
        assert action["begin_ns"] <= record["wire_sent_ns"] <= record["wire_returned_ns"] <= at_ns <= action["end_ns"]
        out.append({"action": action, "relay": wrapper, "relay_request": relay_request, "relay_response": relay_response,
                    "record": record, "action_id": request["id"], "app_frame_bytes": app_bytes,
                    "relay_in_bytes": len(input_frame), "relay_out_bytes": len(replies[0]),
                    "client_ns": action["end_ns"] - action["begin_ns"],
                    "relay_window_ns": record["wire_returned_ns"] - record["wire_sent_ns"]})
    return out, len(request_raw), len(response_raw)


def projection(hit, view):
    up = np.asarray(view["up_world"])
    back = np.asarray(view["camera_back"])
    right = np.asarray(view["camera_right"])
    center = np.asarray(view["world_center"]) + view["camera_range_before_aim_point"] * back
    row, col = hit["pixel_rc"]
    offset = ((col + .5 - .5 * view["width"]) * right +
              (.5 * view["height"] - row - .5) * up) * view["world_step_per_pixel"]
    projected = center + offset - hit["camera_ray_distance_world"] * back
    return float(np.linalg.norm(projected - np.asarray(hit["xyz_world"])))


def ordinary_bytes(calls):
    out = []
    for call in calls:
        if call["action"]["server"] != "blender_native":
            continue
        content = call["action"]["reply"]["content"]
        out.append({"tool": call["action"]["tool"], "client_ns": call["client_ns"],
                    "text_bytes": sum(len(item["text"].encode("utf8")) for item in content if item["type"] == "text"),
                    "decoded_image_bytes": sum(len(b64decode(item["data"], validate=True))
                                               for item in content if item["type"] == "image"),
                    "app_frame_bytes": call["app_frame_bytes"]})
    return out


def check_crop(path, original, archive, region, view, action):
    receipt = read(path / "LOCAL_READBACK.json")
    assert inspect_pin(receipt["source_packet"]) == original / "SURFACES.npz"
    crop_path = inspect_pin(receipt["crop"])
    observed_bytes = crop_path.read_bytes()
    typed = [value for value in action["reply"]["content"] if value["type"] == "image"]
    assert len(typed) == 1 and typed[0]["mimeType"] == "image/png"
    assert b64decode(typed[0]["data"], validate=True) == observed_bytes
    numbers = receipt["encode"]
    x0, y0, x1, y1 = region["crop_window_xyxy"]
    assert [x0, y0, x1, y1] == numbers["projected_grid_window_xyxy"]
    view_suffix = str(region["yaw"])
    full_depth = archive[f"depth_{view_suffix}"]
    shape = full_depth[y0:y1, x0:x1].shape
    normal = archive[f"normal_{view_suffix}"][y0:y1, x0:x1]
    mask = archive[f"visibility_{region['evidence_ref']}"]
    assert mask.shape == shape and np.isin(mask, (0, 1, 2)).all()
    assert np.array_equal(mask > 0, np.isfinite(full_depth[y0:y1, x0:x1]))
    assert int(np.count_nonzero(mask == 1)) == region["crop_screenspace_coverage"]["known_subject_pixels"]
    assert int(np.count_nonzero(mask == 2)) == region["crop_screenspace_coverage"]["unavailable_subject_pixels"]
    ambient = .8 * np.asarray(view["camera_back"]) + [0., 0., .6]
    greys = (255 * np.clip(.48 + .40 * (normal @ ambient), .08, .97)).astype("uint8")
    expected = np.full((*mask.shape, 3), 21, dtype="uint8")
    expected[mask == 1] = greys[mask == 1, None]
    expected[mask == 2] = [147, 104, 44]
    expected = np.repeat(np.repeat(expected, 5, axis=0), 5, axis=1)
    with Image.open(BytesIO(observed_bytes)) as decoded:
        assert decoded.mode == "RGB"
        assert np.array_equal(np.asarray(decoded), expected)
    return {"png_bytes": len(observed_bytes), "base64_bytes": len(typed[0]["data"]),
            "height": expected.shape[0], "width": expected.shape[1],
            "known_samples": int(np.count_nonzero(mask == 1)),
            "masked_samples": int(np.count_nonzero(mask == 2)),
            "encode_ns": numbers["wall_ns"], "encode_cpu_ns": numbers["process_cpu_ns"]}


def audit_scene(cell, leaf, calls, freeze_sources):
    launches = [c["relay"] for c in calls]
    wrapper = launches[0]
    assert all(path == wrapper for path in launches)
    wrapper_start = read(wrapper / "SPAWN.json")
    argv = wrapper_start["argv"]
    verify_source = Path(argv[argv.index("--config") - 1]).resolve()
    assert str(verify_source).lower() in freeze_sources
    inspect_pin(freeze_sources[str(verify_source).lower()])
    policy = read(Path(wrapper_start["argv"][-1]))
    assert leaf["owned_blender_port"] == policy["port"] and leaf["owned_blender_pid"] == policy["blender_pid"]
    assert policy["host"] == "127.0.0.1" and Path(policy["input_blend"]) == Path(leaf["owned_input"]["path"])
    backend_candidates = [p for p in Path(policy["root"]).iterdir() if (p / "001" / "NATIVE.json").is_file()]
    assert len(backend_candidates) == 1
    backend = backend_candidates[0]
    assert (backend / "MCP_IN.bin").read_bytes() == (wrapper / "IN.jsonl").read_bytes()
    assert (backend / "MCP_OUT.bin").read_bytes() == (wrapper / "OUT.jsonl").read_bytes()
    assert read(backend / "INSTANCE.json")["blender_pid"] == policy["blender_pid"]
    raw_in = (backend / "MCP_IN.bin").read_bytes()
    raw_out = (backend / "MCP_OUT.bin").read_bytes()
    wire_rows = [row for row in lines((backend / "WIRE.jsonl").read_bytes()) if row["method"] == "tools/call"]
    assert len(wire_rows) == len(calls)
    initial = backend / "001"
    tx = (initial / "NATIVE_TX.bin").read_bytes()
    rx = (initial / "NATIVE_RX.bin").read_bytes()
    result = read(initial / "NATIVE.json")
    native_clock = read(initial / "NATIVE_CLOCK.json")
    assert result["native_pid"] == leaf["owned_blender_pid"]
    native_request = json.loads(tx)
    native_reply = json.loads(rx)
    assert native_request["type"] == "execute_code" and "runpy.run_path" in native_request["params"]["code"]
    for path in (verify_source.with_name("native_scan.py"), initial / "REQUEST.json"):
        assert repr(str(path)) in native_request["params"]["code"]
    assert native_reply["status"] == "success" and native_reply["result"]["executed"]
    native_echo = json.loads(native_reply["result"]["result"].strip().split("=", 1)[1])
    assert native_echo == {"status": result["status"], "regions": len(result["verified_candidates"]),
                           "native_pid": result["native_pid"]}
    assert len(tx) == native_clock["tx_bytes"] and len(rx) == native_clock["rx_bytes"]
    assert read(initial / "REQUEST.json") == {"owned_blend": policy["input_blend"],
                                              "owned_blender_pid": policy["blender_pid"]}
    brief = read(initial / "PUBLIC_RESULT.json")
    detail_lookup = {row["evidence_ref"]: row for row in result["verified_candidates"]}
    assert brief["source_version_sha256"] == result["source_sha256"] and brief["candidate_total"] == len(detail_lookup)
    brief_order = [r["evidence_ref"] for r in brief["candidates"] + brief["additional_region_refs"]]
    assert len(brief_order) == len(detail_lookup) and set(brief_order) == set(detail_lookup)
    counts = {"subject_rays": 0, "hit_pixels": 0, "whole_scene_coarse_rays": 0,
              "primary_blocked_coarse_rays": 0, "native_witnesses": 0,
              "alternate_view_witnesses": 0, "raw_obstruction_regions": len(result["visibility_unknown_regions"])}
    errors = []
    raster_errors = []
    rows = []
    with np.load(initial / "SURFACES.npz", allow_pickle=False) as arrays:
        for key, camera in result["registered_views"].items():
            size = (camera["height"], camera["width"])
            depth = arrays[f"depth_{key}"]
            assert depth.shape == size and arrays[f"normal_{key}"].shape == (*size, 3)
            assert np.isfinite(arrays[f"normal_{key}"]).all() and not np.isnan(depth).any()
            coverage = result["coverage"][key]
            assert int(np.count_nonzero(np.isfinite(depth))) == coverage["subject_raster_pixels"]
            assert coverage["visible_cells"] + coverage["blocked_cells"] <= coverage["probed_source_cells"]
            counts["subject_rays"] += int(depth.size)
            counts["hit_pixels"] += coverage["subject_raster_pixels"]
            counts["whole_scene_coarse_rays"] += coverage["probed_source_cells"]
            if key in ("0", "-25", "25"):
                counts["primary_blocked_coarse_rays"] += coverage["blocked_cells"]
        for i, (call, framed) in enumerate(zip(calls, wire_rows, strict=True), 1):
            action = call["action"]
            request = json.loads(raw_in[framed["input_offset"]:framed["input_offset"] + framed["input_bytes"]])
            response = json.loads(raw_out[framed["output_offset"]:framed["output_offset"] + framed["output_bytes"]])
            assert request == call["relay_request"] and response["result"] == call["relay_response"]
            assert call["record"]["wire_sent_ns"] <= framed["received_ns"] <= framed["before_reply_ns"] <= call["record"]["wire_returned_ns"]
            trace = backend / f"{i:03d}"
            item = action["reply"]["content"][0]
            assert item["type"] == "text" and item["text"].encode("utf8") + b"\n" == (trace / "PUBLIC_RESULT.json").read_bytes()
            payload = json.loads(item["text"])
            stats = {k: call[k] for k in ("action_id", "app_frame_bytes", "relay_in_bytes", "relay_out_bytes",
                                           "client_ns", "relay_window_ns")}
            stats.update({"mcp_text_bytes": len(item["text"].encode("utf8")), "engine_service_ns": framed["before_reply_ns"] - framed["received_ns"]})
            if i == 1:
                assert payload == brief and not action["arguments"]
                assert framed["received_ns"] <= native_clock["begin_ns"] <= native_clock["end_ns"] <= framed["before_reply_ns"]
                stats["native_queue_ns"] = native_clock["end_ns"] - native_clock["begin_ns"]
                stats["native_tx_bytes"] = len(tx)
                stats["native_rx_bytes"] = len(rx)
            else:
                ref = action["arguments"]["evidence_ref"]
                assert ref == brief_order[i - 2]
                region = detail_lookup[ref]
                assert payload["region"] == region and payload["source_version_sha256"] == result["source_sha256"]
                assert payload["observation_id"] == result["observation_id"]
                for group in ("witnesses", "same_surface_other_views"):
                    for hit in region[group]:
                        if hit["status"] != "verified_visible_native_surface":
                            continue
                        assert 0 <= hit["triangle"] < result["source_triangles"]
                        assert len(set(hit["vertices"])) == 3
                        assert all(0 <= x < result["source_vertices"] for x in hit["vertices"])
                        assert min(hit["barycentric"]) >= -.001 and abs(sum(hit["barycentric"]) - 1.) < 1e-10
                        camera = result["registered_views"][str(hit["yaw"])]
                        errors.append(projection(hit, camera))
                        if group == "witnesses":
                            counts["native_witnesses"] += 1
                            rr, cc = map(int, hit["pixel_rc"])
                            raster_errors.append(float(abs(arrays[f"depth_{hit['yaw']}"][rr, cc] -
                                                           hit["camera_ray_distance_world"])))
                        else:
                            counts["alternate_view_witnesses"] += 1
                stats["image"] = check_crop(trace, initial, arrays, region, payload["view"], action)
            rows.append(stats)
    assert counts["subject_rays"] == result["work"]["subject_bvh_rays"]
    assert counts["whole_scene_coarse_rays"] == result["work"]["whole_scene_coarse_rays"]
    assert sum(r["image"]["known_samples"] + r["image"]["masked_samples"] for r in rows[1:]) == result["work"]["crop_visibility_rays"]
    assert max(errors, default=0.) <= result["whole_object_height_scene_units"] * 2e-5
    assert max(raster_errors, default=0.) <= result["whole_object_height_scene_units"] * 2e-6
    assert not any((backend / f"{i:03d}" / "NATIVE_TX.bin").exists() for i in range(2, len(rows) + 1))
    return {"source_vertices": result["source_vertices"], "source_triangles": result["source_triangles"],
            "source_sha256": result["source_sha256"], "source_object": result["source_object"],
            "native_work": result["work"], "native_wall_ns": result["blender_wall_ns"],
            "native_cpu_ns": result["blender_process_cpu_ns"], "counts": counts,
            "max_projection_residual_world": max(errors, default=0.), "calls": rows,
            "max_raster_depth_residual_world": max(raster_errors, default=0.),
            "blender_pid": result["native_pid"], "server_wrapper_pid": wrapper_start["wrapper"],
            "server_service_pid": read(backend / "INSTANCE.json")["pid"],
            "service_standalone_eof_receipt_present": (backend / "CLOSED.json").exists(),
            "native_source": str(initial / "NATIVE.json"), "archive": file_identity(initial / "SURFACES.npz")}


def audit(root):
    top = read(root / "RESULT.json")
    inputs = read(root / "INPUTS.json")
    freeze = read(inspect_pin(inputs["candidate_freeze"]))
    freeze_sources = {str(inspect_pin(pin).resolve()).lower(): pin for pin in freeze["sources"]}
    for pin in freeze["dependencies"]:
        inspect_pin(pin)
    cases = []
    catalogs = {}
    for record, frozen_slot in zip(top["records"], inputs["slots"], strict=True):
        assert all(record[key] == frozen_slot[key] for key in ("id", "arm"))
        leaf_path = inspect_pin(record["receipt"])
        leaf = read(leaf_path)
        cell = leaf_path.parent
        source = inspect_pin(frozen_slot["asset"])
        owned = inspect_pin(leaf["owned_input"])
        assert file_identity(owned) == file_identity(source)
        assert leaf["status"] == "pass" and leaf["candidate_saves"] == []
        assert leaf["app_close"]["exit_code"] == 0 and leaf["app_close"]["readers_joined"] and not leaf["app_close"]["forced"]
        assert leaf["gui_close"]["process_reaped"] and not leaf["gui_close"]["released_port"]["any_listener"]
        assert all(leaf["gui_close"][key] for key in ("source_unchanged", "owned_copy_unchanged", "original_addon_unchanged"))
        catalog = read(inspect_pin(leaf["opened"]["catalog"]))
        if record["arm"] in catalogs:
            assert catalogs[record["arm"]] == catalog
        catalogs[record["arm"]] = catalog
        calls, app_tx, app_rx = app_calls(cell, leaf)
        shared = calls[0]["action"]
        assert shared["tool"] == "get_scene_info" and shared["arguments"] == {"limit": 20}
        item = {"slot": record["id"], "arm": record["arm"],
                "actual_app_and_relay_calls": len(calls), "total_app_tx_bytes": app_tx, "total_app_rx_bytes": app_rx,
                "common_scene_info_reply": file_identity(Path(leaf["calls"][0]["path"])),
                "raw_ordinary_call_reply": shared["reply"], "common_ordinary_call_client_ns": calls[0]["client_ns"],
                "cell_wall_ns": leaf["end_ns"] - leaf["began_ns"], "app_cpu": read(cell / "APP_CPU.json"),
                "blender_gui_cpu": read(cell / "native" / "GUI_CPU.json"), "no_scene_save": not leaf["candidate_saves"],
                "ordinary_actions": ordinary_bytes(calls)}
        if record["arm"] == "B":
            item["scene"] = audit_scene(cell, leaf, calls[1:], freeze_sources)
        cases.append(item)
    assert catalogs["A"]["blender_native"] == catalogs["B"]["blender_native"]
    assert set(catalogs["B"]) - set(catalogs["A"]) == {"human_eye_scene"}
    # get_scene_info contains ordinary actor metadata; there is no need to replicate it in this private report.
    comparison = cases[0].pop("raw_ordinary_call_reply") == cases[1].pop("raw_ordinary_call_reply")
    for case in cases[2:]:
        case.pop("raw_ordinary_call_reply")
    return {"status": "pass", "input_result": file_identity(root / "RESULT.json"),
            "scope": "App protocol, private TCP, source identity, projected witness and exact decoded crops",
            "common_get_scene_info_A_B_raw_equal": comparison, "model_submissions": 0,
            "cases": cases}


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("root", type=Path)
    cli.add_argument("out", type=Path)
    options = cli.parse_args()
    result = audit(options.root.resolve(strict=True))
    with options.out.open("x", encoding="utf8", newline="\n") as dest:
        json.dump(result, dest, ensure_ascii=False, allow_nan=False)
        dest.write("\n")
    print(f"{result['status']}: {len(result['cases'])} cells")


if __name__ == "__main__":
    main()
