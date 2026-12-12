"""Post-lock diagnostics only. No solver inputs or additional acceptance criteria."""
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-REFERENCE-105")


def read(path):
    return json.loads((ROOT/path).read_bytes())


def load(row):
    path = Path(row["path"])
    assert sha256(path.read_bytes()).hexdigest() == row["sha256"]
    with Image.open(path) as pic:
        return np.asarray(pic.convert("RGB"), dtype=np.int16)


def gradient(q):
    # A full-atlas neighbour-gradient error equals the finite difference of
    # the signed residual. Both off-support endpoints have zero residual.
    a = q["atlas"]
    entries = a["all_values"]
    assert sum(sum(r["before"]) for r in entries)==a["before_l1"]
    assert sum(sum(r["after"]) for r in entries)==a["after_l1"]
    residual = {tuple(row["top_left"]):np.array([row["old"], row["tested"]])-row["truth"] for row in entries}
    side = int(a["complete_RGB_texels"]**.5)
    assert side**2 == a["complete_RGB_texels"]
    def edges():
        for p in residual:
            x,y = p
            for q in ((x+1,y),(x-1,y),(x,y+1),(x,y-1)):
                if min(q)>=0 and max(q)<side:
                    yield tuple(sorted((p,q)))
    zero = np.zeros((2,3),dtype=int)
    errors = np.array([abs(residual.get(p,zero)-residual.get(q,zero)).sum(1) for p,q in sorted(set(edges()))])
    a,b = errors.T
    return {"tested_adjacent_pairs":len(errors), "total_before":int(a.sum()), "total_after":int(b.sum()),
            "larger_error_pairs":int((b>a).sum()), "smaller_error_pairs":int((b<a).sum()),
            "same_pairs":int((a==b).sum()), "max_additional_l1":int((b-a).max())}


def main():
    rows = {}
    for name in ("artec","lee","holdout"):
        pair = read("B_LOCK.json")["outputs"][name]["final"] if name != "holdout" else (
            read("TEST_LOCK.json")["outputs"][name])
        f = read(pair["forecast"])["value"]
        s = f["surround_reference"]
        q = read("fixture/D_"+name+"_001/DIAGNOSTIC.json")
        counterexamples = []
        for role in ("front", "oblique"):
            records = q["images"][role]
            sets = {k: [load(v["versions"][key]) for key in ("off","on")] for k,v in records.items()}
            ref, = [load(item) for item in s["originals_delivery"]["files"]
                    if item["role"] == role+"_registered_reference"]
            a,b = sets["original"]
            assert [sha256(frame.astype('u1').tobytes()).hexdigest() for frame in (a,b,ref)] == [
                s["views"][role]["rgb_sha256"][key] for key in ("source","candidate","registered_reference")]
            for y,x in np.argwhere((abs(b-ref)>abs(a-ref)).any(axis=2)):
                xy = [int(x),int(y)]
                counterexamples.append({"view":role,"xy":xy,"old_photo":ref[y,x].tolist(),
                    "error_delta":(abs(b[y,x]-ref[y,x])-abs(a[y,x]-ref[y,x])).tolist(),
                    "outside_first_pass_support":[role,*xy] in s["restriction"]["unassigned_pixels"],
                    "actual_pairs":{k:[z[y,x].tolist() for z in states] for k,states in sets.items()}})
        rows[name] = {"cold_saved":q["ordinary_save_or_trial_readback"],"atlas_neighbour_error":gradient(q),
                      "original_light_regressions":counterexamples}
    out = ROOT/"RESIDUAL_DIAGNOSTIC.json"
    with out.open("x",encoding="utf-8") as writer:
        json.dump(rows,writer,indent=2)
    print(out,sha256(out.read_bytes()).hexdigest())


if __name__=="__main__":
    main()
