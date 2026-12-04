"""Verify the sealed 074 files, original model input frames, ordinary calls and linked deliverables."""
import base64
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess

from PIL import Image


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-SURFACE-STROKE-074")
HERE = Path(__file__).resolve().parent
WORK = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe")
SEAL = "695e2d65a726b989a35881204abe7d990b24c507"
INVENTORY_SHA = "243cf64b97a86efa3ebc532e3b8db60240443fb60ab642010cf46db401ebb83d"


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def provenance():
    path = ROOT / "RAW_INVENTORY.json"
    assert sha(path) == INVENTORY_SHA
    inventory = read(path)
    seen = set()
    size = 0
    for row in inventory["files"]:
        member = (ROOT / row["relative"]).resolve()
        assert member.is_relative_to(ROOT.resolve()) and member == Path(row["path"]).resolve()
        assert member not in seen and member.stat().st_size == row["bytes"] and sha(member) == row["sha256"]
        seen.add(member)
        size += row["bytes"]
    assert len(seen) == inventory["entries"] == 3944 and size == inventory["file_bytes"]
    index_name = "verification/m6_plugin_continuous_surface_stroke_074/EVIDENCE.json"
    index = json.loads(subprocess.check_output(["git", "show", SEAL + ":" + index_name], cwd=WORK))
    for row in [*index["source_files"], *index["primary_evidence"].values()]:
        member = Path(row["path"])
        assert member.stat().st_size == row["bytes"] and sha(member) == row["sha256"]
    products = {}
    for folder in ("product_geometry_004", "product_geometry_005", "consumer/product_001"):
        catalog = read(ROOT / folder / "PRODUCT.json")["product"]
        blob_records = subprocess.check_output(["git", "ls-tree", "--full-tree", "-rz", catalog["commit"]], cwd=WORK)
        blobs = {}
        for record in blob_records.rstrip(b"\0").split(b"\0"):
            meta, name = record.split(b"\t", 1)
            blobs[name.decode()] = meta.split()[-1].decode()
        files = catalog["identity"]["source_files"]
        for row in files:
            body = (ROOT / folder / "src" / row["path"]).read_bytes()
            header = b"blob " + str(len(body)).encode() + b"\0"
            assert hashlib.sha1(header + body).hexdigest() == blobs[row["path"]]
            assert hashlib.sha256(body).hexdigest() == row["sha256"]
        products[folder] = {"commit": catalog["commit"], "files_checked": len(files)}
    return {"inventory_sha256": INVENTORY_SHA, "verified_files": len(seen), "verified_bytes": size,
            "submission": SEAL, "source_files": len(index["source_files"]),
            "primary_receipts": len(index["primary_evidence"]), "loaded_source_trees": products}


def app_images(slot, turn):
    times = {}
    final = None
    total_blocks = 0
    raw = slot / "app_protocol"
    with (raw / "RX.jsonl").open("rb") as packets, (raw / "RX_TIMES.jsonl").open("rb") as clock:
        for line, stamp in zip(packets, clock, strict=True):
            event = json.loads(line)
            t = json.loads(stamp)["at_ns"]
            data = event.get("params", {})
            if event.get("method") != "rawResponseItem/completed" or data.get("turnId") != turn["turn_id"]:
                continue
            item = data["item"]
            if item.get("phase") == "final_answer" and item.get("type") == "message":
                final = "".join(block.get("text", "") for block in item["content"]).strip()
            if item.get("type") != "custom_tool_call_output" or not isinstance(item.get("output"), list):
                continue
            for block in item["output"]:
                if block.get("type") != "input_image":
                    continue
                header, encoded = block["image_url"].split(",", 1)
                assert header == "data:image/png;base64"
                content = base64.b64decode(encoded, validate=True)
                with Image.open(io.BytesIO(content)) as im:
                    im.load()
                times.setdefault(hashlib.sha256(content).hexdigest(), t)
                total_blocks += 1
    assert final == (slot / "turn_1/FINAL.txt").read_text(encoding="utf-8-sig").strip()
    return times, total_blocks, final


def actual_operations(slot):
    for stream in sorted((slot / "service_wire").iterdir()):
        with (stream / "IN.jsonl").open(encoding="utf8") as f:
            requests = {msg["id"]: msg["params"]["arguments"] for msg in map(json.loads, f)
                        if msg.get("method") == "tools/call"}
        with (stream / "OUT.jsonl").open(encoding="utf8") as f:
            for msg in map(json.loads, f):
                if msg.get("id") not in requests:
                    continue
                args = requests[msg["id"]]
                parts = msg.get("result", {}).get("content", [])
                if parts and parts[0]["type"] == "text" and args.get("op") in ("commit", "view_preview", "verify_delivery"):
                    yield args, json.loads(parts[0]["text"]), parts


