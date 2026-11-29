"""Two bounded replay diagnostics, separate from the frozen comparison and its counts."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
import numpy as np

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
RUNS=ROOT.parent
sys.path.insert(0,str(HERE))
import blind_replay as harness
from INDEPENDENT_GEOMETRY import representation, dump
def read(p):return json.loads(p.read_bytes())
def canonical(d):return json.dumps(d,ensure_ascii=False,separators=(",",":"),sort_keys=True,allow_nan=False).encode()
def prepare(dest):
    original=read(HERE/"holdout_inputs/o1.json")
    variant=read(HERE/"holdout_inputs/o4.json")
    single=deepcopy(original)
    shell=single["capture"]["meshes"][2]
    old=shell["vertices"]
    new=variant["capture"]["meshes"][2]["vertices"]
    lookup={tuple(v):i for i,v in enumerate(new)}
    assert len(lookup)==len(old)==len(new)
    shell["faces"]=[[lookup[tuple(old[i])] for i in f] for f in shell["faces"]]
    shell["vertices"]=new
    assert [[old[i] for i in f] for f in original["capture"]["meshes"][2]["faces"]]==[[new[i] for i in f] for f in shell["faces"]]
    single["id"]="vertex_only"
    cap=single["capture"]
    sig=sha256(canonical(cap["meshes"])).hexdigest()
    cap["revision"]="offline:"+sig
    cap["host_identity"]["document_epoch"]=sig
    cap["capture_state"]["instance_id"]="capt-"+sig[:16]
    assert representation(single)==representation(original)==representation(variant)
    parent=RUNS/"M4-NEAREST-FOCUS-CHANNEL-THROAT-001/review/admin/diagnostic"
    old7=(parent/"holdout_inputs/j7.json").read_bytes()
    assert sha256(old7).hexdigest()=="68f5e47fee3a77e08e5d9f6ddd191df984a1e5f8c63ee5b145eb20b55a786c6b"
    dest.mkdir(parents=True,exist_ok=False)
    pairs={"vertex_only":canonical(single),"j7":old7}
    index={}
    for n,body in pairs.items():
        (dest/(n+".json")).write_bytes(body)
        index[n]={"open":True,"sha256":sha256(body).hexdigest(),"shape":json.loads(body)["shape"]}
    (dest/"INDEX.json").write_bytes(canonical(index))
    return parent

def details(case_root,data):
    product=read(case_root/"PRODUCER.json")
    stage=product["stages"]["focus_view_direction_selection"]
    f,=product["frames"]
    shell=data["capture"]["meshes"][2]
    paths=stage.get("channel_throat",{}).get("paths",[])
    near_edges=[[shell["vertices"][i] for i in t["near_vertex_indices"][:2]] for t in paths if t.get("object_index")==2 and "near_vertex_indices" in t]
    return {"direction":f["pose"]["target_to_eye_unit"],"pixels":product["facts"]["focus"]["sample"]["selected_surface_pixels"],
            "status":product["status"],"selected":stage.get("chosen_candidate"),"first_edge_of_reported_near_rim":near_edges,
            "path_states":[v.get("state") for v in paths],"throat_state":stage.get("channel_throat",{}).get("state"),
            "side_stage":stage.get("side_channel",{}).get("state"),
            "sparse_views":product["work"].get("focus_view_probe_views",0),"real_frames":len(product["constructed_frames"]),
            "image_sha256":f["image_sha256"]}

def run():
    work=HERE/"additional_storage_controls"
    past=prepare(work/"holdout_inputs")
    old=harness.old
    old.HERE=old.runner.HERE=old.checks.HERE=work
    old.run("B",ROOT/"install/candidate-site")
    old.checks.cases("B")
    vertex=details(work/"holdout_runs/B/vertex_only",read(work/"holdout_inputs/vertex_only.json"))
    cases={k:details(HERE/"holdout_runs/B"/k,read(HERE/"holdout_inputs"/(k+".json"))) for k in ("o1","o4")}
    cases["vertex_only"]=vertex
    old7=read(work/"holdout_inputs/j7.json")
    seven=details(work/"holdout_runs/B/j7",old7)
    # Read the archived forced-camera original and bind its reference pixel to the actual j7 triangles again.
    caldir=past/"holdout_runs/CAL/j7"
    archive=read(caldir/"CALIBRATION.json")
    sample=archive["sample"]["sampled_pixel"]
    rc=[sample["row"],sample["column"]]
    img=old.checks.verify_frame(caldir,old7["capture"],archive["frame"],"Piece",0,rc)
    assert img["selected_pixels"]==40958 and len(old.check_section_hits(old7,archive["frame"],rc)["ordered_from_target_outwards"])==3
    previous=read(past/"LIMIT_GEOMETRY.json")
    result={"scope":"two separate post-inspection diagnostics, no new Blender or product changes","new_public_replay_calls":2,
            "new_software_rasters":vertex["real_frames"]+seven["real_frames"],"vertex_reindex_only":cases,
            "historical_j7":{"installed_B":seven,"old_guided_frame_rechecked":img,"subdivision":previous,
                            "same_earlier_camera_recheck":read(past/"REFERENCE_MASKS.json")}}
    dump(HERE/"STORAGE_DIAGNOSTIC.json",result)
    print(cases,seven,img["selected_pixels"])
if __name__=="__main__":
    run()
