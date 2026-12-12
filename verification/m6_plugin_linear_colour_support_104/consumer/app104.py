"""Hold 103's two prompts and client policy fixed. Supply new native Linear photographs."""
from pathlib import Path
from unittest.mock import patch
import subprocess
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_colour_file_delivery_103/consumer"))
import app103 as previous
from app103 import runtime, pin, read, checked, digest, stock, need

CYCLE="M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104"
ROOT=previous.ROOT.with_name(CYCLE)
CONSUMER=ROOT/"consumer"
PLAN=CONSUMER/"INPUT_FROZEN.json"
PLANNING="6feb4025d38e2626a0489b9f5c082f52708981ad"
PRODUCT="709826eadde712f6d6e927b5d9ac8aee2675c096"
PUBLIC=ROOT/"source/PUBLIC.json"
CONTRACT="docs/M6_PLUGIN_LINEAR_COLOUR_SUPPORT_104_TASK.md"


def material():
    old=read(previous.PLAN)
    book=read(PUBLIC)
    photos=[]
    records=[]
    for i,key in enumerate(("cases","lee")):
        src=book[key]["texture"]
        need(src["texel_interpolation"]=="Linear" and book[key]["healthy"]["texel_interpolation"]=="Linear",
             "Sampler registration")
        slot=previous.CONSUMER/"m001"/old["slots"][i]
        original=pin(slot/"turn_1/PROMPT.json")
        packet=read(checked(original))
        prompt,=packet["input"]
        need(prompt["text"]==old["manifest"]["prompts"][i] and packet["model"]=="gpt-5.6-sol"
             and packet["effort"]=="medium" and read(slot/"SERVICE_WIRE.json")["read_only_operations"]==sorted(stock.OPS),
             "Prior slot differs")
        pair=[src["views"][k]["file"] for k in ("front","oblique")]
        for new,prior in zip(pair,old["manifest"]["photos"][i],strict=True):
            stock.prior.png(new)
            need(new["sha256"]!=prior["sha256"] and checked(new).is_relative_to(ROOT/"source"),"Closest substitution")
        photos.append(pair)
        records.append(original)
    data=subprocess.check_output(["git","show",PLANNING+":"+CONTRACT],cwd=HERE)
    return {**old["manifest"], "task":CONTRACT,"planning":PLANNING,"candidate":PRODUCT,
            "sha256":digest(data.decode("utf8")),"photos":photos,"previous":records,"source":pin(PUBLIC)}


def verify(path,item):
    report=previous.verify(path,item)
    measured=read(path.parent/"ACTUAL_LAYER_ASSESSMENT.json")["body"]
    need(measured["identity"]["texel_interpolation"]=="Linear" and
         measured["footprint"]["linear_sampling"]["ray_hits"]>0,"No qualified Linear support")
    if not item["strict"]:
        saved=read(path.parent/"ACTUAL_COLOUR_SAVE.json")["body"]
        need(saved["colour_delivery"]["texel_interpolation"]=="Linear" and
             saved["verification"]["verified"],"Linear cold read")
    return report


if __name__=="__main__":
    with patch.multiple(previous,ROOT=ROOT,PUBLIC=PUBLIC,PRODUCT=PRODUCT), \
         patch.multiple(runtime,ROOT=ROOT,CYCLE=CYCLE,CONSUMER=CONSUMER,PLAN=PLAN,PRODUCT=PRODUCT,
                        material=material,lane=previous.lane,verify=verify,__file__=str(HERE/"app104.py")):
        raise SystemExit(runtime.main())
