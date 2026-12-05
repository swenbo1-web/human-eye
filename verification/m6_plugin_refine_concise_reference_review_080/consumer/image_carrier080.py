"""Bind actual 080 SDK image delivery to the unchanged 079 model image carrier."""
from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
from pathlib import Path

from app080 import ROOT, TOOL, checked, need, old, pin, put, read


def native_pngs(parts):
    image = {}
    for item in parts:
        if item.get("type") != "image":
            continue
        need(item["mimeType"] == "image/png", "Inline original is not PNG")
        data = b64decode(item["data"], validate=True)
        image[sha256(data).hexdigest()] = {"bytes": len(data), "content": data}
    return image


def runtime(leaf):
    rx = leaf / "app_protocol/RX.jsonl"
    frame = next(r for _, r in old.old.stream(rx) if "userAgent" in (r.get("result") or {}))
    argv = read(leaf / "app_protocol/COMMAND.json")
    route = read(leaf / "SERVICE_WIRE.json")
    # The private workdir, relay wrapper/config and source tree are expected
    # to differ. The actual host/binary, code-mode and backend flags do not.
    fixed = [arg for arg in argv[1:] if arg not in {"--cd", str(leaf / "work")}
             and not arg.startswith("mcp_servers.human_eye=")]
    return {"client": frame["result"], "app_executable": argv[0], "app_flags": fixed,
            "ordinary_executable_and_entry": route["downstream"][:-2], "server": route["server"],
            "environment": route["environment"], "effective_model": read(leaf / "EFFECTIVE_READONLY.json")["model"]}


def current(directory):
    expected = read(directory / "RESULT.json")
    closed = read(directory / "OWNER_EXIT.json")
    need(expected["status"] == "client_preflight_pass" and expected["count_actual_turns"] == 0
         and closed["status"] == "pass", "080 actual App arm was not cleanly qualified")
    payload = read(checked(expected["preflight"]["cold_case"]))
    identity = payload["body"]
    app_tx = directory / "app_protocol/TX.jsonl"
    direct = [(offset, row) for offset, row in old.old.stream(app_tx)
              if isinstance(row.get("params"), dict)
              and row["params"].get("arguments") == payload["request"]]
    (app_in, app_request), = direct[:1]
    app_rx = directory / "app_protocol/RX.jsonl"
    app_packet_offset, app_packet = next((oi, item) for oi, item in old.old.stream(app_rx)
                                         if item.get("id") == app_request["id"])
    app_images = native_pngs(app_packet["result"]["content"])
    native = [(a, body, reply) for a, body, reply in old.old.native_calls(directory)
              if a["name"] == TOOL and a["arguments"] == payload["request"]
              and body and body.get("status") == "regional_reference_compared"
              and body["image_bytes"] > 0]
    (_, _, native_result), = native
    need(app_images and app_images == native_pngs(native_result["content"]) == native_pngs(payload["reply"]["content"]),
         "Actual production PNG frames differ from true ordinary App client receipts")
    sources = {}
    for row in identity["originals"]:
        digest = row["sha256"]
        image = app_images[digest]
        original = Path(row["original_link"])
        need((original.read_bytes() == image["content"]) and
             identity["writes"] == 0 and row["size"] == [1440, 1440], "080 source original binding changed")
        sources[digest] = {"source": row["source"], "view_role": row["role"],
                           "png_bytes": image["bytes"], "native_size": row["size"], "registered_png": pin(original)}
    return {"actual_app_tx": {"path": str(app_tx), "offset": app_in, "id": app_request["id"]},
            "actual_app_rx": {"path": str(app_rx), "offset": app_packet_offset, "id": app_packet["id"]},
            "current_product": expected["candidate"], "current_zero_model_app": True,
            "originals": sources, "packet": expected["preflight"]["cold_case"]}, app_images


