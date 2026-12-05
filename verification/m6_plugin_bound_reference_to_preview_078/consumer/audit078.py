"""Audit the delivered App evidence, model choices, and reopened native geometry."""
from argparse import ArgumentParser
from collections import defaultdict
from pathlib import Path
import re
import sys
from urllib.parse import unquote
from unittest.mock import patch

from PIL import Image

from app078 import HERE, ORDER, ROOT, checked, old, pin, put, read
import audit077 as earlier

sys.path.insert(0, str(HERE.parent / "scoring"))
from score078 import point_scores


def gallery_assets(plan, case):
    gallery = read(checked(plan["cases"][case]["gallery"]))["cases"][plan["cases"][case]["case"]]
    return {row["image_ref"]: {"path": Path(row["file"]["path"]).resolve(), "sha256": row["file"]["sha256"],
                               "source": source, "role": role}
            for source, origin in gallery["sources"].items() for role, row in origin["views"].items()}


def service_calls(leaf, assets):
    gallery_paths = {row["path"]: row for row in assets.values()}

    def source_facts(path):
        path = path.resolve(strict=True)
        if not path.is_relative_to(ROOT.resolve()) and path not in gallery_paths:
            raise ValueError("A delivered source escaped the 078 outputs and pinned 077 gallery")
        facts = pin(path)
        if path in gallery_paths and facts["sha256"] != gallery_paths[path]["sha256"]:
            raise ValueError("The historical gallery file differs from the delivered original")
        with Image.open(path) as image:
            image.load()
            return {**facts, "size": list(image.size)}

    business = read(leaf / "COMBINED_BUSINESS_ATTEMPTS.json") if (leaf / "COMBINED_BUSINESS_ATTEMPTS.json").is_file() else {}
    endpoints = {row["execution_id"]: row for row in business.get("attempts", [])}
    photos, rows = defaultdict(list), []
    with patch.object(earlier, "source_facts", source_facts):
        for request, body, raw in old.native_calls(leaf):
            arguments = request.get("arguments", {})
            execution = (request.get("_meta") or {}).get("callId")
            stamps = endpoints.get(execution, {}).get("provider") or {}
            value = body if isinstance(body, dict) else {}
            rows.append({"tool": request["name"], "operation": arguments.get("op"), "arguments": arguments,
                         "execution_id": execution, "status": value.get("status"), "is_error": bool(raw.get("isError")),
                         "body": body, "message": next((p["text"] for p in raw.get("content", ()) if p["type"] == "text"), None),
                         "wire_returned_ns": stamps.get("wire_returned_ns"),
                         "comparison_ref": value.get("relation_ref", value.get("comparison_ref")),
                         "preview_ref": value.get("preview_ref")})
            for image in earlier.originals(request, body, raw):
                photos[image["sha256"]].append({**image, "execution_id": execution})
    return rows, photos, business


def render_links(leaf, photos, result):
    known = {Path(row["file"]["path"]).resolve().as_posix().casefold(): row["file"]
             for rows in photos.values() for row in rows if row["file"]}
    if result.get("model_saved"):
        model = result["model_saved"]
        known[Path(model["path"]).resolve().as_posix().casefold()] = model
    rendered = {}
    for n in (1, 2):
        answer = leaf / f"turn_{n}/FINAL.txt"
        if answer.is_file():
            links = []
            for match in re.finditer(r"\[[^\]\n]+\]\(<?([^)>\r\n]+)>?\)", answer.read_text(encoding="utf8")):
                path = unquote(match.group(1)).replace("\\", "/").casefold()
                links.append({"as_written": match.group(0), "file": known.get(path), "reopen_verified": path in known})
            rendered[str(n)] = links
    return rendered


def relate_model_points(case, calls, model, assets):
    received = defaultdict(list)
    for picture in model.get("image_blocks", []):
        for match in picture["match"]:
            if match["image_ref"]:
                received[match["image_ref"]].append(picture["at_ns"])
    bodies = defaultdict(list)
    for body in model.get("native_reply_text", []):
        bodies[body["execution_id"]].append(body)
    hints = []
    for call in calls:
        body = call["body"] or {}
        suggested = body.get("source_pixel")
        if call["execution_id"] and isinstance(suggested, list) and len(suggested) == 2:
            for event in bodies[call["execution_id"]]:
                hints.append({"execution_id": call["execution_id"], "pixel": suggested, "status": event["mode"],
                              "at_ns": event["at_ns"], "operation": call["operation"]})
    found = []
    for call in calls:
        args = call["arguments"]
        if call["operation"] != "compare_reference" or not call["execution_id"]:
            continue
        started = model.get("tool_starts", {}).get(call["execution_id"], {}).get("at_ns")
        selection, first_seen = {}, {}
        for side in ("target", "reference"):
            point = args.get(side)
            if not isinstance(point, dict):
                continue
            photo_ref, position = point.get("image_ref"), point.get("pixel")
            if isinstance(photo_ref, str):
                first_seen[side] = min(received.get(photo_ref, ()), default=None)
                if photo_ref in assets and isinstance(position, list) and len(position) == 2:
                    selection[side] = {k: assets[photo_ref][k] for k in ("source", "role")}
                    selection[side].update(image_ref=photo_ref, pixel=position)
        prior_hints = [hint for hint in hints if started is not None and hint["at_ns"] <= started]
        row = {"execution_id": call["execution_id"], "request_at_ns": started,
               "first_model_input_by_role": first_seen, "selection": selection, "arguments": args,
               "both_images_received_before_request": started is not None and len(first_seen) == 2 and
                   all(stamp is not None and stamp <= started for stamp in first_seen.values()),
               "prior_visible_hints": prior_hints,
               "body": call["body"], "is_error": call["is_error"], "status": call["status"],
               "native_reply_receipts": bodies[call["execution_id"]]}
        if selection:
            try:
                row["independent_native_score"] = point_scores(case, [
                    {"label": role, "role_in_relation": role, **point} for role, point in selection.items()])
            except (KeyError, ValueError, OSError) as exc:
                row["independent_native_error"] = str(exc)
        found.append(row)
    return found, hints


