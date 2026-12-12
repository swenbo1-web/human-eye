"""Join each actual service answer to that model turn, independently of which links were printed."""
from argparse import ArgumentParser
from collections import Counter
import json
import sys
from unittest.mock import patch

from app101 import (CONSUMER, VERIFY, PLAN, ROOT, read, pin, put, checked, need, digest,
                    stock, carrier101)

sys.path.insert(0, str(VERIFY / "m6_plugin_colour_surround_reference_100"))
import frame100
import score100


def response_fields(texts, body):
    extension = {}
    for field in ("protection_choice", "colour_edit_authorized", "writes", "trial_unused",
                  "read_only", "selection", "footprint", "preview_ref", "verified",
                  "images", "originals_delivery"):
        if field in body:
            extension[field] = [i for i, text in enumerate(texts) if any(
                (json.dumps(field) + (": " if spaces is None else ":") +
                 json.dumps(body[field], ensure_ascii=False, separators=spaces)) in text
                for spaces in (None, (",", ":")))]
    for name, value in body.get("protection_choice",{}).items():
        extension["choice."+name] = [i for i, text in enumerate(texts) if any(
            (json.dumps(name)+(": " if spaces is None else ":")+
             json.dumps(value, ensure_ascii=False, separators=spaces)) in text
            for spaces in (None, (",", ":")))]
    return extension


def audit(index):
    plan = read(PLAN)
    path = CONSUMER/"m001"/plan["slots"][index]
    raw = read(path/"RESULT.json")
    prompt = read(path/"turn_1/PROMPT.json")["input"][0]["text"]
    need(digest(prompt) == plan["manifest"]["user_utf8_sha256"][index] and raw["count_actual_turns"] == 1
         and not raw.get("submission_audit_failed"), "Missing original frozen question")
    old_fields = frame100.fields
    with patch.object(frame100,"fields",lambda lines, body:old_fields(lines,body)|response_fields(lines,body)):
        matched = frame100.frame_join(path)
    with patch.object(score100,"ROOT",ROOT):
        report = score100.formal(path)
    report["native_proofs_at_exit"]["original_whole_including_appearance_equal"] = (
        report["native_proofs_at_exit"]["geometry_and_normals_same"])
    report["native_proofs_at_exit"]["geometry_and_normals_same"] = carrier101.same_geometry(raw)
    needs = [item["sha256"] for item in plan["manifest"]["photos"]]
    report["original_attachments_exact"] = needs == [
        p["sha256"] for p in report["exact_actual_initial_model_photos"].get("attachments",[])]
    report["new_question_utf8_sha256"] = digest(prompt)
    report["raw_model_originals_by_call"] = matched
    report["actual_operations"] = read(path/"SERVICE_WIRE.json")["read_only_operations"]
    report["thread_sandbox"] = read(path/"THREAD_START.json")["sandbox"]
    report["first_turn_prompt"] = pin(path/"turn_1/PROMPT.json")
    report["literal_open_registry"] = {item["literal_path"]: item.get("actual_disclosed_file")
                                        for item in report["exact_user_links"]}
    for call in report["calls"]:
        for item in call["picture_blocks"]:
            # The 100 helper uses each execution id, but only the below frame join
            # requires the original call id and distinguishes repeated hashes.
            item["use_for_deduplicated_score"] = False
    for row in matched["rows"]:
        row["delivered_exact_image_multiset"] = bool(row["wire_image_sha256"]) and any(
            Counter(row["wire_image_sha256"]) <= Counter(f["raw_model_png_sha256"]) and
            all(m["state"]=="unique" for m in f["association"]) for f in row["linked_frames"])
        print(row["op"],row["status"],len(row["wire_image_sha256"]),row["delivered_exact_image_multiset"])
    print(put(path/"NATURAL_101_SCORE.json",report))


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("index", type=int, choices=[1,2,3])
    audit(cli.parse_args().index-1)
