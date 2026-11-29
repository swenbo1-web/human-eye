"""Exercise the new finite layer budget on adjacent inputs with identical full-face angular windows."""
import argparse
from pathlib import Path
from hashlib import sha256
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from channel_holdouts import HERE,IDENT,levels,solve,prev,g
WHERE=HERE/"layer_limit"
def generate():
    dest=WHERE/"holdout_inputs";dest.mkdir(parents=True,exist_ok=False)
    idx={};truth={}
    for k,n in (("w31",22),("w32",23)):
        rings=levels("long_bore",n,IDENT)
        d=g.build_case(k,"same_open_window_with_"+str(n+2)+"_layers",g.UP,rings,(0,0))
        ray,proof=solve(d,IDENT)
        assert proof["class_name"]=="whole_face"
        d["clear_direction_world"]=list(map(float,ray));truth[k]=proof
        raw=g.canonical(d);(dest/(k+".json")).write_bytes(raw)
        idx[k]=dict(sha256=sha256(raw).hexdigest(),open=True,section_count=n+2,shape=d["shape"])
    assert truth["w31"]["whole_source_slopes"]==truth["w32"]["whole_source_slopes"]
    (dest/"INDEX.json").write_bytes(g.canonical(idx))
    (WHERE/"GROUND_TRUTH.json").write_bytes(g.canonical(truth))
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("action");p.add_argument("arm",nargs="?")
    p.add_argument("site",nargs="?",type=Path);a=p.parse_args()
    if a.action=="generate":generate()
    elif a.action=="run":prev.harness(WHERE).run(a.arm,a.site)
    elif a.action=="check":prev.harness(WHERE).checks.cases(a.arm)