def turns(leaf):
    records = []
    for n in (1, 2):
        here = leaf / f"turn_{n}/TURN.json"
        if here.is_file():
            record = read(here)
            records.append((n, record))
    return records


def associate_question(model, records):
    if not model:
        return
    begin = records[0][1]["posted_ns"]
    intervals = [(n, record["posted_ns"] - begin, record["turn_terminal_ns"] - begin)
                 for n, record in records if record["posted_ns"] and record["turn_terminal_ns"]]

    def question(stamp):
        return next((n for n, start, stop in intervals if start <= stamp <= stop), None)

    for label in ("image_blocks", "native_reply_text", "usage_frames", "app_only", "tool_starts"):
        rows = model[label].values() if label == "tool_starts" else model[label]
        for row in rows:
            row["question"] = question(row["at_ns"])


def inspect_slot(leaf, plan):
    result = read(leaf / "RESULT.json")
    assets = gallery_assets(plan, result["slot"])
    calls, photos, business = service_calls(leaf, assets)
    records = turns(leaf)
    turn_meta = []
    for n, record in records:
        turn_meta.append({"number": n, "id": record["turn_id"], "status": record["status"],
                          "posted_ns": record["posted_ns"], "terminal_ns": record["turn_terminal_ns"],
                          "visible": record["visible"], "final": record["final"],
                          "last_turn_usage": record["token_usage"][-1] if record["token_usage"] else None})
    model = earlier.model_timeline(leaf, calls, photos, records[0][1]) if records and records[0][1]["posted_ns"] else {}
    associate_question(model, records)
    selections, hints = relate_model_points(result["case"], calls, model, assets)
    saves = [{**row["body"]} for row in calls if row["status"] == "saved" and row["operation"] == "commit"]
    receipts_by_op = defaultdict(list)
    for row in model.get("native_reply_text", ()):
        receipts_by_op[row["execution_id"]].append(row)
    action = []
    for call in calls:
        body = call["body"]
        if not isinstance(body, dict):
            continue
        for key in ("preview", "preview_moderate"):
            if offered := body.get("next_actions", {}).get(key):
                action.append({"operation": call["operation"], "action": offered, "execution_id": call["execution_id"],
                               "readiness": body.get("trial_readiness"),
                               "native_receipts_received": receipts_by_op[call["execution_id"]]})
    draft_rows = [row for row in calls if row["operation"] == "preview" and row["status"] == "previewed"]
    draft_evidence = []
    for row in draft_rows:
        draft = row["body"]
        ref = draft["preview_ref"]
        images = [{"at_ns": img["at_ns"], **match} for img in model.get("image_blocks", [])
                  for match in img["match"] if match["preview_ref"] == ref]
        first = {}
        for image in images:
            first.setdefault(image["role"], image["at_ns"])
        draft_evidence.append({"execution": row["execution_id"], "preview_ref": ref, "native_preview_receipt": draft,
                               "actual_named_image_arrival": first,
                               "closeup_and_fullface_model_input": {"closeup_preview", "portrait_preview"} <= set(first),
                               "matching_save_operations": [d["operation_id"] for d in saves if d["preview_ref"] == ref]})
    score = None
    if result["case"] == "artec" and result["count_actual_turns"]:
        try:
            score = earlier.score_artec(leaf, calls, result, plan["cases"][result["slot"]]["registration"]["object_name"])
        except (ValueError, RuntimeError, AssertionError, KeyError, OSError) as exc:
            score = {"status": "unverified", "error": str(exc)}
    data = {"slot": result["slot"], "result": pin(leaf / "RESULT.json"), "turns": turn_meta,
            "business": business, "actual_executions": [{k: v for k, v in row.items() if k not in ("body", "message")} for row in calls],
            "model_input": model, "original_links_in_final": render_links(leaf, photos, result),
            "explicit_model_selections": selections, "native_suggestions_visible": hints, "actual_offered_trials": action,
            "drafts": draft_evidence, "actual_geometry": score,
            "operator_and_model_closure": {k: result.get(k) for k in ("app_close", "relay_shutdown", "model_explicit_revert",
                "unselected_model_trial_withdrawn_by_operator", "model_saved", "model_selection_reopen")}}
    target = leaf / "INDEPENDENT_AUDIT.json"
    put(target, data)
    return pin(target)


def summarize(root):
    config = read(root / "SUMMARY.json")
    plan = read(checked(config["plan"]))
    results = {}
    for slot in ORDER:
        if slot in config["slots"]:
            results[slot] = inspect_slot(checked(config["slots"][slot]).parent, plan)
    summary = {"formal": pin(root / "SUMMARY.json"), "audits": results}
    put(root / "AUDITED.json", summary)
    return pin(root / "AUDITED.json")


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation", type=Path)
    print(summarize(cli.parse_args().generation))
