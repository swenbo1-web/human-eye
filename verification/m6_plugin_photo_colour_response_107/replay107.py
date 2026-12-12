"""Reconstruct measured component evidence from registered current data and historical PNGs only."""
from pathlib import Path
import argparse
import json
import sys
from collections import Counter

import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent / "fixture"))
from context107 import ROOT, exact, read, public, rgb, pin

def view_samples(camera, position, diff):
    camera_to_world = np.array(camera["world_camera"])
    w, h = camera["full_resolution"]
    px = np.linalg.solve(camera_to_world[:3, :3], position - camera_to_world[:3, 3])
    uv = np.array([w/2, h/2]) + px[:2]*[1, -1]*w/camera["scale"]
    x, y = np.floor(uv).astype(int)
    samples = diff[y-1:y+2, x-1:x+2].reshape(-1, 3)
    u, v = uv-.5
    l, t = int(u), int(v)
    value = np.array([1-v+t, v-t]) @ diff[t:t+2, l:l+2].reshape(2, 6)
    return samples, np.array([1-u+l, u-l]) @ value.reshape(2, 3)


def material(w, h, key, faces, mesh):
    target = np.array([(key[0]+.5)/w, 1.-(key[1]+.5)/h, 1])
    hits = {}
    for f in faces:
        tri = mesh["uv"][3*f:3*f+3].astype(float)
        coeff = np.linalg.solve(np.vstack((tri.T, np.ones(3))), target)
        if min(coeff) > 1.e-7:
            point = coeff @ mesh["points"][mesh["faces"][f]]
            hits[f] = (mesh["world"] @ np.r_[point, 1])[:3]
    assert len(hits) == 1
    return next(iter(hits.items()))


def read_orig(a):
    path = exact(a["forecast"])
    among = read(path.parent / "INDEPENDENT_INPUTS.json")
    rows = [exact(item["source"]) for item in among]
    with np.load(rows[0]) as native:
        mesh = {k:native[k] for k in ("points","uv","faces","world")}
    cameras = read(rows[-1])["views"]
    lights = [rgb(old).astype(np.int16) - rgb(now) for now,old in zip(rows[1:3], rows[4:6])]
    return read(path)["value"], mesh, [(cameras[r]["camera"], light)
                                        for r, light in zip(("front","oblique"), lights)]


