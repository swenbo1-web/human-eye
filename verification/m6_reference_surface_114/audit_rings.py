"""After locking the outputs, check the measurements from the released originals.

Uses 3D Moller-Trumbore against all triangles, exact line/mesh intersections,
and independent QR solves. Does not import the experimental product.
"""
from collections import Counter
from io import BytesIO
from pathlib import Path
import gzip
import math
import sys
import time

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent/"m4_m6_current_point_113")]
from optics import Rays
from receive_current import decode, encode, h, require, save, snapshot
from reveal_score import INDEX, OUTPUT, SEALED, locked
from verify_section import verify


def quantile90(error):
    ordered=sorted(error)
    left=(len(error)-1)*9//10
    frac=(len(error)-1)*9%10
    return (ordered[left]*(10-frac)+ordered[left+1]*frac)/10


def fit(radial, samples, value, station):
    x,y=np.asarray(radial).T
    # Reorder the columns and work with a different depth origin.
    z=np.asarray(samples)
    mean=z.mean()
    design=np.column_stack((x*y,y*y,x*x,x,y,np.ones_like(x)))
    masks=[np.ones(36,bool)]+[np.arange(36)//12!=i for i in range(3)]
    masks.extend((np.arctan2(y,x)%(2*np.pi)//(np.pi*.5))!=i for i in range(4))
    error=0.
    q90=[[],[]]
    offsets=[]
    for j,(mask,record) in enumerate(zip(masks,station["fits"],strict=True)):
        q,r=np.linalg.qr(design[mask],mode="reduced")
        beta=np.linalg.solve(r,q.T@(z[mask]-mean))
        height=mean+beta[5]
        offsets.append(value-height)
        error=max(error,abs(value-height-record["centre_delta_mm"]))
        if j:
            residuals=abs(design[~mask]@beta+mean-z[~mask])
            error=max(error,abs(record["held_max_mm"]-max(residuals)))
            q90[int(j>3)].extend(residuals)
    for k,level in zip(("ring","quadrant"),q90):
        error=max(error,abs(quantile90(level)-station["heldout_p90_mm"][k]))
    cut=.016+quantile90(q90[-1])
    sign=1 if min(offsets)>cut else -1 if max(offsets)<-cut else 0
    require(error<1e-7 and abs(cut-station["threshold_mm"])<1e-7 and
            sign==station["review_sign"],"different_fit")
    return error


def verify_case(snap, docs, output, box):
    obs,live,prof=docs["OBSERVATION"],docs["LIVE"],docs["PROFILE"]
    report=Counter()
    if obs["status"]=="unknown":
        require(not output["stations"] and prof["point"] is None,"unknown_used")
        return dict(no_selection=1)
    with np.load(BytesIO(snap["native"]),allow_pickle=False) as source:
        mesh=dict(source)
    views=obs["current"]["views"]
    rays={}
    for name,view in views.items():
        camera,=[c for c in live["binding"]["cameras"] if c["world_camera"]==view["world_camera"]]
        rays[name]=Rays(mesh,view,camera["clip"])
    front=rays["front"]
    path=verify(mesh,views["front"],obs["profile"],obs["point"]["material_slot"],[front.near,front.far])
    require(path["faces"]>0,"no_path")
    report.update(sections=1,path_faces=path["faces"],path_checks=path["competitor_endpoints"],
                  narrow_faces=len(path["missed_even_with_endpoints"]))
    widths=path["minimum_width_px"]
    for face,pixel in zip(obs["profile"]["front_path"],path["midpoint_pixels"],strict=True):
        require(front.hit(pixel)["face"]==face,"path_mismatch")
    if not output["stations"]:
        require(prof["point"] is None,"unscored_confirmed")
        return dict(report,witheld_profile=1,minimum_width_px=widths)
    peak=0.
    qdiff=0.
    points=[r["point"] for r in prof["profile"]["stations"]]
    for point,station in zip(points,output["stations"],strict=True):
        centres={}
        for name,ray in rays.items():
            centre=ray.hit(point[name]["pixel"])
            require(centre is not None and centre["face"]==point["triangle"]==station["triangle"] and
                    math.dist(centre["w"],point["barycentric"])<1.e-7,"centre")
            peak=max(peak,1000*math.dist(centre["world"],point["world_m"]))
            centres[name]=centre
            report["station_rays"]+=1
        u,v=point["pixel"]
        pitch=min(box[2]-box[0],box[3]-box[1])/13
        radius=min(3.5*pitch,.999*min(u-box[0],v-box[1],box[2]-u,box[3]-v))
        require(abs(radius-station["radius_px"])<1.e-9,"radius")
        samples=[]
        radial=[]
        for j,entry in enumerate(station["samples"]):
            ring,k=divmod(j,12)
            angle=math.radians(7.5+15*ring+30*k)
            x,y=np.array([math.cos(angle),math.sin(angle)])*(2+ring)/4
            loc=[u+x*radius,v+y*radius]
            require(math.dist(loc,entry["pixel"])<1.e-9 and entry["ring"]==ring,"angle")
            radial.append([x,y])
            target=rays["front"].hit(loc)
            side=rays["oblique"].hit(entry["oblique_pixel"])
            require(target and side and target["face"]==side["face"]==entry["triangle"] and
                    math.dist(target["w"],entry["barycentric"])<1.e-7,
                    "ring_occlusion")
            z=target["depth"]*1000*np.linalg.norm(front.direction)
            other=side["depth"]*1000*np.linalg.norm(rays["oblique"].direction)
            peak=max(peak,math.dist(target["world"],side["world"])*1000,abs(z-entry["depth_mm"]),
                     abs(other-entry["oblique_depth_mm"]))
            samples.append(z)
            report["ring_rays"]+=2
        if "fits" in station:
            value=centres["front"]["depth"]*1000*np.linalg.norm(front.direction)
            qdiff=max(qdiff,fit(radial,samples,value,station))
            report["stations_with_fit"]+=1
            report["qr_solves"]+=8
    require(peak<1.e-7,"different_first_layer")
    return dict(report,peak_mm=peak,fit_difference_mm=qdiff,minimum_width_px=widths)


def run(index,root,out):
    original=locked(index,INDEX)
    ready=locked(root/"RECEIPT.json",OUTPUT)
    locked(root/"SEALED.json",SEALED)
    started=time.perf_counter()
    out.mkdir(exist_ok=False)
    summary=Counter()
    results={}
    for tag,pins in original["cases"].items():
        row=ready["cases"][tag]
        snap,docs=snapshot(index.parent.resolve(),pins,original["box"])
        detail=row["detail"]
        file=root/detail["name"]
        require(file.resolve().parent==root.resolve(),"path")
        archived=file.read_bytes()
        require(h(archived)==detail["sha256"],"output")
        data=decode(gzip.decompress(archived))
        try:
            r=verify_case(snap,docs,data,original["box"])
        except (ValueError,KeyError,TypeError,AssertionError) as exc:
            print(tag,type(exc).__name__,str(exc),flush=True)
            results[tag]=dict(error=str(exc))
            summary["errors"]+=1
            continue
        results[tag]=r
        summary.update({k:v for k,v in r.items() if not k.endswith(("_mm","_px"))})
    summary.update(count=len(results))
    summary=dict(summary,seconds=time.perf_counter()-started,
                 peak_difference_mm=max(v.get("peak_mm",0) for v in results.values()),
                 max_qr_error_mm=max(v.get("fit_difference_mm",0) for v in results.values()))
    save(out/"CHECKS.json",encode(dict(summary=summary,rows=results,seal=SEALED)))
    print(encode(summary).decode("ascii"))


if __name__=="__main__":
    run(*[Path(f).resolve() for f in sys.argv[1:]])
