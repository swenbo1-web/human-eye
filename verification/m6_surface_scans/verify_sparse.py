"""Independent fixed-motion lower bounds. This file imports no solver.

Any subset of necessary questions is valid if the final upper construction
meets it. We use an independently evaluated witness for every proposed
edge and branch on each of the remaining (very small) sets of alternatives.
For area, use a different integer scale, projected edge midpoints and the
chord majorant. All intervals are rounded outwards.
"""
from pathlib import Path
from itertools import product,combinations
from fractions import Fraction as F
from statistics import median
import sys
import math
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,save,ensure_isolated
import certified_band as cb
import curved_budget as cv
import surface_error as se
import proof_io as io
import verify_uncertainty as vu
import uncertainty_run as study
import sparse_support as sg
from trajectory import dot

FIRST='4bb2cf6a8fc5194bba9fa055298957b6789dfc50202b32eb2df513acc3094d37'
REFINED='a6c1b76dc98c4d4e20d6bec14eec93f3a2fa9c7f351774bbc3b62661b995a2d4'
RADIUS=F(1,125)
DEN=10**16
STEP=10**6
BITS=list(product([0,1],repeat=3))


def tilt_lost(n,q,v):
    # Compare the two signed cosines without using the proposal method.
    a,b=dot(n,v),dot(q,v)
    if a<0<=b:
        return False
    if b<0<=a:
        return True
    left=dot(n,n)*b*b
    right=dot(q,q)*a*a
    return left<right if a>=0 else left>right


def cuts(jobs,key,items):
    j=jobs[0]
    old=j.xyz[:,2]
    new=io.endpoint(j,key)
    sets=[]
    for row,proof in items:
        need(sorted(set(row))==row and row)
        if proof[0]=='limit':
            i,=row
            _,label,side=proof
            p=(key,new)[label]
            need(old[i]!=p[i] and side in (0,1))
            d=(F(float(jobs[side].target[i,2]))-F(float(p[i])))*j.sign*1000
            need(0<=d<RADIUS)
        else:
            label,face,side,signs=proof
            need(label=='angle' and face in j.support and side in (0,1))
            tri=j.tri[face].tolist()
            need(len(signs)==3 and all(z in (-1,0,1)for z in signs))
            need(sorted(i for i,q in zip(tri,signs)if q)==row)
            def normal(a,offsets=(0,0,0)):
                points={i:(F(j.mm[i,0]),F(j.mm[i,1]),F(float(a[i]))*1000+j.sign*RADIUS*r)
                      for i,r in zip(tri,offsets)}
                return io.chart_normal(points,tri)
            need(tilt_lost(normal(old),normal(new),normal(jobs[side].target[:,2],signs)))
        sets.append(tuple(row))
    forced={s[0]for s in sets if len(s)==1}
    other=[s for s in sets if len(s)>1]
    need(all(not forced.intersection(t)for t in other))
    def best(edges):
        if not edges:
            return ()
        return min((tuple(sorted((i,*best([t for t in edges if i not in t]))))for i in edges[0]),
                   key=lambda s:(len(s),s))
    return forced,other,sorted(forced|set(best(other)))


def unit_domain(j,key):
    goal=j.target[:,2]
    after=io.endpoint(j,key)
    ids=np.unique(j.patch).tolist()
    # No implicit reuse of the search's area table or its scale.
    common=math.lcm(RADIUS.denominator,*(F(float(x)).denominator
           for i in ids for x in [*j.mm[i],goal[i],after[i]]))
    points={i:tuple(int(F(float(x))*common) for x in j.mm[i])for i in ids}
    goal={i:int(F(float(goal[i]))*(common*1000))for i in ids}
    after={i:int(F(float(after[i]))*(common*1000))for i in ids}
    return common,points,goal,after


