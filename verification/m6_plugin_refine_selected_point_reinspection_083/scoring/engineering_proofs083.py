"""Cross-check real 083 engineering images, optics, and trial geometry from raw packets."""
from argparse import ArgumentParser
import json
from pathlib import Path
from unittest.mock import patch

import numpy as np

from native_chain083 import claimed_native,ordinary_child_image
from point083 import Caster,equal_point
from trial_images083 import ROOT,pin,read,save,wire
from score078 import draft_score


LABELS=("A_EXPLICIT_FIRST","B_ORIGINAL_FIRST_BOX","B_EXPLICIT_SECOND_UNIQUE_CURRENT_FRONT")


def reply(leaf,tag,folder="stdio"):
    receipt=leaf / (tag+".json")
    meta=read(receipt)
    ident=meta["rpc_id"]
    tx=[data["params"] for _,data,_ in wire.lines(leaf/folder/"TX.jsonl") if data.get("id")==ident and data.get("method")=="tools/call"]
    rx=[data["result"] for _,data,_ in wire.lines(leaf/folder/"RX.jsonl") if data.get("id")==ident and "result" in data]
    if len(tx)!=1 or len(rx)!=1 or json.loads(wire.text_block(rx[0]))!=meta["value"]:
        raise ValueError(f"Ordinary request and reply do not match the archived engineering receipt: {tag}")
    return tx[0],meta["value"],rx[0],pin(receipt)


def envelope(leaf,tag,caster):
    request,value,raw,source=reply(leaf,tag)
    original=caster.original_point(request["arguments"]["target"])
    body=value.get("oblique") or {}
    parent=value.get("observer_front") or {}
    if not parent or not body:
        return {"raw":source,"status":value.get("status"),"reason":value.get("reason"),"original":original}
    q1=parent["raster_observation"]["pixel"]
    q2=body["raster_observation"]["pixel"]
    parent_measure=caster.placed_rays(parent["camera"],original,[q1["column"],q1["row"]])
    child_measure=caster.placed_rays(body["camera"],original,[q2["column"],q2["row"]])
    origin=claimed_native(value["original"],caster,original)
    assert origin and origin["compared_to_exact_selection"]["same_native_material_point"]
    photos=ordinary_child_image(request,value,raw,wire.gallery("artec"))
    if len(photos)!=1 or photos[0]["native_frame"]!=body["frame"]:
        raise ValueError("Audited candidate did not deliver its distinct native PNG")
    geometry=child_measure.get("continuous_vs_original") or {}
    expected=value["status"]=="point_reinspected"
    if expected!=geometry.get("same_native_material_point"):
        raise ValueError("Candidate bound different material points than the independent visibility check")
    return {"raw":source,"status":value["status"],"original":original,"m6_current":origin,"independent_parent":parent_measure,
            "independent_child":child_measure,"ordinary_child_image":photos[0],"write_authority":value["geometry_edit_authorized"],
            "license":value["original"]["license"],"actual_child_work":value["work"],"reason":value.get("reason"),
            "same_point_forwarded_without_replacement":value.get("current_address")==value.get("requested_original")}


def trial(leaf):
    # Scope is the actually selected geometry and the whole independently frozen evaluation domain.
    pair=leaf/"ACTUAL_NATIVE_PAIR.npz"
    before,preview,after=(leaf/f"ACTUAL_NATIVE_{tag}.npz" for tag in ("BEFORE","PREVIEW","RESTORED"))
    measured=draft_score(pair)
    with np.load(before,allow_pickle=False) as first,np.load(after,allow_pickle=False) as restored:
        exact=bool(np.array_equal(first["world_mm"],restored["world_mm"]) and np.array_equal(first["faces"],restored["faces"]))
    viewed=leaf/"SAME_DRAFT_NEUTRAL_ORIGINALS.json"
    return {"before":pin(before),"preview":pin(preview),"restored":pin(after),"viewed":pin(viewed) if viewed.is_file() else None,
            "exact_revert_all_vertices_and_faces":exact,"measured":measured}


def run(output,slots):
    caster=Caster()
    rows={}
    with patch.object(wire,"ROOT",ROOT):
        for leaf in slots:
            records={tag:envelope(leaf,tag,caster) for tag in LABELS if (leaf/(tag+".json")).is_file()}
            rows[leaf.relative_to(ROOT).as_posix()]={"original_result":pin(leaf/"RESULT.json"),"actual_ordinary_current_rays":records,
                  "snapshot_trial":trial(leaf) if (leaf/"ACTUAL_NATIVE_PAIR.npz").is_file() else None}
    save(output,{"ordinary_engineering":rows})


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--slot",type=Path,action="append",required=True)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    run(args.out,args.slot)
