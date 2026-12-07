"""Seal the independently readable ordinary-client 088 engineering comparison."""
from pathlib import Path

from PIL import Image

from prepare088 import A_PRODUCT, BOOK, LOCKED, ROOT, ensure, pin, put, read


def admitted(leaf):
    result, ownership = read(leaf / "RESULT.json"), read(leaf / "native/TERMINAL_OWNERSHIP.json")
    stdio = read(leaf / "stdio/CLOSED.json")
    ensure(result["status"] == "passed" and result["source_unchanged"] and
           ownership["process_reaped"] and ownership["exit_code"] == 0 and ownership["source_unchanged"] and
           not ownership["released_port"]["any_listener"] and stdio["reader_closed"] and
           not stdio["forced"] and stdio["exit_code"] == 0, leaf)
    return {"result":pin(leaf / "RESULT.json"), "host_closure":pin(leaf / "native/TERMINAL_OWNERSHIP.json"),
            "stdio_closure":pin(leaf / "stdio/CLOSED.json"), "trace":pin(leaf / "AUDIT.jsonl")}


def ordinary_cost(leaf, name):
    path = leaf / f"{name}.json"
    rec = read(path)
    clock = leaf / "stdio" / f"{rec['rpc_id']:03d}_CLOCK.json"
    audit = read(clock)
    work = rec["value"]["regional_work"]
    ensure(work["historical_tree_builds"] == 1 and work["geometry_solver_calls"] ==
           work["preview_attempts_used"] == 0, work)
    return {"receipt":pin(path), "client_clock":pin(clock), "wall_ns":rec["wall_ns"], "regional_ns":work["wall_ns"],
            "text_utf8_bytes":rec["text_utf8_bytes"], "wire_reply_bytes":audit["rx_bytes"],
            "image_sha256":[row["sha256"] for row in rec["images"]],
            "png_bytes":sum(row["bytes"] for row in rec["images"]),
            "historical_tree_builds":work["historical_tree_builds"], "geometry_solver_calls":work["geometry_solver_calls"],
            "preview_attempts_used":work["preview_attempts_used"]}


def post_close_images(items):
    for name, expected in items.items():
        ensure(pin(expected["path"]) == expected, name)
        with Image.open(expected["path"]) as opened:
            opened.load()
            ensure(opened.format == "PNG" and opened.size == (1440, 1440), name)
    return items


def seal():
    root = ROOT / "engineering"
    a, b, artec = root/"a01/A_wind", root/"b02/B_wind", root/"b03/B_artec"
    variant = ROOT/"product_088/PRODUCT.json"
    slots = {"wind_A": admitted(a), "wind_B": admitted(b), "artec_B":admitted(artec)}
    for label, leaf, product in (("wind_A", a, A_PRODUCT), ("wind_B", b, variant), ("artec_B", artec, variant)):
        ensure(read(leaf / "RESULT.json")["product"] == pin(product), label)
    meter = {}
    for name in ("TRUE_087_TOWARD_CHEEK","TRUE_087_SCREEN_RIGHT","FULL_HORIZONTAL_PROFILES_DISTINCT_TISSUE"):
        arm_a, arm_b = ordinary_cost(a, name), ordinary_cost(b, name)
        ensure(arm_a["image_sha256"] == arm_b["image_sha256"] and
               arm_a["png_bytes"] == arm_b["png_bytes"], name)
        meter[name] = {"A":arm_a, "B":arm_b, "added_text_bytes":arm_b["text_utf8_bytes"]-arm_a["text_utf8_bytes"],
                       "added_wire_bytes":arm_b["wire_reply_bytes"]-arm_a["wire_reply_bytes"]}
    historical_full = read(a/"FULL_HORIZONTAL_PROFILES_DISTINCT_TISSUE.json")["value"]
    new_full = read(b/"FULL_HORIZONTAL_PROFILES_DISTINCT_TISSUE.json")["value"]
    ensure(historical_full["feature_comparison"] == new_full["feature_comparison"], new_full["feature_comparison"])
    original_paths = post_close_images({row["source"]:pin(row["original_link"])
        for row in read(b/"TRUE_087_TOWARD_CHEEK.json")["value"]["originals"]})
    result = read(artec/"RESULT.json")["engineering"]
    protection = read(artec/"ACTUAL_REVIEW_PROTECTION_AND_CONTACT.json")["value"]["checks"]
    ensure(protection["status"] == "pass" and not result["actual_delivery_count"] and
           result["rollback"]["revert"]["current_state"]["trial_attempts_used"] == 1 and
           all(result["arrays_equal_to_087"].values()), result)
    numeric = ROOT/"NUMERIC_RUNS.json"
    ensure(read(numeric)["status"] == "passed", numeric)
    failure = root/"b01/B_wind"
    ensure(read(failure/"RESULT.json")["status"] == "failed" and
           "ModuleNotFoundError" in read(failure/"RESULT.json")["error"], failure)
    put(ROOT/"ENGINEERING_FINAL.json", {
        "status":"passed", "cycle_id":ROOT.name, "products":{"A":pin(A_PRODUCT),"B":pin(variant)},
        "casebook":pin(BOOK), "archived_service_wires":pin(LOCKED), "ordinary_slots":slots,
        "ordinary_wind_comparison":meter,
        "wind":{"section_station_match":46, "locations_known":40, "locations_unknown":6, "new_preview_attempts":0,
                "two_exact_originals_openable_after_exit":original_paths,
                "complete_control":{
                    "description_only_difference":new_full["feature_comparison"],
                    "pair_correspondence":new_full["shape_evidence"]["cross_draft_same_material"],
                    "restoration":new_full["shape_evidence"]["shape_intent"]["restoration"]},
                "negative_and_role_controls":read(b/"RESULT.json")["engineering"]["boundary"]},
        "artec":{"positive":result["changed"],"normal":result["unchanged"],"same_draft":result["same_draft"],
                 "trial":pin(artec/"TRIAL_VIA_EXACT_RETURNED_ACTION.json"),"four_review_originals_openable_after_exit":
                 post_close_images(result["four_originals"]), "protection":result["ordinary_review"],
                 "independent_087_cold_arrays":result["old_independent_mesh"],
                 "independent_087_cold_file":result["old_independent_delivery"],
                 "actual_current_arrays":pin(artec/"ACTUAL_NATIVE_PAIR.npz"),
                 "actual_rolled_back_arrays":pin(artec/"ACTUAL_NATIVE_RESTORED.npz"),
                 "arrays_equal_to_087":result["arrays_equal_to_087"],
                 "fixed_524_face_score":pin(artec/"UNALTERED_524_FACES_SCORE.json"),
                 "actual_revert":pin(artec/"ACTUAL_REVERT_AND_VERIFY.json"),"used_trial_attempts":1,
                 "new_saved_files":0},
        "numeric_missing_run_controls":pin(numeric),
        "preserved_first_harness_failure":{"result":pin(failure/"RESULT.json"),
             "actual_first_candidate_receipt":pin(failure/"TRUE_087_TOWARD_CHEEK.json"),
             "reason":"Qualification harness had not set the detached scoring import path. Exact product unchanged."}
    })
    print(ROOT/"ENGINEERING_FINAL.json")


if __name__ == "__main__":
    seal()
