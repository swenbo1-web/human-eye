"""Pin the comparison and test a reversible first-reply reorder on authentic 019 traffic."""

from base64 import b64decode
from collections import Counter
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-FIRST-REPLY-019/runtime")
PLAN_SHA = "168ff27fc44370d6f038a22eeeac740671ba37e8a66f5abf076f4ecd4048ae82"
ORDER = (
    ("richie", "mixed", "AB"), ("yunhex", "mixed", "BA"),
    ("richie", "geometry", "BA"), ("yunhex", "normals", "AB"),
    ("richie", "light", "AB"), ("yunhex", "hidden", "BA"),
    ("richie", "normal", "BA"), ("yunhex", "geometry", "AB"),
    ("richie", "normals", "AB"), ("yunhex", "light", "BA"),
    ("richie", "hidden", "BA"), ("yunhex", "normal", "AB"),
    ("yunhex", "mixed", "AB"), ("richie", "mixed", "BA"),
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def compact(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()


def save(name, obj):
    (HERE / name).write_bytes((json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode())


def replay_slot(slot):
    raw = SOURCE / "formal_001" / slot / "app_protocol/RX.jsonl"
    moved = None
    counts = Counter()
    for line in raw.read_bytes().splitlines(keepends=True):
        row = json.loads(line)
        item = row.get("params", {}).get("item", {})
        if row.get("method") != "item/completed" or item.get("server") != "eye_observation":
            continue
        content = item["result"]["content"]
        body_text = content[0]["text"].encode()
        body = json.loads(body_text)
        counts["replies"] += 1
        png = [sha(b64decode(chunk["data"], validate=True)) for chunk in content[1:]]
        counts["pngs"] += len(png)
        if moved is not None or body.get("status") != "organized_observation":
            counts["untouched_replies"] += 1
            continue
        keys = list(body)
        assert keys[:2] == ["status", "intent"] and keys.index("decision_evidence") > 2
        assert compact(row) + b"\n" == line and compact(body) == body_text
        new_body = {k: body[k] for k in ("status", "intent", "decision_evidence")}
        new_body.update(body)
        revised = compact(new_body)
        assert json.loads(revised) == body and len(revised) == len(body_text)
        content[0]["text"] = revised.decode()
        new_frame = compact(row) + b"\n"
        assert len(new_frame) == len(line) and new_frame != line
        verified = json.loads(new_frame)["params"]["item"]["result"]["content"]
        assert [sha(b64decode(p["data"], validate=True)) for p in verified[1:]] == png
        decoded = json.loads(verified[0]["text"])
        content[0]["text"] = compact({k: decoded[k] for k in keys}).decode()
        assert compact(row) + b"\n" == line
        moved = {"call": item["id"], "ordinal": counts["replies"],
                 "original_frame_sha256": sha(line), "reordered_frame_sha256": sha(new_frame),
                 "body_bytes": len(revised), "frame_bytes": len(new_frame),
                 "before_offset": body_text.index(b'"decision_evidence"'),
                 "after_offset": revised.index(b'"decision_evidence"'), "png_sha256": png}
    assert moved is not None
    return {"counts": dict(counts), "original_log_sha256": sha(raw.read_bytes()), "change": moved}


def main():
    path = SOURCE / "FORMAL_PLAN.json"
    data = path.read_bytes()
    assert sha(data) == PLAN_SHA
    old = json.loads(data)
    cases = {}
    historical = {}
    for spec in old["slots"]:
        case = spec["case"]
        previous = cases.setdefault((spec["family"], old["condition_by_case_private"][case]), {})
        if previous:
            twin = next(iter(previous.values()))
            for key in ("case", "public", "goal", "asset", "prompt"):
                assert twin[key] == spec[key]
        previous[spec["arm"]] = spec
        if spec["arm"] == "B":
            historical[spec["id"]] = replay_slot(spec["id"])
    assert len(cases) == 12 and all(set(v) == {"A", "B"} for v in cases.values())
    fingerprints, seen, blocks = {}, Counter(), []
    for index, (character, condition, arms) in enumerate(ORDER, 1):
        pair = cases[character, condition]
        spec = pair["B"]
        public = spec["public"]
        for kind in ("current_blend", "reference_blend"):
            src = public[kind]
            if src["path"] not in fingerprints:
                geometry = Path(src["path"]).read_bytes()
                assert len(geometry) == src["bytes"] and sha(geometry) == src["sha256"]
                fingerprints[src["path"]] = src["sha256"]
        seen[character, condition] += 1
        blocks.append({"pair": index, "character": character, "condition_private": condition,
                       "repeat_of_same_geometry": seen[character, condition], "run_order": arms,
                       "old_control_slot_019": spec["id"], "case": spec["case"], "goal": spec["goal"],
                       "prompt_utf8_sha256": sha(spec["prompt"].encode()),
                       "current_sha256": public["current_blend"]["sha256"],
                       "reference_sha256": public["reference_blend"]["sha256"],
                       "registration_sha256": sha(compact(public))})
    assert Counter(t["run_order"] for t in blocks) == {"AB": 7, "BA": 7}
    assert all(v == (2 if c == "mixed" else 1) for (_, c), v in seen.items())
    freeze = {"cycle": "M6-PLUGIN-EYE-SUMMARY-ORDER-020", "historical_plan_sha256": PLAN_SHA,
              "implementation_parent": "0fc457269c0d2fc1667906b598997f69cbe94b71",
              "model": old["model"], "effort": old["effort"], "seconds_per_session": old["session_seconds"],
              "tool_limit_per_session": old["tool_cap"], "first_turns": 28, "followups": 0,
              "scope": "Evaluator only. Never expose condition_private, case labels or arm to the model.",
              "pairs": blocks}
    save("FROZEN_PAIRS.json", freeze)
    totals = sum((Counter(v["counts"]) for v in historical.values()), Counter())
    assert (totals["replies"], totals["untouched_replies"], totals["pngs"]) == (52, 40, 36)
    comparison = {"scope": "Offline manipulation of the same received 019 client frames; zero new model turns.",
                  "distinct_files_checked": len(fingerprints), "input_sha256_by_path": fingerprints,
                  "old_candidate_sessions": historical, "totals": dict(totals)}
    save("INTAKE.json", comparison)
    print(len(blocks), len(fingerprints), totals)


if __name__ == "__main__":
    main()
