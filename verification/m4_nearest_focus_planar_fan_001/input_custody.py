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
    cases=(("c21",OLDER/"holdout_inputs/c21.json","76121e7d016d876fe16332555d43d4477a334b040c39c4c8cef669381c809531"),
           ("d27",OLDER/"five_fan_diagnostic/holdout_inputs/d27.json","6a0139596e2be1d0f83efb8993d1abbfcd780210b112c69d53e9d16ca8903429"))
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
    proof=exact_union(evaluated["c21"],evaluated["d27"])
    idx=HERE/"holdout_inputs/INDEX.json"
    twin=ROOT/"review"/"independent_reconstruction"
    assert pin(idx)=="659a0634ba373ecdae648f2c87ebce15d9eb6433c01292f288ca7fddfe601085"
    assert idx.read_bytes()==(twin/idx.name).read_bytes()
    for k,v in read(idx).items():
        path=idx.with_name(k+".json")
        assert pin(path)==v["sha256"] and path.read_bytes()==(twin/path.name).read_bytes()
    record={"frozen_plan_sha256":pin(ROOT/"preflight/ADMIN_PLAN.md"),"dispatch":pin(ROOT/"preflight/DISPATCH.json"),
            "two_independent_rebuilds_sha256":pin(idx),"generated_mesh_entries":len(read(idx)),
            "fixture_ids":durable,"evaluated_d27_exact_partition_of_evaluated_c21":proof}
    (HERE/"INPUT_CUSTODY.json").write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8")
    print(proof)
if __name__=="__main__":check()
