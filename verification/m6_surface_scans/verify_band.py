"""Verify the two adjacent band thresholds on all 32 existing pairs.

No LP, graphics process or previous owner's filesystem is needed. Recompute
the ordering from the original coordinates. Check the final witness for each
side of the boundary. Optional --all also rechecks all intermediate records.
"""
from pathlib import Path
import sys
from statistics import median
from fractions import Fraction as F
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,save,ensure_isolated
from trajectory import dot
import surface_error as se
import certified_band as cb
import band_finish as ext
import uncertainty_run as study
import trace_check
import line_space
import curved_budget as cv
import verify_uncertainty as vu
import proof_io as io
import contact

SLOPES='a6a32d07e020b44192d750b26ddb8ba9932ae988717b3c8f9934a4d41f00a4e3'
FINISH='6b16889bfac11c5c1ed4b39760b9c5c09c0d9cb1df74c87259d23f877210106e'


def reference(j,d):
    """Independent projected first contact, including the unscored outer ring."""
    intervals={}
    for tri in j.tri.tolist():
        a,b,c=sorted(F(float(j.xyz[i,1]))*1000 for i in tri)
        h=min(map(abs,(a,c))) if a*c>0 else F(0)
        for i in tri:
            intervals[i]=min(h,intervals.get(i,h))
    scope=set(j.patch.ravel().tolist())
    grouped={}
    for i in sorted(scope):
        grouped.setdefault(intervals[i],[]).append(i)
    exact=sorted(grouped)
    heights,bands=cb.order(j)
    need(list(map(F,heights))==exact and bands==[grouped[h]for h in exact])
    need(d['levels']==len(heights) and d['total']==len(scope))
    seen=d["stations"]["readings"]
    need(len(seen)==5)
    for order,p in enumerate(seen):
        w=p['weights']
        tri=j.tri[p['face']].tolist()
        need(0<=p['face']<len(j.tri)and len(w)==3 and min(w)>=0 and abs(sum(w)-1)<1.e-12)
        x=np.array(w)@j.mm[tri]
        need(abs(x[1])<1.e-10 and np.max(abs(x-p['xyz_mm']))<1.e-10)
        need(abs(p['pixel'][0]-320-(order-2)*352/13)<1.e-10 and p['pixel'][1]==320)
        need(all(intervals[i]==0 for i in tri))
    return heights,bands


def tie_proofs(m):
    """Check the parallel direction and propagation claims by direct identities."""
    joined={int(f)for row in m.joins for f in row}
    roots={i:i for i in m.base}
    def update(tri):
        old={roots[i]for i in tri}
        for i,g in roots.items():
            if g in old:
                roots[i]=min(old)
    for f,value in m.parallel.items():
        if f in joined:
            continue
        tri,n,table=m.rows[f]
        if type(m)is line_space.Trace:
            need(all(type(k)is int and 0<=k<len(table)and w>0 for k,w in value))
            need(all(sum(w*(table[k][0][d]-n[d]) for k,w in value)==0 for d in range(3)))
        else:
            w,c=map(F,value)
            need(0<=w<=1)
            for i in tri:
                e=c+m.base[i][2]-((1-w)*m.nominal[0][i]+w*m.nominal[1][i])
                need(abs(e)<=m.pulses[i])
        update(tri)
    for batch in m.joins:
        for key,(index,*codes)in batch.items():
            tri,n,table=m.rows[int(key)]
            other=[i for i in tri if i!=index]
            need(len(other)==2 and roots[other[0]]==roots[other[1]])
            frame={p:m.base[p] for p in tri}
            x,y,z=frame[index]
            frame[index]=(x,y,z+m.jobs[0].sign)
            z=io.chart_normal(frame,tri)
            slopes=[]
            for k in codes:
                t=table[k][0]
                need(dot(n,t)>0)
                slopes.append(dot(z,t)*dot(n,n)-dot(n,t)*dot(z,n))
            need(min(slopes)<=0<=max(slopes))
        for f in batch:
            update(m.rows[int(f)][0])


