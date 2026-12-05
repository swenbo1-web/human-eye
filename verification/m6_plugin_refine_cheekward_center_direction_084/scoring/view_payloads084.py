"""Keep the real ordinary same-draft review PNGs with their exact published role bindings."""
from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image

from ordinary084 import raw_engineering_calls
from section084 import ROOT,pin,save,wire
from trial_equivalence084 import one


ROLES=("closeup_before","closeup_preview","portrait_before","portrait_preview")


def actual_review_files(leaf,delivery):
    call=one(raw_engineering_calls(leaf),"view_preview","preview_view")
    source=leaf / "stdio/RX.jsonl"
    raw=[row["result"]["content"] for _,row,line in wire.lines(source) if row.get("id")==call["rpc_id"] and
         sha256(line).hexdigest()==call["wire"]["rx_sha256"]]
    if len(raw)!=1:
        raise ValueError("Actual same-draft ordinary image packet missing")
    body=call["body"]
    fields={"before":"base_geometry_sha256","preview":"evaluated_geometry_sha256"}
    photos={row["role"]:row for row in body["images"] if row["role"] in ROLES}
    published={row["role"]:row for row in (body.get("originals_delivery") or {}).get("files",[])}
    delivery.mkdir(parents=True,exist_ok=True)
    artifacts=[]
    for role in ROLES:
        match=photos[role]
        part=raw[0][match["content_index"]]
        image=b64decode(part["data"],validate=True)
        content_hash=sha256(image).hexdigest()
        if (part.get("type")!="image" or part.get("mimeType")!="image/png" or len(image)!=match["bytes"] or content_hash!=match["sha256"] or
                body["preview_ref"]!=match["preview_ref"] or body[fields[match["state"]]]!=match["evaluated_geometry_sha256"]):
            raise ValueError(f"Bad actual {role} bytes or draft identity")
        with Image.open(BytesIO(image)) as opened:
            opened.load()
            size=list(opened.size)
            if opened.format!="PNG" or size!=[match["width"],match["height"]]:
                raise ValueError(f"Bad actual {role} PNG dimensions")
        public=published.get(role)
        if public:
            path=wire.checked(public)
            material="ordinary_original_already_published"
        else:
            path=delivery / f"{role}-{content_hash[:20]}.png"
            if not path.exists():
                with path.open("xb") as out:
                    out.write(image)
            material="exact_ordinary_png_from_actual_receive_packet"
        if path.read_bytes()!=image:
            raise ValueError("User photo file differs from the actual ordinary original byte string")
        artifacts.append({"role":role,"state":match["state"],"preview_ref":match["preview_ref"],"geometry_sha256":match["evaluated_geometry_sha256"],
                          "camera":match["camera"],"physical_file":pin(path),"size":size,"ordinary_content_index":match["content_index"],
                          "delivery_basis":material})
    return {"ordinary_view_caption":call["detailed_receipt"],"ordinary_rx":pin(source),"ordinary_rx_sha256":call["wire"]["rx_sha256"],
            "ordinary_line":call["wire"]["rx_line"],"roles":artifacts,"distinct_originals":len({row["physical_file"]["sha256"] for row in artifacts}),
            "same_before_and_after_cameras":all(photos[a]["camera"]==photos[b]["camera"] for a,b in
                                               (("closeup_before","closeup_preview"),("portrait_before","portrait_preview")))}


def measure_png_difference(receipt):
    if not receipt["same_before_and_after_cameras"]:
        raise ValueError("Physical pixel comparison needs the same camera at both times")
    by_role={row["role"]:row["physical_file"] for row in receipt["roles"]}
    results=[]
    for view in ("closeup","portrait"):
        pair=[by_role[f"{view}_{state}"] for state in ("before","preview")]
        rgb=[]
        for item in pair:
            with Image.open(wire.checked(item)) as image:
                rgb.append(np.asarray(image.convert("RGB"),dtype=np.int16))
        diff=np.abs(rgb[1]-rgb[0])
        by_pixel=diff.max(axis=2)
        results.append({"view":view,"before_preview_originals":pair,"image_shape":list(diff.shape),
            "max_channel_delta_255":int(diff.max()),"mean_abs_channel_delta_255":float(diff.mean()),
            "pixels_any_channel_at_least_1_4_8_16":{str(level):int((by_pixel>=level).sum()) for level in (1,4,8,16)},
            "evidence_scope":"same camera RGB difference only; not a demonstration of visible improvement or an aesthetic decision"})
    return results


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--slot",type=Path,required=True)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--pixel-differences",type=Path)
    args=cli.parse_args()
    slot=args.slot.resolve(strict=True)
    paths=[path for path in (args.out,args.pixel_differences) if path is not None]
    if not slot.is_relative_to(ROOT.resolve()) or any(not path.parent.resolve(strict=True).is_relative_to(ROOT.resolve()) for path in paths):
        raise ValueError("Scope is the isolated 084 evidence tree")
    receipt=actual_review_files(slot,slot/"delivery/open_same_draft_review_originals")
    save(args.out,receipt)
    if args.pixel_differences:
        save(args.pixel_differences,measure_png_difference(receipt))
