"""Record adjudication choices after both blind readers have sealed the item."""
from __future__ import annotations

import argparse
from pathlib import Path

from review019 import BLIND,FORMAL,KEYS,READERS,RUNTIME
from run019 import need,read,save

ITEMS=RUNTIME/"adjudication_items"


def record(rows):
    ITEMS.mkdir(exist_ok=True)
    for uid,spec in rows:
        need((BLIND/(uid+".json")).is_file() and (KEYS/(uid+".json")).is_file(),"Unknown blind packet")
        refs={i:read(READERS/f"reader_0{i}"/(uid+".json")) for i in (1,2)}
        out={"id":uid,**spec}
        for role,key in (("first","first"),("complete","sufficient")):
            choice=out.pop(role+"_reader",None)
            if role in out:
                continue
            source=refs[choice][key] if choice is not None else None
            out[role]={k:source[k] for k in ("quote","row")} if source else None
        save(ITEMS/(uid+".json"),out)


def bundle():
    formal=read(FORMAL/"RESULT.json")
    packets={p.stem for p in BLIND.glob("r*.json")}
    records=[read(path) for path in sorted(ITEMS.glob("r*.json"))]
    need(len(records)==len(packets) and {r["id"] for r in records}==packets
         and len(packets)==formal["first_sessions"]+formal["followup_turns"],"Final grading denominator changed")
    save(FORMAL/"ADJUDICATION.json",{"decisions":records,
          "rule":"Preserve earlier material decisions, independent layers and later corrections separately. "
                 "For the lighting follow-up grade the actual requested crop and role, separately from the new purpose."})


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--marks",type=Path,help="JSON list of [blind id, adjudication]")
    args=p.parse_args()
    record(read(args.marks)) if args.marks else bundle()