def upper_cells(j,key,fixed,signs):
    d,old,base,after=unit_domain(j,key)
    free=sorted(set(old)-fixed)
    need(len(free)==len(signs)and all(type(s)is int and -1<=s<=1 for s in signs))
    columns={i:int(RADIUS*d)*j.sign*s for i,s in zip(free,signs)}
    # Interval arithmetic, with finer precision than the proposer.
    u=10**24
    result=[]
    for tri in j.patch.tolist():
        def eval_corner(bits):
            positions={i:(*old[i][:2],base[i]+(1-b)*columns.get(i,0))for i,b in zip(tri,bits)}
            n=io.chart_normal(positions,tri)
            a=math.isqrt(dot(n,n)*u*u)//(2*d*d)
            need(a>0)
            def square(z):
                diff=[positions[i][2]-z[i] for i in tri]
                return sum((x+y)**2 for x,y in combinations(diff,2))
            s=square({i:old[i][2]for i in tri})
            r=square(after)
            den=12*d*d
            # True U lies below U+, true V between V- and V+.
            return ((s*(a+1)+den-1)//den,r*a//den,a,(r*(a+1)+den-1)//den,a+1)
        result.append([eval_corner(t)for t in BITS])
    return u,result


def verify_sectors(j,key,forced,other,cap,r):
    goal=r['count']-1
    need(goal==cap and goal>=len(forced))
    scale,cells=upper_cells(j,key,forced,r['adversary'])
    segments=r['impossible']
    need(segments and all(a['hi']==b['lo'] for a,b in zip(segments,segments[1:])))
    bound=lambda f,h:sum(h(v[f]for v in row)for row in cells)
    need(0<segments[0]['lo'] and bound(1,min)*STEP**2>=segments[0]['lo']**2*bound(4,max))
    need(bound(3,max)*STEP**2<=segments[-1]['hi']**2*bound(2,min))
    margins=[]
    for seg in segments:
        need(0<seg['lo']<seg['hi'])
        l,u=F(seg['lo'],STEP),F(seg['hi'],STEP)
        tau=F(21,1000)
        coeff=(F(1),-(1+2*tau/(l+u)),-tau*tau-2*tau*l*u/(l+u))
        den=math.lcm(*(q.denominator for q in coeff))
        g,h,c=map(lambda x:int(x*den),coeff)
        proof=seg['price']
        need(len(proof['links'])==len(cells)and len(proof['cuts'])==len(other))
        scores={i:0 for i in np.unique(j.patch).tolist()}
        total=0
        for q,t in zip(proof['cuts'],other):
            need(type(q)is int and q>=0)
            total-=q
            for i in t:
                scores[i]+=q
        raw=0
        for t,values,z in zip(j.patch.tolist(),cells,proof['links']):
            need(len(z)==3 and all(type(q)is int for q in z))
            choices=[]
            for bits,(U,V,A,_,_)in zip(BITS,values):
                if all(b==1 or i not in forced for i,b in zip(t,bits)):
                    choices.append((g*U+h*V+c*A)*DEN+dot(z,bits)*scale*den)
            raw+=max(choices)
            for i,x in zip(t,z):
                scores[i]-=x
        total+=sum(scores[i]for i in forced)
        order=sorted([x for i,x in scores.items()if x>0 and i not in forced],reverse=True)
        total+=sum(order[:goal-len(forced)])
        upper=F(raw,scale*den)+total
        need(upper<=0 and seg['upper']<=0)
        margins.append(float(upper/DEN))
    return margins

def verify():
    a=io.unbox(HERE/'sparse.json.gz',FIRST)['cases']
    b=io.unbox(HERE/'pins.json.gz',REFINED)['cases']
    added=set()
    plans=sg.plans()
    rows={}
    for k,jobs,v in study.inputs():
        item={}
        j=jobs[0]
        _,scope=cb.order(j)
        for letter in ('N','R'):
            ref,idx=plans[k][letter]
            raw=a[k][letter]
            key=v if ref is None else io.key(j.xyz,ref)
            fixed,other,minimum=cuts(jobs,key,raw['cuts'])
            need(len(minimum)==raw['minimum'] and minimum==raw['queries'])
            known=cb.cumulative(scope,idx)
            need(len(known)==raw['known']and sorted(set(minimum)-known)==raw['outside'])
            box=cb.Band(jobs,minimum)
            checked=vu.evidence(box,key,raw['first'])
            need(raw['first']['affected']['feasible_normals'] and raw['first']['affected']['monotone'])
            out=dict(band=len(known),forced=len(fixed),choices=len(other),local=len(minimum))
            if checked:
                pins=minimum
            else:
                label=k+'_'+letter
                rec=b[label]
                added.add(label)
                pins=rec['queries']
                need(len(pins)==rec['count']>len(minimum))
                need(all(set(pins).intersection(t)for t in other)and fixed<=set(pins))
                side=rec['side']
                need(side in (0,1)and not raw['first']['energy'][side]['proof']['verified'])
                out['ceilings']=verify_sectors(jobs[side],key,fixed,other,len(pins)-1,rec)
                box=cb.Band(jobs,pins)
                guard=box.check(key)
                need(guard==rec['guard']and guard['monotone']and guard['feasible_normals'])
                for model,tag in [(cv.Curved(box,side),'tight'),(se.Budget(box,1-side),'other')]:
                    proof=model.verify_energy(key,rec[tag]['support'])
                    need(proof==rec[tag]['proof'] and proof['verified'])
            need(sorted(set(pins))==pins and len(pins)<=len(known))
            item[letter]=dict(**out,required=len(pins),movable=len(set(pins).intersection(j.free.tolist())),
                  off_band=len(set(pins)-known),positions=pins)
        rows[k]=item
        print(k,item['N']['required'],item['R']['required'],flush=True)
    need(added==set(b) and len(rows)==len(a)==32)
    stats=dict(count=len(rows),area_additions=len(b))
    for letter in 'NR':
        values=[x[letter]for x in rows.values()]
        stats[letter]={t:median(row[t]for row in values)for t in ['band','forced','local','required','movable']}
        stats[letter]['range']=[f(row['required']for row in values)for f in (min,max)]
    differences={k:v['N']['required']-v['R']['required']for k,v in rows.items()}
    stats.update(reduced=sum(v>0 for v in differences.values()),
                 extra={k:-v for k,v in differences.items()if v<0},
                 median_reduction=median(differences.values()))
    return dict(cases=rows,summary=stats)


if __name__=='__main__':
    ensure_isolated()
    d=verify()
    if len(sys.argv)==2:
        save(Path(sys.argv[1]),d)
    print(d['summary'])
