"""Match actual 094 App receipts, model input blocks, and final user files."""
from argparse import ArgumentParser
import json
from pathlib import Path
import re
from unittest.mock import patch
from urllib.parse import unquote

from PIL import Image

from app094 import ASSESS, CONSUMER, PREVIEW, ROOT, ROLES, checked, need, owned, pin, prior, put, read
import audit092 as legacy


def preflight(path):
    line = read(path)
    lane = read(path.parent / "OWNED_INPUT.json")["cases"]["holdout"]
    need(line["status"] == "client_preflight_pass" and line["count_actual_turns"] == 0 and
         line["texture_before"] == line["texture_after"] and line["native_before"] == line["native_after"] and
         not line.get("submission_audit_failed"), "Actual App preflight did not restore its original colour and native state")
    calls = [legacy.operation(path.parent, row, row["wire_sent_ns"]) for row in legacy.meters(path.parent)]
    preflight_note = line["preflight"]
    draft = preflight_note.get("ordinary_draft_lifecycle")
    required = [ASSESS, ASSESS, PREVIEW, "view_preview", "review", "revert"] if lane["positive"] else [ASSESS, ASSESS]
    need([call["op"] for call in calls] == required, "Actual zero-model App operation ledger differs from the frozen scope")
    originals = {}
    if draft:
        view = read(path.parent / "ACTUAL_COLOUR_FOUR_IMAGES.json")
        pngs = prior.images(view["reply"])
        for entry in view["body"]["originals_delivery"]["files"]:
            role, proof = entry["role"], pin(Path(entry["path"]))
            with Image.open(checked(proof)) as photo:
                photo.load()
                need(photo.format == "PNG" and role in ROLES and any(prior.same_bytes(proof, row) for row in pngs),
                     "One true App-delivered original is lost")
                originals[role] = {**proof, "size": list(photo.size)}
        need(set(originals) == ROLES, "Both registered views and portrait require complete pairs")
    return {"case": lane["case_key"], "zero_model_messages": line["count_actual_turns"], "result": pin(path),
            "calls": calls, "elapsed_ns": line["wall_ns"], "reads_and_draft": preflight_note,
            "app_originals_reopened_after_exit": originals, "app_and_native_ownership": legacy.actual_liveness(path.parent, line)}


def picture_blocks(request, body, raw, assets):
    published = body.get("originals_delivery", {}).get("files", [])
    claimed = [*published, *body.get("photos", {}).values()] if isinstance(body.get("photos"), dict) else published
    files = {}
    for row in claimed:
        path = row.get("path") or row.get("original_link")
        if path and Path(path).is_file():
            file = pin(Path(path))
            files[(file["sha256"], file["bytes"])] = file
    output = []
    images = iter(prior.images(raw))
    for i, part in enumerate(raw["content"]):
        if part["type"] != "image":
            continue
        image = next(images)
        roles = [row.get("role") for row in published if row.get("sha256") == image["sha256"]]
        file = files.get((image["sha256"], image["bytes"])) or assets.get(image["sha256"])
        output.append({**image, "content_index": i, "file": file, "preview_ref": body.get("preview_ref"),
                       "roles": roles, "registered_image_refs": []})
    return output


def open_final(path, files):
    if not path.is_file():
        return []
    known = {str(Path(item["path"]).resolve()).casefold(): item for item in files if item}
    final = path.read_text(encoding="utf-8")
    rows = []
    for target in re.findall(r"\]\(<?([^)\r\n>]+)>?\)", final):
        decoded = unquote(target)
        path = Path(decoded[1:] if re.match(r"^/[A-Za-z]:/", decoded) else decoded)
        file = known.get(str(path.resolve()).casefold()) if path.is_absolute() else None
        if file and checked(file).suffix.lower() == ".png":
            with Image.open(checked(file)) as bitmap:
                bitmap.load()
                need(bitmap.format == "PNG", "User link no longer opens as the actual original")
        rows.append({"literal_path": target, "actual_disclosed_file": file})
    return rows


def confirmed_measurements(calls, events):
    out = []
    fields = ("classification", "coverage", "reason", "layers", "geometry", "normal", "lighting", "base_colour")
    decoder = json.JSONDecoder()
    for call in calls:
        if call["operation"] != ASSESS or "box" not in call["arguments"]:
            continue
        exact = {key: call["body"][key] for key in fields if key in call["body"]}
        received = []
        for entry in events["model_text"]:
            if entry["execution_id"] != call["execution_id"]:
                continue
            values = {}
            for key, raw in exact.items():
                match = re.search(r'"' + key + r'"\s*:\s*', entry["text"])
                if match:
                    try:
                        value, _ = decoder.raw_decode(entry["text"], match.end())
                    except ValueError:
                        continue
                    if value == raw:
                        values[key] = value
            if values:
                received.append({"rx_offset": entry["rx_offset"], "since_prompt_ns": entry["at_ns"],
                                 "actual_fields": values})
        out.append({"request": call["arguments"], "execution_id": call["execution_id"],
                    "stock_fields": exact, "model_received": received})
    return out


