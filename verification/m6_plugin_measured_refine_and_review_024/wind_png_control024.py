"""Compare the repaired studio file-byte decoder with independent RGB reads."""
from __future__ import annotations

import argparse
import ast
import json
from pathlib import Path
from struct import pack, unpack_from
import struct
from time import perf_counter_ns
import zlib

import numpy as np
from PIL import Image


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-MEASURED-REFINE-AND-REVIEW-024")
SOURCE = Path(__file__).resolve().parents[2]/"human_eye_plugin"/"local_refine_visual.py"
PNG = b"\x89PNG\r\n\x1a\n"
COLOR = {b"sRGB", b"gAMA", b"cHRM", b"iCCP"}


def activate(source):
    tree = ast.parse(source.read_bytes())
    select = [node for node in tree.body if isinstance(node,ast.FunctionDef)
              and node.name in ("_chunk","_studio_png_pixels","_crop_studio_png")]
    assert len(select)==3
    env=dict(np=np,struct=struct,zlib=zlib,Path=Path,perf_counter_ns=perf_counter_ns,
             PNG=PNG,MAX_IMAGE_BYTES=8*1024*1024)
    exec(compile(ast.Module(body=select,type_ignores=[]),str(source),"exec"),env)
    return env["_studio_png_pixels"],env["_crop_studio_png"]


def chunks(content):
    offset = 8
    while offset < len(content):
        size, label = unpack_from(">I4s",content,offset)
        complete = content[offset:offset+12+size]
        yield label,complete
        offset+=12+size
    assert offset==len(content)


def independently_encode(path, pixels):
    size=len(pixels)
    def form(kind,payload):
        return pack(">I",len(payload)) + kind + payload + pack(">I",zlib.crc32(kind+payload))
    n=size*3
    prev=[0]*n
    encoded=[]
    for i, row in enumerate(pixels):
        current=row.flatten().tolist()
        f=i%5
        encoded.append(f)
        for j, v in enumerate(current):
            left=current[j-3] if j>=3 else 0
            up=prev[j]
            average=(left+up)//2
            chain=[left,up,prev[j-3] if j>=3 else 0]
            approximate=left+up-chain[-1]
            paeth=min(chain,key=lambda choice:abs(choice-approximate))
            predictors=(0,left,up,average,paeth)
            encoded.append((v-predictors[f])%256)
        prev=current
    packed = zlib.compress(bytes(encoded))
    middle=len(packed)//2
    path.write_bytes(PNG+form(b"IHDR",pack(">IIBBBBB",size,size,8,2,0,0,0))
                     +form(b"gAMA",pack(">I",45455))+form(b"sRGB",b"\x00")
                     +form(b"IDAT",packed[:middle])+form(b"IDAT",packed[middle:])+form(b"IEND",b""))


def run(generation):
    source=SOURCE
    output=ROOT/generation
    output.mkdir(exist_ok=False)
    external,_write=activate(source)
    old_source=ROOT/"wind_guard_diag_001/delivery/.local_refine_views"
    original=list(old_source.glob("**/portrait.png"))
    assert len(original)==2
    example=output/"all_filters.png"
    reference=np.random.default_rng(24).integers(0,256,size=(13,13,3),dtype=np.uint8)
    independently_encode(example,reference)
    probes=[]
    for index,path in enumerate([example,*original]):
        with Image.open(path) as frame:
            assert frame.mode=="RGB" and frame.width==frame.height
            size=frame.width
            box=(1,3,12,12) if path==example else (588,600,985,920)
            if path==example: assert np.array_equal(np.asarray(frame),reference)
            pixel_guess=frame.crop(box).tobytes()
        t=perf_counter_ns()
        to=output/f"crop_{index}.png"
        _write(path,to,box,size,t+95*10**9)
        with Image.open(to) as candidate:
            assert candidate.size==(box[2]-box[0],box[3]-box[1])
            assert candidate.tobytes()==pixel_guess
        before,after=([chunk for kind,chunk in chunks(f.read_bytes()) if kind in COLOR] for f in (path,to))
        assert before==after
        probes.append({"scope":str(path),"output":str(to),"box":box,"rgb_equal":True,
                       "color_chunks_equal":len(before),"wall_ns":perf_counter_ns()-t})
    rejects={}
    with Image.new("RGBA",(13,13)) as image:
        wrong=output/"rejected_rgba.png";image.save(wrong)
    for key, path, box, deadline in (
            ("format", wrong, (1,3,12,12),perf_counter_ns()+5*10**9),
            ("offset", example,(1,3,15,12),perf_counter_ns()+5*10**9),
            ("deadline",example,(1,3,12,12),perf_counter_ns()-1)):
        try:
            external(path,13,box,deadline)
        except ValueError as e:
            rejects[key]=str(e)
        else:
            raise AssertionError(f"Accepted bad {key}")
    with (output/"RESULT.json").open("x",encoding="utf8") as out:
        json.dump({"status":"pass","fixtures":probes,"rejects":rejects},out,indent=2)
    print("3/3 true RGB outputs plus 3/3 required rejections")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    opts=cli.parse_args()
    run(opts.generation)
