"""Bind the two Blender housings and all held-back meshes to their actual source triangles."""
from fractions import Fraction as Q
from hashlib import sha256
import json
from pathlib import Path
import sys
import numpy as np

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
OLDER=ROOT.parent/"M4-NEAREST-FOCUS-COPLANAR-SECTION-001/review/admin"
sys.path.insert(0,str(OLDER))
from exact_surfaces import exact_union,read
def pin(p):return sha256(p.read_bytes()).hexdigest()

def check():
    fixture=ROOT/"preflight"/"fixture"
    truth=read(fixture/"TRUTH.json")["cases"]
    objs={o["name"]:o for o in read(fixture/"CURRENT_SOURCE.json")["objects"]}
    durable={}
    evaluated={}
    prev=ROOT.parent/"M4-NEAREST-FOCUS-PLANAR-FAN-001/review/admin"
    cases=(("u61",prev/"crease_companion/holdout_inputs/u61.json","a829a69d65c0d6fcbfa2a7705bf3f172d88e226611e5bd5df5bc60bef0e4b26a"),
           ("k24",prev/"holdout_inputs/k24.json","07a89a30327418e7498c81fd235c0a011b8a8fa40cea630c376baaf58e692426"))
    for key,pre,expected in cases:
        src=fixture/"sealed_holdout"/(key+".json")
        assert src.read_bytes()==pre.read_bytes() and pin(src)==expected
        raw=read(src)
        shell=raw["capture"]["meshes"][2]
        obj=objs[truth[key]["housing"]]
        n=obj["native"];e=obj["evaluated"]
        assert n==e and n["triangles"]==shell["faces"]
        saved=np.asarray(shell["vertices"])
        live=np.asarray(e["vertices_local_m"])
        assert np.array_equal(saved.astype(np.float32).astype(float),live)
        evaluated[key]={"vertices":live.tolist(),"faces":e["triangles"]}
        durable[key]={"shape":pin(src),"native_evaluated_same":True,"same_as_saved_before_float32":np.array_equal(saved,live),
                      "source_triangles":len(shell["faces"]),"max_local_float32_delta_m":float(np.max(np.abs(saved-live)))}
    proof=exact_union(evaluated["u61"],evaluated["k24"])
    idx=HERE/"holdout_inputs/INDEX.json"
    twin=ROOT/"review"/"independent_reconstruction"
    assert pin(idx)=="c6ba397576ed8581c3cd650f4fa2cd5ce30388bc72c48df5b22f85f3f00d6da4"
    assert idx.read_bytes()==(twin/idx.name).read_bytes()
    for k,v in read(idx).items():
        path=idx.with_name(k+".json")
        assert pin(path)==v["sha256"] and path.read_bytes()==(twin/path.name).read_bytes()
    record={"frozen_plan_sha256":pin(ROOT/"preflight/ADMIN_PLAN.md"),"dispatch":pin(ROOT/"preflight/DISPATCH.json"),
            "two_independent_rebuilds_sha256":pin(idx),"generated_mesh_entries":len(read(idx)),
            "fixture_ids":durable,"evaluated_k24_exact_partition_of_evaluated_u61":proof}
    (HERE/"INPUT_CUSTODY.json").write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8")
    print(proof)
if __name__=="__main__":check()
