"""Reconstruct all original 018 image blocks and price each isolated presentation change in bytes."""

import base64
import hashlib
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-FIRST-REPLY-019/replay/candidate_002")
MODES = ("A", "summary_only", "dedupe_only", "B")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()


def validate_summary(original, summary):
    atoms = {v["evidence"]: v for v in original["sections"]}
    surface, normals = (atoms[k]["facts"] for k in ("surface", "normals"))
    state = summary["main_skin_position"]
    checked, changed = normals["same_native_corner_authored_checks"], normals["pixels_with_different_authored_corner_values"]
    assert (state["compared"], state["registered"], state["median"], state["min_max"], state["unit"]) == (
        surface["paired_visible_main_surface_pixels"], surface["sampled_registered_pixels"],
        surface["median_current_minus_reference_view_depth_m"], surface["min_max_current_minus_reference_view_depth_m"], "m")
    direction = summary["authoring_vs_derived_direction"]
    assert direction["authored_corners_checked_pixels"] == checked and direction["authored_delta_pixels"] == changed
    assert direction["median_geometric_face_delta_deg"] == normals["median_face_orientation_angle_delta_deg"]
    assert direction["median_shading_delta_deg"] == normals["median_evaluated_shading_angle_delta_deg"]
    assert summary["unresolved"]["not_paired"] == state["registered"] - state["compared"]
    assert summary["unresolved"]["why"] == surface["unknown_counts_by_reason"]
    facts = {(f["surface"], f["lighting"]): f["median_display_luma_0_to_1"]
             for k in ("appearance", "lighting") for f in atoms[k]["facts"]["frames"]}
    for light in summary["lighting_on_fixed_surface"]:
        role = light["same_surface"]
        x, y = facts[role, "current"], facts[role, "reference"]
        assert (x, y) == (light["current_lighting_luma"], light["reference_lighting_luma"])
        assert light["reference_lighting_minus_current_lighting"] == (None if x is None or y is None else y-x)


def main():
    totals = {k: Counter() for k in MODES}
    checked = Counter()
    for slot in sorted(ROOT.glob("s[0-9][0-9]")):
        rows = json.loads((slot/"EVENTS.json").read_bytes())["events"]
        captures = {m: (slot/(m+".jsonl")).read_bytes().splitlines(keepends=True) for m in MODES}
        assert all(len(v) == len(rows) for v in captures.values())
        previous = {m: {} for m in MODES}
        for i, event in enumerate(rows):
            source = event["original"]
            ref = source["app_raw_frame"]
            with Path(source["app"]["path"]).open("rb") as f:
                f.seek(ref["offset"])
                raw = f.read(ref["bytes"])
            assert digest(raw) == ref["sha256"]
            frame = json.loads(raw)
            original_content = frame["params"]["item"]["result"]["content"]
            original = json.loads(original_content[0]["text"])
            assert original == json.loads(Path(source["public_body"]["path"]).read_bytes())
            old_images = [block["data"] for block in original_content[1:]]
            for mode in MODES:
                line = captures[mode][i]
                if mode == "A":
                    assert digest(line) == source["original_frame_sha256"]
                    assert line in Path(source["relay"]["path"]).read_bytes().splitlines(keepends=True)
                content = json.loads(line)["result"]["content"]
                body = json.loads(content[0]["text"])
                assert {k: body[k] for k in original} == original
                if "decision_evidence" in body:
                    assert mode in {"summary_only", "B"}
                    validate_summary(original, body["decision_evidence"])
                    checked[mode] += 1
                images = [block["data"] for block in content[1:]]
                if mode in {"A", "summary_only"}:
                    assert old_images == images
                else:
                    roles = [(s["evidence_ref"], f["surface"], f["lighting"], f["crop_xyxy"])
                             for s in original.get("sections", [original])
                             for f in s.get("facts", {}).get("frames", [])]
                    rows_in_reply = body.get("image_delivery", [])
                    assert len(rows_in_reply) == len(old_images)
                    for j, row in enumerate(rows_in_reply):
                        assert (row["evidence_ref"], row["surface"], row["lighting"], row["crop_xyxy"]) == roles[j]
                        state = body["observation_snapshot"]["id"]
                        key = (state, row["png_sha256"])
                        if row["delivery"] == "earlier_reply":
                            image = previous[mode][key]
                        else:
                            image = images[row["attachment_index"]]
                        assert image == old_images[j] and digest(base64.b64decode(image)) == key[1]
                    for row in rows_in_reply:
                        if row["delivery"] == "attached":
                            previous[mode][state, row["png_sha256"]] = images[row["attachment_index"]]

                # Use the original App serializer's observed key order for each type.
                ordered = [{k: item[k] for k in original_content[0 if item["type"] == "text" else 1]} for item in content]
                frame["params"]["item"]["result"]["content"] = ordered
                projected = encode(frame) + b"\n"
                if mode == "A":
                    assert projected == raw
                totals[mode].update(replies=1, pngs=len(images), png_bytes=sum(len(base64.b64decode(b)) for b in images),
                                    text_bytes=len(content[0]["text"].encode()), app_bytes=len(projected), service_bytes=len(line))
    assert checked == {"B": 13, "summary_only": 13}
    assert totals["A"]["replies"] == 137 and totals["B"]["pngs"] == 60
    out = {"modes": totals, "summary_checks": checked, "scope": "App bytes for modified replies are offline projections."}
    (HERE/"REPLAY.json").write_bytes((json.dumps(out, indent=2)+"\n").encode())
    print(totals)


if __name__ == "__main__":
    main()
