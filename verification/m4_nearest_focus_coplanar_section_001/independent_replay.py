"""Replay immutable meshes through the installed observation tool, then verify actual images."""
import argparse
from hashlib import sha256
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
prior=ROOT.parent/"M4-NEAREST-FOCUS-CHANNEL-THROAT-001/review/admin"
assert sha256((prior/"holdout_run.py").read_bytes()).hexdigest()=="a2ecfdc0bd2455c46a276712df292b5954c8e27564638af26264a6c7ebf741d7"
sys.path.insert(0,str(prior))
import holdout_run as prior_run
prior_run.HERE=prior_run.runner.HERE=prior_run.checks.HERE=HERE
prior_run.checks.planes=prior_run.check_section_hits
index=HERE/"holdout_inputs/INDEX.json"
assert sha256(index.read_bytes()).hexdigest()=="3c5a23b8d958d8237b19ef80bb91429025816d2c6585d93d460853a9569b25d1"

def check_inputs():
    base=index.parent
    copy=ROOT/"review"/"independent_reconstruction"
    assert {p.name for p in base.glob("*.json")} == {p.name for p in copy.glob("*.json")}
    for p in base.glob("*.json"):
        assert p.read_bytes()==(copy/p.name).read_bytes()
    items=prior_run.read(index)
    truth={}
    for key,pin in items.items():
        case=prior_run.runner.original(key,pin)
        truth[key]=prior_run.verify_geometry(case)
        truth[key]["topology"]=case["topology"]
    prior_run.runner.write(HERE/"GEOMETRY_TRUTH.json",truth)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("geometry","run","check"))
    parser.add_argument("arm",choices=("A","B","CAL"),nargs="?")
    parser.add_argument("site",type=Path,nargs="?")
    opt=parser.parse_args()
    if opt.action=="geometry":
        check_inputs()
    elif opt.action=="run":
        prior_run.run(opt.arm,opt.site)
    else:
        prior_run.checks.cases(opt.arm)
