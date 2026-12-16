"""Check current and historical front blockers, equal limits, and angular regressions."""
from io import BytesIO
import json
from pathlib import Path
import sys
import time

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent/"m4_m6_current_point_113")]
from matched_budget import matched
from optics import Rays
from verify_scope import angles, close, face_data, geom, metric, project, read, trace, visible

check=geom.check


def native(pin):
    with np.load(BytesIO(geom.read(pin)),allow_pickle=False) as data:
        return dict(data)


def run(parent,dest):
    start=time.perf_counter()
    dest.mkdir(exist_ok=False)
    jobs=read(parent/"PLAN_LOCK.json")["plans"]
    review={}
    # Cache only exact mathematical worlds with identical ordered faces and cameras.
    cache={}
    def exact(xyz,tri,cams,ids):
        from hashlib import sha256
        key=sha256(xyz.tobytes()+tri.tobytes()+
                   json.dumps([cams,ids],sort_keys=True).encode()).hexdigest()
        if key not in cache:
            cache[key]=visible(xyz,tri,cams,ids)
        return dict(key=key,**cache[key])
    anchor=None
    for label,pin in jobs.items():
        spec=geom.doc(pin)
        cfg=spec["reference"]
        meta=geom.doc(cfg["registration"])
        reg=geom.doc(meta["input"])
        src=reg["sources"]
        reg_c=geom.doc(meta["capture"]["current"])
        reg_h=geom.doc(meta["capture"]["historical"])
        check(reg_c["cameras"]==reg_h["cameras"],"cross_camera")
        cams=reg_c["cameras"]
        w=parent/label/"workspace"
        receipt=read(w/"STUDY.json")
        notes=receipt["report"]
        candidate=receipt["candidate"]
        profile=read(w/"PROFILE.json")
        local=read(w/"CONTEXT.json")
        points=[v["point"] for v in profile["profile"]["stations"]]
        blocked=label in ("front","history_front")
        check((candidate is None)==blocked and receipt["writes"]==0 and
              not receipt["trial_authorized"] and not receipt["geometry_edit_authorized"],"selection")
        if blocked:
            check(receipt["reason"]=="front_occluded","wrong_stop")
        if label=="deeper":
            anchor=(points,local["stations"],candidate)
        if label not in ("deeper","higher"):
            check(points==anchor[0] and local["stations"]==anchor[1],"sample_change")
            if not blocked:
                check(candidate==anchor[2],"behind_effect")
        cameras={k:next(c for c in cams if c["world_camera"]==view["world_camera"])
                 for k,view in src["current"]["views"].items()}
        meshes={k:native(v["native"]) for k,v in src.items()}
        base,ref=(meshes[k]["world"] for k in ("current","historical"))
        tri=meshes["current"]["triangles"]
        check(np.array_equal(tri,meshes["historical"]["triangles"]),"connectivity")
        direction=-1 if label=="higher" else 1
        check(local["stations"][2]["review_sign"]==direction,"centre_sign")
        scope=cfg["scope"]
        ids,affected,edges=trace(tri,base,ref,scope,receipt,direction=direction)
        box=project(base,tri,src["current"]["views"]["front"],scope,affected,ids)
        check(box["outside_mm2"]==0 and not box["outside_vertices"],"outside_region")
        blockers={}
        for name,mesh in meshes.items():
            view=src[name]["views"]["front"]
            face=Rays(mesh,view,cameras["front"]["clip"])
            world_pixel=np.array([.00583,.00334])/face.pitch+face.centre
            seen=face.hit(world_pixel)
            front_piece=name=="current" and label=="front" or name=="historical" and blocked
            check(seen is not None and (seen["face"]==len(tri)-1)==front_piece,"blocker")
            # Isolated additional triangle is strictly over an affected graph face.
            graph=Rays(dict(mesh,triangles=tri[:2*62*56]),view,cameras["front"]["clip"])
            underneath=graph.hit(world_pixel)
            check(underneath and underneath["face"] in affected,"outside_footprint")
            at=[face.hit(p["pixel"])["face"] for p in points]
            check(at==[p["triangle"] for p in points],"front_station_hidden")
            blockers[name]=dict(first=seen["face"],graph=underneath["face"],all_front_stations_clear=True,
                                gap_mm=1000*(underneath["depth"]-seen["depth"]),depth_mm=1000*seen["depth"])
        scope_info=dict(probes=blockers,affected=len(affected),vertices=len(ids),boundary=len(notes["fixed_boundary"]),
                        review=local["stations"][2]["review_sign"],decision=receipt["status"],
                        station_reasons=[s["reason"] for s in notes["stations"]],history_after_current=(
                            "current" in notes.get("proof",{})),reason=receipt.get("reason"))
        review[label]=scope_info
        if candidate:
            total,peak=candidate["total_mm"],candidate["peak_mm"]
            k=candidate["fraction"]
            active=ref[ids,2]-base[ids,2]
            shot=min(1.,scope["peak_mm"]/max(abs(active)*1000),scope["total_mm"]/sum(abs(active)*1000))
            check(np.floor(shot*64)/64==k,"level")
            close(sum(abs(active))*1000*k,total)
            close(max(abs(active))*1000*k,peak)
            scope_info["current_visibility"]=exact(base,tri,cams,affected)
            scope_info["historical_visibility"]=exact(ref,tri,cams,affected)
            scope_info["before"]=metric(ref,base,tri,affected)
            close(scope_info["before"]["rms_mm"],notes["before_rms_mm"])
            versions=matched(base,ref,tri,affected,ids,total,peak)
            if label=="rear":
                versions={"continuous":versions["continuous"]}
            runs=scope_info["equal_limits"]={}
            n0=face_data(base,tri)[0]
            start_angles=angles(base,tri,edges)
            for key,(trial,solver) in versions.items():
                move=np.linalg.norm(trial-base,axis=1)*1000
                close(sum(move),total)
                check(max(move)<=peak+1.e-9 and set(np.flatnonzero(move))<=set(ids),"allowance")
                check(np.all((trial-ref)*(base-ref)>=-1.e-18) and
                      np.all((trial-base)*(ref-base)>=-1.e-18),"overshoot")
                n=face_data(trial,tri)[0]
                bend=max(angles(trial,tri,edges)-start_angles)
                turn=bool(np.any(np.sum(n[affected]*n0[affected],1)<=0))
                score=metric(ref,trial,tri,affected)
                if key=="continuous":
                    close(bend,candidate["max_added_bend_deg"])
                    close(score["rms_mm"],candidate["after_rms_mm"])
                proof=exact(trial,tri,cams,affected)
                runs[key]=dict(optimization=solver,count=int((move>0).sum()),total_mm=sum(move),
                               peak_mm=max(move),bend_deg=bend,reversed=turn,score=score,visibility=proof,
                               within_angle_limit=bool(bend<=8 and not turn))
        with (dest/(label+".json")).open("x",encoding="ascii") as stream:
            json.dump(scope_info,stream,indent=2,allow_nan=False)
        print(label,receipt["status"],flush=True)
    final=dict(unique_visibility_checks=len(cache),seconds=time.perf_counter()-start,rows=review,writes=0)
    with (dest/"REVIEW.json").open("x",encoding="ascii") as stream:
        json.dump(final,stream,indent=2,allow_nan=False)
    print(json.dumps({k:v["decision"] for k,v in review.items()}))


if __name__=="__main__":
    run(*[Path(a) for a in sys.argv[1:]])
