"""Bind the complete registered inputs, two camera responses, comparison A and actual scorer."""
import argparse
from pathlib import Path
import hashlib
import json
import time

ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107")
PRIOR=ROOT.with_name("M6-PLUGIN-COHERENT-PHOTO-COLOUR-106")
START="c26378622fb13bd0e010ef8aee28ab16d9a8849a1d604e8929eff4c3b16bbe9c"


def read(f):
    return json.loads((ROOT/f).read_bytes())


def pin(f):
    f=ROOT/f
    with f.open('rb') as stream:
        return dict(path=str(f),bytes=f.stat().st_size,sha256=hashlib.file_digest(stream,"sha256").hexdigest())


def photos(rows):
    return {view:{k:v[k] for k in ("source","candidate","registered_reference")}
            for view,r in rows.items() for v in [r["rgb_sha256"]]}


def baseline(v):
    s=v["surround_reference"]
    return s.get("uniform_half",{}).get("initial_views",s.get("views",{}))


def pair(label,old,arm):
    home=ROOT/"engineering"/label/"texture"
    f=home/"FORECAST.json"
    v=read(f)["value"]
    first=baseline(v)
    stages=v["surround_reference"]
    fp=v.get("footprint",{})
    items=fp.get("proposed",[])
    assert len(items)==len({tuple(t["texel_top_left"]) for t in items})==fp.get("proposed_texels",0)
    prior=read(old)["value"]
    if items:
        assert stages["status"]=="measured" and set(first)=={"front","oblique"}
        assert all(r["hops"] in (0,1,2) and any(r["delta_rgb"]) for r in items)
        if arm=="B":
            for ver in [first,stages["views"]]:
                for row in ver.values():
                    assert len(row["regression_counts_rgb"])==3 and sum(row["regression_counts_rgb"])>=row["regression_pixels"]
    def path(v):
        return [(r["texel_top_left"],r["native_faces"],r["hops"],r["from_top_left"],r.get("full_delta_rgb",r["delta_rgb"]))
                for r in v.get("footprint",{}).get("proposed",[])]
    assert path(v)==path(prior)
    assert photos(first)==photos(baseline(prior))
    assert v.get("photo_estimate",{}).get("correction_sha256")==prior.get("photo_estimate",{}).get("correction_sha256")
    return dict(id=label,forecast=pin(f),A=pin(old),inputs=pin(home/"INDEPENDENT_INPUTS.json"),
                native_readback=pin(home/"NATIVE_AFTER_FORECAST.json"),time=pin(home/"production/004_CLOCK.json"),
                armed=pin(home/"ARMED.json"),count=len(items),status=stages.get("status"),reason=v["reason"],
                eligible=bool(v.get("assessment_ref")),groups=fp.get("coherent_support"),
                first=photos(first),final=photos(stages.get("views",{})),
                second="uniform_half" in stages,kept_channel=stages.get("uniform_half",{}).get("kept_channel"),
                direction=stages.get("uniform_half",{}).get("direction_check"),
                proposal_sha256=hashlib.sha256(json.dumps(items,sort_keys=True).encode()).hexdigest())


def lock(phase,attempts):
    start=read("START.json")
    assert pin("START.json")["sha256"]==START
    for f,h in start["pins"].items():
        assert pin(f)["sha256"]==h
    score=read("fixture/SCORING_LOCK.json")
    for record in score["scripts"]+score["data"]+[score["immutable_copy"]]:
        assert pin(record["path"])["sha256"]==record["sha256"]
    assert score["frozen_unix_ns"]<start["frozen_unix_ns"]
    files={k:pin(f) for k,f in dict(start="START.json",operative="fixture/SCORING_LOCK.json",
                                      replay="engineering/A_REPLAY.json",original="product_A/PRODUCT.json").items()}
    files["scoring_archive"]=score["immutable_copy"]
    outputs={}
    if phase=="dev":
        assert not (ROOT/"source/NEW.json").exists()
        for name,item in read("engineering/A_REPLAY.json")["records"].items():
            label=attempts.get(name,f"b_{name}_001")
            outputs[name]=pair(label,PRIOR/"engineering"/item["slot"]/"FORECAST.json","B")
        assert len(outputs)==4
        target="B_LOCK.json"
    else:
        files.update(development=pin("B_LOCK.json"),released=pin("source/NEW.json"))
        for arm in ("A","B"):
            label=attempts.get(arm,arm.lower()+"_fresh_001")
            outputs[arm]=pair(label,ROOT/"engineering"/attempts.get("A","a_fresh_001")/"texture/FORECAST.json",arm)
        assert read(outputs["A"]["inputs"]["path"])[0]["source"]==read(outputs["B"]["inputs"]["path"])[0]["source"]
        target="TEST_LOCK.json"
    version=pin("product_B/PRODUCT.json")
    assert read(version["path"])["product"]["commit"]==start["product_B"]
    lock=dict(cycle=ROOT.name,files=files,outputs=outputs,product=version,commit=start["product_B"],
              frozen_unix_ns=time.time_ns(),decision=start["decision"],non_default_labels=attempts)
    with (ROOT/target).open("x",encoding="utf8") as file:
        json.dump(lock,file,indent=2,allow_nan=False)
    print(pin(target))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("phase",choices=["dev","test"])
    parser.add_argument("--recovery",action="append",default=[])
    args=parser.parse_args()
    lock(args.phase,dict(p.split("=") for p in args.recovery))
