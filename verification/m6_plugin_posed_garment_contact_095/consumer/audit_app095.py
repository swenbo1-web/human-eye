"""Verify actual App inputs, matching scene responses, useful frame evidence and final original files."""
from argparse import ArgumentParser
import json
from pathlib import Path
import re
from unittest.mock import patch
from urllib.parse import unquote

from app095 import CONS, INSPECT, OPS, ROOT, VIEW, checked, need, owned, pin, png, prior, put, read
import audit092 as costs


def preflight(path):
    row = read(path)
    before, after = row["native_before"], row["native_after"]
    need(row["status"] == "client_preflight_pass" and row["count_actual_turns"] == 0
         and before == after and not row.get("submission_audit_failed") and prior.was_closed(path.parent, row),
         "Actual zero-model App did not retain pose or finish")
    actual = row["preflight"]
    want = [item["request"]["op"] for item in actual["ordinary_readonly_replays"]]
    calls = [costs.operation(path.parent, item, item["wire_sent_ns"]) for item in costs.meters(path.parent)]
    need(want == [call["op"] for call in calls] and set(want) <= OPS and want[0] == INSPECT,
         "The real App replay meter diverged from the receipt")
    originals = actual["originals"]
    for proof in originals:
        png({k: proof[k] for k in ("path", "bytes", "sha256")})
    need(len(originals) >= 3, "Three registered pose originals must still open after Blender and App exit")
    return {"actual_result": pin(path), "zero_model_messages": 0, "native_preserved": before == after,
            "real_operations": calls, "actual_elapsed_ns": row["wall_ns"], "actual_replays": actual,
            "resource_notes": costs.actual_liveness(path.parent, row), "after_close_originals": originals}


def picture_blocks(request, body, raw, assets):
    delivery = body.get("originals_delivery", {}).get("files", [])
    known = {}
    for row in delivery:
        path = Path(row["path"]).resolve(strict=True)
        need(path.is_relative_to(CONS) and pin(path)["sha256"] == row["sha256"], "Issued original identity changed")
        known.setdefault(row["sha256"], []).append(row)
    pictures = iter(prior.images(raw))
    output = []
    for index, block in enumerate(raw.get("content", [])):
        if block.get("type") != "image":
            continue
        pic = next(pictures)
        registered = known.get(pic["sha256"], ())
        selected = next((r for r in registered if r.get("content_index") == index), None)
        if selected is None and len(registered) == 1:
            selected = registered[0]
        proof = pin(Path(selected["path"])) if selected else assets.get(pic["sha256"])
        if proof:
            need(prior.same_bytes(pic, proof), "The actual wire photo differs from the issued file")
        frame = selected.get("frame") if selected else None
        output.append({**pic, "file": proof, "content_index": index,
                       "preview_ref": None, "roles": [selected.get("role", "")] if selected else [],
                       "registered_image_refs": [selected["image_ref"]] if selected and selected.get("image_ref") else [],
                       "frame": frame, "view": selected.get("view") if selected else None})
    return output


def field_in_text(text, field, value):
    decoder = json.JSONDecoder()
    for hit in re.finditer(r'"' + re.escape(field) + r'"\s*:\s*', text):
        try:
            readback, _ = decoder.raw_decode(text, hit.end())
        except ValueError:
            continue
        if readback == value:
            return True
    return False


def evidence(call, events):
    aim = ("sample_findings", "samples", "coverage", "limits", "limitations", "status", "unsampled_intervals", "observation_ref",
           "first_contact_time", "thickness", "scope", "crossing_pairs")
    body = call["body"]
    data = {field: body[field] for field in aim if field in body}
    returned = []
    for received in events["model_text"]:
        if received["execution_id"] != call["execution_id"]:
            continue
        same = {k: v for k, v in data.items() if field_in_text(received["text"], k, v)}
        if same:
            returned.append({"rx_offset": received["rx_offset"], "since_prompt_ns": received["at_ns"], "fields": same})
    photos = []
    for row in call["images"]:
        bound = [item for item in events["model_images"] if item["sha256"] == row["sha256"]
                 and any(match["execution_id"] == call["execution_id"] and match["content_index"] == row["content_index"]
                         for match in item["match"])]
        only = min(bound, key=lambda item: item["at_ns"]) if bound else None
        photos.append({"response": row, "arrived": {k: only[k] for k in ("rx_offset", "at_ns")} if only else None})
    return {"request": call["arguments"], "execution_id": call["execution_id"],
            "status": call["status"], "is_error": call["is_error"], "server_received_ns": call["wire_sent_ns"],
            "server_returned_ns": call["wire_returned_ns"], "actual_evidence": data,
            "measured_fields_arriving_in_model": returned, "image_blocks": photos}


