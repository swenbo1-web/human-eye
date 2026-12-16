"""Owner-side registration for newly constructed analytic development controls only."""
from pathlib import Path
from io import BytesIO
import json
import hashlib
import sys
import time

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m4_m6_current_point_113"))
from kit_acceptance import checked, need, pin, put

ORDER=(("deeper","deeper","carrier"),("higher","higher","carrier"),
       ("front","front_deeper","front_carrier"),("rear","rear_deeper","rear_carrier"),
       ("history_front","rear_deeper","front_carrier"))
BOX=[144,144,496,496]


def store(path,output):
    put(path,output)
    return pin(path)


def internal_case(folder,key,now,past):
    folder.mkdir()
    rows={k:json.loads(checked(p)) for k,p in (("current",now),("historical",past))}
    need(rows["current"]["closed"]==rows["historical"]["closed"],"separate_builds")
    sources={k:p["current"] for k,p in rows.items()}
    f=store(folder/"PAIR.json",dict(cases={"registered":dict(sources=sources)}))
    meta=store(folder/"INPUT.json",dict(case=key,pair=f,sources=sources,
                                        files={k:p["files"] for k,p in rows.items()}))
    reg=store(folder/"REGISTRATION.json",dict(schema="m4.reference_registration.v1",case=key,input=meta,
            capture={k:p["capture"] for k,p in rows.items()},closed=rows["current"]["closed"]))
    cur=sources["current"]
    with np.load(BytesIO(checked(cur["native"])),allow_pickle=False) as data:
        xyz=data["world"]
        # Fixed material scope on the graph only. The detached triangle never receives permission.
        licensed=np.flatnonzero(np.max(np.abs(xyz[:63*57,:2]),axis=1)<=.018).tolist()
    support=dict(pair_sha256=f["sha256"], current_sha256=cur["source"]["sha256"],
                 historical_sha256=sources["historical"]["source"]["sha256"],region=BOX,licensed=licensed,
                 held=[0,62,63*56,63*57-1],radius_mm=15.,peak_mm=.6,total_mm=16.,repeat_mm=.021,
                 extent="inside_box")
    scope_key=hashlib.sha256(json.dumps(support,sort_keys=True,separators=(",",":"),
                                       allow_nan=False).encode("ascii")).hexdigest()
    intent=dict(provenance=f["sha256"],semantic_target=cur["object_name"],
                correspondence="same_index_from_owned_copy")
    return dict(registration=reg,scope=support,scope_sha256=scope_key,intent=intent)


def prepare(parent, base_index, blocker_index, deployment, binary):
    meta=json.loads(deployment.read_bytes())
    parent.mkdir(exist_ok=False)
    items={}
    for file in (base_index,blocker_index):
        doc=json.loads(file.read_bytes())
        need(not items.keys()&doc.keys(),"repeated_registration")
        items.update(doc)
    jobs={}
    for key,source,ref in ORDER:
        pair=internal_case(parent/(key+"_registration"),key,items[source],items[ref])
        plan=dict(profile=True,blender=pin(binary),current=items[source],region=BOX,reference=pair,
                  **{k:meta[k] for k in ("kit","kit_sha256","installation")})
        jobs[key]=store(parent/(key+".json"),plan)
    print(json.dumps(store(parent/"PLAN_LOCK.json",dict(plans=jobs,created=time.time_ns(),runtime=meta))))


if __name__=="__main__":
    prepare(*(Path(p).resolve() for p in sys.argv[1:]))
