"""Independent, certified angle/position trade-off for a requested axial gain.

A numerical search may miss feasible steps. A lower statement on RMS uses
the rational outer relaxation only, never 'no solution' from that search.
"""
import math
from fractions import Fraction as F
from pathlib import Path
import sys
import time
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,hashed
import trajectory as tr
import face_progress as face
import normal_bound as nb
from stroke import evaluate,normals,angle,admissible

GRID = 32
STEP = .021
SIDES = 64


def assess_normals(job,origin,key,slack):
    """Floating values for display. Angular acceptance uses a separate integer test."""
    if not slack:
        mark = face.progress(job,origin,key)
        ok = not mark["worse"]
    else:
        need(0.<slack<=8.)
        ids = np.unique(job.patch)
        states = [tr.integer_vertices(job.xyz,evaluate(job.xyz[:,2],v),ids)[2] for v in (origin,key)]
        target = tr.integer_vertices(job.target,job.target[:,2],ids)[2]
        slack_rad = tr.PI_LOW*F(slack)/180
        ok = True
        for t in job.patch:
            a,b,c = [tr.chord_vectors(s,t) for s in (*states,target)]
            w,k = tr.bounding_cosines(a,c,slack_rad,True)
            if tr.violates(w,k,b,c):
                ok = False
                break
        mark = face.progress(job,origin,key)
    t = normals(job.goal,job.patch)
    def compare(z):
        x = job.mm.copy()
        x[:,2] = evaluate(job.xyz[:,2],z)*1000.
        return angle(normals(x,job.patch),t)
    delta = compare(key)-compare(origin)
    return dict(ok=ok,worse=mark["worse"],closer=mark["closer"],equal=mark["equal"],
                peak_increase_deg=float(delta.max(initial=0.)),mean_delta_deg=float(np.average(delta,weights=job.areas)),
                worst_face=int(job.support[np.argmax(delta)]) if mark["worse"] else None)


def test(job,origin,slack):
    t = time.perf_counter()
    if slack:
        y,meta = face.proposal(job,origin,mode="linear",k=SIDES,slack=slack)
        tries = [meta]
    else:
        y,_,tries,_ = face.repair(job,origin,'linear',SIDES)
    rejected = None
    if y is None:
        y = origin
        rejected = tries[-1]["reason"]
    check = assess_normals(job,origin,y,slack)
    interval = tr.proof(job,y)
    if not (admissible(job.statistics(y)) and interval["ok"] and check["ok"] and
            np.all(job.motion(y)>=job.motion(origin))):
        rejected = dict(reason="post_storage",orientation=check,interval=interval,stats=job.statistics(y))
        y = origin.copy()
        check = assess_normals(job,origin,y,slack)
        interval = tr.proof(job,y)
    need(check["ok"] and admissible(job.statistics(y)) and interval["ok"])
    stats = job.statistics(y)
    proposed = time.perf_counter()
    money,note = nb.prices(job,origin,y,SIDES,slack)
    bound = nb.exact(job,origin,y,money,slack)
    elapsed = time.perf_counter()
    need(bound['normal_lower_mm']<=stats["rms_mm"]+1.e-12)
    info = dict(slack_deg=slack,attempts=tries,rejection=rejected,accepted=bool(np.any(job.motion(y)>job.motion(origin))),
                key_sha=hashed(y.astype("<f4").tobytes()),stats=stats,orientation=check,interval=interval,
                money=money,source_of_prices=note,proof=bound,propose_s=proposed-t,certify_s=elapsed-proposed)
    return y,info


def bracket(job,strict,record,step=STEP):
    """Search interval for the infimum, not a promise to authorize the relaxed edit."""
    origin = job.xyz[:,2].astype('<f4')
    need(record['slack_deg']==0.)
    def verdict(row):
        p = row["proof"]
        return "sufficient" if p["proved_gain_mm"]>step else ("excluded" if p["max_gain_mm"]<=step else "undecided")

    bank = {0:dict(state=verdict(record))}
    keys = {0:strict}
    def run(i):
        if i not in bank:
            key,q = test(job,origin,i/GRID)
            bank[i] = dict(state=verdict(q),audit=q)
            keys[i]=key
        return bank[i]["state"]
    # Begin with the small tolerances. Do not use solver failure as a lower bound.
    def limits():
        low = max((i for i,q in bank.items() if q["state"]=="excluded"),default=-1)
        high = min((i for i,q in bank.items() if q["state"]=="sufficient"),default=8*GRID+1)
        need(low<high)
        return low,high
    if bank[0]["state"]!="sufficient":
        for node in (8,32,128,256):
            if run(node)=="sufficient":
                break
        for _ in range(8):
            low,high = limits()
            if high-low<=1 or high>8*GRID:
                break
            possibilities = [j for j in range(max(1,low+1),high) if j not in bank]
            if not possibilities:
                break
            run(min(possibilities,key=lambda a:(abs(a*2-low-high),a)))
    low,high = limits()
    lo = low/GRID if low>=0 else None
    hi = high/GRID if high<=8*GRID else None
    return keys.get(high),dict(lower_exclusive_deg=lo,upper_deg=hi,grid_denominator=GRID,
        strict_gain_threshold_mm=step,raw={str(i):q for i,q in sorted(bank.items())},additional_write_authority=False)
