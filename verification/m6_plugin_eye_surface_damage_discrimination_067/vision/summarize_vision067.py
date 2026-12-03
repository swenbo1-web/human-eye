"""Calculate closest footprint distance and bind actual costs to completed formal slots."""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image

from run_vision067 import ROOT, checked, pin, put, read, need


def enrich(mask, turns):
    pixels = np.asarray(Image.open(checked(mask["path"]))) > 0
    skin = np.load(checked(mask["first_hit_skin_mask"]), allow_pickle=False)
    row, column = np.where(pixels & skin)
    for turn in turns.values():
        for box in turn["boxes"]:
            left, top, right, bottom = box["px"]
            if len(row):
                dx = np.maximum(np.maximum(left-column, column-(right-1)), 0)
                dy = np.maximum(np.maximum(top-row, row-(bottom-1)), 0)
                distance = float(np.sqrt(np.min(dx*dx+dy*dy)))
                box["nearest_target_box_pixels"] = distance
                box["nearest_target_box_mm_camera_plane"] = distance / mask["map_scale_px_per_mm"]
            else:
                box["nearest_target_box_pixels"] = None
            box["scope"] = "known aligned target vs first-hit skin. Outside target remains unlabelled on Fengchi."
    return turns


def usage(turn):
    tail = turn.get("usage_updates") or []
    if not tail:
        return {}
    return tail[-1]["usage"]["total"]


def elapsed(first, last):
    return (last-first)/1e9 if first is not None and last is not None else None


def nominated_points(mask, second, qualifying, slot):
    visible = (np.asarray(Image.open(checked(mask["path"]))) > 0) & np.load(
        checked(mask["first_hit_skin_mask"]), allow_pickle=False)
    rows, columns = np.where(visible)
    private = None
    if slot == "s02":
        with np.load(checked(mask["private_mask"]), allow_pickle=False) as data:
            private = data["original_native_world"], data["source_faces"]
    outputs = {}
    for evidence in second.get("matched_native_text", []):
        key = evidence["call_id"]
        if key not in qualifying or key in outputs:
            continue
        parts = []
        for point in evidence["native_points"]:
            source = point.get("source") or {}
            representative = {"point": point["front_xy"], "status": point["status"], "actual_native_source": source,
                              "screen_point_in_actual_visible_target": False}
            x, y = point["front_xy"]
            u, v = int(x * visible.shape[1]), int(y * visible.shape[0])
            if len(rows):
                representative.update(screen_point_in_actual_visible_target=bool(visible[v, u]),
                                      nearest_known_visible_target_pixels=float(np.min(np.hypot(columns-u, rows-v))))
            if private is not None and source.get("native_triangle") is not None:
                world, triangles = private
                healthy = np.asarray(source["barycentric"]) @ world[triangles[source["native_triangle"]]]
                actual = np.asarray(source["world"])
                representative["actual_displacement_from_private_healthy_mm"] = float(np.linalg.norm(actual - healthy) * 1000)
            parts.append(representative)
        outputs[key] = parts
    return outputs


def summarize(folder: Path, gate: Path, out: Path):
    proof = read(gate)
    masks = read(checked(proof["scoring"]))["masks"]
    baseline = read(ROOT.parents[1] /
                    "M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/vision/private_score/ACTUAL_VISION_AUDIT_001.json")
    formal = read(folder / "SUMMARY.json")
    records = {}
    for slot, ref in formal["results"].items():
        judged = read(checked(ref))
        session = judged["independent_actual_wire"]
        preflight = read(checked(proof["actual_app"][slot]))
        stages = enrich(masks[slot], session["turns"])
        first = stages.get("1", {})
        second = stages.get("2", {})
        custody = read(checked(session["owned_closed"]))
        start = first.get("posted_ns")
        reads = [row for row in judged["all_ordinary_evidence_originals_entered_second_turn"] if row["call_id"] in judged["same_request_calls"]]
        # One ordinary supplement is sufficient only when its last image really entered model input.
        enough = dict()
        for event in reads:
            enough[event["call_id"]] = max(event["at_ns"], enough.get(event["call_id"], 0))
        total = usage(second) or usage(first)
        records[slot] = {"first_1440_only": judged["first_is_only_exact_front"], "verified_evidence_to_actual_model": judged["status"],
                         "actual_second_turn_count": int(bool(second)), "old_066_same_prompt_first": baseline["formal"][slot]["turns"]["1"]["final"],
                         "first": first, "second": second, "preflight_wall_sec": preflight["wall_ns"]/1e9,
                         "independent_actual_model_points": nominated_points(masks[slot], second, judged["same_request_calls"], slot),
                         "private_full_formal_wall_sec": session["wall_ns"]/1e9, "first_tokens": usage(first), "all_tokens": total,
                         "first_final_sec": elapsed(start, first.get("final_ns")),
                         "target_evidence_arrival_sec": elapsed(second.get("posted_ns"), min(enough.values()) if enough else None),
                         "second_final_sec": elapsed(second.get("posted_ns"), second.get("final_ns")),
                         "normal_owner_release": custody["status"] == "pass" and not custody["released_port"]["any_listener"],
                         "evidence": ref}
    token_names = ("inputTokens","cachedInputTokens","outputTokens","reasoningOutputTokens")
    sum_fields = lambda field: {name: sum(record[field].get(name,0) for record in records.values()) for name in token_names}
    put(out, {"first_answers": len(records), "issued_session_slots": list(records), "unlaunched": formal["unlaunched"],
              "qualified_supplement_count": sum(row["verified_evidence_to_actual_model"] == "pass" for row in records.values()),
              "first_only_token_sums": sum_fields("first_tokens"), "all_visible_token_sums": sum_fields("all_tokens"),
              "cases": records, "source": proof["vision_source"], "formal_claim": pin(ROOT / "FORMAL_CLAIM.json")})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("gate", type=Path)
    parser.add_argument("out", type=Path)
    summarize(**vars(parser.parse_args()))
