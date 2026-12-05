"""From the ordinary wheels' real wire and Blender witnesses, verify the engineering gate."""
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

import numpy as np
from PIL import Image

from check080 import ROOT, ensure, pin, put, read
from audit079 import calls


FINAL = "71983bc4b390789764f0b6cec6998238b7896743"


def received_images(leaf, label, expected):
    signed = read(leaf / (label + ".json"))
    sequence = signed["rpc_id"]
    request_path = leaf / "stdio/TX.jsonl"
    reply_path = leaf / "stdio/RX.jsonl"
    with request_path.open("rb") as stream:
        request = next(row for line in stream if (row := json.loads(line)).get("id") == sequence)
    with reply_path.open("rb") as stream:
        reply, line_bytes = next((row, len(line.rstrip(b"\r\n"))) for line in stream
                                 if (row := json.loads(line)).get("id") == sequence)
    ensure(request["params"]["arguments"] == signed["request"], request)
    wire = reply["result"]
    body = wire["content"][0]["text"]
    ensure(len(body.encode("utf-8")) == signed["text_utf8_bytes"] and
           (wire.get("structuredContent") or json.loads(body)) == signed["value"], "Receipt body differs from ordinary wire")
    images = []
    for row in expected:
        index = row["content_index"]
        ensure(type(index) is int and index >= 1, row)
        block = wire["content"][index]
        ensure(block["mimeType"] == "image/png" and block["type"] == "image", row)
        png = b64decode(block["data"], validate=True)
        checksum = sha256(png).hexdigest()
        with Image.open(BytesIO(png)) as graphic:
            graphic.load()
            ensure(graphic.format == "PNG" and graphic.size == (1440, 1440), row)
        ensure(checksum == row["sha256"], row)
        if path := row.get("original_link"):
            disk = pin(Path(path))
            ensure(checksum == disk["sha256"] and len(png) == disk["bytes"], row)
        images.append({"role": row["role"], "bytes": len(png), "sha256": checksum, "content_index": index})
    ensure(len(images) == signed["image_count"], "Unexpected extra media in response")
    return {"text_bytes": signed["text_utf8_bytes"], "raw_line_bytes": line_bytes,
            "png_bytes": sum(row["bytes"] for row in images), "images": images,
            "wire": {"request": pin(request_path), "reply": pin(reply_path)}, "rpc_id": sequence}


def draft_images(leaf):
    trial = read(leaf / "TRIAL_VIA_EXACT_RETURNED_ACTION.json")["value"]
    photos = read(leaf / "SAME_DRAFT_NEUTRAL_ORIGINALS.json")["value"]
    ensure(trial["preview_ref"] == photos["preview_ref"], photos)
    received = received_images(leaf, "SAME_DRAFT_NEUTRAL_ORIGINALS", photos["images"])
    needed = {role + suffix for role in ("closeup", "portrait", "target_angle") for suffix in ("_before", "_preview")}
    ensure(needed <= {m["role"] for m in received["images"]}, needed)
    output = {}
    for link in photos["originals_delivery"]["files"]:
        image = pin(Path(link["path"]))
        ensure(image["sha256"] == link["sha256"] and any(item["sha256"] == image["sha256"]
                                                       for item in received["images"]), link)
        with Image.open(image["path"]) as graphic:
            graphic.load()
            ensure(graphic.size == (1440, 1440), link)
        output[link["role"]] = image
    ensure(len(output) == 4, output)
    return {**received, "openable_originals": output, "preview_ref": trial["preview_ref"],
            "geometry_sha256": trial["evaluated_geometry_sha256"]}


def same_native_arrays(first, second, keys):
    with np.load(first, allow_pickle=False) as first_array, np.load(second, allow_pickle=False) as second_array:
        return all(np.array_equal(first_array[key], second_array[key]) for key in keys)


