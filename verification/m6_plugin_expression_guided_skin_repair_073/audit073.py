"""Check 073 resources, actual geometry preservation and original image custody."""
from pathlib import Path

from PIL import Image

from run073 import ROOT,need,pin,put,read


def pictures(records):
    verified = {}
    for name,row in records.items():
        source = Path(row["file"]["path"])
        need(pin(source)==row["file"],"Ordinary PNG byte custody changed after exit")
        with Image.open(source) as photo:
            photo.load()
            need(photo.format=="PNG" and list(photo.size)==row["dimensions"],"Original PNG dimensions changed")
        verified[name] = row["file"]
    return verified


def closure(row):
    return (row["source_unchanged"] and row["closed"]["process_reaped"]
            and row["closed"]["released_port"]["any_listener"] is False)


def verify_geometry():
    slots = {}
    for path in sorted((ROOT/"ordinary_geometry").rglob("RESULT.json")):
        row = read(path)
        leaf = path.parent
        need(closure(row),"Private geometry host release unverified")
        steps = {}
        for request in leaf.glob("*.json"):
            rec = read(request)
            if not isinstance(rec,dict) or "clock" not in rec or "is_error" not in rec:
                continue
            clock = rec["clock"]
            steps[request.stem] = {"ns":clock["received_ns"]-clock["start_ns"],
                 "rx_bytes":clock["rx_bytes"],"tx_bytes":clock["tx_bytes"],"error":rec["is_error"]}
        slot = path.relative_to(ROOT/"ordinary_geometry").parent.as_posix()
        slots[slot] = {"status":row["status"],"closure_verified":True,"receipt":pin(path),
                       "whole_slot_ns":row["wall_ns"],"photos_opened_after_exit":pictures(row.get("pictures",{})),"steps":steps}
        if row["status"] == "actual_trial_rejected":
            actual = read(Path(row["independent_score"]["path"]))
            need(not actual["geometry_score_can_keep"] and row["baseline_held"] and
                 row["revert"]["base_evaluated_geometry_exact"] and not list((leaf/"delivery").glob("*.blend")),
                 "Rejected geometry escaped independent gate or was not restored")
        if row["case"] in {"healthy","light"}:
            need(row["status"]=="held_native_refusal" and not row["preview"]["wrote_shape_key"],"Negative control wrote")
    return slots


if __name__=="__main__":
    print(put(ROOT/"ORDINARY_GEOMETRY_AUDIT.json",verify_geometry()))
