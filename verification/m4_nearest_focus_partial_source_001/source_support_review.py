"""Audit the proposal against independently reconstructed feasible source areas and measured pixel ownership."""
from pathlib import Path
from fractions import Fraction as F
import argparse
import base64
import json
import math
import sys
import numpy as np
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE))
from subpatch_diagnostics import PRIOR,read,write,coords,pixels,boundary
from partial_holdouts import prior
from tilted_sources import WHERE
sys.path.insert(0,str(PRIOR))
from source_patch_probe import walls
from live_recheck import sha

def v(p):return tuple(map(F,p))
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def sub(a,b):return tuple(x-y for x,y in zip(a,b))
def c2(a,b):return a[0]*b[1]-a[1]*b[0]
def convex_contains(poly,p):
    ds=[c2(sub(b,a),sub(p,a)) for a,b in zip(poly,poly[1:]+poly[:1])]
    return min(ds)>=0 or max(ds)<=0

def certificate(producer,capture,who,housing,truth):
    sel=producer["stages"].get("focus_view_direction_selection",{})
    rect=sel.get("rectangular_channel") or {}
    source,=[m for m in capture["meshes"] if m["name"]==who]
    tri=[v(source["vertices"][i]) for i in source["faces"][0]]
    cert=[]
    area=F(truth["source_fraction"] if "source_fraction" in truth else truth["feasible_source_area_fraction"])
    for i,path in enumerate(rect.get("paths",[])):
        mesh=capture["meshes"][path["object_index"]]
        if mesh["name"]!=housing:continue
        feat=path.get("partial_source")
        if not feat:continue
        pair=sel["channel_throat"]["paths"][path["channel_path_index"]]
        face_ids=walls(mesh,pair["near_vertex_indices"],pair["far_vertex_indices"])
        assert face_ids==set(path["wall_source_triangle_indices"])
        t={"state":feat["state"],"constraints":feat["constraints_checked"],"vertex_visits":feat["polygon_vertex_visits"],
           "wall_faces":len(face_ids),"layers":len(path["stations"]),"original_area_fraction":str(area)}
        if feat["state"]=="positive_area_support":
            assert area==F(feat["feasible_source_area_fraction_exact"])>0
            weights=list(map(v,feat["source_support_barycentric_exact"]))
            assert all(sum(w)==1 and min(w)>=0 for w in weights)
            assert prior.twice_area([w[1:] for w in weights])==area
            if truth.get("source_patch") is not None:
                uv=list(map(v,truth["source_triangle"]))
                actual=[tuple(dot(w,column) for column in zip(*uv)) for w in weights]
                expected=list(map(v,truth["source_patch"]))
                assert all(convex_contains(actual,p) for p in expected) and all(convex_contains(expected,p) for p in actual)
            anchor=v(feat["anchor_barycentric_exact"])
            assert sum(anchor)==1 and min(anchor)>0
            world=tuple(dot(anchor,column) for column in zip(*tri))
            assert world==v(feat["anchor_world_m_exact"])
            basis=list(map(v,path["basis_world_exact"]));origin=v(path["origin_world_m"])
            assert all(dot(a,b)==0 for i,a in enumerate(basis) for b in basis[:i])
            def local(p):return tuple(dot(sub(p,origin),b)/dot(b,b) for b in basis)
            xyz=local(world);vt=[local(p) for p in tri];stations=[]
            for station in path["stations"]:
                xyzr=[local(v(mesh["vertices"][j])) for j in station["source_vertex_indices"]]
                z=F(station["depth_exact"]);range_uv=list(map(F,station["uv_bounds_exact"]))
                assert all(p[2]==z for p in xyzr)
                assert {p[:2] for p in xyzr}=={(x,y) for x in range_uv[:2] for y in range_uv[2:]}
                stations.append((z,range_uv))
            t["rays"]=[]
            for name,cand in rect["candidates"].items():
                if cand["path_index"]!=i:continue
                assert v(cand["anchor_barycentric_exact"])==anchor
                direction=v(sel["directions_world"][name])
                ds=[dot(direction,b)/dot(b,b) for b in basis]
                dx,dy=ds[0]/ds[2],ds[1]/ds[2]
                assert ds[2]>0 and (dx,dy)==v(cand["checked_camera_slopes_exact"])
                def margins(p):
                    for z,(left,right,bottom,top) in stations:
                        x,y=p[0]+(z-p[2])*dx,p[1]+(z-p[2])*dy
                        yield min(x-left,right-x,y-bottom,top-y)
                clearance=min(margins(xyz))
                assert clearance>0 and any(min(margins(p))<=0 for p in vt)
                t["rays"].append(dict(name=name,layers_crossed=len(stations),checked_margin=str(clearance),
                    fixed_grid_votes=sel["votes"].get(name)))
        elif feat["state"] in ("no_positive_source_support","zero_area_contact","no_strict_slope"):
            assert area==0
        cert.append(t)
    return dict(chosen=sel.get("chosen_candidate"),reason=sel.get("reason"),rectangular_state=rect.get("state"),
                passes=cert,probe_views=rect.get("probe_views",0),rect_proposal_ms=rect.get("proposal_ns",0)/1e6,
                rect_probe_ms=rect.get("probe_ns",0)/1e6)

