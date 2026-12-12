"""Seal each result before scoring. Use only the operator receipts and registered inputs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
import time

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).parent/"fixture"))
from context108 import ROOT, exact, pin, read
from seal108 import verified

START="bbd3c38e24ca44de037ae9e6e4ae77f1f22b523fbc4fe7bf8d51df5670da3420"
SCORE="e6f1b7ed876e442a42a44b519ed8f2fe6b828770aeaf7f9f9bdc1b837240193c"


def create(path, record):
    if path.is_file():
        assert read(path)==record
    else:
        with path.open("x",encoding="utf8") as f:
            json.dump(record,f,allow_nan=False,indent=2)
    return pin(path)


def record(case, label, generate=False):
    slot=ROOT/"engineering"/label/"texture"
    src=slot/"FORECAST.json"
    readout=read(src)
    body=readout["value"]
    study=body["photo_direction_research"]
    assert not (study["write_authority"] or study["trial_consumed"] or body["writes"])
    s=body["surround_reference"]
    initial=s.get("uniform_half",{})
    assert study["response"]==initial.get("initial_binding",s["response_binding"])
    data=read(exact(study["detail"]))
    assert data["response"]==study["response"]
    assert data["sources"]==initial.get("initial_views",s["views"])
    rows=body["footprint"]["proposed"]
    assert [(r["texel_top_left"],r["native_faces"],r.get("full_delta_rgb",r["delta_rgb"])) for r in rows]==[
        (r["texel_top_left"],r["native_faces"],r["delta_rgb"]) for r in data["rows"]]
    replay=read(ROOT/"engineering/A_REPLAY.json")["cases"]
    prior=replay[case]["forecast"] if case in replay else None
    if prior:
        a=read(exact(prior))["value"]
        assert a["footprint"]["proposed"]==rows and a["reason"]==body["reason"]
        assert a["surround_reference"]["views"]==s["views"]
        assert a["surround_reference"].get("uniform_half",{}).get("initial_views")==initial.get("initial_views")
    variants={}
    for key,delta in data["inverse"]["estimates"].items():
        assert len(delta)==len(rows)
        assert all(len(d)==3 and all(type(v)==int and 0<=v+c<=255 for v,c in zip(d,p)) for d,p in zip(delta,data["current"]))
        variants[key]=[dict(texel_top_left=row["texel_top_left"],native_faces=row["native_faces"],delta_rgb=v)
                       for row,v in zip(rows,delta)]
    assert set(variants)=={"center","uncalibrated","calibrated","final"}
    eligible=study["eligible"]
    assert eligible==data["inverse"]["eligible"]
    if not eligible:
        assert not any(any(r["delta_rgb"]) for k,v in variants.items() if k!="center" for r in v)
    payload=dict(case=case,eligible=eligible,forecast=pin(src),box=readout["request"]["box"],
                 variants=variants,diagnosis=study,offline_limits=data["inverse"]["offline_limits"])
    path=ROOT/"estimates"/(case+".json")
    if generate:
        path.parent.mkdir(exist_ok=True)
        create(path,payload)
    if path.exists():
        assert read(path)==payload
    return dict(case=case,label=label,status=study["status"],eligible=eligible,estimate=pin(path) if path.exists() else None,
                forecast=pin(src),detail=study["detail"],control=prior,setup=pin(slot/"ARMED.json"),actual=pin(slot/"RESULT.json"))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("phase",choices=["dev","test","inspect"])
    parser.add_argument("--case")
    parser.add_argument("--replace-driver",action="append",default=[])
    parser.add_argument("--create",action="store_true")
    args=parser.parse_args()
    start=read(ROOT/"START.json")
    assert START==pin(ROOT/"START.json")["sha256"]
    for name,digest in start["pins"].items():
        assert digest==pin(ROOT/name)["sha256"]
    verified(SCORE)
    alt=dict(q.split("=",1) for q in args.replace_driver)
    if args.phase=="inspect":
        r=record(args.case,alt.get(args.case,"b_"+args.case+"_001"))
        print(r["case"],r["status"],r["detail"]["sha256"])
        return
    dev=args.phase=="dev"
    target=ROOT/("B_LOCK.json" if dev else "TEST_LOCK.json")
    if args.create:
        assert not target.exists()
        if dev:
            assert not (ROOT/"source/NEW.json").exists()
    else:
        alt=read(target)["engineering_exceptions"]
    book={k:record(k,alt.get(k,"b_"+k+"_001"),args.create) for k in (start["cases"] if dev else ["unseen"])}
    assert pin(ROOT/"REPAIR.json")["sha256"]=="fe8ee400a8b5a6e20c21f0d7d7edd0395a94c2879c599dc05f22f8cf254c45d2"
    repair=read(ROOT/"REPAIR.json")
    for f,digest in repair["pins"].items():
        assert pin(ROOT/f)["sha256"]==digest
    candidate=ROOT/"product_B2/PRODUCT.json"
    commit=read(candidate)["product"]["commit"]
    assert commit==repair["product_B2"]
    bindings=[pin(ROOT/f) for f in ["START.json","REPAIR.json","fixture/SCORING_LOCK.json","fixture/SCORING_LOCK.zip"]]
    if not dev:
        bindings.extend(pin(ROOT/f) for f in ["B_LOCK.json","source/NEW.json"])
    doc=dict(commit=commit,product=pin(candidate),files=bindings,outputs=book,engineering_exceptions=alt,
             frozen_unix_ns=time.time_ns() if args.create else read(target)["frozen_unix_ns"])
    if args.create:
        create(target,doc)
    assert read(target)==doc
    print(pin(target))


if __name__=="__main__":
    main()
