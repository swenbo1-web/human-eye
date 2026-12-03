"""Audit completed ordinary 071 receipts and re-open published PNGs after owner exit."""
from hashlib import file_digest
from argparse import ArgumentParser
import json
from pathlib import Path
from struct import unpack


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071")
APPROVED = {"d02":"physical_006", "d08":"physical_006", "wind":"physical_005", "d04":"physical_005",
            "d09":"physical_005", "f02":"physical_005"}


def read(path):
    return json.loads(path.read_bytes())


def verify_public_png(record):
    path = Path(record["path"])
    with path.open("rb") as stream:
        header = stream.read(24)
        stream.seek(0)
        digest = file_digest(stream, "sha256").hexdigest()
    if (not header.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR") or digest != record["sha256"]
            or path.stat().st_size != record["bytes"]
            or unpack(">II",header[16:24]) != (record["width"],record["height"])):
        raise ValueError(f"Published PNG cannot be reopened as specified: {path}")
    return {"path":str(path),"width":record["width"],"height":record["height"],"sha256":digest}


def audit_case(leaf):
    result = read(leaf/"RESULT.json")
    steps = {}
    for step in leaf.glob("*.json"):
        packet = read(step)
        if "clock" not in packet or "is_error" not in packet:
            continue
        clock, body = packet["clock"],packet.get("value") or {}
        image_work = body.get("image_work",{})
        steps[step.stem] = {"complete_ipc_ns":clock["received_ns"]-clock["start_ns"],
                            "tx_bytes":clock["tx_bytes"],"rx_bytes":clock["rx_bytes"],"error":packet["is_error"],
                            "host_capture_ns":body.get("capture_ns"),"host_diagnose_ns":body.get("work_ns"),
                            "isolated_render_wall_ns":image_work.get("render_wall_ns"),
                            "isolated_render_worker":image_work.get("worker")}
    cleanup = result.get("native_shutdown",{})
    photos = [verify_public_png(frame["source_link"]) for group in ("originals","closeup")
              for frame in result.get(group,{}).values()]
    return {"original":str(leaf/"RESULT.json"),"status":result["status"],"case":result["case"],"arm":result["arm"],
            "whole_slot_wall_ns":result["wall_ns"],"original_asset_unchanged":result["original_asset_unchanged"],
            "native_closed":cleanup.get("process_reaped"),"native_shutdown_ns":cleanup.get("elapsed_ns"),
            "no_listener_after":cleanup.get("released_port",{}).get("any_listener") is False,
            "expired_material_reference_denied":result.get("material_reference_expired"),
            "photos_reopened_after_exit":photos,"actual_requests":steps}


def audit_final_links(evidence):
    from PIL import Image

    slots = read(evidence)["slots"]
    results = {}
    for slot, data in slots.items():
        images = []
        for link in data.get("confirmed_clickable_originals_in_final",()):
            proof = verify_public_png(link["native_product_original"]["link"])
            with Image.open(proof["path"]) as opened:
                opened.load()
                if opened.format != "PNG" or opened.size != (proof["width"],proof["height"]):
                    raise ValueError("Actual end-user link changed original pixels or image format")
            images.append(proof)
        results[slot] = images
    return {"parent":str(evidence),"decoded_after_process_exit":results,
            "count":sum(map(len,results.values()))}


def audit_ordinary():
    attempts = [audit_case(path.parent) for path in sorted((ROOT/"ordinary").rglob("RESULT.json"))]
    final = {item["case"]:item for item in attempts
             if item["case"] in APPROVED and Path(item["original"]).parent.parent.name == APPROVED[item["case"]]}
    if final.keys() != APPROVED.keys() or any(item["status"] != "ordinary_verified" for item in final.values()):
        raise ValueError("Final ordinary evidence incomplete")
    if not all(item["original_asset_unchanged"] and item["native_closed"] and item["no_listener_after"] for item in attempts):
        raise ValueError("Native resource or source closure not independently recorded")
    return {"final":final,"all_attempts":attempts}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--model-evidence",type=Path)
    args = cli.parse_args()
    output = "MODEL_FINAL_LINKS_AUDIT.json" if args.model_evidence else "ORDINARY_AUDIT.json"
    with (ROOT/output).open("x",encoding="utf-8") as stream:
        result = audit_final_links(args.model_evidence) if args.model_evidence else audit_ordinary()
        json.dump(result,stream,indent=2,ensure_ascii=False,allow_nan=False)
        stream.write("\n")