def earlier(directory, raw_by_sha):
    prior = read(directory / "RESULT.json")
    old_provider = read(directory / "COMBINED_BUSINESS_ATTEMPTS.json")
    by_execution = {row["execution_id"]: row["provider"] for row in old_provider["attempts"]}
    receipts = {}
    for request, _, reply in old.old.native_calls(directory):
        if request["name"] != TOOL or request["arguments"].get("op") != "reference_gallery":
            continue
        identity = request["_meta"]["callId"]
        response = by_execution[identity]["wire_returned_ns"]
        for digest, image in native_pngs(reply["content"]).items():
            if digest in raw_by_sha:
                need(image == raw_by_sha[digest], "079 production original differs in actual bytes")
                receipts.setdefault(digest, []).append({"execution_id": identity, "wire_returned_ns": response})
    rx = directory / "app_protocol/RX.jsonl"
    times = {row["offset"]: row["at_ns"] for _, row in old.old.stream(rx.with_name("RX_TIMES.jsonl"))}
    actual_model_receipts = {}
    for offset, frame in old.old.stream(rx):
        p = frame.get("params") or {}
        item = p.get("item") or {}
        blocks = item.get("output")
        if frame.get("method") != "rawResponseItem/completed" or not isinstance(blocks, list):
            continue
        for part in blocks:
            if part.get("type") != "input_image":
                continue
            header, data = part["image_url"].split(",", 1)
            need(header == "data:image/png;base64", "Original not preserved by 079 model image carrier")
            decoded = b64decode(data, validate=True)
            digest = sha256(decoded).hexdigest()
            if digest not in raw_by_sha:
                continue
            scale = next(image["size"] for image in old.host.media_parts([part]))
            returned = [receipt for receipt in receipts[digest] if receipt["wire_returned_ns"] <= times[offset]]
            need(returned and decoded == raw_by_sha[digest]["content"] and tuple(scale) == (1440, 1440),
                 "Image in original model input did not originate in the verified 079 service reply")
            actual_model_receipts.setdefault(digest, {"app_raw_file": str(rx), "offset": offset,
                    "received_ns": times[offset], "turn_id": p["turnId"], "size": list(scale),
                    "provider": returned[0], "png_bytes": len(decoded)})
    need(set(actual_model_receipts) == set(raw_by_sha), "Not all 080 actual originals have a real 079 model receipt")
    return {"source_product": prior["candidate"], "actual_model_originals": actual_model_receipts,
            "raw_app": pin(rx), "originals_match_byte_for_byte": True}


def verify(preflight):
    gate = read(preflight)
    plan = read(checked(gate["plan"]))
    need(gate["status"] == "passed" and gate["actual_turns"] == 0, "Current true App qualifications not passed")
    historical = old.ROOT / "consumer/formal_001"
    failed = ROOT / "consumer/visual_qualification_002/FAILURE_AUDIT.json"
    failed_detail = read(failed)
    need(failed_detail["status"] == "qualification_failed" and failed_detail["actual_model_received_png_count"] == 0
         and failed_detail["formal_slots_consumed"] == 0, "Retain the current auxiliary qualification as failed")
    results = {}
    for case in ("artec", "wind"):
        slot = case + "_B"
        session = checked(gate["slots"][slot]).parent
        received, raw = current(session)
        sampled = earlier(historical / slot, raw)
        joined = runtime(session)
        need(runtime(historical / slot) == joined, "Actual App image carrier launch path differs across cycles")
        results[slot] = {"common_app_transport": joined, "080_actual_app": received, "079_actual_model": sampled}
    return {"status": "passed", "preflight": pin(preflight), "current_candidate": plan["cases"]["wind_B"]["product"],
            "actual_failed_080_auxiliary_preserved": pin(failed), "cases": results,
            "same_image_bytes_current_app_to_historical_model": True,
            "current_080_inline_model_intake_proven": False,
            "boundary": "079 model consumed through the same App image carrier; 080 verified production to App, not actual model intake",
            "new_model": 0, "new_blender": 0}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("preflight", type=Path)
    cli.add_argument("--output", default=ROOT / "consumer/IMAGE_CARRIER_EQUIVALENCE.json", type=Path)
    args = cli.parse_args()
    need(args.output.parent.resolve() == (ROOT / "consumer").resolve(), "Keep equivalence output in the owned evidence root")
    print(put(args.output, verify(args.preflight)))