def consumer(relative):
    slot = ROOT / relative
    turn = read(slot / "turn_1/TURN.json")
    times, all_blocks, final = app_images(slot, turn)
    ops = list(actual_operations(slot))
    commits = [reply for args, reply, _ in ops if args.get("op") == "commit" and reply.get("status") == "saved"]
    assert len(commits) == 1
    saved = commits[0]
    reopened = [reply for args, reply, _ in ops if args.get("op") == "verify_delivery" and
                reply.get("operation_id") == saved["operation_id"] and reply.get("verified")]
    assert reopened and not any(row.get("save_reapplied") for row in reopened)
    views = [(reply, parts) for args, reply, parts in ops if args.get("op") == "view_preview" and
             reply.get("preview_ref") == saved["preview_ref"] and "images" in reply]
    assert len(views) == 1
    view, parts = views[0]
    wire_hashes = {hashlib.sha256(base64.b64decode(b["data"], validate=True)).hexdigest()
                   for b in parts if b.get("type") == "image"}
    required = {"closeup_before", "closeup_preview", "target_angle_preview", "portrait_preview"}
    records = {row["role"]: row for row in view["images"] if row["role"] in required}
    assert set(records) == required
    sight = {}
    for role, row in records.items():
        digest = row["sha256"]
        assert digest in wire_hashes and (row["width"], row["height"]) == (1440, 1440)
        sight[role] = {"sha256": digest, "received_s": (times[digest] - turn["posted_ns"]) / 1e9}
    linked = []
    for target in re.findall(r"\]\(([^)]+)\)", final):
        path = Path(target.strip("<>"))
        assert path.resolve().is_relative_to((slot / "delivery").resolve())
        if path.suffix.lower() == ".png":
            with Image.open(path) as im:
                im.load()
        linked.append({"name": path.name, "sha256": sha(path)})
    assert any(item["sha256"] == saved["saved_sha256"] for item in linked)
    assert all(any(item["sha256"] == receipt["sha256"] for item in linked) for receipt in sight.values())
    starts = [entry["item"]["arguments"].get("op") for entry in turn["starts"]]
    assert starts.index("view_preview") < starts.index("commit") < starts.index("verify_delivery")
    return {"actual_turn": turn["turn_id"], "operations": starts, "role_images": sight, "raw_model_blocks": all_blocks,
            "first_seen_all_required_s": max(v["received_s"] for v in sight.values()), "final_s": (turn["final_ns"]-turn["posted_ns"])/1e9,
            "reopened_operation": saved["operation_id"], "accessible_reply_files": linked,
            "last_usage": turn["token_usage"][-1]["tokenUsage"]["total"]}


def main():
    provenance_result = provenance()
    garments = ROOT / "garment"
    ring = read(garments / "post_freeze_replay_001/RING_RESULT.json")
    choices = read(garments / "ordinary_read_002/RESULT.json")
    assert all(v == "ordinary_lookup_no_write" for v in choices.values())
    assert ring["reason"] == "same_skin_ring_or_authorized_aperture_undercovered"
    independent = read(garments / "post_freeze_replay_001/INDEPENDENT_SCORE.json")
    checks = {}
    for case in ("dent", "normal", "foreground"):
        samples = read(garments / "ordinary_read_002" / case / "CHORD_SAMPLES.json")
        checks[case] = {}
        for direction, line in samples["rays"].items():
            observed = sum(sample["same_material_point"] is True for sample in line)
            assert len(line) == 15 and observed == (0 if case == "foreground" else 15)
            assert observed == samples["chords"][direction]["measured_sample_count"]
            checks[case][direction] = observed
    garment = {"ordinary_cases": choices, "actual_ring": ring["meta"]["ring_points"],
               "licensed_aperture_points": ring["meta"]["licensed_aperture_points"], "scored_faces": independent["faces_total"],
               "measured_error_mm": independent["rms_along_positive_x_mm"], "areas_mm2": independent["area_mm2"],
               "same_material_two_view_samples_of_15": checks}
    report = {"provenance": provenance_result, "garment": garment, "model_inputs_and_delivery": {
        "shading": consumer("consumer/app_formal_001/s01"), "geometry": consumer("consumer/geometry/app_formal_001/s01")}}
    (HERE / "REVIEW.json").write_text(json.dumps(report, indent=2, ensure_ascii=False)+"\n", encoding="utf8", newline="\n")
    print("REVIEW_OK", provenance_result["verified_files"], {k: v["first_seen_all_required_s"] for k,v in report["model_inputs_and_delivery"].items()})


if __name__ == "__main__":
    main()
