"""Disentangle a translated v71 group from the presence of other objects in the first montage."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import argparse
import json
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from channel_holdouts import HERE,ROOT,PRIOR,prev,g
def canonical_hash(x):return sha256(g.canonical(x)).hexdigest()
def read(p):return json.loads(p.read_bytes())
def update(cap):
    sig=canonical_hash(cap["meshes"])
    cap["revision"]="offline:"+sig
    cap["host_identity"]["document_epoch"]=sig
    cap["capture_state"]["instance_id"]="capt-"+sig[:16]

def run(arm,site):
    site=site.resolve(strict=True);sys.path.insert(0,str(site))
    import human_eye_plugin.observation_focus as installed
    assert Path(installed.__file__).resolve().is_relative_to(site)
    h=prev.harness(HERE)
    original=read(PRIOR/"critical_section/holdout_inputs/v71.json")
    montage=ROOT/"preflight/synthetic_montage_A"
    captured=read(montage/"CAPTURE.json")
    request=next(q["arguments"] for q in read(montage/"REQUESTS.json") if q["label"]=="v71")
    name=request["query"]["objects"][0]["name"]
    named={m["name"]:m for m in captured["meshes"]}
    native=next(o for o in read(montage/"SOURCE_MODEL.json")["objects"] if o["name"]==name)
    translation=[r[-1] for r in native["matrix_world"][:3]]
    shifted=deepcopy(original)
    shifted["origin"]=[v+t for v,t in zip(shifted["origin"],translation)]
    for m in shifted["capture"]["meshes"]:
        m["vertices"]=[[v+t for v,t in zip(p,translation)] for p in m["vertices"]]
        actual=named[m["name"]+" v71"]
        assert actual["faces"]==m["faces"] and actual["vertices"]==m["vertices"]
    update(shifted["capture"])
    full=dict(shifted,capture=captured,arguments=request)
    samples=[("original",original,"Piece"),("translated",shifted,"Piece"),("montage",full,name)]
    out={}
    for k,d,n in samples:
        dst=HERE/"v71_placement"/arm/k;dst.mkdir(parents=True,exist_ok=False)
        h.runner.service_run(dict(d,id=k),dst)
        prod=read(dst/"PRODUCER.json");stage=prod["stages"]["focus_view_direction_selection"]
        published=prod["frames"][0]
        facts=prod["facts"]["focus"];anchor=facts["sample"].get("sampled_pixel")
        rc=[anchor["row"],anchor["column"]] if anchor else None
        checked=h.checks.verify_frame(dst,d["capture"],published,n,0,rc)
        ray=h.check_section_hits(d,published,rc) if rc else None
        frames=prod["constructed_frames"]
        assert len(frames)==prod["work"]["raster_attempts"]==2
        out[k]=dict(checked=checked,ray=ray,view=stage["chosen_candidate"],new_frames=len(frames),
            target_position_delta=translation if k!="original" else [0,0,0],scene_objects=len(d["capture"]["meshes"]),
            selection_ms=stage["elapsed_ns"]/1e6,origin_mesh_sha256=canonical_hash(d["capture"]["meshes"]))
    h.runner.write(HERE/("V71_PLACEMENT_"+arm+".json"),out)
    print(arm,[(k,v["view"],v["checked"]["selected_pixels"]) for k,v in out.items()])
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("arm");p.add_argument("site",type=Path)
    args=p.parse_args();run(args.arm,args.site)
