"""Re-open actual ordinary PNGs and inventory post-exit source state and clocks."""
from argparse import ArgumentParser
from pathlib import Path
import sys

from PIL import Image

from run072 import ROOT,need,pin,put,read


HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m6_plugin_coarse_eye_cause_071"))
from audit_entry071 import audit_final_links,verify_public_png


def ordinary():
    trials = {}
    for path in sorted((ROOT/"ordinary").rglob("RESULT.json")):
        leaf = path.parent
        slot = read(path)
        closed = slot["native_shutdown"]
        need(closed["process_reaped"] and not closed["released_port"]["any_listener"]
             and closed["source_unchanged"] and slot["original_asset_unchanged"],"owned Blender resource or source not recovered")
        results = {}
        for packet in leaf.glob("*.json"):
            row = read(packet)
            clock = row.get("clock") if isinstance(row,dict) else None
            if not isinstance(clock,dict):
                continue
            body = row.get("value") or {}
            results[packet.stem] = {"wall_ns":clock["received_ns"]-clock["start_ns"],"bytes_sent":clock["tx_bytes"],
                "bytes_received":clock["rx_bytes"],"rejected":row["is_error"],"host_ns":body.get("work_ns"),
                "render":body.get("source_render_counts"),"detail_render":body.get("image_work"),"rank":body.get("timing")}
        photos = [verify_public_png(frame["source_link"]) for key in ("overview","close","specified_originals")
                  for frame in slot.get(key,{}).values()]
        for photo in photos:
            with Image.open(photo["path"]) as opened:
                opened.load()
                need(list(opened.size)==[photo["width"],photo["height"]],"Openable native photo differs from signed source")
        trials[f"{leaf.parent.name}/{leaf.name}"] = {"status":slot["status"],"pid":closed["pid"],
            "file_and_owner_release":True,"slot_wall_ns":slot["wall_ns"],"native_shutdown_ns":closed["elapsed_ns"],
            "scene_writes":False if slot.get("no_scene_write") else None,"photos":photos,"actual_requests":results,
            "receipt":pin(path)}
    return trials


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--model",type=Path)
    options = cli.parse_args()
    if options.model:
        print(put(ROOT/"MODEL_FINAL_LINKS_AUDIT.json",audit_final_links(options.model)))
    else:
        print(put(ROOT/"ORDINARY_AUDIT.json",ordinary()))
