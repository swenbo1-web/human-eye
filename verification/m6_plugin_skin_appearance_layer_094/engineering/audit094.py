"""Index ordinary 094 production requests, original photos, geometry and custody."""
from collections import Counter
import json

from baseline094 import ROOT, ensure, pin, put, read


ENGINEERING = ROOT / "engineering"


def wire(path):
    with path.open("rb") as lines:
        for line in lines:
            if line.strip():
                yield json.loads(line)


def summary(item):
    folder = item.parent
    value = read(item)
    owner = value["owned_close"]
    process = read(folder / "production/CLOSED.json")
    ensure(owner["exit_code"] == 0 and owner["process_reaped"] and not owner["released_port"]["any_listener"],
           f"{item} did not release its owned Blender or port")
    ensure(value["source_unchanged"] and process["reader_closed"] and not process["forced"], item)
    if value["status"] != "driver_failure":
        ensure(process["exit_code"] == 0, item)
    program = folder / "production"
    calls = {row["id"]: row["params"] for row in wire(program / "TX.jsonl") if row["method"] == "tools/call"}
    received = {row["id"] for row in wire(program / "RX.jsonl") if row.get("id") in calls}
    ensure(not (calls.keys() - received), f"Business call missing response in {folder}")
    receipt_tags = ("ACTUAL_CURRENT_GALLERY", "ACTUAL_READ_SELECTION", "ACTUAL_COLOUR_PREVIEW",
                    "ACTUAL_DRAFT_ORIGINALS", "ACTUAL_OWNED_REVIEW", "OUTDATED_DRAFT_REFUSED",
                    "ACTUAL_SAVE_COPY_AND_REOPEN", "ORDINARY_VERIFY_DELIVERY", "ACTUAL_EXACT_REVERT",
                    "EXTERNAL_EDIT_COMMIT_REFUSED", "REAL_STALE_PHOTO_READ", "REAL_STALE_ASSESSMENT_PREVIEW",
                    "WRONG_PHOTO", "WRONG_REFERENCE", "FOREIGN_SESSION")
    steps = {}
    for tag in receipt_tags:
        path = folder / f"{tag}.json"
        if path.is_file():
            reply = read(path)
            body = reply["value"]
            steps[tag] = {"result": pin(path), "status": body.get("status"), "is_error": reply["is_error"],
                          "reason": body.get("reason", body.get("error")), "wall_ns": reply["wall_ns"]}
            for key in ("classification", "coverage", "layers", "changed_texels", "exact_baseline_restored",
                        "geometry_and_corner_normals_preserved", "verified"):
                if key in body:
                    steps[tag][key] = body[key]
    result = {
        "result": pin(item), "status": value["status"], "wall_ns": value["wall_ns"],
        "scene_calls": len(calls), "ops": dict(Counter(row["arguments"].get("op", row["name"]) for row in calls.values())),
        "owned_gui_exit_code": owner["exit_code"], "owned_gui_port_released": owner["released_port"],
        "production_exit_code": process["exit_code"], "production_reader_closed": process["reader_closed"],
        "stdio": {role: pin(program / role) for role in ("TX.jsonl", "RX.jsonl", "CLOSED.json", "STDERR.txt")},
        "steps": steps,
    }
    if "selected_optical" in value:
        optical = value["selected_optical"]["body"]
        result["stock_selected_optics"] = {"specified_native": optical.get("specified_native"),
                                           "cause": optical.get("cause"), "geometry_unchanged": value["native_unchanged"]}
    if "images" in value:
        result["actual_delivery_images"] = value["images"]
    if "delivery" in value:
        result["actual_blend"] = value["delivery"]
    if "exception" in value:
        result["first_error"] = value["exception"]
    return result


def main():
    rows = {p.relative_to(ENGINEERING).parent.as_posix(): summary(p)
            for p in sorted(ENGINEERING.glob("*/*/RESULT.json"))}
    ensure(len(rows) == 23, f"Expected all recorded ordinary slots including failures, saw {len(rows)}")
    return put(ROOT / "ENGINEERING_APPEARANCE_094.json", {
        "cycle": ROOT.name, "scope": "ordinary production stdio only, no model or App inference",
        "first_unstarted_driver_error": pin(ENGINEERING / "A_LEE_FIRST_BOOTSTRAP.json"),
        "status_counts": dict(Counter(row["status"] for row in rows.values())),
        "ordinary_scene_calls": sum(row["scene_calls"] for row in rows.values()),
        "ordinary_sum_wall_ns": sum(row["wall_ns"] for row in rows.values()),
        "rows": rows,
    })


if __name__ == "__main__":
    print(main(), flush=True)
