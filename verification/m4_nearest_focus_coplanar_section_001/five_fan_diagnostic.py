"""Post-inspection control. Split each sloping parent edge to make five-face planar fans."""
import argparse
from fractions import Fraction as Q
from hashlib import sha256
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import BLIND_GEOMETRY as gen
from independent_replay import prior_run
from exact_surfaces import classify,exact_union
D=HERE/"five_fan_diagnostic"

def prepare():
    index=prior_run.read(HERE/"holdout_inputs/INDEX.json")
    raw=prior_run.runner.original("c22",index["c22"])
    base=prior_run.runner.original("c21",index["c21"])
    shell=raw["capture"]["meshes"][2]
    verts=[tuple(map(Q,p)) for p in shell["vertices"]]
    faces=[(list(f),i) for i,f in enumerate(shell["faces"])]
    coarse=base["capture"]["meshes"][2]
    points=[tuple(map(Q,p)) for p in coarse["vertices"]]
    levels=lambda p:sum((x-Q(o))*Q(row[2]) for x,o,row in zip(p,raw["origin"],raw["rotation"]))
    z=[levels(p) for p in points]
    lo,hi=[Q(raw["sections"][i]["plane"][0]) for i in (0,-1)]
    edges=set()
    for face in coarse["faces"]:
        if lo<=min(z[i] for i in face)<max(z[i] for i in face)<=hi:
            for i,j in zip(face,face[1:]+face[:1]):
                if z[i]!=z[j]:
                    edges.add(tuple(sorted((verts.index(points[i]),verts.index(points[j])))))
    assert len(edges)==24
    for a,b in sorted(edges):
        _,faces=gen.split_edge(verts,faces,(a,b),gen.lerp(verts[a],verts[b],Q(1,2)))
    shell["vertices"]=[list(map(float,p)) for p in verts]
    assert all(tuple(map(Q,q))==p for p,q in zip(verts,shell["vertices"]))
    shell["faces"]=[f for f,i in faces]
    stats=classify(raw)
    eq=exact_union(coarse,shell)
    coarse_pts=set(points)
    degrees={v:sum(i in f for f in shell["faces"]) for i,v in enumerate(verts) if v not in coarse_pts}
    assert sum(n==5 for n in degrees.values())==24
    raw["topology"]={"higher_valence_stars":24,"midpoints_added":24,"original_encoding":"c22",**eq,**stats}
    cap=raw["capture"]
    sig=sha256(gen.g.canonical(cap["meshes"])).hexdigest()
    cap["revision"]="offline:"+sig
    cap["host_identity"]["document_epoch"]=sig
    cap["capture_state"]["instance_id"]="capt-"+sig[:16]
    raw.update(id="d27",shape="two_planar_five_face_fans")
    dest=D/"holdout_inputs"
    dest.mkdir(parents=True,exist_ok=False)
    data=gen.g.canonical(raw)
    pin=sha256(data).hexdigest()
    (dest/"d27.json").write_bytes(data)
    ndx={"d27":{"sha256":pin,"shape":raw["shape"],"open":True,"section_count":len(raw["sections"])}}
    (dest/"INDEX.json").write_bytes(gen.g.canonical(ndx))
    proof=prior_run.verify_geometry(raw)
    prior_run.runner.write(D/"FIVE_FAN_TRUTH.json",dict(input_sha=pin,**proof,**raw["topology"]))
    print(pin,stats,eq)

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=("prepare","run","check"));cli.add_argument("arm",nargs="?")
    cli.add_argument("site",type=Path,nargs="?")
    opt=cli.parse_args()
    if opt.action=="prepare":
        prepare()
    else:
        prior_run.HERE=prior_run.runner.HERE=prior_run.checks.HERE=D
        if opt.action=="run":
            prior_run.run(opt.arm,opt.site)
        else:
            prior_run.checks.cases(opt.arm)
