"""Read only pre-existing sealed current evidence. No Blender or selector."""
import hashlib
import json
import math
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from verification.m4_m6_current_point_113.profile_intervals import trace_profile
from verification.m4_m6_current_point_113.optics import Rays, require
from verification.m4_m6_current_point_113.commission_current import preflight_current_mesh


def checked(pin):
    f=Path(pin["path"])
    require(f.stat().st_size==pin["bytes"] and hashlib.sha256(f.read_bytes()).hexdigest()==pin["sha256"],
            "changed source")
    return f


def get(pin):
    return json.loads(checked(pin).read_bytes())


def readback(path):
    data=path.read_bytes()
    require(hashlib.sha256(data).hexdigest()=="191f1059bfbd89633e03cb8b440d9b0ebef62025d7136745948ed17039e138b2",
            "different ledger")
    package=json.loads(data)
    results={}
    for name, case in package["cases"].items():
        obs=get(case["OBSERVATION"])
        if obs["status"]=="unknown":
            continue
        binding=get(case["LIVE"])["binding"]
        section=obs["profile"]
        mat=obs["point"]["material_slot"]
        view=obs["current"]["views"]["front"]
        ends=[section["stations"][k]["pixel"] for k in (0,4)]
        cam,=[c for c in binding["cameras"] if c["world_camera"]==view["world_camera"]]
        with np.load(checked(case["NATIVE"]),allow_pickle=False) as raw:
            a=dict(raw)
        spans=[]
        probes=trace_profile(a,view,cam["clip"],ends,mat,section["front_path"],spans_out=spans)
        ray=Rays(a,view,cam["clip"])
        for face,px in probes:
            hit=ray.hit(px)
            require(hit and hit["face"]==face, "different surface at span midpoint")
        width=math.dist(*ends)
        results[name]=dict(parts=len(spans), min_px=width*float(min(b-a for _,a,b in spans)),
                          old_unsampled=sum(math.ceil(512*a)>math.floor(512*b) for _,a,b in spans))
    # Check preflight on already registered arrays, including the blocked inputs.
    # This never reconstructs a scene or sends a new call.
    source_ledger = (path.parent / "REGISTERED.json").read_bytes()
    require(hashlib.sha256(source_ledger).hexdigest() ==
            "f8e81973826fefe6f4c62aa04c8fd24b208339511a858706a498320a96d3e402",
            "different registration ledger")
    reg = json.loads(source_ledger)
    rejected=set()
    for code,item in reg.items():
        with np.load(checked(get(item["source"])["native"]),allow_pickle=False) as m:
            try:
                preflight_current_mesh(len(m["world"]), m["triangles"])
            except ValueError as exc:
                require(str(exc)=="topology_mismatch","different preflight reason")
                rejected.add(code)
    require({c+"-"+arm for c in rejected for arm in "ABC"}==set(package["not_issued"]), "preflight mismatch")
    return dict(profiles=len(results),parts=sum(v["parts"] for v in results.values()),
                min_px=min(v["min_px"] for v in results.values()),
                missed_by_grid=sum(v["old_unsampled"] for v in results.values()),
                affected=sum(v["old_unsampled"]>0 for v in results.values()),
                preflight_rejected=len(rejected),preflight_accepted=len(reg)-len(rejected))


if __name__=="__main__":
    record=readback(Path(sys.argv[1]))
    with Path(sys.argv[2]).open("x", encoding="utf8") as f:
        json.dump(record,f,sort_keys=True,indent=2)
        f.write("\n")
    print(record)
