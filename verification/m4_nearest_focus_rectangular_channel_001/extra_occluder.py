"""Pair a visible and a hidden opaque screen against identical rectangular-channel geometry."""
import argparse
import json
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from channel_holdouts import HERE, PRIOR, prev
g=prev.g
WHERE=HERE/"additional_occluder"
def generate():
    source=PRIOR/"holdout_inputs/h13.json"
    assert sha256(source.read_bytes()).hexdigest()=="74c287b24acb91093c49d118739e712af2b6396807c354abec4e1f78e374528f"
    original=json.loads(source.read_bytes())
    frame=original["rotation"];org=original["origin"]
    def world(p):return [sum(a*b for a,b in zip(row,p))+o for row,o in zip(frame,org)]
    opening=original["sections"][0]["local_ring_xyz"]
    screen={"object_id":"D","name":"Cover","vertices":[world(p) for p in opening],
            "faces":[[0,1,2],[0,2,3]]}
    dest=WHERE/"holdout_inputs";dest.mkdir(parents=True,exist_ok=False)
    idx={}
    for k,visible in (("n81",False),("n82",True)):
        d=deepcopy(original)
        d["id"]=k;d["shape"]="same_four_meshes_cover_"+("visible" if visible else "hidden")
        cap=d["capture"];cap["meshes"].append(screen)
        sig=sha256(g.canonical(cap["meshes"])).hexdigest()
        cap["revision"]="offline:"+sig;cap["host_identity"]["document_epoch"]=sig
        cap["host_identity"]["object_instances"]["D"]="4"
        cap["capture_state"]["instance_id"]="capt-"+sig[:16]
        display=cap["display_snapshot"];del display["sha256"]
        display["objects"].append({"host_id":"D","instance_id":"4","visible_get":visible})
        display["sha256"]=sha256(g.canonical(display)).hexdigest()
        if visible:d["clear_direction_world"]=None
        assert d["arguments"]==original["arguments"]
        raw=g.canonical(d);(dest/(k+".json")).write_bytes(raw)
        idx[k]={"sha256":sha256(raw).hexdigest(),"open":not visible,
                "shape":d["shape"],"section_count":len(d["sections"])}
    (dest/"INDEX.json").write_bytes(g.canonical(idx))
    print(idx)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("step");p.add_argument("arm",nargs="?")
    p.add_argument("site",nargs="?",type=Path);a=p.parse_args()
    if a.step=="generate":generate()
    elif a.step=="run":prev.harness(WHERE).run(a.arm,a.site)
    elif a.step=="check":prev.harness(WHERE).checks.cases(a.arm)
if __name__=="__main__":main()
