"""Check the original service frames, model inputs and meshes for the two 064 trials."""

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_current_mark_readback_063_review"))
from review063 import app, inventory, ordinary, read, same, verified_source

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-ACTIVE-DRAFT-REVIEW-064")
INDEX = "4c99ac74d53868f8f2c36655a66c522e7976831522b771aa51358fd6a52c7723"
PRODUCT = "9d4f62e0250a81d656786c0ff23fe1e20be3b521"


def check_mesh(folder, body, active):
    reg = read(folder / "LIVE_MARKS_063.json")["local_refine"]["registration"]
    with (np.load(folder / "NATIVE_BEFORE.npz") as base, np.load(folder / "NATIVE_ACTIVE_DRAFT.npz") as draft,
          np.load(folder / "NATIVE_AFTER_READER.npz") as after, np.load(folder / "NATIVE_AFTER_REVERT.npz") as reverted):
        same(base, reverted)
        same(draft if active else base, after)
        same(base, draft, ("matrix", "triangles"))
        delta = (draft["world"] - base["world"]) * 1000
        moved = set(np.flatnonzero(np.any(delta != 0, axis=1)))
        assert len(moved) == 10 and not any(moved.intersection(group) for group in reg["hard_regions"].values())
        values = []
        if active:
            direction = np.asarray(reg["view_direction_outward"], dtype=float)
            direction /= np.linalg.norm(direction)
            for row in body["current_mark_readback"]["marks"]:
                verts = base["triangles"][row["triangle"]]
                np.testing.assert_array_equal(verts, row["vertices"])
                lift = float(np.asarray(row["barycentric"]) @ delta[verts] @ direction)
                remainder = row["authored_outward_interval_mm"][0] - lift
                np.testing.assert_allclose([lift, remainder], [row["actual_outward_since_bind_mm"],
                                           row["actual_remaining_to_authored_interval_mm"][0]], rtol=0, atol=1e-8)
                values.append([lift, remainder])
        else:
            assert body["status"] == "no_active_draft" and "current_mark_readback" not in body
        return {"vertices": len(delta), "moved_in_prepared_draft": len(moved),
                "reader_moved": 0, "actual_lift_and_remaining_mm": values}


def model(slot):
    folder = ROOT / "formal/formal_001" / slot
    sent, received = app(folder)
    prompt, = [q["params"] for q in sent if q.get("method") == "turn/start"]
    turn = read(folder / "turn_1/TURN.json")
    calls = []
    for service in (folder / "service_wire").iterdir():
        for raw in (service / "IN.jsonl").read_bytes().splitlines():
            request = json.loads(raw)
            meta = request.get("params", {}).get("_meta", {})
            if (request.get("method") == "tools/call" and meta.get("threadId") == prompt["threadId"]
                    and meta.get("x-codex-turn-metadata", {}).get("turn_id") == turn["turn_id"]):
                calls.append((service, request))
    (service, request), = calls
    args = request["params"]["arguments"]
    assert args == {"op": "measure_sparse", "measurement_detail": "points", "preview_ref": "current", "session_id": "local-refine-064"}
    assert request["params"]["name"] == "human_eye_local_refine"
    reply, = [json.loads(line)["result"] for line in (service / "OUT.jsonl").read_bytes().splitlines()
              if json.loads(line).get("id") == request["id"]]
    body = json.loads(reply["content"][0]["text"])
    hits = []
    for at, frame in received:
        p = frame.get("params", {})
        item = p.get("item", {})
        if frame.get("method") != "rawResponseItem/completed" or p.get("turnId") != turn["turn_id"] or item.get("type") != "custom_tool_call_output":
            continue
        for block in item["output"]:
            t = block.get("text", "")
            if t.startswith("{") and json.loads(t) == body:
                hits.append(at)
    assert hits and body["writes"] == 0 and body["read_only"]
    action = read(folder / "OPERATOR_PREVIEW.json")["body"]
    prompt_text = json.dumps(prompt["input"], ensure_ascii=False)
    assert action["preview_ref"] not in prompt_text and action["scope_ref"] not in prompt_text
    final = (folder / "turn_1/FINAL.txt").read_text(encoding="utf-8")
    active = slot == "s01"
    if active:
        assert all(t in final for t in ("0.188", "0.190", "0.071", "0.073", "0.105"))
    else:
        assert "没有正在生效的试稿" in final and "0.188" not in final
    return {"call_count": len(calls), "status": body["status"], "input_ms": (hits[0] - turn["posted_ns"]) / 1e6,
            "mesh": check_mesh(folder, body, active)}


def main():
    files = inventory(ROOT, INDEX)
    bench = ROOT / "ordinary"
    sources = [verified_source(bench / path, commit) for path, commit in
               [("a_live_001/A", "122100bcb6b6f0d5dd2d2023780a26fd73f25bd4"), ("b_light_001/B", PRODUCT)]]
    for case in ("a_live_001", "a_reverted_001"):
        assert ordinary(bench / case / "A", "READER_MEASURE_CURRENT_LITERAL.json")["error"] == "local_refine_operation_arguments_invalid"
    native = {}
    for case in ("b_light_001", "b_moderate_001"):
        folder = bench / case / "B"
        body = ordinary(folder, "READER_MEASURE_CURRENT.json")
        explicit = ordinary(folder, "OPERATOR_EXPLICIT_POINTS.json")
        for actual, original, evidence in zip(body["current_mark_readback"]["marks"],
                explicit["current_mark_readback"]["marks"], explicit["target_evidence"]["points"], strict=True):
            expected = original.copy()
            del expected["write_support"]
            expected["front_current_full_xy"] = evidence["views"]["front"]["current_full_xy"]
            assert actual == expected
        native[case] = check_mesh(folder, body, True)
    for case, name, status in [("b_reverted_001", "READER_MEASURE_CURRENT", "no_active_draft"),
                               ("b_ambiguous_001", "READER_MEASURE_CURRENT", "insufficient_evidence"),
                               ("b_external_001", "READER_EXTERNAL_UNVERIFIED", "error"),
                               ("b_light_001", "READER_FOREIGN_SESSION", "error")]:
        body = ordinary(bench / case / "B", name + ".json")
        assert body["status"] == status and "current_mark_readback" not in body
    result = {"inventory": files, "product_sources": sources, "engineering": native,
              "formal": {slot: model(slot) for slot in ("s01", "s02")}}
    (HERE / "RESULTS.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
