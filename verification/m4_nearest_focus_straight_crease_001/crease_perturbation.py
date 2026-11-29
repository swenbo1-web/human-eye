"""Distinguish a true fold one binary64 coordinate away from a harmless crease vertex."""
import argparse
from collections import defaultdict
from fractions import Fraction as Q
from hashlib import sha256
import json
import math
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import crease_holdouts as fixtures
from crease_certificates import split_crease,plane,old
from exact_surfaces import normal, classify
HERE=fixtures.HERE
WHERE=HERE/"crease_perturbation"
def ring(mesh,j):
    nxt={}
    for f in mesh["faces"]:
        if j not in f:continue
        i=f.index(j);nxt[f[(i+1)%3]]=f[(i+2)%3]
    start=min(nxt);order=[start]
    while nxt[order[-1]]!=start:
        assert len(order)<len(nxt);order.append(nxt[order[-1]])
    assert len(order)==len(nxt)
    return order
def info(mesh,j):
    v=[tuple(map(Q,v)) for v in mesh["vertices"]];c=v[j];ns=ring(mesh,j)
    n=[normal(c,v[a],v[b]) for a,b in old.closed_pairs(ns)]
    return split_crease(c,[v[k] for k in ns]),set(plane(q) for q in n),ns

def generate():
    seed=HERE/"holdout_inputs/g12.json";x=old.read(seed);raw=x["capture"]["meshes"][2]
    ids=[j for j in range(len(raw["vertices"])) if info(raw,j)[0] is not None]
    assert len(ids)==24
    folder=WHERE/"holdout_inputs";folder.mkdir(parents=True,exist_ok=False)
    index={};checks={}
    axis=next(i for i,v in enumerate(x["rotation"]) if v[2])
    for k,selection in (("t51",ids[:1]),("t52",ids)):
        d=old.read(seed);cap=d["capture"];m=cap["meshes"][2];edits=[]
        for j in selection:
            _,ns,neighbors=info(raw,j)
            dims=[i for i in range(3) if i!=axis]
            dim=max(dims,key=lambda i:sum(1 for n in ns if n[i]))
            v=m["vertices"][j][dim]
            step=math.nextafter(v,math.inf if j%2==0 else -math.inf)
            assert any(n[dim] for n in ns) and step!=v
            m["vertices"][j][dim]=step
            edits.append(dict(vertex_index=j,axis=dim,before_hex=v.hex(),after_hex=step.hex(),
                              signed_step_m=str(Q(step)-Q(v)),initial_degree=len(neighbors)))
        for edit in edits:
            split,planes,_=info(m,edit["vertex_index"])
            assert split is None and len(planes)>=3
            edit["actual_support_planes"]=len(planes)
        pin=sha256(fixtures.g.canonical(cap["meshes"])).hexdigest()
        cap["capture_state"]["instance_id"]="capt-"+pin[:16];cap["host_identity"]["document_epoch"]=pin
        cap["revision"]="offline:"+pin
        d.update(id=k,shape="one_ulp_off_crease",topology={"changed_vertices":edits})
        blob=fixtures.g.canonical(d);(folder/(k+".json")).write_bytes(blob)
        index[k]=dict(sha256=sha256(blob).hexdigest(),open=True,shape=d["shape"],section_count=4)
        checks[k]={"original":sha256(seed.read_bytes()).hexdigest(),"edits":edits,"rays":fixtures.harness().verify_geometry(d),"class":classify(d)}
    (folder/"INDEX.json").write_bytes(fixtures.g.canonical(index))
    fixtures.harness().runner.write(WHERE/"GROUND_TRUTH.json",checks)
def actual():
    details={}
    for k in ("t51","t52"):
        d=old.read(WHERE/"holdout_inputs"/(k+".json"));cap=d["capture"]
        target,ref,mesh=cap["meshes"]
        p=old.read(WHERE/"holdout_runs/B"/k/"PRODUCER.json")
        path,=[p for p in p["stages"]["focus_view_direction_selection"]["channel_throat"]["paths"] if "section_reduction" in p]
        rr=path["section_reduction"]
        origin=[sum(Q(target["vertices"][j][i]) for j in target["faces"][0])/3 for i in range(3)]
        axis=tuple(map(Q,path["normal_world"]))
        expected=set()
        for edit in d["topology"]["changed_vertices"]:
            j=edit["vertex_index"];z=old.dot(old.sub(tuple(map(Q,mesh["vertices"][j])),origin),axis)
            assert all(j!=s["vertex_index"] for grp in rr["removed_groups"] for s in grp["proofs"])
            assert min(abs(float(z)-v) for v in rr["retained_heights_m"])<1.e-9
            expected.add(z)
        details[k]=dict(actual_edited_vertices=len(d["topology"]["changed_vertices"]),distinct_edited_levels=len(expected),
                        raw=rr["raw_station_count"],retained=rr["retained_station_count"],path=path["state"])
    fixtures.harness().runner.write(WHERE/"RETAINED_FOLDS.json",details);print(details)
if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument("action");cli.add_argument("arm",nargs="?")
    cli.add_argument("site",type=Path,nargs="?");o=cli.parse_args()
    if o.action=="generate":generate()
    elif o.action=="folds":actual()
    else:
        h=fixtures.harness(WHERE)
        if o.action=="run":h.run(o.arm,o.site)
        else:h.checks.cases(o.arm)
