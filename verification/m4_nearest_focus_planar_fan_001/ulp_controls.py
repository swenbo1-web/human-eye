"""Perturb the retained input coordinates by the next representable world-space value."""
from collections import defaultdict
from fractions import Fraction as Q
from hashlib import sha256
import argparse
import json
import math
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
WHERE=HERE/"ulp_controls"
sys.path.insert(0,str(HERE))
from fan_holdouts import g,gen,harness
def prepare():
    seed=HERE/"holdout_inputs/k22.json"
    before=json.loads(seed.read_bytes())
    surface=before["capture"]["meshes"][2]
    faces=surface["faces"]
    raw=[tuple(map(Q,p)) for p in surface["vertices"]]
    incident=defaultdict(list)
    for i,f in enumerate(faces):
        for j in f:incident[j].append(i)
    ids=sorted(j for j,fs in incident.items() if len(fs)==5)
    assert len(ids)==24
    axis=next(i for i,row in enumerate(before["rotation"]) if row[2])
    inputs=WHERE/"holdout_inputs"
    inputs.mkdir(parents=True,exist_ok=False)
    h=harness()
    proof={};index={}
    for key,changed in (("u51",ids[:1]),("u52",ids)):
        case=json.loads(seed.read_bytes())
        mesh=case["capture"]["meshes"][2]
        deltas=[]
        for j in changed:
            rings=incident[j]
            n=gen.normal(raw,faces[rings[0]])
            assert all(not any(gen.cross(n,gen.normal(raw,faces[i]))) for i in rings)
            d=max([k for k in range(3) if k!=axis],key=lambda k:abs(n[k]))
            assert n[d]
            old=mesh["vertices"][j][d]
            val=math.nextafter(old,math.inf)
            mesh["vertices"][j][d]=val
            assert Q(val)>Q(old) and gen.dot(gen.sub(tuple(map(Q,mesh["vertices"][j])),raw[j]),n)
            deltas.append({"vertex_index":j,"axis":d,"before_hex":old.hex(),"after_hex":val.hex(),
                           "increment_m":str(Q(val)-Q(old)),"incident_faces":rings})
        cap=case["capture"]
        sig=sha256(g.canonical(cap["meshes"])).hexdigest()
        cap["capture_state"]["instance_id"]="capt-"+sig[:16]
        cap["revision"]="offline:"+sig
        cap["host_identity"]["document_epoch"]=sig
        case.update(id=key,shape=key+"_one_ulp_from_planar",topology={"changed_vertices":deltas})
        encoded=g.canonical(case);(inputs/(key+".json")).write_bytes(encoded)
        index[key]={"sha256":sha256(encoded).hexdigest(),"open":True,"section_count":4,"shape":case["shape"]}
        proof[key]={"basis":sha256(seed.read_bytes()).hexdigest(),"changed_vertices":deltas,"ground_truth":h.verify_geometry(case)}
    (inputs/"INDEX.json").write_bytes(g.canonical(index))
    h.runner.write(WHERE/"PERTURBATIONS.json",proof)
def check_proofs():
    h=harness();out={}
    for key in ("u51","u52"):
        p=h.read(WHERE/"holdout_runs"/"B"/key/"PRODUCER.json")
        data=h.read(WHERE/"holdout_inputs"/(key+".json"))
        cap=data["capture"]; mesh=cap["meshes"][2]
        s,=(k for k in p["stages"]["focus_view_direction_selection"]["channel_throat"]["paths"] if "section_reduction" in k)
        r=s["section_reduction"]
        target=cap["meshes"][0]; tri=[target["vertices"][j] for j in target["faces"][0]]
        centre=[sum(t[c] for t in tri)/3 for c in range(3)]
        expected=set()
        for edit in data["topology"]["changed_vertices"]:
            v=edit["vertex_index"]
            assert not any(proof["vertex_index"]==v for group in r["removed_groups"] for proof in group["proofs"])
            z=sum((a-b)*n for a,b,n in zip(mesh["vertices"][v],centre,s["normal_world"]))
            assert any(abs(z-retained)<1e-9 for retained in r["retained_heights_m"])
            expected.add(round(z,9))
        out[key]=dict(real_folds=len(expected),retained=r["retained_station_count"],raw=r["raw_station_count"],state=s["state"])
    h.runner.write(WHERE/"RETAINED_FOLDS.json",out)
    print(out)
if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=("prepare","run","check","folds"));cli.add_argument("arm",nargs="?");cli.add_argument("site",nargs="?",type=Path)
    opt=cli.parse_args()
    if opt.action=="prepare":prepare()
    elif opt.action=="folds":check_proofs()
    else:
        h=harness();h.HERE=h.runner.HERE=h.checks.HERE=WHERE
        if opt.action=="run":h.run(opt.arm,opt.site)
        else:h.checks.cases(opt.arm)
