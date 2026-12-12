"""Bind real ordinary photographic outputs, frozen protocol, binaries and scoring."""
import argparse
import hashlib
import json
from pathlib import Path
import time

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-COHERENT-PHOTO-COLOUR-106")
START = "0d4e6721d3c6107b765e1be75e46bca3f4881cabd48ade6633451a20460a9dbe"
SCORER = "077be865c5275c51b11e0c6cf0be7f729e5dcfb365b9062989b19b8262b886fd"


def pin(p):
    f = ROOT / p
    with f.open("rb") as stream:
        return dict(path=str(f), sha256=hashlib.file_digest(stream, "sha256").hexdigest(),
                    bytes=f.stat().st_size)


def read(p):
    return json.loads((ROOT / p).read_bytes())


def check(scorer):
    assert pin("START.json")["sha256"] == START
    for key, value in read("START.json")["pins"].items():
        assert pin(key)["sha256"] == value
    assert pin("fixture/SCORING_LOCK.json")["sha256"] == SCORER
    score = read(scorer)
    for row in score["scripts"] + score["data"] + [score["immutable_copy"]]:
        actual = pin(row["path"])
        assert actual["sha256"] == row["sha256"] and actual["bytes"] == row["bytes"]
    return {"first_score":pin("fixture/SCORING_LOCK.json"), "operative":pin(scorer),
            "scoring_archive":score["immutable_copy"], "start":pin("START.json")}


def receipt(label):
    home = ROOT/"engineering"/label/"texture"
    forecast = home/"FORECAST.json"
    data = read(forecast)
    value = data["value"]
    fp = value.get("footprint", {})
    items = fp.get("proposed", [])
    assert len(items) == len({tuple(p["texel_top_left"]) for p in items}) == fp.get("proposed_texels",0)
    assert all(len(row["delta_rgb"])==3 and any(row["delta_rgb"]) and row["hops"] in (0,1,2) for row in items)
    summary = value["surround_reference"]
    views = summary.get("views", {})
    if items:
        assert summary["status"]=="measured" and set(views)=={"front","oblique"}
    raw = home/"production"
    info = {"forecast":pin(forecast), "inputs":pin(home/"INDEPENDENT_INPUTS.json"),
            "id":label, "time":pin(raw/"004_CLOCK.json"), "status":summary["status"],
            "reason":value["reason"], "eligible":bool(value.get("assessment_ref")),
            "native_readback":pin(home/"NATIVE_AFTER_FORECAST.json"),
            "proposal_sha256":hashlib.sha256(json.dumps(items, sort_keys=True).encode()).hexdigest(),
            "groups":fp.get("coherent_support",{}), "count":len(items),
            "images":{k:v["rgb_sha256"] for k,v in views.items()},
            "max_error_increase":{k:v["regions"]["whole"]["max_error_increase_dn"] for k,v in views.items()}}
    return info


def lock(args):
    files = check(args.scorer)
    is_new = args.phase=="test"
    if not is_new:
        assert not (ROOT/"source/NEW.json").exists()
    else:
        files["development"] = pin("B_LOCK.json")
        files["released"] = pin("source/NEW.json")
    if args.phase=="dev":
        files["first"] = pin("FIRST_LOCK.json")
    cases = ("new",) if is_new else ("artec","lee","holdout")
    outputs = {k:receipt(v) for k,v in zip(cases,args.labels,strict=True)}
    version = read(args.product+"/PRODUCT.json")["product"]
    if args.phase == "test":
        assert version["commit"] == read("B_LOCK.json")["commit"]
    data = {"files":files, "outputs":outputs, "cycle":ROOT.name,
            "product":pin(args.product+"/PRODUCT.json"), "commit":version["commit"],
            "decision":args.decision, "frozen_unix_ns":time.time_ns()}
    name = dict(first="FIRST_LOCK", dev="B_LOCK", test="TEST_LOCK")[args.phase]+".json"
    with (ROOT/name).open("x",encoding="utf-8") as handle:
        json.dump(data,handle,sort_keys=True,indent=2)
    print(pin(name))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("phase",choices=["first","dev","test"])
    parser.add_argument("product")
    parser.add_argument("decision")
    parser.add_argument("labels",nargs="+")
    parser.add_argument("--scorer",default="fixture/SCORING_LOCK.json")
    lock(parser.parse_args())
