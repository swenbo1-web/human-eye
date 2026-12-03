"""Verify draft identity and actual client intake for 054 read-only image reports."""
from collections import Counter
from pathlib import Path
import json

from audit054_rubric import ROOT, SLOTS, pin, read, write
from audit054_wire import _packet_body, checked, require


def _provider_reply(call, inputs):
    for row in inputs:
        if str(row["request_id"]) != str(call["relay"]["request_id"]):
            continue
        output = Path(row["trace"]).with_name("OUT.jsonl")
        for line in output.read_bytes().splitlines():
            envelope = json.loads(line)
            if str(envelope.get("id")) == str(row["request_id"]):
                return envelope.get("result")
    return None


def verify(receipt, plan):
    record = read(receipt)
    custody = record["custody"]
    files = {row["sha256"]: row for row in custody["private_render_artifacts"]}
    counted, details = set(), []
    roles, renders, reused = Counter(), Counter(), Counter()
    for call in record["calls"]:
        body = _packet_body(_provider_reply(call, record["exact_attempt_identity"]["relay_frames"]))
        local_view = call["tool"] == "human_eye_local_refine" and call["op"] == "view_preview" and "work" in body
        source_frame = call["tool"] == "human_eye_scene_observe" and bool(body.get("frames"))
        if not (local_view or source_frame):
            require(not call["model_picture_receipts"], "unclassified delivered image")
            continue
        work = body["work"]
        if local_view:
            before, current = plan["comparison"]["sha256"], plan["selected"]["sha256"]
            require(body["saved_state"] == {"before_sha256": before, "preview_sha256": current, "review_only": True},
                    "local-view comparison no longer refers to the actual pair")
            renders["bound_draft_blender_renders"] += work["baseline_renders_this_request"] + work["preview_renders_this_request"]
            reused["bound_draft_cached_views"] += work["image_reuses"]
            for state, worker in work["workers"].items():
                require(worker["snapshot_sha256"] == (before if state == "before" else current)
                        and worker["exit_code"] == 0 and worker["reaped"] and worker["profile_removed"],
                        "draft worker identity or owned cleanup is unproven")
            images = [{"role": row["role"], "sha256": row["sha256"], "bytes": row["bytes"],
                       "asset": before if row["state"] == "before" else current,
                       "proof": files[row["native_full_render"]["sha256"]]}
                      for row in body.get("images", [])]
        else:
            renders["ordinary_scene_rasters_attempted"] += work["raster_attempts"]
            renders["ordinary_scene_rasters_completed"] += work["raster_completed"]
            reused["ordinary_scene_raster_reuses"] += work["frame_reuses"]
            images = [{"role": "independent_scene:" + row["view_name"], "sha256": row["image_sha256"],
                       "bytes": row["PNG_bytes"], "asset": row["scene_identity"], "proof": pin(Path(row["image_path"]))}
                      for row in body["frames"]]
        tied = []
        for observed in call["model_picture_receipts"]:
            key = observed["model_raw_frame"]["offset"], observed["part"]
            if key in counted:
                continue
            same = [i for i in images if (i["sha256"], i["bytes"]) == (observed["sha256"], observed["bytes"])]
            require(bool(same), "actual model PNG is missing bound native image")
            prior_same = sum(row["image"]["sha256"] == observed["sha256"] for row in tied)
            image = same[prior_same]
            checked(image["proof"])
            counted.add(key)
            roles[image["role"]] += 1
            tied.append({"image": image, "actual_model_input": observed})
        details.append({"sequence": call["relay"]["sequence"], "provider_body": body["status"],
                        "request_image_work": work if local_view else {
                            key: work[key] for key in ("raster_attempts", "raster_completed", "frame_reuses", "PNG_bytes")},
                        "actual_intake": tied})
    require(len(counted) == record["attempts"]["actual_visible_png_count"], "duplicate or miscounted input picture")
    return {"input_receipt": pin(receipt), "actual_model_image_roles": dict(roles),
            "successful_return_image_work": dict(renders), "reuse": dict(reused), "requests": details}


if __name__ == "__main__":
    paired = read(ROOT / "intake" / "PLAN.json")["paired_files"]
    write(ROOT / "audit" / "MEDIA_BOUND_001.json", {
        slot: verify(ROOT / "audit" / f"{slot.upper()}_ASSOCIATED_002.json", paired[slot]) for slot in SLOTS
    })
