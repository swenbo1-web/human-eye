"""Independent-topology replay. This runner reads the original optical inputs and no material labels."""
from hashlib import sha256
import json
from pathlib import Path
import runpy
import subprocess
import sys
from time import perf_counter_ns

DIR = Path(__file__).resolve().parent
ROOT = DIR.parent
OLD = ROOT.parent / "M4-ACTIVE-OBSERVATION-LOCAL-SURFACE-RESIDUAL-001"
PAIRED = ROOT.parent / "M4-ACTIVE-OBSERVATION-SAME-OBJECT-COUNTERPART-001"
FROZEN = DIR / "FREEZE.json"
sys.path.insert(0,str(ROOT / "execution"))
import domain
import select_visible
import stock_a

def read(path):
    return json.loads(Path(path).read_bytes())

def pin(path):
    path=Path(path)
    assert all(p.casefold()!="review_admin" for p in path.parts)
    buf=path.read_bytes()
    return {"path":str(path.resolve()),"bytes":len(buf),"sha256":sha256(buf).hexdigest()}

def write(path,doc):
    with path.open("x",encoding="utf-8",newline="\n") as fp:
        json.dump(doc,fp,ensure_ascii=False,separators=(",",":"),allow_nan=False)
        fp.write("\n")
    return pin(path)

def stock_address(scanned,body):
    pending,unused=stock_a.continuation(scanned,body)
    if pending is None and len(body["public"]) >=3:
        pending=body["public"][2]["proposal"]
    if pending is None:
        return None
    p=(pending["witnesses"]+pending["same_surface_other_views"])[0]
    return [p["yaw"],*p["pixel_rc"]]

def route(b):
    return "B" if b["reason"]=="strongest_archived_annular_depth_cue_at_qualified_current_pixel" else "A"

def validate_input(sh):
    assert pin(FROZEN)["sha256"]==sh
    spec=read(FROZEN)
    for item in spec["common_bindings"]:
        assert pin(item["path"])["sha256"]==item["sha256"]
    assert Path(spec["interpreter"]).samefile(sys.executable)
    return spec

def analyze(label,sh):
    spec=validate_input(sh)
    assert label in spec["holdout"] and not (DIR/label).exists()
    target=DIR/label
    target.mkdir()
    write(target/"ENTRY.json",{"freeze":sh,"ordinal":label,"allow_one_pass":True})
    reg=spec["holdout"][label]
    for mark in reg.values():
        assert pin(mark["path"])["sha256"]==mark["sha256"]
    previously=runpy.run_path(str(PAIRED/"execution/replay.py"))
    admin,old,unused=previously["initialize"]()
    rank,replay,sources=old["load_installed"](admin)
    sparse=old["blind_case"](label,{"blind_packages":{label:reg["package"]}},replay)
    rec=dict(sparse,case=label,rank=rank,replay=replay,stock_funcs=old,installed_products=sources,foreground_override=None)
    base=read(reg["baseline"]["path"])
    assert base["arm"]=="A" and base["case"]==label and base["passed"]
    assert base["registered_views"]==rec["body"]["registered_views"] and base["source_pins"]==rec["sources"]
    assert base["product_sources"]==sources
    world,faces,_=rec["geometry"]
    import numpy as np
    canon=np.asarray(faces,dtype="<i8")
    topology={"vertices":len(world),"triangles":len(faces),"ordered_faces_sha256":sha256(canon.tobytes()).hexdigest()}
    assert topology["ordered_faces_sha256"] not in spec["development_topology_sha256"]
    started=perf_counter_ns()
    optical=previously["scene_for"](rec)
    pool=domain.make_domain(rec,base,optical)
    shared=pool["candidates"]
    u=select_visible.uniform(shared)
    b=select_visible.rank_visible(shared,rec["depths"])
    idx={domain.address(z):z for z in shared}
    chosen={arm:sol["selected_address"] for arm,sol in [("U",u),("B",b)]}
    chosen["A"]=stock_address(rec,base)
    use=route(b)
    choices=write(target/"CHOICES.json",{"A":chosen["A"],"U":u,"B":b,"H_uses":use,"H_address":chosen[use],"topology":topology,
                      "common_budget":pool["budget"],"original_first_four":[i["key"] for i in base["public"]],
                      "original_first_two":[i["key"] for i in base["simulated_opens"]],"baseline":reg["baseline"]})
    assert chosen["B"]==b["selected_address"] and 0<=len(shared)<=736
    # Lock all four paths above. The guarded route reuses one observation, and cannot choose again after support is read.
    elapsed=perf_counter_ns()
    proof_a=stock_a.choose(rec,previously["scene_for"](rec),base)
    assert proof_a["selected_address"]==chosen["A"]
    marks={"A":write(target/"A.json",proof_a)}
    for arm in ("U","B"):
        selected=idx[tuple(chosen[arm])] if chosen[arm] else None
        op=domain.open_selected(rec,optical,pool,selected)
        assert op["open_count"]<=1
        marks[arm]=write(target/(arm+".json"),{"mode":arm,"opening":op,"choice":choices})
    result={"freeze":sh,"case":label,"topology":topology,"decisions":choices,"arms":marks,"H_uses":use,"H_evidence":marks[use],
            "domain_attempts":len(pool["attempts"]),"domain_count":len(shared),"selection_ns":elapsed-started,"total_ns":perf_counter_ns()-started,
            "complete":True,"renders":0,"model_calls":0}
    write(target/"RESULT.json",result)
    print(label,result["topology"],"completed")
if __name__=="__main__":
    analyze(sys.argv[1],sys.argv[2])
