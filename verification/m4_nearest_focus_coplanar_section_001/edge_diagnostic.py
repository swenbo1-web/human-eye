"""Secondary diagnostics on the previously fixed double-throat shape, after baseline inspection."""
import argparse
from hashlib import sha256
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import BLIND_GEOMETRY as geom
from independent_replay import prior_run
D=HERE/"edge_diagnostic"

def build(out):
    saved=geom.cases
    try:
        geom.cases=[("d25","two","spoke"),("d26","two","straight_seam")]
        geom.generate(out)
    finally:
        geom.cases=saved

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("inputs","geom","run","check"))
    parser.add_argument("arm",nargs="?")
    parser.add_argument("path",type=Path,nargs="?")
    args=parser.parse_args()
    if args.action=="inputs":
        build(args.path)
        raise SystemExit
    prior_run.HERE=prior_run.runner.HERE=prior_run.checks.HERE=D
    index=D/"holdout_inputs"/"INDEX.json"
    assert (D/"INPUT_PIN.txt").read_text().strip()==sha256(index.read_bytes()).hexdigest()
    if args.action=="geom":
        records={}
        for case,pin in prior_run.read(index).items():
            data=prior_run.runner.original(case,pin)
            records[case]=prior_run.verify_geometry(data)
        prior_run.runner.write(D/"GEOMETRY_TRUTH.json",records)
    elif args.action=="run":
        prior_run.run(args.arm,args.path)
    else:
        prior_run.checks.cases(args.arm)
