"""Freeze the already-observed 056, 072 and 073 picture handoffs."""
from pathlib import Path
import sys

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]/"m6_plugin_expression_guided_skin_repair_073"/"consumer"))
import app073 as previous


BASE = Path("D:/HumanEye/runs")
ROOT = BASE/"M6-PLUGIN-CONTINUOUS-SURFACE-STROKE-074"/"consumer"
INITIAL = previous.ROOT/"app_formal_001/s01"
PRODUCT_073 = previous.ROOT.parent/"candidate_002/PRODUCT.json"
need, read, put, pin = previous.need, previous.read, previous.put, previous.pin


def assess():
    audited = BASE/"M6-PLUGIN-REFINE-USER-OPENABLE-ORIGINALS-056"/"audit"
    evidence_056 = []
    for name in ("s01", "s02"):
        record = audited/(name+"_FINAL_LINKS_LITERAL.json")
        qualification = audited/(name+"_DESKTOP_LITERAL_REPLAY.json")
        views = {}
        for item in read(record)["slots"]:
            for role, data in item["preserved_private_originals"].items():
                pinned = data["source_artifact"]
                need(pin(pinned["path"]) == pinned, "056 literal original changed")
                with Image.open(pinned["path"]) as image:
                    image.load()
                    views[role] = {"source":pinned, "size":list(image.size)}
        evidence_056.append({"receipt":pin(record), "desktop_replay":pin(qualification), "literal_originals":views})
    archive_072 = BASE/"M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072"/"consumer/app_formal_001"
    evidence_072 = []
    for slot in ("s01", "s02"):
        wire = archive_072/slot/"app_protocol/RX.jsonl"
        images = []
        emits = 0
        for _, frame in previous.stream(wire):
            if frame.get("method") != "rawResponseItem/completed":
                continue
            row = frame["params"]["item"]
            if row.get("type") in {"function_call","custom_tool_call"}:
                emits += ".type" in str(row.get("input")) and "image(c)" in str(row.get("input"))
            if isinstance(row.get("output"), list):
                images.extend(previous.established.media_parts(row["output"]))
        need(emits and images, "072 established genuine image handoff absent")
        evidence_072.append({"source":pin(wire), "image_script_items":emits, "received_png":images})
    repeats = []
    for request, body, raw in previous.exchanges(INITIAL):
        if request["arguments"].get("op") != "view_preview":
            continue
        image_rows = {row["role"]:{k:row[k] for k in ("sha256","width","height")} for row in body["images"]}
        repeats.append({"arguments":request["arguments"],"image_rows":image_rows,
                        "image_blocks":sum(1 for _ in previous.established.media_parts(raw["content"])),
                        "public_current_png_links":len(body.get("originals_delivery",{}).get("files",[]))})
    model = previous.model_receipts(INITIAL)
    need([row["image_blocks"] for row in repeats] == [6,2] and not model["model_origins"]
         and not any(row["public_current_png_links"] for row in repeats), "073 receipt reconstruction changed")
    return {"056_verified_originals":evidence_056, "072_confirmed_vision":evidence_072,
            "073": {"product":pin(PRODUCT_073), "calls_to_replay":repeats, "received_png":model["model_origins"],
                    "open_actual_final_links":model["final_originals_reopened"],
                    "receipt":pin(INITIAL/"RESULT.json")}}


if __name__ == "__main__":
    ROOT.mkdir(parents=True, exist_ok=True)
    print(put(ROOT/"HISTORICAL_IMAGE_HANDOFF.json", assess()))
