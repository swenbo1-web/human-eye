"""Cross-check paired engineering picks, physical trials, prior-state restoration, and PNGs."""
from argparse import ArgumentParser
from pathlib import Path

import numpy as np
from PIL import Image

from handoff082 import checked_native_pick, REPROJECTION_TOLERANCE_MM
from nomination082 import Nomination, ROOT, pin, read, save, wire
from score078 import draft_score


def value(leaf, tag):
    return read(leaf / f"{tag}.json")["value"]


def originals(leaf):
    receipt = leaf / "SAME_DRAFT_NEUTRAL_ORIGINALS.json"
    entry = read(receipt)
    body = entry["value"]
    images = []
    for part in body["originals_delivery"]["files"]:
        p = wire.checked(part)
        with Image.open(p) as image:
            image.load()
            size = list(image.size)
        if size!=[part["width"],part["height"]] or p.stat().st_size!=part["bytes"]:
            raise ValueError("Engineering PNG link differs from product receipt")
        image_wire = [row for row in entry["images"] if row["sha256"]==part["sha256"] and row["bytes"]==part["bytes"]]
        if not image_wire:
            raise ValueError("Engineering link is not the actual image sent by the ordinary service")
        images.append({"role":part["role"], "file":pin(p), "size":size, "content_index":[row["content_index"] for row in image_wire]})
    return {"source":pin(receipt),"preview_ref":body["preview_ref"],"images":images}


def detached(leaf):
    pair = leaf / "ACTUAL_NATIVE_PAIR.npz"
    outcome = draft_score(pair)
    before, trial, after = (leaf / f"ACTUAL_NATIVE_{name}.npz" for name in ("BEFORE", "PREVIEW", "RESTORED"))
    with np.load(before,allow_pickle=False) as a, np.load(trial,allow_pickle=False) as b, np.load(after,allow_pickle=False) as c:
        changed = np.flatnonzero(np.any(a["world_mm"]!=b["world_mm"],axis=1))
        same = all(np.array_equal(a[name],c[name]) for name in ("world_mm","faces"))
        if not np.array_equal(a["faces"],b["faces"]) or len(changed)!=outcome["moved_vertices"] or not same:
            raise ValueError("Current trial and rollback do not find the expected exact prior native state")
        arr = b["world_mm"].copy()
    return {"measured":outcome,"actual_restore_equal_on_all_world_and_native_faces":same,
            "raw":{"before":pin(before),"trial":pin(trial),"after":pin(after)},
            "images":originals(leaf),"changed_vertex_ids":changed.tolist()},arr


def check_picks(leaf):
    nomination=Nomination()
    results={}
    handback=read(leaf / "POINT_HANDBACK.json")
    for label,record in handback.items():
        m4 = checked_native_pick(record["m4_native_receipt"],nomination)
        m6 = value(leaf,label+"_M6_CURRENT_NATIVE")["target"]
        separation = float(np.linalg.norm(np.asarray(m6["world"])*1000. - m4["independent_world_mm"]))
        if not m4["eligible"] or m4["native_triangle"]!=m6["triangle"] or separation>REPROJECTION_TOLERANCE_MM:
            raise ValueError(f"Sealed engineering cross-module material point failed separate reprojection: {label}")
        results[label] = {"m4":m4,"m6":m6,"independent_same_material_point_mm":separation,
                          "read_authority_only":m4["receipt_hit"].get("source_triangle_index")==m6["triangle"]}
    return results


if __name__ == "__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    a=ROOT / "engineering/a01/A_artec"
    b=ROOT / "engineering/b02/B_artec"
    first,points_a=detached(a)
    second,points_b=detached(b)
    save(args.out,{"engineering_manifest":pin(ROOT / "ENGINEERING.json"),
              "A":first,"B":second,"exact_same_vertices_moved":first["changed_vertex_ids"]==second["changed_vertex_ids"],
              "trial_A_to_trial_B_maximum_world_mm":float(np.linalg.norm(points_a-points_b,axis=1).max()),
              "actual_native_cross_module_picks":check_picks(b)})
