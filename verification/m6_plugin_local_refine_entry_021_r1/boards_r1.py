"""Assemble comparison boards from PNGs the ordinary client actually received."""
from __future__ import annotations

import argparse
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw

from independent_r1 import load, pin, require, view_results, write


def build(slot, output):
    ordinary = slot / "ordinary/RX.jsonl"
    p1 = load(slot / "LIGHT.json")["preview"]["preview_ref"]
    p3 = load(slot / "SELECTED.json")["preview"]["preview_ref"]
    known = {p1:"Light", p3:"Selected subtle"}
    images = {}
    for _, result, body in view_results(ordinary):
        if body["preview_ref"] not in known:
            continue
        for item in body["images"]:
            key = item["view"], "Before" if item["state"] == "before" else known[body["preview_ref"]]
            raw = b64decode(result["content"][item["content_index"]]["data"], validate=True)
            require(sha256(raw).hexdigest() == item["sha256"], "An attached PNG changed")
            prior = images.setdefault(key, (raw, item))
            require(prior[0] == raw and prior[1]["camera"] == item["camera"], "Same state yielded different display")
    output.mkdir(parents=True, exist_ok=False)
    results = {}
    for view, names in (("front", ["Before","Light","Selected subtle"]),
                        ("target_angle", ["Before","Light","Selected subtle"]),
                        ("portrait", ["Before","Selected subtle"])):
        panels = []
        settings = None
        for title in names:
            raw, meta = images[(view,title)]
            if settings is None:
                settings = meta["camera"]
            require(settings == meta["camera"], "Cannot place mismatched cameras on a comparison board")
            with Image.open(BytesIO(raw)) as source:
                panels.append(source.convert("RGB"))
        width,height = panels[0].size
        board = Image.new("RGB", (len(names)*width,height+32), (244,244,244))
        draw = ImageDraw.Draw(board)
        for i,(title,image) in enumerate(zip(names,panels,strict=True)):
            board.paste(image,(i*width,32))
            draw.text((i*width+10,10),title,fill=(28,28,28))
        path = output / (view+"_comparison.png")
        with path.open("xb") as f:
            board.save(f,format="PNG")
        results[view] = {"board":pin(path),"camera":settings,
                         "source_client_image_sha256":[images[view,title][1]["sha256"] for title in names]}
    write(output/"BOARDS.json",{"status":"pass","actual_client_wire":pin(ordinary),"boards":results})
    print(pin(output/"BOARDS.json"))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--slot",type=Path,required=True)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    build(args.slot,args.out)