def offline(arm,where):
    tilt=where==WHERE
    truth=read(where/("TRUTH.json" if tilt else "EXACT_WINDOWS.json"))
    result={}
    for key,spec in read(where/"holdout_inputs/INDEX.json").items():
        data=read(where/"holdout_inputs"/(key+".json"))
        folder=where/"holdout_runs"/arm/key
        rr=read(folder/"RESPONSE.json")["result"]
        assert read(folder/"REQUEST.json")["params"]["arguments"]==data["arguments"]
        if rr.get("isError"):
            error=json.loads(rr["content"][0]["text"])
            assert error["error"]=="Attention raster pixel work budget exceeded"
            result[key]=dict(error=error["error"],public_frames=0,
                physical_frame_files=len(list(folder.rglob("*.png"))),complete=False)
            continue
        producer=read(folder/"PRODUCER.json")
        body=json.loads(rr["content"][0]["text"])
        assert body["facts"]["focus"]==producer["facts"]["focus"]
        f=body["facts"]["focus"];dist=f["nearest_surface"]["distance_m"]
        assert math.isclose(dist,data["expected_gap_m"],rel_tol=3e-13)
        w=f["nearest_surface"]["witness"]
        assert all(w[side]["source_triangle_index"]==0 for side in ("a","b"))
        endpoints=[np.asarray([float(F(q)) for q in w[side]["point_m"]]) for side in ("a","b")]
        assert math.isclose(math.dist(*endpoints),dist,rel_tol=3e-13)
        for ep,mesh in zip(endpoints,data["capture"]["meshes"][:2]):
            a,b,c=np.asarray(mesh["vertices"])[mesh["faces"][0]]
            e=np.column_stack((b-a,c-a))
            bary=np.linalg.lstsq(e,ep-a,rcond=None)[0]
            assert np.max(np.abs(a+e@bary-ep))<2e-14 and min(*bary,1-sum(bary))>=-1e-12
        returned,=producer["frames"];image,=[base64.b64decode(c["data"],validate=True) for c in rr["content"] if c["type"]=="image"]
        assert image==Path(returned["image_path"]).read_bytes() and sha(Path(returned["image_path"]))==returned["image_sha256"]
        frs=producer["constructed_frames"];assert len(frs)==producer["work"]["raster_completed"]<=2
        raw=[]
        t,rims=coords(data)
        for fr in frs:
            mask=pixels(fr,t,rims,"Piece")
            assert mask["predicted_only"]==mask["observed_only"]==0
            edges=boundary(fr,data["capture"],"Piece")
            raw.append(dict(pixels=mask["observed"],png_sha256=fr["image_sha256"],mask=mask,boundaries=edges))
        px=f["sample"]["selected_surface_pixels"]
        result[key]={"status":body["status"],"published_pixels":px,"complete":px>=16 and body["status"]=="complete",
            "frames":raw,"distance_m":dist,"certificate":certificate(producer,data["capture"],"Piece","Shell",truth[key]),
            "published_png_sha256":returned["image_sha256"],"dispatch_ms":read(folder/"CLOCK.json")["entry_to_return_ms"]}
    return result

def live_cert():
    truth=read(PRIOR/"EXACT_RAY_WINDOWS.json")
    fixture=read(ROOT/"preflight/fixture/TRUTH.json")["cases"]
    out={}
    cap=read(ROOT/"slots/B/initial_capture.json")
    for key in ("r17","r20","r18","r19"):
        pr=read(ROOT/"slots/B/cases"/key/"PRODUCER.json");f=fixture[key]
        out[key]=certificate(pr,cap,f["target"],f["housing"],truth[key])
        assert len(out[key]["passes"])==1
    return out

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument("arm",choices=("A","B","live"));a=cli.parse_args().arm
    if a=="live":
        res=live_cert();write(HERE/"FIELD_CERTIFICATES.json",res)
        print([(k,x["chosen"]) for k,x in res.items()])
    else:
        res={"prespecified":offline(a,HERE),"tilted":offline(a,WHERE)}
        write(HERE/(a+"_HOLDOUT.json"),res)
        print([(k,v.get("published_pixels"),v.get("error"),v.get("certificate",{}).get("chosen")) for group in res.values() for k,v in group.items()])