def reconstruct(name, info):
    rec, mesh, views = read_orig(info)
    fp = rec["footprint"]
    rows = {tuple(x["texel_top_left"]): x for x in fp["proposed"]}
    unaccepted = {tuple(x["texel_top_left"]): x["reason"] for x in fp["retained"]}
    assert not set(rows) & set(unaccepted)
    _, scope, _ = public(name)
    now = rgb(exact(scope["colour_source"]["current"]["image"]))
    domain = set(scope["writable_faces"])
    h, w = now.shape[:2]
    core, measurements, history = [], {}, []
    comp, = fp["coherent_support"]["components"]
    disp = np.asarray(comp["step_rgb"])
    weaker = np.trunc(disp / 2).astype(int)
    sr = rec["surround_reference"]
    full = sr.get("uniform_half", {}).get("initial_views",sr["views"])
    adjustment = None
    if "uniform_half" in sr:
        union = np.any([row["regression_counts_rgb"] for row in full.values()],axis=0)
        if len(fp["coherent_support"]["components"]) == 1 and union.sum()==1 and weaker[union].any() and weaker[~union].any():
            weaker[union]=0
            adjustment = "RGB"[union.argmax()]
        assert adjustment == sr["uniform_half"]["kept_channel"]
    else:
        weaker=disp.copy()
        assert not any(r["regression_pixels"] for r in full.values())
    assert np.array_equal(comp.get("effective_step_rgb",comp["step_rgb"]), weaker)
    edges=[]
    for pos, row in rows.items():
        assert set(row["native_faces"]) <= domain
        owner, point = material(w,h,pos,row["native_faces"],mesh)
        windows, diffs = zip(*(view_samples(cam, point, im) for cam,im in views))
        window = np.vstack(windows)
        small = np.min(np.abs(window), axis=0)
        step = np.where((small>=8)&(window.max(0)*window.min(0)>0),
                        (small//2)*np.sign(window.min(0)), 0)
        if not row["hops"]:
            assert step.any()
            core.append(pos)
            assert row["from_top_left"] is None
        else:
            assert not step.any()
            via = tuple(row["from_top_left"])
            assert sum(abs(a-b) for a,b in zip(pos,via)) == 1
            assert rows[via]["hops"]+1 == row["hops"] <= 2
            diff = now[pos[::-1]].astype(int) - now[via[::-1]]
            assert abs(diff @ disp) <= disp @ disp
            edges.append(float(abs(diff @ weaker)/(weaker @ weaker)))
        assert np.all((now[pos[::-1]] + weaker >= 0) & (now[pos[::-1]] + weaker < 256))
        assert np.array_equal(row.get("full_delta_rgb",row["delta_rgb"]),disp) and np.array_equal(row["delta_rgb"],weaker)
        assert (np.stack(diffs)[:,disp!=0]*disp[disp!=0]>0).all()
        measurements[pos] = dict(uv_top=pos,owner=owner,seed=step.tolist(),hops=row["hops"],
                                 residual=np.array(diffs).tolist(),s=(np.array(diffs)@disp).tolist())
    assert len(core) == comp["seed_count"]
    assert np.array_equal(disp,np.trunc(np.median([measurements[p]["seed"] for p in core],axis=0)))
    median = np.median([measurements[p]["s"] for p in core],axis=0)
    rel = np.array([m["s"] for m in measurements.values()])/median
    assert np.allclose(comp["median_projection"],median,atol=.02,rtol=0) and rel.min()>=.25
    tail=None
    if adjustment is not None:
        assert all([(np.array(m["residual"])[:,weaker!=0]*weaker[weaker!=0]>0).all() for m in measurements.values()])
        v=np.median([np.array(measurements[p]["residual"])@weaker for p in core],axis=0)
        ratio=np.array([np.asarray(m["residual"])@weaker for m in measurements.values()])/v
        lowest=ratio.min(0)
        limit=max(edges,default=0.)
        claimed=sr["uniform_half"]["direction_check"]
        assert np.allclose(lowest,claimed["minimum_projection_ratio"],rtol=0,atol=1e-4)
        assert np.allclose(v,claimed["seed_median_projection"],rtol=0,atol=.02)
        assert abs(claimed["maximum_edge_ratio"]-limit)<1.e-8 and limit<=1 and lowest.min()>=0.25
        tail=dict(kept=adjustment,minimum=lowest.tolist(),median=v.tolist(),largest=limit)
    return dict(count=len(rows),seeds=len(core),parent_links=len(edges),
                consecutive_median=median.tolist(),min_relative=rel.min(0).tolist(),
                measures=list(measurements.values()),direction=tail)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--record",action="store_true")
    args=parser.parse_args()
    data=read(ROOT/"B_LOCK.json")["outputs"]
    if (ROOT/"TEST_LOCK.json").exists():
        data["fresh"]=read(ROOT/"TEST_LOCK.json")["outputs"]["B"]
    else:
        assert not args.record
    results={}
    for name,record in data.items():
        if not record["count"]:
            results[name]=dict(proposed=0,reason=record["reason"])
            continue
        value=results[name]=reconstruct(name,record)
        print(name,value["count"],value["min_relative"],value["direction"])
    out=ROOT/"REPLAY.json"
    if args.record:
        with out.open("x",encoding="utf8") as fh:
            json.dump(results,fh,allow_nan=False,sort_keys=True)
    if out.exists():
        assert read(out)==json.loads(json.dumps(results))
        print(pin(out))


if __name__=="__main__":
    main()
