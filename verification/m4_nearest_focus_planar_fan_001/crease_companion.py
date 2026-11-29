"""Recover the four-face crease subdivisions directly from the sealed six/five-face case."""
import argparse
from collections import Counter
from fractions import Fraction as Q
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
WHERE=HERE/"crease_companion"
sys.path.insert(0,str(HERE))
from fan_holdouts import g,gen,harness,OLDER
sys.path.insert(0,str(OLDER))
from exact_surfaces import exact_union,classify

def prepare():
    seed=HERE/"holdout_inputs/k24.json"
    row=json.loads(seed.read_bytes())
    cap=row["capture"];original=cap["meshes"][2]
    vertices=original["vertices"];faces=list(original["faces"])
    degree=Counter(v for f in faces for v in f)
    centres=[j for j,n in degree.items() if n==3]
    assert len(centres)==17
    for j in centres:
        incident=[f for f in faces if j in f]
        assert len(incident)==3
        links={f[(f.index(j)+1)%3]:f[(f.index(j)+2)%3] for f in incident}
        a=min(links);b=links[a];c=links[b]
        assert links[c]==a
        faces=[f for f in faces if j not in f]+[[a,b,c]]
    used=sorted({j for f in faces for j in f});new={j:i for i,j in enumerate(used)}
    mesh=dict(original,vertices=[vertices[j] for j in used],faces=[[new[j] for j in f] for f in faces])
    certificate=exact_union(mesh,original)
    assert certificate["parents_split"]==17
    cap["meshes"][2]=mesh
    sig=sha256(g.canonical(cap["meshes"])).hexdigest()
    cap["revision"]="offline:"+sig;cap["host_identity"]["document_epoch"]=sig;cap["capture_state"]["instance_id"]="capt-"+sig[:16]
    row.update(id="u61",shape="same_split_crease_with_four_faces",topology=certificate)
    h=harness();truth=h.verify_geometry(row)
    data=g.canonical(row);inputs=WHERE/"holdout_inputs"
    inputs.mkdir(parents=True,exist_ok=False);(inputs/"u61.json").write_bytes(data)
    ndx={"u61":{"sha256":sha256(data).hexdigest(),"shape":row["shape"],"open":True,"section_count":4}}
    (inputs/"INDEX.json").write_bytes(g.canonical(ndx))
    result={"original_fixture_pin":sha256(seed.read_bytes()).hexdigest(),"reverted_planar_points":len(centres),"partition":certificate,
            "geometry":truth,"classification":classify(row)}
    h.runner.write(WHERE/"CREASE_TOPOLOGY.json",result);print(result)
if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=("prepare","run","check"));cli.add_argument("arm",nargs="?");cli.add_argument("site",nargs="?",type=Path)
    opt=cli.parse_args()
    if opt.action=="prepare":prepare()
    else:
        h=harness();h.HERE=h.runner.HERE=h.checks.HERE=WHERE
        if opt.action=="run":h.run(opt.arm,opt.site)
        else:h.checks.cases(opt.arm)