def audit():
    folder = ROOT / "engineering"
    a_artec, a_wind = [folder / "a01" / ("A_" + case) for case in ("artec", "wind")]
    b_artec, b_wind, b_save = [folder / "b02" / ("B_" + case) for case in ("artec", "wind", "save")]
    slots = {}
    for file in sorted(folder.glob("*/*/RESULT.json")):
        result = read(file)
        ensure(result["source_unchanged"] and result["closed"]["status"] == "pass", file)
        summary = {k: result[k] for k in ("status", "wall_ns", "host_ready_ns", "stdio_ready_ns")}
        slots[file.parent.relative_to(folder).as_posix()] = {**summary, "result": pin(file),
            "closed_stdio": pin(file.parent / "stdio/CLOSED.json"), "product": result["product"],
            "calls": calls(file.parent)}
    for slot in (a_artec, a_wind, b_artec, b_wind, b_save):
        result = read(slot / "RESULT.json")
        ensure(result["status"] == "passed", result)
        if slot in (b_artec, b_wind, b_save):
            ensure(read(result["product"]["path"])["product"]["commit"] == FINAL, result["product"])

    orig = {}
    for case, slot in (("artec", b_artec), ("wind", b_wind), ("save", b_save)):
        budget = read(slot / "COLD_SHORT_BUDGET_AND_ORIGINALS.json")
        body = read(slot / "COLD_REF_ALIASES.json")["value"]
        received = received_images(slot, "COLD_REF_ALIASES", body["originals"])
        ensure(budget["under_ceiling"] and received["text_bytes"] <= budget["max_budget_bytes"], budget)
        orig[case] = {**received, "max_budget_bytes": budget["max_budget_bytes"]}

    rollback = read(b_artec / "RESULT.json")["engineering"]
    saved = read(b_save / "RESULT.json")["engineering"]
    for state in ("BEFORE", "PREVIEW"):
        ensure(same_native_arrays(*[p / f"ACTUAL_NATIVE_{state}.npz" for p in (b_artec, b_save)],
                                  ("world_mm", "faces")), "Engineering branches used different geometry")
    ensure(rollback["exact_rollback"] and same_native_arrays(b_artec / "ACTUAL_NATIVE_BEFORE.npz",
           b_artec / "ACTUAL_NATIVE_RESTORED.npz", ("world_mm", "faces")), "Independent rollback mismatch")

    for result in (rollback, saved):
        geo = result["score"]
        ensure(geo["scored_faces"] == 524 and geo["rms_gain_mm"] > 0 and geo["unlicensed_vertices_moved"] == 0 and
               geo["original_normal_vertices_moved"] == 0 and geo["adjacent_edge_evidence"]["status"] == "passed" and
               geo["actual"]["excess_outward_area_mm2"] == 0 and result["checks"]["contact_and_face_orientation"]["status"] == "pass"
               and all(count == 0 for mask in geo["hard_protected_moves"].values() for count in mask.values()), geo)
        ensure(result["prebind_relation"] != result["postbind_relation"] and result["remaining_before_trial"] == 1, result)
    ensure(pin(Path(saved["delivery"]["path"])) == saved["delivery"] and saved["verify_delivery"]["verified"], saved)
    cold = saved["independent_native"]
    with np.load(cold["native"]["path"], allow_pickle=False) as reopened, \
            np.load(b_save / "ACTUAL_NATIVE_PAIR.npz", allow_pickle=False) as actual:
        to_mm = cold["units_m"] * 1000
        ensure(all(np.array_equal(reopened[column] * to_mm, actual[snapshot])
                   for column, snapshot in (("world", "world_mm"), ("off_world", "zero_mm"))) and
               np.array_equal(reopened["faces"], actual["faces"]), "Cold file toggle differs from real native states")
    put(ROOT / "ENGINEERING.json", {"status": "passed", "product": FINAL, "slots": slots,
        "cold_original_deliveries": orig, "selected_trial_photos": {"rollback": draft_images(b_artec),
        "save": draft_images(b_save)}, "native_rollback": rollback, "native_save": saved,
        "independent_save_world_and_topology_match_live_states": True})


if __name__ == "__main__":
    audit()