def disprove(m,note):
    tie_proofs(m)
    adjusted=cb.dual(m,note['price'])
    need(adjusted==note['upper'] and adjusted['upper_mm']<=.021)
    return adjusted['upper_mm']


def result_key(m,record,final):
    key=io.key(m.jobs[0].xyz,record['key'])
    need(record['status']=='constructed')
    if final:
        need(record['actual_visibility']['ok'] and m.check(key)==record['guard'])
        need(record['guard']['monotone']and record['guard']['feasible_normals'])
        side=record['side']
        check=cv.Curved(m,side).verify_energy(key,record['curvature']['support'])
        need(check==record['curvature']['proof'] and check['verified'])
        second=se.Budget(m,1-side).verify_energy(key,record['second']['support'])
        need(second==record['second']['proof'] and second['verified'])
    else:
        need(record['visibility']['ok']and vu.evidence(m,key,record['proof']))
    measured=vu.measure(key,m.jobs,record['nominal'])
    return key,measured


def solve(jobs,levels,bands,d,final):
    i=d['index']
    known=cb.cumulative(bands,i)
    need(d["half_mm"]==levels[i] and d['count']==len(known))
    m=cb.Band(jobs,known)
    if final:
        shifted,info=ext.shifted(jobs,known,d['side'],d['field'])
        need(info==d['perturbation'])
    if d["status"]=='excluded':
        return dict(upper_mm=disprove(shifted if final else m,d),available=len(known))
    key,meas=result_key(m,d,final)
    return dict(action=meas,available=len(known),key=d['key']['sha256'])


def slope_proof(jobs,center,extra):
    """A global height discrepancy vanishes on Y=0, leaving a shared slope."""
    a=jobs[0]
    m=line_space.Trace(jobs)
    groups=line_space.components(a)
    for t in a.tri.tolist():
        ys={i:F(float(a.xyz[i,1]))*1000 for i in t}
        if min(ys.values())<0<max(ys.values()):
            values=[(groups[i][0],groups[i][1]/ys[i]) for i in t if ys[i]]
            need(len(set(values))==1)
        for i,v in ys.items():
            if not v:
                need(groups[i][1]==0)
    for rep in set(i for i,w in groups.values()):
        values=[(i,w)for i,(g,w)in groups.items()if g==rep]
        if values and any(w for i,w in values):
            need(max(abs(w)for i,w in values)==1)
    five=trace_check.corners(jobs,center)
    small=disprove(five,extra['five'])
    if 'refined'in extra:
        leaf=extra['refined']
        need(trace_check.challenge(m,leaf['field'],leaf['side'])==leaf['observed'])
        key=io.key(a.xyz,leaf['diagnostic'])
        for model,attr in [(a,'nominal_mm'),(m.jobs[leaf['side']],'actual_mm')]:
            need(abs(io.independent(model,key)['gain']-leaf[attr])<1.e-12)
        top=disprove(m,leaf)
    else:
        top=disprove(m,extra['continuous'])
    return dict(five_mm=small,continuous_mm=top)


def reuse(jobs,y,c,levels,bands):
    necessary=c['original']['necessary']
    need(len(c['original']['attempts'])==1)
    p=c['original']['attempts'][0]
    i=p['index']
    need(i==necessary['index'] and i>0 and p['half_mm']==levels[i])
    m=cb.Band(jobs,cb.cumulative(bands,i))
    need(vu.evidence(m,y,p['check']))
    k=len(m.known)
    need(k==p['count']==necessary['count'])
    weaker=cb.Band(jobs,cb.cumulative(bands,i-1)).check(y)
    need(not weaker['monotone']or not weaker['feasible_normals'])
    for kind,index,*extra in necessary["supporting"]:
        if kind=='face':
            need(index in weaker["faces"])
        else:
            need(str(index)in weaker["depth_exceeded"])
    return dict(half_mm=levels[i],count=k,prior_failed_faces=len(weaker['faces']),
         prior_depth_failures=len(weaker['depth_exceeded']))


