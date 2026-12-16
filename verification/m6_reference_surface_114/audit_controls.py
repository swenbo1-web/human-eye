"""Close the four additional current-only development controls independently."""
from io import BytesIO
import json
import math
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from audit_live import inspect_all
from check_acceptance import (as_bytes, check_seal, digest, fetch, MEASURE, no_authority,
                              Rays, read, require, unpack, verify_host)
from optics import grid_and_scores
from verify_section import verify


def verify_controls(root, work, plan, before, installation, wire, *, profile, directed=False):
    require(profile, "expected_five")
    path=work/"m4_actual"
    pins=read(path/"OWNER_STDOUT.json")
    require(fetch(pins["seal"])==(path/"SEAL.json").read_bytes() and
            all(pins[k]==unpack(pins["seal"])[k] for k in ("status","observation","live")),
            "wrong_receipt")
    box=plan["spec"]["current_reference"]["region_xyxy_px"]
    obs, live=check_seal(path,plan["owner"],box)
    binding=live["binding"]
    require(live["source"]==plan["current"] and live["host_port"]==read(root/"READY.json")["port"]
            and binding["mesh_instance"]==before["mesh"]
            and list(binding["identity"]["object_instances"].values())==[str(before["obj"])],
            "scene")
    verify_host(root,plan,binding,wire,expected=15)
    src=obs["current"]
    with np.load(BytesIO(fetch(src["native"])),allow_pickle=False) as data:
        arrays=dict(data)
    for name, values in arrays.items():
        require(binding["arrays"][name]==dict(shape=list(values.shape),dtype=values.dtype.str,
                                              sha256=digest(values.tobytes())),"wrong_array")
    cams = binding["cameras"]
    rays={}
    for k,v in src["views"].items():
        cam,=[c for c in cams if c["world_camera"]==v["world_camera"] and c["scale"]==v["scale"]]
        rays[k]=Rays(arrays,v,cam["clip"])
    front = rays["front"]
    curve=obs["profile"]
    count=obs["work"]["checked_profiles"]
    if directed:
        from fractions import Fraction
        reg=unpack(obs["registration"])
        require(reg["schema"]=="m4.current_registration.v2"
                and reg["focus_policy"]==obs["work"]["policy"]=="horizontal_center"
                and obs["work"]["front_probes"]==obs["work"]["eligible_front"]==5
                and obs["work"]["ranked_profiles"]==count==1 and curve["image_axis"]=="x","policy")
        x0,y0,x1,y1=box
        seq=[front.hit([float(Fraction(x0+x1,2)+k*Fraction(x1-x0,13)),(y0+y1)/2])
             for k in range(-2,3)]
        require(all(h and int(arrays["material_slots"][h["face"]]) in src["skin_material_slots"]
                    for h in seq),"centre_first_layer")
        distances=[]
        for k in (1,2):
            a,b=seq[2-k]["depth"],seq[2+k]["depth"]
            width=2*k*(x1-x0)*front.pitch/13
            distances.append(((a+b)*.5-seq[2]["depth"])*width/math.hypot(width,b-a))
    else:
        hits,scores=grid_and_scores(front,arrays,box,src["skin_material_slots"])
        key,distances,seq=scores[count-1]
        require(1<=count<=12 and len(hits)==obs["work"]["eligible_front"]
                and len(scores)==obs["work"]["ranked_profiles"] and obs["work"]["front_probes"]==169
                and key[-1]=="xy".index(curve["image_axis"]),"rank")
    require(np.allclose(np.asarray(distances)*1000,curve["chord_departures_mm"],atol=1.e-8,rtol=0),
            "distances")
    chain=curve["front_path"]
    audit=verify(arrays,src["views"]["front"],curve,obs["point"]["material_slot"],[front.near,front.far])
    # Keep all prior uniform samples. Also fire one real ray inside each exact interval.
    seen=[]
    for px in np.linspace(seq[0]["pixel"],seq[-1]["pixel"],513):
        q=front.hit(px)
        require(q and q["face"] in chain,"sample_disagrees")
        if not seen or q["face"]!=seen[-1]:
            seen.append(q["face"])
    missing=audit["missed_even_with_endpoints"]
    require(seen==[i for i in chain if i not in missing],"sample_coverage")
    faces=[front.hit(px)["face"] for px in audit.pop("midpoint_pixels")]
    require(faces==chain,"exact_section")
    receipt=read(work/"PROFILE.json")
    no_authority(receipt)
    rows=receipt["profile"]["stations"]
    require(receipt["status"]=="confirmed_current_point" and
            receipt["binding_sha256"]==digest(as_bytes(binding))==live["binding_sha256"] and
            receipt["point"]==rows[2]["point"] and
            receipt["historical_correspondence"]==receipt["repair_direction"]=="unknown","receipt")
    err=[]
    for index,(s,row,request_id) in enumerate(zip(seq,rows,(5,7,3,9,11),strict=True)):
        p=row["point"]
        issue=wire[request_id]
        measure=wire[request_id+1]
        args=dict(op=MEASURE,session_id=plan["spec"]["session_id"])
        stamp=json.loads(issue[1]["content"][0]["text"])
        for (req,reply),params in ((issue,args),(measure,dict(args,photo_ref=stamp["photo_ref"],pixel=p["pixel"]))):
            body=json.loads(reply["content"][0]["text"])
            no_authority(body)
            require(req["method"]=="tools/call" and req["params"]==
                    {"name":"human_eye_local_refine","arguments":params}
                    and body["binding_sha256"]==live["binding_sha256"],"call")
        i=s["face"]
        require(s["pixel"]==p["pixel"]==curve["stations"][index]["pixel"]
                and i==p["triangle"]==curve["stations"][index]["triangle"]
                and all(v==body[k] for k,v in p.items())
                and p["ordered_vertices"]==arrays["triangles"][i].tolist()
                and p["loop_indices"]==arrays["triangle_loops"][i].tolist()
                and p["material_slot"]==arrays["material_slots"][i] and p["polygon"]==arrays["polygons"][i]
                and row["origin"]==("primary" if index==2 else "front_station"),"wrong_station")
        for view,ray in rays.items():
            hit=ray.hit(p[view]["pixel"])
            require(hit and hit["face"]==i and math.dist(hit["w"],p["barycentric"])<1.e-7,"first_layer")
            err.extend((math.dist(hit["world"],p["world_m"])*1000,p[view]["native_hit_error_mm"]))
            if index==2:
                require(obs["point"]["triangle"]==i and obs["point"]["pixel"]==p["pixel"],"m4_point")
                err.append(math.dist(obs["point"]["world_m"],hit["world"])*1000)
    require(max(err)<=.008,"error")
    return dict(m4_calls=2,m6_calls=10,host_calls=15,first_layers=10,peak_mm=max(err),proof=audit,
                uniform_faces=len(seen),face_ids=faces,grid_front=obs["work"]["front_probes"],writes=0)


if __name__=="__main__":
    results=inspect_all(Path(sys.argv[1]).resolve(),verifier=verify_controls)
    with Path(sys.argv[2]).open("x",encoding="ascii") as out:
        json.dump(results,out,allow_nan=False,indent=2)
    print(json.dumps({k:[r["uniform_faces"],r["proof"]["faces"],r["peak_mm"]] for k,r in results.items()}))
