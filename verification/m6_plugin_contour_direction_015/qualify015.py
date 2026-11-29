"""Qualify the actual second preflight using its archived cached PNG producer."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from preflight015 import AUDIT, exact, source_pins
from runtime015 import CONTRACT, MODE, RUNTIME, check, client, core, need, now, pin, read, save


decode_rgba = client.verify_numeric.__globals__["read_rgba"]


def verify_numeric(folder, leaf, camera):
    owner = AUDIT.owned_instance(folder / "server")
    received = [read(check(row)) for row in leaf["actions"][2:]]
    expected_names = ["blender_reference", "blender_scene", "blender_compute"]
    need([row["name"] for row in received] == expected_names, "Changed p01 actual request order")
    qualified = [exact(owner, row) for row in received]
    (reference, ref, ref_images, _), (current, scene, cur_images, _), (numeric, outcome, extra, _) = qualified
    need(len(ref_images) == len(cur_images) == 1 and not extra and outcome["status"] == "completed"
         and outcome["error"] is None
         and sha256(ref_images[0]).hexdigest() == leaf["fixture"]["reference"]["sha256"],
         "Registered reference or numeric reply identity does not match")
    cam = ref["camera"]
    stdout = json.loads(outcome["stdout"])
    need(scene["camera"] == cam and cam["camera_world"] == camera["matrix_world"]
         and [cam["width"], cam["height"]] == camera["resolution"]
         and stdout["camera"] == {"reference": cam, "current": cam}, "Actual registered camera changed")

    full = cur_images[0]
    served = owner / "images/current.png"
    producers = list((owner / "business").glob("*/*/CURRENT.png"))
    need(len(producers) == 1 and not (current / "render").exists() and served.read_bytes() == full,
         "Full-image call did not reuse the sole earlier actual render")
    producer, = producers
    need(str(producer.parents[1]) == leaf["observation"]["detail"]["job"]
         and np.array_equal(decode_rgba(producer.read_bytes()), decode_rgba(full)),
         "Served cache PNG differs in RGBA from its unique native producer")
    native_render = producer.with_name("BLENDER_RESULT.json")
    native_inventory = reference / "inventory/BLENDER_RESULT.json"
    native_capture = numeric / "capture/BLENDER_RESULT.json"
    need(all(read(path)["owned_blender_pid"] == leaf["owner_pid"] for path in
             (native_render, native_inventory, native_capture)), "Wrong actual Blender process")
    packet = numeric / "capture/MESH.npz"
    with np.load(packet, allow_pickle=False) as mesh:
        vertices, faces, ids = mesh["vertices"], mesh["faces"], mesh["source_ids"]
        need(stdout["geometry"] == {"vertex_count": len(vertices), "triangle_count": len(faces),
             "edge_rows": faces[[0, -1]].tolist(), "selected_vertices": vertices[[0, -1]].tolist(),
             "source_ids": ids[[0, -1]].tolist()}, "The numeric operation did not read the actual native mesh")
    need(outcome["capture"]["source_sha256"] == read(native_capture)["source_sha256"], "Native source hash mismatch")
    executor = numeric / "executor/COMPLETE_RESULT.json"
    pixel_reads = read(executor)["image_pixel_reads"]
    for role, png in (("reference", ref_images[0]), ("current", full)):
        array = decode_rgba(png)
        rgb = array[..., :3]
        visible = stdout["pixels"][role]
        need(visible == {"rgb_shape": list(rgb.shape), "rgba_shape": list(array.shape), "rgb_agreement": True,
                         "rgb_read_only": True, "rgba_read_only": True, "sums": array.sum(axis=(0, 1)).tolist()},
             "Public programmable RGB/RGBA values do not match their actual PNG responses")
        decoded = {"RGB": sha256(rgb.tobytes()).hexdigest(), "RGBA": sha256(array.tobytes()).hexdigest()}
        matching = [row for row in pixel_reads if row["role"] == role and row["sha256"] == sha256(png).hexdigest()]
        need(len(matching) == 2 and {row["mode"]: row["decoded_sha256"] for row in matching} == decoded,
             "Whole-array numeric reads do not bind to the actual image responses")

    calls = []
    for label, item, observed in zip(("shared_reference", "shared_render", "shared_rgba_numeric"), received, qualified,
                                    strict=True):
        job, body, images, size = observed
        index = item["business_index"]
        calls.append({"label": label, "name": item["name"], "index": index, "arguments": item["arguments"],
                      "error": bool(item["reply"].get("isError")), "status": body.get("status"), "reason": body.get("reason"),
                      "job": str(job), "app": pin(folder / f"CLIENT_ACTION_{index:02}.json"),
                      "request": pin(job / "MCP_REQUEST.json"), "reply": pin(job / "MCP_REPLY_META.json"),
                      "text_bytes": size, "image_bytes": [len(raw) for raw in images],
                      "images": [{"sha256": sha256(raw).hexdigest(), "bytes": len(raw)} for raw in images],
                      "wall_ns": item["end_ns"] - item["begin_ns"]})
    return {"calls": calls, "registered_camera": cam, "mesh_packet": pin(packet), "numeric_executor": pin(executor),
            "actual_current_render_producer": pin(producer), "actual_current_png": pin(served),
            "native_render": pin(native_render), "native_inventory": pin(native_inventory),
            "native_capture": pin(native_capture), "same_rgba_after_png_metadata_sanitisation": True,
            "extra_renders": 0}


def main():
    began = now()
    original = RUNTIME / "preflight_002/RESULT.json"
    data = read(original)
    need(data["status"] == "fail" and data["contract"] == CONTRACT and data["mode"] == MODE
         and data["source_files"] == source_pins() and data["sources_unchanged"]
         and data["catalog_equal"] and not data["halted"] and data["model_submissions"] == 0,
         "Second preflight identity or actual model budget changed")
    for p in core.contained_pins(data):
        check(p)
    camera = read(check(data["public_fixture"]))["camera"]
    amended = {}
    for arm, source in data["cases"]["p01"].items():
        path = check(source)
        leaf = read(path)
        need(leaf["status"] == "fail" and leaf["observation"]["initial"]["status"] == "local_deviation"
             and leaf["observation"]["detail"]["status"] == "local_deviation"
             and "The full current PNG should reuse the original local detail's render" in leaf["error"]
             and leaf["app_close"]["exit_code"] == 0 and leaf["gui_close"]["process_reaped"]
             and not leaf["unexpected_blends"] and leaf["model_submissions"] == 0
             and not leaf.get("gui_cleanup_failure") and not leaf.get("app_cleanup_failure"),
             "The isolated failure was not the comparison of the two encoded PNGs")
        numeric = verify_numeric(path.parent, leaf, camera)
        qualified = path.with_name("QUALIFIED.json")
        corrected = {**leaf, "status": "pass", "numeric_control": numeric, "raw_failed_verifier": source,
                     "recovery": "same_two_native_and_client_receipts_offline"}
        if qualified.is_file():
            need(read(qualified) == corrected, "Prior offline receipt did not match current recomputation")
        else:
            save(qualified, corrected)
        amended[arm] = pin(qualified)
    cases = {**data["cases"], "p01": amended}
    need(len(cases) == 6 and all(set(pair) == {"A", "B"} and all(read(check(v))["status"] == "pass"
             for v in pair.values()) for pair in cases.values()), "The original twelve preflight cells were not qualified")
    output = RUNTIME / "qualification_001"
    output.mkdir(exist_ok=False)
    result = output / "RESULT.json"
    save(result, {**data, "status": "pass", "cases": cases,
                  "raw_as_run": pin(original), "raw_first_attempt": pin(RUNTIME / "preflight_001/RESULT.json"),
                  "offline_verifier": pin(Path(__file__)), "offline_verifier_ns": now() - began,
                  "additional_app_sessions": 0, "additional_native_sessions": 0})
    print(pin(result), flush=True)


if __name__ == "__main__":
    main()
