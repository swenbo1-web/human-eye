"""Reveal only condition keys after both the receiver and the dispatch are sealed."""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from lab import load, pin, require, save


def reveal(root,receiver,seal_sha,receipt_sha):
    seal=pin(receiver/"SEALED.json")
    receipt=pin(receiver/"RECEIPT.json")
    require(seal["sha256"]==seal_sha and receipt["sha256"]==receipt_sha,"receiver lock")
    other=load(seal)
    sent=pin(root/"FOR_M6.json")
    audit=pin(root/"TECHNICAL.json")
    verified=load(audit)
    require(not other["oracle_available"] and other["current_index_sha256"]==sent["sha256"] and
            other["m4"]==pin(root/"FREEZE.json")["sha256"] and len(verified["results"])==240
            and not verified["errors"], "unverified run")
    freeze=load(root/"FREEZE.json")
    truth_pin=load(freeze["setup"])["truth"]
    truth=load(truth_pin)
    require(set(truth)=={name.split("-")[0] for name in verified["results"]},"missing groups")
    rows={}
    for name,row in truth.items():
        rows[name]=dict(source=row["group"],target_faces=row["faces"],site=row["site"],
                        depth_sign=row["axis"],generated=row["formed"],
                        center_xy_mm=(row["draw"] or {}).get("xy_mm"))
    return save(root/"REVEAL.json",dict(cases=rows,truth_sha256=truth_pin["sha256"],
        input_sha256=sent["sha256"],technical_sha256=audit["sha256"],receiver_seal=seal_sha,
        receiver_receipt=receipt_sha,depth_mm="1000 * barycentric @ (unchanged_z - current_z)",
        center_xy_mm="world x right, y up, aligned face frame",
        rule="same sign as depth_sign and abs(d)>=P/2 and abs(d)>.008 mm",
        authority="Score only the current arrays already handed off. No inference of restoration."))


if __name__=="__main__":
    print(reveal(Path(sys.argv[1])/"formal",Path(sys.argv[2]),sys.argv[3],sys.argv[4]))
