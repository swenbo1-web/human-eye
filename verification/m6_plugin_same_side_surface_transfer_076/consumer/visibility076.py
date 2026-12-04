"""Measure contrast and byte provenance of the exact ordinary images."""
from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image

from app076 import old, need, put, read


def report(leaf):
    shots=[]
    for req,body,raw in old.native_calls(leaf):
        if (req["arguments"].get("op")!="view_preview" or not isinstance(body,dict)
                or body.get("view_set")!="decision"):
            continue
        images=[item for item in raw["content"] if item.get("type")=="image"]
        rows={}
        for metadata, block in zip(body["images"],images,strict=True):
            pixels=b64decode(block["data"],validate=True)
            digest=sha256(pixels).hexdigest()
            need(metadata["sha256"]==digest,"Original app source and pixel receipt have different digests")
            with Image.open(BytesIO(pixels)) as picture:
                rows[metadata["role"]]={"image":np.asarray(picture.convert("RGB"),dtype=np.int16),"sha256":digest}
        comparison={}
        for role in ("closeup","front","target_angle","portrait"):
            a=rows[role+"_before"]
            b=rows[role+"_preview"]
            delta=np.abs(a["image"]-b["image"]).max(axis=2)
            comparison[role]={"before_rgb_min":int(a["image"].min()),"before_rgb_max":int(a["image"].max()),
                              "current_rgb_min":int(b["image"].min()),"current_rgb_max":int(b["image"].max()),
                              "before_rgb_quantile_05_95":np.quantile(a["image"],[.05,.95]).tolist(),
                              "current_rgb_quantile_05_95":np.quantile(b["image"],[.05,.95]).tolist(),
                              "max_per_channel_delta_8bit":int(delta.max()),"changed_pixels":int(np.count_nonzero(delta)),
                              "total_pixels":int(delta.size),"before_sha256":a["sha256"],"current_sha256":b["sha256"]}
        shots.append({"preview_ref":body["preview_ref"],"views":comparison})
    model=[]
    if (leaf/"turn_1/TURN.json").is_file():
        eye=old.prior.previous.model_receipts(leaf)
        model=eye["model_origins"]
    wrapped=read(leaf/"RESULT.json")
    return {"scene":wrapped["case"],"actual_picture_sets":shots,"actual_model_incoming_images":model}


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("slot", type=Path)
    opts=cli.parse_args()
    print(put(opts.slot/"EXACT_RENDER_VISIBILITY.json",report(opts.slot)))
