"""Join closed ordinary App receipts to their native source, originals and real calls."""
from argparse import ArgumentParser
from pathlib import Path
import sqlite3

from PIL import Image

from app090 import EDITABLE, ROOT, checked, need, pin, put, read, was_closed
from audit089 import measured_source, original_after_exit
from receipt086 import operation


def inspect(path):
    leaf = path.parent
    report = read(path)
    lane = read(leaf / "OWNED_INPUT.json")["cases"][report["specimen"]]
    sources = read(checked(lane["gallery"]))["cases"][lane["case"]]["sources"]
    need(report["status"] == "client_preflight_pass" and was_closed(leaf, report) and
         report["count_actual_turns"] == 0 and report["native_before"] == report["native_after"] and
         not list((leaf / "delivery").glob("*.blend")), "No model, extra artifact or live difference is allowed")
    with sqlite3.connect((leaf / "BUDGET.sqlite").resolve().as_uri() + "?mode=ro", uri=True) as sql:
        sql.row_factory = sqlite3.Row
        calls = [operation(leaf, dict(row), row["wire_sent_ns"]) for row in sql.execute("SELECT * FROM requests ORDER BY sequence")]
    need(all(row["reason"] == "operator_setup" and row["wire_sent_ns"] is not None and
             row["wire_returned_ns"] is not None for row in calls), "Preflight business count drift")
    preflight = report["preflight"]
    trial = preflight.get("same_fixture_matched_point")
    found = {}
    for name, evidence in preflight.items():
        if "ordinary" not in evidence:
            continue
        body = read(checked(evidence["ordinary"]))["body"]
        work = body["regional_work"]
        need(work["geometry_solver_calls"] == work["preview_attempts_used"] == body["writes"] == 0 and
             not body["geometry_edit_authorized"], "A measured read earned neither scope nor a stroke")
        found[name] = {"raw": evidence["ordinary"], "source": measured_source(body, sources), "coverage": evidence["pairs"],
                       "repair_direction": evidence["repair_direction"], "index_work": body.get("material_index_work"),
                       "real_originals": [original_after_exit(row) for row in evidence["photos"]],
                       "reply_text_utf8_bytes": evidence["reply_text_utf8_bytes"], "native_work": work}
    if trial and not trial["prepare_only"]:
        need(lane["specimen"] in EDITABLE and trial["restored_native_signature"] == report["native_before"]
             and len(trial["four_actual_originals"]) == 4, "Positive App custody lacks exact native restore or photos")
        for picture in trial["four_actual_originals"].values():
            check = checked(picture["published"])
            with Image.open(check) as png:
                png.load()
                need(png.format == "PNG" and png.size == (picture["width"], picture["height"]),
                     "Original draft image failed to open at full size after close")
        for label in ("actual_preparation", "actual_preview", "actual_view", "actual_review", "actual_revert"):
            checked(trial[label]["ordinary"])
    return {"result": pin(path), "owners_closed": pin(leaf / "OWNER_EXIT.json"), "case": lane["specimen"], "arm": lane["arm"],
            **{name: lane[name] for name in ("product", "gallery", "asset", "history")}, "wall_ns": report["wall_ns"],
            "actual_model_questions": report["count_actual_turns"], "surface_reads": found,
            "measured_trial": trial, "actual_ordinary_calls": calls, "actual_native_business": report["native_business"]}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    cli.add_argument("--lane", action="append", type=Path, required=True)
    cli.add_argument("--earlier-failure", action="append", type=Path, default=[])
    args = cli.parse_args()
    need(args.output.resolve().is_relative_to((ROOT / "consumer").resolve()) and not args.output.exists(),
         "Write one fresh independent custody report under this batch")
    lanes = [inspect(path) for path in args.lane]
    print(put(args.output, {"status": "passed_actual_app_custody", "actual_model_questions": 0,
          "lanes": lanes, "earlier_attempts": [pin(path) for path in args.earlier_failure],
          "actual_ordinary_calls": sum(len(row["actual_ordinary_calls"]) for row in lanes)}))
