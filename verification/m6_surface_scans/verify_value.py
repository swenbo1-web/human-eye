"""Independent checks of the plan-dependent necessary score and its two witnesses."""
from pathlib import Path
from fractions import Fraction as F
from itertools import combinations
import math,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,ensure_isolated,save
from trajectory import dot
import value_run as campaign
import value_close as extra
import value_price as vp
import observed_run as old
import area_run as previous
import proof_io as io
import certified_band as cb
import finite_reading as fr
import finite_cells as fc
import surface_error as se
import verify_area as va
import verify_uncertainty as vu
import verify_reading as vr

CLOSED='5d4a119e3317001284dd3a5e07da8cfcbb8be754346f97bcbc007478efaf693c'


def audit_support(jobs,m,prices):
    """Check every active area cut by a separate midpoint evaluation.

    Verify chord domain bounds by direct interval comparison and test
    intercept/gradient enclosures at all eight states. No recorded float
    from the solver is used to enlarge the interval.
    """
    tau=F(21,1000)
    total=0
    for term in prices['arcs']:
        field=prices['fields'][term['index']]
        j=jobs[field['side']]
        arc=vp.Arc(m,field['side'],field['signs'])
        probe={int(i):v for i,v in term['probe'].items()}
        den,table=arc.support(probe)
        free=set(j.free.tolist())
        signs=dict(zip(sorted(m.base),field['signs'],strict=True))
        l,u=arc.lo,arc.hi
        coord={i:tuple(F(float(v))*1000 for v in j.xyz[i])for i in signs}
        d0={i:j.sign*(F(float(j.target[i,2]))*1000-coord[i][2]) for i in signs}
        lower=upper=F(0)
        for f,tri in zip(j.support.tolist(),j.patch.tolist()):
            p={i:F(probe.get(i,0),vp.HEIGHT)for i in tri}
            pairs=list(combinations(tri,2))
            pm=[(p[i]+p[h])/2 for i,h in pairs]
            small=[]
            large=[]
            for bits,row in zip(vp.pb.BITS,table[f],strict=True):
                dz={i:d0[i]+signs[i]*(old.R if b else cb.EPS)for i,b in zip(tri,bits)}
                t={i:(*coord[i][:2],coord[i][2]+j.sign*dz[i])for i in tri}
                n=io.chart_normal(t,tri)
                area2=dot(n,n)/4
                mid=[(dz[i]+dz[h])/2 for i,h in pairs]
                before=dot(mid,mid)/3
                residual=[v-q for v,q in zip(mid,pm)]
                deriv={i:sum(v for v,pr in zip(residual,pairs)if i in pr)/3 for i in tri}
                initial=before-dot(residual,residual)/3+tau*tau-2*tau*(before+l*u)/(l+u)
                constant=initial-sum(deriv[i]*p[i]for i in tri)
                for w,mult in zip(row,[constant]+[deriv[i]for i in tri]):
                    bound=F(w,den)
                    # bound >= signed multiple of the true area.
                    need(bound*abs(bound)>=mult*abs(mult)*area2)
                scale=10**26
                a=math.isqrt(area2.numerator*scale**2//area2.denominator)
                small.append(min(a*(before-l*l),(a+1)*(before-l*l)))
                large.append(max(a*(before-u*u),(a+1)*(before-u*u)))
                total+=1
            lower+=min(small)
            upper+=max(large)
        need(lower>=0 and upper<=0)
    return total


def check_closure(jobs,r,d):
    key=io.key(jobs[0].xyz,r['key'])
    m=fr.reading(jobs,r['pins'],old.R)
    need(d['key']==r['key']['sha256']and d['visibility']['ok'])
    need(not vr.fails(jobs,key,r['pins'],old.R))
    assert len(d['energy'])==2
    for s,t in enumerate(d['energy']):
        if t['kind']=='same':
            saved=r['proof']['energy'][s]
            q=se.Budget(m,s).verify_energy(key,saved['support'])
            need(q['verified']and q==saved['proof'])
        else:
            need(t['kind']=='sharp')
            prop=fc.corners(jobs,r['pins'])
            for f,(tri,n,orig)in m.rows.items():
                for t0,t1 in zip(orig,prop.rows[f][2],strict=True):
                    need(all(x*prop.unit==y*m.unit for x,y in zip(t0[1],t1[1])))
            q=fc.verify(va.cv.Curved(prop,s),cb.Band(jobs,[]),key,t['support'])
            need(q==t['proof']and q['verified'])
    score=vu.measure(key,jobs,d['nominal'])
    return dict(verified=True,score=score,count=len(r['pins']),sharp=True)


def inspect(jobs,answer,alt):
    plan=answer['plan']
    pricer=vp.Prices(jobs)
    verified=pricer.verify(plan['prices'])
    need(verified==plan['proof'])
    checked=audit_support(jobs,pricer.domain,plan['prices'])
    rank=campaign.locations(jobs,plan)
    prev=answer['comparison']
    tests={}
    for n,d in answer['tests'].items():
        need(d['pins']==(rank if n=='all' else list(dict.fromkeys(rank+prev))[:len(prev)]))
        if n in alt:
            tests[n]=check_closure(jobs,d,alt[n])
        else:
            tests[n]=va.read_probe(jobs,d)
        if tests[n]['verified']:
            need(tests[n]['count']>=verified['minimum'])
    return dict(verified=verified,states=checked,tests=tests)


def verify():
    data=io.unbox(HERE/'value.json.gz',extra.VALUE)['cases']
    closed=io.unbox(HERE/'resolved.json.gz',CLOSED)['cases']
    after=previous.original()
    rows={}
    counts=[0,0,0]
    used=set()
    for k,jobs,_,_ in previous.all_answers():
        record=data[k]
        last=after[k]['tests']['own']
        need(record['comparison']==last['pins'])
        extras={}
        for t in record['tests']:
            label=k+'_'+t
            if label in closed:
                used.add(label)
                extras[t]=closed[label]
        r=rows[k]=inspect(jobs,record,extras)
        tests=r['tests']
        a=int(last['status']=='constructed')
        b=int(tests['same']['verified'])
        c=int(tests['all']['verified'])
        counts=[x+y for x,y in zip(counts,(a,b,c))]
        print(k,r['verified']['minimum'],a,b,c,flush=True)
    need(set(rows)==set(old.NAMES)==set(data) and set(closed)==used)
    return dict(cases=rows,counts=counts,states=sum(x['states']for x in rows.values()))


if __name__=='__main__':
    ensure_isolated()
    data=verify()
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]).resolve(),data))
    print(data['counts'],data['states'])
