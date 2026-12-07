"""Audit closed 092 App rows against real ordinary, client and model records."""
from argparse import ArgumentParser
from pathlib import Path
import sqlite3
import sys
from unittest.mock import patch

from PIL import Image
from app092 import CASES, CONSUMER, HERE, PROMPT, ROOT, WRITES, checked, inherited, need, pin, put, read, was_closed

sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_subdivided_skin_visibility_090" / "scoring"))
import natural090 as prior
from natural_evidence090 import blocks
from receipt086 import operation

MATERIAL_FACTS = {"reference_compared", "regional_reference_compared", "surface_target_assessed",
                  "same_side_surface_measured", "measured", "assessed"}


def actual_liveness(leaf, row):
    need(was_closed(leaf, row), "A closed 092 record still owns App, relays or Blender")
    return {"app": row["app_close"], "owner_exit": pin(leaf / "OWNER_EXIT.json")}


def meters(leaf):
    with sqlite3.connect((leaf / "BUDGET.sqlite").resolve().as_uri() + "?mode=ro", uri=True) as sql:
        sql.row_factory = sqlite3.Row
        return [dict(row) for row in sql.execute("SELECT * FROM requests ORDER BY sequence")]


def surface_bytes(lane):
    settings = read(checked(lane["configuration"]))["local_refine"]
    guide = settings.get("guided_reference")
    if not guide:
        return {f"attached_{k}": p for k, p in lane["photos"].items()}
    sources = read(checked(guide["manifest"]))["cases"][guide["case"]]["sources"]
    return {view["image_ref"]: {**view["file"], "source": alias, "role": role,
            "image_ref": view["image_ref"], "size": view["full_resolution"],
            "source_file_sha256": entry["source"]["sha256"]}
            for alias, entry in sources.items() for role, view in entry["views"].items()}


def readonly_qualification(leaf):
    result = read(leaf / "RESULT.json")
    lane = read(leaf / "OWNED_INPUT.json")["cases"]["holdout"]
    need(result["status"] == "client_preflight_pass" and result["native_before"] == result["native_after"] and
         result["count_actual_turns"] == 0 and not result.get("submission_audit_failed") and
         not list((leaf / "delivery").glob("*.blend")), "Ordinary App did not complete a zero-model photo/geometry qualification")
    bounded = meters(leaf)
    actual = [operation(leaf, row, row["wire_sent_ns"]) for row in bounded]
    expected = len(result["preflight"]["ordinary_readonly_replays"])
    if result["preflight"].get("ordinary_draft_lifecycle", {}).get("actual_reversible_trial"):
        expected += 5
    need(len(actual) == expected, "Declared and actually forwarded 092 reads/draft calls disagree")
    return {"result": pin(leaf / "RESULT.json"), "native_unchanged": True, "actual_app_calls": actual,
            "photographs_and_scope": result["preflight"], "app_and_owned_close": actual_liveness(leaf, result),
            "case": lane["slot"], "product": lane["product"], "wall_ns": result["wall_ns"]}


def usage_receipts(leaf, lane):
    result = read(leaf / "RESULT.json")
    file = leaf / "turn_1/FINAL.txt"
    attachment = result.get("actual_model_user_front")
    actual = read(checked(attachment)) if attachment else None
    sources = surface_bytes(lane)
    observed = {}
    turn = leaf / "turn_1/TURN.json"
    if turn.is_file():
        with (patch.object(prior, "ROOT", ROOT), patch.object(prior, "gallery", lambda _: sources),
              patch.object(prior, "open_user_outputs", lambda f, c, s, e, a, o: original_links(
                  f, c, s, e, a, o, actual["attachments"] if actual else []))):
            observed = prior.inspect(leaf, lane)
    clock_path = leaf / "FORMAL_STOCK_AND_CLOCKS.json"
    clock = read(clock_path) if clock_path.is_file() else {}
    business = [row for row in clock.get("formal_requests", []) if row["wire_sent_ns"]]
    open_blends = [pin(path) for path in sorted((leaf / "delivery").glob("*.blend"))]
    read_only = {"write_calls_to_stock": [row["op"] for row in business if row["op"] in WRITES],
                 "actual_geometry_still_exact": result["native_before"] == result["native_after"], "saved_blend_files": open_blends}
    if not lane["editable"]:
        need(not read_only["write_calls_to_stock"] and read_only["actual_geometry_still_exact"] and not open_blends,
             "A real readonly formal slot mutated the scene or materialized a draft")
    first_observed = [row for row in business if row.get("status") in MATERIAL_FACTS]
    typed_fields = []
    for body, wire in blocks(leaf) if turn.is_file() else ():
        fields = {k: body[k] for k in ("target_status", "native_coverage", "repair_direction", "transfer",
                 "relative_target_minus_reference", "feature_comparison", "reason", "reference_role")
                  if k in body}
        if fields:
            typed_fields.append({"actual_model_wire": wire, "status": body.get("status"), "actual_field_values": fields})
    observation_claim = observed.get("model_really_selected_exact_material_points")
    return {**observed, "slot": lane["slot"], "prompts": result["count_actual_turns"],
            "native_readonly_or_successful_changes": read_only,
            "real_archive_or_surface_requests": first_observed, "material_selection": observation_claim,
            "actual_model_received_measurement_fields": typed_fields,
            "zero_unregistered_model_messages": result["count_actual_turns"] == 1 and not result.get("submission_audit_failed"),
            "authentic_model_start_images": actual, "app_and_owned_close": actual_liveness(leaf, result),
            "terminal_answer": pin(file) if file.is_file() else None,
            "phase_and_real_cost": pin(leaf / "COSTS.json") if (leaf / "COSTS.json").is_file() else None,
            "all_forwarded_ordinary": len(business), "app_wall_ns": result["wall_ns"]}


def original_links(leaf, calls, assets, events, attachment, outcomes, actual):
    issued = {entry["path"]: entry for entry in assets.values()}
    issued.update({entry["path"]: entry for entry in actual})
    for entry in issued.values():
        item = Path(entry["path"])
        if item.suffix.lower() == ".png":
            with Image.open(checked({"path": entry["path"], "sha256": entry["sha256"], "bytes": entry["bytes"]})) as photo:
                photo.load()
                need(photo.format == "PNG", "Published original did not reopen")
    return prior_user_links(leaf, calls, issued, events, attachment, outcomes)


prior_user_links = prior.open_user_outputs


def main():
    ap = ArgumentParser(description=__doc__)
    ap.add_argument("phase", choices=("preflight", "formal"))
    ap.add_argument("--lane", type=Path, action="append", required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    need(all(p.resolve().is_relative_to(CONSUMER.resolve()) for p in (*args.lane, args.out)),
         "Physical App audit must remain in the owned study")
    items = {}
    for result in args.lane:
        leaf = result.parent
        lane = read(leaf / "OWNED_INPUT.json")["cases"]["holdout"]
        row = readonly_qualification(leaf) if args.phase == "preflight" else usage_receipts(leaf, lane)
        need(lane["slot"] not in items and lane["slot"] in CASES, "Duplicate formal result")
        items[lane["slot"]] = row
    print(put(args.out, {"phase": args.phase, "slots": items, "original_question": PROMPT,
                         "released_owned_processes_and_ports": True}), flush=True)


if __name__ == "__main__":
    main()
