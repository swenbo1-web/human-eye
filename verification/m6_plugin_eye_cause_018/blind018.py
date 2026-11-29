"""Export visible assistant content without an arm, family, condition or tool packet."""
from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path
import secrets
from time import sleep

from setup018 import RUNTIME, check, need, pin, read, save

FORMAL = RUNTIME / "formal_001"
PUBLIC = RUNTIME / "blind_review"
PRIVATE = RUNTIME / "blind_mapping"


def create_seed():
    PRIVATE.mkdir(exist_ok=True)
    path = PRIVATE / "SEED.json"
    if not path.exists():
        save(path, {"seed": secrets.token_hex(32)})
    return read(path)["seed"]


def entry(slot, number, turn, path, seed, previous):
    uid = "r"+sha256(f"{seed}/{slot}/{number}".encode()).hexdigest()[:14]
    prompt = read(path.parent / "PROMPT.json")["input"][0]["text"]
    events = []
    start = turn["posted_ns"]
    for index, row in enumerate(read(check(turn["visible"])),1):
        events.append({"row": index, "elapsed_ms": (row["at_ns"] - start) / 1e6,
                       "kind": "delta" if row["event"].endswith("/delta") else "completed",
                       "message": row["item_id"], "phase": row.get("phase"), "text": row["text"]})
    final = check(turn["final"]["artifact"]).read_text(encoding="utf-8") if turn["final"] else None
    content = {"id": uid, "kind": "first" if number == 1 else "followup", "question": prompt,
               "prior_visible_final": previous if number > 1 else None,
               "events": events, "final": final, "ended_without_final": final is None}
    return content, {"slot": slot, "turn": number, "turn_record": pin(path)}


def mark_before_publish(path, content, binding):
    key = path.stem
    private = PRIVATE / (key+".json")
    if private.exists():
        need(read(private) == binding, "A blind identity rebound")
    else:
        save(private,binding)
    if path.exists():
        need(read(path) == content, "Existing visible blind export changed")
        return False
    pending = path.with_suffix(".pending")
    save(pending,content)
    pending.rename(path)
    return True


def export():
    PUBLIC.mkdir(parents=True, exist_ok=True)
    seed = create_seed()
    unseen = []
    for status in sorted(FORMAL.glob("s??_STATUS.json")):
        try:
            row = read(status)
        except ValueError:
            continue  # The owner may still be writing its foreground receipt.
        slot = row["id"]
        leaf = FORMAL / slot
        receipt = read(check(row["receipt"]))
        previous = None
        for pos, ref in enumerate(receipt["turns"],1):
            src = check(ref)
            turn = read(src)
            if turn["posted_ns"] is not None:
                data,binding = entry(slot,pos,turn,src,seed,previous)
                previous = data["final"]
                unseen.append((PUBLIC/(data["id"]+".json"),data,binding))
    fresh = [path.stem for path,data,mark in sorted(unseen,key=lambda row:row[0].name)
             if mark_before_publish(path,data,mark)]
    if fresh:
        print(len(fresh), sorted(fresh), flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--follow",action="store_true")
    args=parser.parse_args()
    while args.follow and not (FORMAL/"RESULT.json").exists():
        export()
        sleep(10)
    export()
