"""Verify closed ordinary App outputs, matching inputs, images and actual costs."""
import sqlite3

from PIL import Image

from app089 import ROOT, checked, need, pin, put, read, was_closed
from receipt086 import operation

ARMS = {"A": ("same_index", "reordered", "retessellated"),
        "B": ("same_index", "reordered", "retessellated", "holdout", "wind", "plane")}


def original_after_exit(row):
    original = checked(row["actual_app_original"])
    with Image.open(original) as photo:
        photo.load()
        need(photo.format == "PNG" and photo.size == (1440, 1440), "Actual original did not decode after the App owner exited")
    return {"source": row["source"], "opened_original": pin(original), "dimensions": [1440, 1440]}


def measured_source(body, sources):
    shaped = {row["source"]: row["source_sha256"] for row in body["shape_evidence"]["sections_in_source_order"]}
    old = {}
    for role in ("target", "reference"):
        own = body[role]
        source = own["source"]
        expected = sources[source]
        fingerprint = own.get("source_sha256") or shaped[source]
        need(fingerprint == expected["source"]["sha256"], "Ordinary source compared different physical bytes")
        old[role] = {"source_sha256_in_reply": fingerprint, "geometry_sha256_in_reply": own.get("geometry_sha256"),
                     "geometry_sha256_in_gallery": expected["geometry_sha256"]}
    return old


def inspect_lane(base, arm, name):
    leaf = base / ("app_a_002" if arm == "A" else "app_b_001") / name
    report_path = leaf / "RESULT.json"
    report = read(report_path)
    lane = read(leaf / "OWNED_INPUT.json")["cases"][name]
    sources = read(checked(lane["gallery"]))["cases"][lane["case"]]["sources"]
    need(report["status"] == "client_preflight_pass" and was_closed(leaf, report)
         and report["native_before"] == report["native_after"] and not list((leaf / "delivery").glob("*.blend")),
         "Real App lane did not remain read-only or release its owners")
    with sqlite3.connect((leaf / "BUDGET.sqlite").resolve().as_uri() + "?mode=ro", uri=True) as sql:
        sql.row_factory = sqlite3.Row
        meters = [dict(row) for row in sql.execute("SELECT * FROM requests ORDER BY sequence")]
    calls = [operation(leaf, row, row["wire_sent_ns"]) for row in meters]
    need(all(row["status"] == "regional_reference_compared" and row["reason"] == "operator_setup" for row in calls),
         "App gate did not use true operator-only ordinary comparison")
    findings = {}
    for group, proof in report["preflight"].items():
        if "ordinary" not in proof:
            continue
        body = read(checked(proof["ordinary"]))["body"]
        work = body["regional_work"]
        need(work["geometry_solver_calls"] == work["preview_attempts_used"] == body["writes"] == 0 and
             not body["geometry_edit_authorized"], "Ordinary read gained writes or expended a stroke")
        findings[group] = {"raw": proof["ordinary"], "actual_source": measured_source(body, sources),
                           "coverage": proof["pairs"], "repair_direction": proof["repair_direction"],
                           "actual_images_after_exit": [original_after_exit(row) for row in proof["photos"]],
                           "index_work": body.get("material_index_work"), "native_comparison_work": work,
                           "reply_text_utf8_bytes": proof["reply_text_utf8_bytes"]}
    return {"result": pin(report_path), "gallery": lane["gallery"], "history": lane["history"], "asset": lane["asset"],
            "owned_exit": pin(leaf / "OWNER_EXIT.json"), "resources_closed": True, "wall_ns": report["wall_ns"],
            "questions_sent": report["count_actual_turns"], "physical_work": findings,
            "roundtrip_ns": [row["returned_since_model_ns"] for row in calls]}


def join():
    base = ROOT / "consumer"
    lanes = {arm + "_" + name: inspect_lane(base, arm, name) for arm, names in ARMS.items() for name in names}
    for name in ARMS["A"]:
        a, b = [lanes[arm + "_" + name] for arm in ("A", "B")]
        need(all(a[key] == b[key] for key in ("gallery", "history", "asset")), "Actual source drift between App arms")
        for group in ("changed", "normal"):
            one, two = [row["physical_work"][group] for row in (a, b)]
            need(one["actual_images_after_exit"] == two["actual_images_after_exit"] and
                 one["actual_source"] == two["actual_source"], "A/B changed their real original photograph or source")
    return put(base / "APP_FINAL.json", {"status": "passed_readonly_and_custody", "ordinary_app_lanes": lanes,
        "model_questions_sent": sum(result["questions_sent"] for result in lanes.values()),
        "actual_ordinary_calls": sum(len(result["roundtrip_ns"]) for result in lanes.values()),
        "actual_formal_state": "not_run_positive_trial_gate_failed", "native_engineering": pin(ROOT / "ENGINEERING_FINAL.json"),
        "independent_holdout": pin(ROOT / "scoring/INDEPENDENT_HOLDOUT_089.json"),
        "first_app_loader_failure": pin(base / "app_a_001/same_index/RESULT.json"),
        "scope_replay": pin(base / "APP_SCOPE_REPLAY.json"),
        "first_detached_join_issue": "Summary Wind puts source SHA in shape_evidence rather than the brief target/reference sections."})


if __name__ == "__main__":
    print(join())
