"""Expose the ordinary tool catalog with enforced read-only pre-stroke access."""
from pathlib import Path
import argparse
import json
import sys


HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / item) for item in (
    "m6_plugin_refine_readonly_model_review_054_r1", "m6_plugin_refine_readonly_model_review_054")]
import counter054_r1 as counter
import readonly_relay054 as ordinary
from relay054_r1 import denials as measured_denial


original_read_only = ordinary.read_only


def readable(params):
    tool, args = params.get("name"), params.get("arguments",{})
    if tool == "human_eye_local_refine":
        return type(args) is dict and args.get("op") in ("bind","measure","measure_sparse")
    return original_read_only(params)


def command(work, config, python, *, direct):
    spec = ordinary.command(work,config,python)
    spec["args"][4] = str(Path(__file__).resolve())
    if direct:
        spec["args"].append("--direct")
    return spec


def admit_direct(db, namespace, frame, raw):
    # Only the authorized verification controller can launch direct mode. Provider enforces schemas.
    return ordinary.admit(db,namespace,frame,raw)


def admit_formal(db, namespace, frame, raw):
    return counter.admit(db,namespace,frame,raw,allowed=readable(frame["params"]))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config",type=Path,required=True)
    parser.add_argument("--direct",action="store_true")
    opts=parser.parse_args()
    ordinary.read_only = readable
    ordinary.ordinary.admit = admit_direct if opts.direct else admit_formal
    ordinary.ordinary.denials = ordinary.denials if opts.direct else measured_denial
    return ordinary.ordinary.relay(json.loads(opts.config.read_bytes()))


if __name__=="__main__":
    raise SystemExit(main())