def boundary(k,jobs,initial,c,width,correction,slope,full):
    j=jobs[0]
    heights,bands=reference(j,c)
    base=reuse(jobs,initial,c,heights,bands)
    center=solve(jobs,heights,bands,c['center'],False)
    if 'upper_mm'in center:
        trace=dict(five_mm=center['upper_mm'],continuous_mm=center['upper_mm'])
    else:
        trace=slope_proof(jobs,c,slope[k])
    lo,hi=width['low'],width['high']
    original=(lo,hi)
    branches={int(t):q for t,q in width['queries'].items()}
    branches[0]=c['center']
    need(all(i==t['index']for i,t in branches.items()))
    if full:
        for i,note in branches.items():
            if i and note['status']!='unknown':
                solve(jobs,heights,bands,note,False)
    if hi-lo>1:
        correction=correction[k]
        if correction['status']=='excluded':
            lo=correction['index']
        else:
            hi=correction['index']
        branches[correction['index']]=correction
        supplemental=correction['index']
    else:
        supplemental=None
    need(hi-lo==1 and hi>=0)
    good=solve(jobs,heights,bands,branches[hi],hi==supplemental)
    need('action'in good and heights[hi]<base['half_mm'])
    if lo>=0:
        bad=solve(jobs,heights,bands,branches[lo],lo==supplemental)
        need('upper_mm'in bad)
        low=dict(half_mm=heights[lo],**bad)
    else:
        # Exact height-only trace is the limiting case. A two-dimensional
        # positive-width open trace could fix triangles even at tiny width.
        need(trace['continuous_mm']<=.021)
        low=dict(half_mm=None,upper_mm=trace['continuous_mm'],available=None)
    return dict(eligible=len(j.free),vertices=c['total'],faces=len(j.support),
       center=center,trace=trace,reuse=base,
       raw_bracket=list(original),preliminary_gap=original[1]-original[0]-1,
       below=low,position=hi,required=dict(half_mm=heights[hi],**good))


def verify(full=False):
    lines=trace_check.source()
    widths=ext.data()
    finish=io.unbox(HERE/'finish.json.gz',FINISH)['cases']
    slope=io.unbox(HERE/'slopes.json.gz',SLOPES)['cases']
    need(set(widths)==set(lines) and len(slope)==2 and len(finish)==8)
    checks={}
    for k,jobs,v in study.inputs():
        need(all(contact.check(j)['ok'] for j in jobs))
        q=boundary(k,jobs,v,lines[k],widths[k],finish,slope,full)
        checks[k]=q
        print(k,q['position'],q['required']['half_mm'],q['reuse']['half_mm'],flush=True)
    need(len(checks)==32)
    stats=dict(examples=len(checks),optimistic_center=sum('action'in a['center']for a in checks.values()),
         full_line_upper=max(a['trace']['continuous_mm']for a in checks.values()),
         five_upper=max(a['trace']['five_mm']for a in checks.values()),
         width_resolved_before_extension=sum(a['preliminary_gap']==0 for a in checks.values()),
         improved_width=sum(a['reuse']['half_mm']>a['required']['half_mm']for a in checks.values()))
    for t,field in [('reuse','count'),('required','available')]:
        widths=[a[t]['half_mm']for a in checks.values()]
        stats[t]=dict(median_mm=median(widths),min_mm=min(widths),max_mm=max(widths),
                   median_vertices=median(a[t][field] for a in checks.values()))
    stats['median_paired_half_width_change']=median(x['reuse']['half_mm']-x['required']['half_mm']for x in checks.values())
    return dict(summary=stats,cases=checks,extra=full)


if __name__=='__main__':
    ensure_isolated()
    result=verify('--all'in sys.argv[1:])
    files=[t for t in sys.argv[1:]if t!='--all']
    if files:
        need(len(files)==1)
        save(Path(files[0]),result)
    print(result['summary'])
