"""Whole-frame audit from real clean registration, current and forecast images."""
from collections import Counter
from pathlib import Path
import numpy as np
from context108 import pin, exact, read, rgb, VIEW
from score108 import sha, photo


def values(record,view):
    return rgb(exact(record[view]['file']))


def projected_bounds(camera,support):
    pose=np.asarray(camera['world_camera'])
    w,h=camera['full_resolution']
    assert w==h
    pieces=[]
    for row in support['pieces']:
        xyz=np.asarray(row['xyz'])
        xy=(xyz-pose[:3,3])@pose[:3,:2]*np.array([1,-1])*(w/camera['scale'])+w/2
        pieces.append([xy.min(axis=0)-2.,xy.max(axis=0)+2.])
    return np.asarray(pieces)


def compare(view,registration,frames,spec,support,record=None):
    old=rgb(exact(registration['current']))
    human=rgb(exact(registration['historical']))
    off=values(frames["off"],view)
    on=values(frames["on"],view)
    assert np.array_equal(off,old)
    raw=photo(old,on,human)["whole"]
    counts=raw["regression_counts_rgb"]
    hashes=dict(source=sha(old),registered_reference=sha(human),candidate=sha(on))
    caller=None
    if record:
        assert record["rgb_sha256"]==hashes
        caller=record.get("regression_counts_rgb")
        if caller is not None:
            assert list(caller)==counts
    direct={}
    for mode in ("base_only","zero_bounce"):
        direct[mode]=[values(frames[mode+"_"+k],view) for k in ("off","on")]
    projected=projected_bounds(spec["views"][view],support)
    for row in raw["all_failures"]:
        x,y=row["pixel_top"]
        centre=np.array([x+.5,y+.5])
        lower,upper=projected[:,0,:],projected[:,1,:]
        distance=np.min(np.maximum(0,np.maximum(centre-upper,lower-centre)).max(axis=1))
        row["min_chebyshev_gap_from_projected_fragments_plus_two_px"]=float(distance)
        for key,(a,b) in direct.items():
            row[key]=dict(before=a[y,x].tolist(),after=b[y,x].tolist(),
                          changed=not np.array_equal(a[y,x],b[y,x]))
    return dict(rgb8_sha256=hashes,ordinary_declared_counts=caller,computed=raw)


def validate(record,material,native,packet,initial):
    observed=packet["surround_reference"]
    state=observed.get("uniform_half") or {}
    expected=state["initial_views"] if initial and state else observed["views"]
    images=native["images"]
    support=read(exact(native["native_support"]))
    evidence={view:compare(view,record[view],images,material,support,expected[view]) for view in VIEW}
    return dict(measured=evidence,union=union(evidence),min_margin_notes="Orthographic projected physical support per-face AABBs with 2px guard; not a light transport attribution")


def union(views):
    return ['RGB'[i] for i in range(3) if any(views[v]['computed']['regression_counts_rgb'][i] for v in VIEW)]