def final_links(final, evidence_files):
    if not final.is_file():
        return []
    known = {str(Path(item["path"]).resolve()).casefold(): item for item in evidence_files if item}
    raw = final.read_text(encoding="utf8")
    out = []
    for link in re.findall(r"\]\(<?([^\r\n>)]+)>?\)", raw):
        path = unquote(link)
        path = Path(path[1:] if re.match(r"^/[A-Za-z]:/", path) else path)
        exact = known.get(str(path.resolve()).casefold()) if path.is_absolute() else None
        if exact:
            png({k: exact[k] for k in ("path", "bytes", "sha256")})
        out.append({"literal": link, "actual_original_file": exact})
    return out


def formal(path):
    from natural090 import transport, wire

    leaf, actual = path.parent, read(path)
    lane = read(leaf / "OWNED_INPUT.json")["cases"]["holdout"]
    initial = read(checked(actual["actual_model_user_front"])) if actual.get("actual_model_user_front") else {}
    assets = {image["sha256"]: image for image in (*lane["photos"].values(), *initial.get("attachments", []))}
    with (patch.object(transport, "ROOT", ROOT), patch.object(wire, "ROOT", ROOT),
          patch.object(wire, "pictures", picture_blocks)):
        calls, images, _ = transport.combined_service(leaf, assets)
    turns = transport.app_basis.legacy.turns(leaf)
    events = transport.app_basis.client_trace(leaf, calls, images, turns)
    reads = [evidence(call, events) for call in calls]
    first_samples = min((item["since_prompt_ns"] for reply in reads for item in reply["measured_fields_arriving_in_model"]
                         if item["fields"].get("sample_findings") or item["fields"].get("samples")), default=None)
    files = [pic["file"] for reply in calls for pic in reply.get("images", []) if pic.get("file")]
    final = leaf / "turn_1/FINAL.txt"
    writes = sorted((leaf / "delivery").glob("*.blend"))
    cost_path = leaf / "COSTS.json"
    return {"case": lane["case_key"], "status": actual["status"],
            "actual_submission_count": actual["count_actual_turns"],
            "native_pose_and_source_untouched": actual.get("native_before") == actual.get("native_after"),
            "actual_blend_writes": [pin(p) for p in writes],
            "initial_model_received": initial, "actual_measured_evidence": reads,
            "first_full_sample_set_in_model_ns": first_samples,
            "first_actual_scene_send_ns": min((call["wire_sent_ns"] for call in calls if call["wire_sent_ns"] is not None),
                                             default=None),
            "terminal_answer": pin(final) if final.is_file() else None,
            "verified_openable_links": final_links(final, [*files, *assets.values()]),
            "costs": pin(cost_path) if cost_path.is_file() else None,
            "closed_resources": costs.actual_liveness(leaf, actual)}


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("preflight", "formal"))
    cli.add_argument("--result", type=Path, action="append", required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    need(args.out.resolve().is_relative_to(CONS.resolve()), "Audit goes in the actual owned App scope")
    shots = []
    for result in args.result:
        path = owned(result)
        try:
            shots.append((preflight if args.phase == "preflight" else formal)(path))
        except Exception as error:
            shots.append({"actual_result": pin(path), "scope_audit_failed": repr(error)})
    print(put(args.out, {"phase": args.phase, "shots": shots}), flush=True)


if __name__ == "__main__":
    main()
