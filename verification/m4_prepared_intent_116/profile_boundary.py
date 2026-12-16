"""Recheck the rejected profile and unresolved grid locations from sealed current arrays."""
from collections import Counter
from fractions import Fraction as Q
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from verification.m4_prepared_intent_116.audit import (camera, exact_profile_key, need, read, source)
from verification.m4_m6_current_point_113 import profile_intervals as geom


def axis(j):
    return float(144 + 352*Q(2*j+1, 26))


def directions(mesh, views, i):
    a,b,c = mesh["world"][mesh["triangles"][i]]
    n = np.cross(b-a,c-a)
    return [float(-n @ v.direction / (np.linalg.norm(n)*np.linalg.norm(v.direction)))
            for v in views]


def line_proof(mesh, current, key):
    """Compare first depth on either side of every exact projected triangle boundary."""
    x,y = key
    stations = [[axis(x+j),axis(y)] for j in range(-2,3)]
    ends = stations[0],stations[-1]
    view = current["views"]["front"]
    clip = (.01,.9)
    f, s = (camera(mesh,current,k) for k in ("front","oblique"))
    points = []
    for pixel in stations:
        hit = f.hit(pixel)
        need(hit is not None, "missing_front_sample")
        # Derive the oblique location from this point, not from its front pixel.
        loc = np.linalg.solve(np.column_stack((s.axis,-s.direction)),hit["world"]-s.t)
        side = s.hit(s.centre + loc[:2]*[1,-1]/s.pitch)
        same = bool(side is not None and side["face"]==hit["face"] and
                    np.linalg.norm(side["world"]-hit["world"])<1e-9)
        points.append(dict(index=len(points),front_depth_mm=1000*hit["depth"],
                           also_first_oblique=same))
    try:
        geom.trace_profile(mesh,view,clip,ends,0,[])
    except ValueError as e:
        need(str(e)=="interior_occlusion", "unexpected_independent_cause_"+str(e))
    else:
        raise AssertionError("no_break")
    origins, direction = geom._rays(view,ends)
    pieces = {}
    cuts = {Q(0),Q(1)}
    for i in geom._possible(mesh, view, ends):
        corners = [geom._point(z) for z in mesh["world"][mesh["triangles"][i]]]
        item = geom._piece(corners,origins,direction,clip)
        if item is not None:
            pieces[int(i)]=item
            cuts.update(item[:2])
    bounds = sorted(cuts)
    intervals = []
    for lo,hi in zip(bounds,bounds[1:]):
        mid = (lo+hi)/2
        active = sorted((geom._depth(row,mid),k) for k,row in pieces.items() if row[0]<=mid<=row[1])
        need(active and (len(active)==1 or active[0][0]<active[1][0]), "gap_or_tie")
        i = active[0][1]
        xy = [float(Q(a)+mid*(Q(b)-Q(a))) for a,b in zip(*ends)]
        test = f.hit(xy)
        need(test and test["face"]==i, "winner_disagrees")
        intervals.append((i,lo,hi))
    jumps = []
    for (i,_,t),(j,u,_) in zip(intervals,intervals[1:]):
        need(t==u,"gap")
        dz = 1000*(geom._depth(pieces[j],t)-geom._depth(pieces[i],t))
        if dz:
            k=int(t*4)
            need(0<=k<4 and t*4!=k, "at_grid_station")
            jumps.append(dict(between_zero_based=[k,k+1],along_fraction=float(t),
                              right_minus_left_limit_mm=float(dz)))
    need(jumps, "no_visible_discontinuity")
    return dict(offline_front_stations=points, tested_pieces=len(pieces),
                atomic_intervals=len(intervals), gaps=jumps, independent="interior_occlusion")


def diagnose(root):
    base=root/"study"
    cases=read(base/"inputs/CASES.json")
    unresolved=[]
    blocked=[]
    reasons=Counter()
    for case in sorted(read(base/"DESIGNATED_LOCK.json")["records"]):
        parent=base/"designated"/case/"cold/workspace"
        receipt=read(parent/"INTENT.json")
        decision=read(parent/"m4_actual/OBSERVATION.json")
        reasons[decision.get("reason","complete")]+=1
        bad=[row for row in receipt["comparison"]["rows"] if "unknown" in row]
        occluded=decision["work"].get("profile_rejections",{}).get("profile_occlusion")
        if not bad and not occluded:
            continue
        current,mesh=source(cases[case])
        need(decision["current"]==current,"wrong_current")
        if occluded:
            need(decision["point"] is None and decision["work"]["eligible_front"]==5 and
                 read(parent/"REGION.json")["calls"]==dict(m4=2,m6=0), "unexpected_dispatch")
            blocked.append(dict(case=case,choice=receipt["choice"],
                                **line_proof(mesh,current,exact_profile_key(receipt["choice"]))))
        if bad:
            f,s = (camera(mesh,current,k) for k in ("front","oblique"))
            for row in bad:
                x,y=exact_profile_key(row["label"])
                hit=f.hit([axis(x),axis(y)])
                need(hit is not None,"missing_current_hit")
                z=directions(mesh,[f,s],hit["face"])
                need(row["unknown"]=="current/unsupported_first_layer" and min(z)<=.15,
                     "unexpected_ineligibility")
                unresolved.append(dict(case=case,choice=row["label"],front_and_oblique_cosines=z))
    return dict(reasons=dict(reasons),unsupported=unresolved,rejected=blocked,
                extra_live_calls=0,reselection=False,grants_evidence=False)


if __name__=="__main__":
    result=diagnose(Path(sys.argv[1]))
    out=Path(sys.argv[2])
    if out.exists():
        need(read(out)==result,"changed_diagnostic")
    else:
        with out.open("x",encoding="utf8",newline="\n") as f:
            json.dump(result,f,indent=2,sort_keys=True,allow_nan=False)
            f.write("\n")
    print(json.dumps(result,allow_nan=False))
