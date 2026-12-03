"""Apply the prerequisite and timing rules without promoting partial answers."""
from collections import Counter

from freeze055 import ORDER, ROOT, pin, read, write


def summarize(directory):
    rows = {}
    tokens = Counter()
    typed_images = 0
    for slot, arm, task in ORDER:
        source = directory / f"{slot.upper()}_ASSOCIATED_001.json"
        if not source.is_file():
            rows[slot] = {"arm": arm, "task": task, "status": "not_scored"}
            continue
        result = read(source)
        attempts = result["actual_attempts"]
        calls = result["actual_calls"]
        usage = result["usage"]["raw"]["total"]
        tokens.update(usage)
        photos = sum(result["actual_media"]["model_typed_input_pngs"].values())
        typed_images += photos
        rows[slot] = {"arm": arm, "task": task, "status": "complete" if result["completed"] else "incomplete",
                      "first_successfully_returned_right_pair": result["first_scene_pair_provider"],
                      "first_result_right_pair_seen_by_model": result["first_scene_pair_reached_model"],
                      "real_business_attempts": attempts["exact_combined"], "first_scene": result["first_scene"]["args"] if result["first_scene"] else None,
                      "comparison_attempts": sum(call["args"].get("profile_detail") == "opposite_eye_change" for call in calls),
                      "operation_parameter_errors": sum(call["reason"] == "local_refine_operation_arguments_invalid" for call in calls),
                      "model_received_pngs": photos, "user_can_open_both_images": result["sufficient_originals_opened"],
                      "ordinary_request_bytes": sum(call["packet"]["wire_request_bytes"] for call in calls),
                      "ordinary_reply_bytes": sum(call["packet"]["wire_response_bytes"] for call in calls),
                      "guide_visible_ms": result["guide_visible_ms"], "times": result["timing"], "usage": usage, "artifact": pin(source)}
    pairs = {}
    for task in ("numeric", "mixed", "photo"):
        view = {row["arm"]: row for row in rows.values() if row["task"] == task}
        quality_equal = all(row["status"] == "complete" for row in view.values())
        paired = {"complete_and_equal": quality_equal}
        for phase in ("first_sufficient_model_ms", "complete_numeric_text_ms", "complete_user_task_ms", "final_ms", "full_wall_ns"):
            a, b = (view[arm].get("times", {}).get(phase) for arm in ("A", "B"))
            paired[phase] = {"A": a, "B": b, "B_minus_A": b-a if a is not None and b is not None else None}
        pairs[task] = paired
    count = {arm: sum(row.get("first_result_right_pair_seen_by_model", False) for row in rows.values()
                      if row["arm"] == arm and row["task"] in {"numeric", "mixed"}) for arm in ("A", "B")}
    only_photo = next(r for r in rows.values() if r["arm"] == "B" and r["task"] == "photo")
    photos = [r for r in rows.values() if r["task"] == "photo"]
    accept = (count["B"] == 2 and count["B"] > count["A"]
              and all(r["status"] == "complete" for r in rows.values() if r["arm"] == "B")
              and all(r.get("user_can_open_both_images") for r in photos) and only_photo.get("comparison_attempts") == 0)
    consistency = all(pairs[task]["complete_and_equal"] and pairs[task]["complete_user_task_ms"]["B_minus_A"] < 0
                      for task in ("numeric", "mixed"))
    write(directory / "FORMAL_AGGREGATE_001.json", {"acceptance": accept, "first_pair_by_arm": count,
          "equal_and_faster_on_both_comparison_tasks": consistency, "rows": rows, "paired_descriptive_times": pairs,
          "actual_total_usage": dict(tokens), "actual_png_model_inputs": typed_images})


if __name__ == "__main__":
    summarize(ROOT / "audit")
