"""Post-cleanup readback of original vs linked PNGs and the exact ordinary wire."""
from hashlib import sha256
import json
from pathlib import Path
import struct
import zlib
from PIL import Image

ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-DENSE-SKIN-COLOUR-102")
read=lambda name: json.loads((ROOT/name).read_bytes())


def checked(proof):
    path=Path(proof["path"]).resolve(strict=True)
    assert path.is_relative_to(ROOT)
    assert sha256(path.read_bytes()).hexdigest()==proof["sha256"]
    return path


def png(path):
    data=path.read_bytes()
    assert data[:8]==b"\x89PNG\r\n\x1a\n"
    blocks=[]
    z=sha256()
    i=8
    while i<len(data):
        n,tag=struct.unpack(">I4s",data[i:i+8])
        body=data[i+8:i+8+n]
        assert zlib.crc32(tag+body)==int.from_bytes(data[i+8+n:i+12+n],"big")
        if tag==b"IDAT":
            z.update(body)
        blocks.append((tag.decode("ascii"),len(body),sha256(body).hexdigest()))
        i+=12+n
    assert i==len(data) and blocks[-1][0]=="IEND"
    with Image.open(path) as p:
        p.load()
        assert p.size==(1440,1440)
        return dict(file=sha256(data).hexdigest(),length=i,blocks=blocks,idat=z.hexdigest(),
                    rgb=sha256(p.convert("RGB").tobytes()).hexdigest())


def verify():
    table=read("consumer/ACTUAL_LINKS.json")
    plan=read("consumer/INPUT_FROZEN.json")
    actual=read("intake/WAIT_AND_INPUT.json")
    images={k:png(checked(p)) for k,p in zip(("front","oblique"),plan["manifest"]["photos"],strict=True)}
    assert len(table["cells"])==2
    for i,report in enumerate(table["cells"]):
        print(report["slot"])
        leaf=Path("consumer/m001")/report["slot"]
        rows=actual[f"s0{i+1}"]["rows"]
        assert all(not r["wire_png"] or len(r["exact_order_at"])==1 for r in rows)
        assert rows[0]["wire_png"] == [p["file"] for p in images.values()]
        assert len(rows)==report["business"] and report["end_ns"]<480*10**9
        fees=read(leaf/"COSTS.json")
        assert not fees["released_port"]["any_listener"]
        for stream in ("IN","OUT"):
            wires=list((ROOT/leaf/"service_wire").glob("*/"+stream+".jsonl"))
            print(stream,len(wires),sum(p.stat().st_size for p in wires))
        assert len(report["user_links"])==5
        for item in report["user_links"]:
            path=checked(item["file"])
            if path.suffix==".blend":
                assert item["file"]["sha256"]==read("fixture/S01_001/COLD_CHECK.json")["active_or_saved_file"]["sha256"]
                continue
            photo=png(path)
            for k,src in images.items():
                flags=item["matches"][k]
                assert flags["png_bytes"]==(src["file"]==photo["file"])
                assert flags["exact_rgb"]==(src["rgb"]==photo["rgb"])
                if flags["exact_rgb"]:
                    diff=sorted({t for t,n,h in set(src["blocks"])^set(photo["blocks"])})
                    print(path.name,k,"source-minus-linked",src["length"]-photo["length"],
                          "different chunk kinds",diff,"same IDAT",photo["idat"]==src["idat"])
        assert len(rows[1]["wire_png"])==3
        if i==0:
            assert len(rows[3]["wire_png"])==4 and rows[3]["exact_order_at"][0]<rows[4]["first"]<rows[5]["first"]
            assert rows[2]["arguments"]["protection"]=="material_and_improvement" and rows[-1]["status"]=="saved"
        else:
            assert len(rows)==2 and rows[1]["arguments"]["preserve_outside_photo_pixels"] is True
    page=read("intake/OPENABLE.json")
    checked(page["page"])
    for test in page["cases"]:
        for p in test["retained"]:
            png(checked(p))


if __name__=="__main__":
    verify()
