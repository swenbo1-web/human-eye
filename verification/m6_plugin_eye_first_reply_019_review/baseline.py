"""Measure repeated eye crops in the original 018 client under explicit redisplay."""

import base64
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-CAUSE-018/runtime")
ASSETS = Path("D:/codex data/2026-10-02/fps-blender-models")


def read(path):
    return json.loads(path.read_bytes())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def native_calls(slot):
    calls = {}
    for path in slot.glob("evidence/*/*/MCP_REQUEST.json"):
        params = read(path)["params"]
        cid = params["_meta"]["callId"]
        assert cid not in calls
        calls[cid] = path.parent, params["arguments"]
    return calls


def image_origins(section, origin):
    atom = section["evidence"]
    rows = section["facts"].get("frames", [])
    if not rows:
        return []
    native = read(origin / "NATIVE.json")
    processing = read(origin / "MEASURED_PROCESSING.json")
    frame_records = processing["postprocess_by_atom"][atom]
    assert len(rows) == len(frame_records)
    linked = []
    for frame, record in zip(rows, frame_records):
        role = frame["surface"] + "_" + frame["lighting"]
        source = native["frames"][role]
        assert (source["geometry"], source["lighting"]) == (frame["surface"], frame["lighting"])
        assert source["file"] == Path(record["source"]["path"]).name
        path = origin / ("CROP_" + role.upper() + ".png")
        assert path == Path(record["crop"]["path"])
        data = path.read_bytes()
        assert sha(data) == record["crop"]["sha256"]
        linked.append((role, sha(data), len(data)))
    return linked


def review_slot(spec):
    slot = ROOT / "formal_001" / spec["id"]
    calls = native_calls(slot)
    origins, delivered = {}, defaultdict(set)
    counts = Counter()
    for line in (slot / "app_protocol/RX.jsonl").read_bytes().splitlines():
        rec = json.loads(line)
        item = rec.get("params", {}).get("item", {})
        if rec.get("method") != "item/completed" or item.get("type") != "mcpToolCall":
            continue
        folder, args = calls.pop(item["id"])
        assert item["arguments"] == args
        content = item["result"]["content"]
        body = json.loads(content[0]["text"])
        assert body == read(folder / "PUBLIC_RESULT.json")
        counts["replies"] += 1
        images = [base64.b64decode(block["data"], validate=True) for block in content if block["type"] == "image"]
        if body["status"] == "observation_unavailable":
            assert not images
            continue
        expected = []
        snapshot = body["status"] == "snapshot_detail"
        for section in body.get("sections", [body]):
            ref = section["evidence_ref"]
            if snapshot:
                assert ref == args["evidence_ref"] and ref in origins
            else:
                assert ref not in origins
                origins[ref] = folder
            if args.get("include_images", not snapshot):
                expected.extend(image_origins(section, origins[ref]))
        assert len(images) == len(expected)
        redisplay = snapshot and args.get("include_images") is True
        if redisplay and images:
            counts["explicit_image_replies"] += 1
        in_reply = set()
        for data, (role, digest, size) in zip(images, expected):
            assert (sha(data), len(data)) == (digest, size)
            counts["images"] += 1
            counts["png_bytes"] += size
            if digest in delivered:
                counts["identical_to_prior_occurrence"] += 1
                counts["identical_png_bytes"] += size
                if redisplay:
                    counts["identical_on_explicit_redisplay"] += 1
                    counts["identical_on_explicit_redisplay_bytes"] += size
            # Conservative estimate: explicit rereads keep every original image block.
            if digest not in delivered or redisplay:
                counts["conservative_image_count"] += 1
                counts["conservative_png_bytes"] += size
            # Alternative for an explicit reread: show each requested distinct crop once in this reply.
            if digest not in delivered or (redisplay and digest not in in_reply):
                counts["per_distinct_redisplay_image_count"] += 1
                counts["per_distinct_redisplay_png_bytes"] += size
            in_reply.add(digest)
            delivered[digest].add(role)
    assert not calls
    counts["distinct_images_in_thread"] = len(delivered)
    counts["distinct_images_serving_multiple_conditions"] = sum(len(v) > 1 for v in delivered.values())
    return counts


def main():
    assets = {}
    for name, digest in {
        "Richie": "3e6d3a477c516e625515c327f6d4365da6821835206a5d8ce51779bdaba7aba0",
        "Yunhex": "f25116e94a56018afa97f2f3bd12307934b4103d972526a329f5ca3c36d48b3f",
    }.items():
        path = ASSETS / name / "outputs" / (name + "_Appearance.blend")
        data = path.read_bytes()
        assert sha(data) == digest
        assets[name] = {"bytes": len(data), "sha256": digest, "path": str(path)}
    totals = {key: Counter() for key in "AB"}
    results = {}
    for spec in read(ROOT / "FORMAL_PLAN.json")["slots"]:
        counts = review_slot(spec)
        totals[spec["arm"]].update(counts)
        results[spec["id"]] = {"prior_arm": spec["arm"], "counts": dict(counts)}
    assert (totals["A"]["replies"], totals["B"]["replies"]) == (82, 55)
    assert (totals["A"]["images"], totals["B"]["images"]) == (47, 64)
    assert (totals["A"]["png_bytes"], totals["B"]["png_bytes"]) == (822059, 1154702)
    receipt = {
        "kind": "offline intake using actual old App and native role/crop bindings; no new model or 019 run",
        "sources": assets, "old_arm_totals": totals, "old_sessions": results,
        "scope": "Counts concern PNG payloads only; re-fetches and behavior of the new client require live verification.",
    }
    Path(__file__).with_name("BASELINE.json").write_bytes((json.dumps(receipt, indent=2) + "\n").encode())
    print(json.dumps(totals))


if __name__ == "__main__":
    main()