def formal(path):
    from natural090 import transport, wire

    leaf = path.parent
    row = read(path)
    lane = read(leaf / "OWNED_INPUT.json")["cases"]["holdout"]
    user = read(checked(row["actual_model_user_front"])) if row.get("actual_model_user_front") else {}
    assets = {logo["sha256"]: logo for logo in (*lane["photos"].values(), *user.get("attachments", []))}
    with (patch.object(transport, "ROOT", ROOT), patch.object(wire, "ROOT", ROOT),
          patch.object(wire, "pictures", picture_blocks)):
        calls, images, _ = transport.combined_service(leaf, assets)
    turns = transport.app_basis.legacy.turns(leaf)
    events = transport.app_basis.client_trace(leaf, calls, images, turns)
    attempts = events["execution_starts"]
    final = leaf / "turn_1/FINAL.txt"
    files = [file for call in calls for pic in call["images"] if (file := pic["file"])]
    saved = [pin(file) for file in sorted((leaf / "delivery").glob("*.blend"))]
    links = open_final(final, [*files, *saved, *assets.values()])
    accepted = []
    decisions = [call for call in calls if call["operation"] in {"commit", "revert"} and call["execution_id"] in attempts]
    for view in calls:
        if view["operation"] != "view_preview" or not view["preview_ref"]:
            continue
        matching = {}
        for role in ROLES:
            returned = [pic for pic in view["images"] if role in pic["roles"]]
            if len(returned) != 1:
                continue
            photo = returned[0]
            arrivals = [item for item in events["model_images"] if item["sha256"] == photo["sha256"] and
                        any(x["execution_id"] == view["execution_id"] and x["content_index"] == photo["content_index"]
                            for x in item["match"])]
            if arrivals:
                receipt = min(arrivals, key=lambda item: item["at_ns"])
                matching[role] = {"sha256": photo["sha256"], "rx_offset": receipt["rx_offset"],
                                  "arrived_ns": receipt["at_ns"], "file": photo["file"]}
        actual_decisions = []
        for decision in decisions:
            if decision["arguments"].get("preview_ref") != view["preview_ref"]:
                continue
            start = attempts[decision["execution_id"]]["at_ns"]
            ordered = {name for name, record in matching.items() if record["arrived_ns"] <= start}
            actual_decisions.append({"operation": decision["operation"], "status": decision["status"], "start_ns": start,
                                     "all_six_before": ordered == ROLES,
                                     "oblique_and_portrait_pairs_before": {name for name in ROLES
                                                                          if not name.startswith("front_")} <= ordered})
        accepted.append({"actual_preview_ref": view["preview_ref"], "same_draft_model_images": matching,
                         "subsequent_explicit_decisions": actual_decisions})
    report = {"status": row["status"], "submitted_prompts": row["count_actual_turns"],
              "native_scene_scope": {"geometry_and_normals_unchanged": row.get("native_before") == row.get("native_after"),
                                     "textures_initial_final_same": row.get("texture_before") == row.get("texture_after")},
              "positive": lane["positive"], "fixed_case": lane["case_key"], "actual_user_photo_blocks": user,
              "actual_model_selections_and_causal_evidence": confirmed_measurements(calls, events),
              "preview_requests": [{k: item[k] for k in ("execution_id", "status", "arguments", "is_error")}
                                   for item in calls if item["operation"] == PREVIEW],
              "proof_of_received_same_draft_originals": accepted, "openable_links_verified": links,
              "actual_saved_files": saved, "terminal_answer": pin(final) if final.is_file() else None,
              "actual_dispatch_ns": min((item["at_ns"] for item in attempts.values()), default=None),
              "actual_first_scene_send_ns": min((item["wire_sent_ns"] for item in calls if item["wire_sent_ns"] is not None),
                                                default=None),
              "calls": [{"op": item["operation"], "status": item["status"], "is_error": item["is_error"],
                         "execution_id": item["execution_id"], "send_ns": item["wire_sent_ns"],
                         "return_ns": item["wire_returned_ns"]} for item in calls],
              "costs": pin(leaf / "COSTS.json"), "closed_resources": legacy.actual_liveness(leaf, row)}
    return report


def main():
    ap = ArgumentParser(description=__doc__)
    ap.add_argument("phase", choices=("preflight", "formal"))
    ap.add_argument("--result", type=Path, required=True, action="append")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    need(args.out.resolve().is_relative_to(CONSUMER.resolve()), "This audit is only for the owned 094 run")
    run = preflight if args.phase == "preflight" else formal
    output = []
    for result in args.result:
        path = owned(result)
        try:
            output.append(run(path))
        except Exception as error:
            output.append({"actual_result": pin(path), "scope_audit_failed": repr(error)})
    print(put(args.out, {"phase": args.phase, "shots": output}), flush=True)


if __name__ == "__main__":
    main()
