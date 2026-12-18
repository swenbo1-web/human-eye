"""Verify the two follow-up conclusions from compressed coordinates, without a solver.

In addition to the proof reader, rebuild the derivatives from a height graph
and the label costs by midpoint quadrature in independent arithmetic.
"""
import itertools
import math
from fractions import Fraction as R
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import read,pin,save,need,HERE,ensure_isolated
import proof_io as io
import paired_stress as ps
import joint_rounding as jr
from coherence import Atlas
from rounding_search import chart,entries,verified_gain
import agreement

SUPPORT='bb8710c56f843a31bfca3c709c7bdc4648909e43fe2758693c922e19250a62e5'


def dot(u,v):
    need(len(u)==len(v))
    return sum(a*b for a,b in zip(u,v))


def positions(raw,tri):
    return [tuple(R(float(t))*1000 for t in raw[i])for i in tri]


def gradient(X):
    """Height z=a*x+b*y+c. Use (-a,-b,1) as normal."""
    (x,y,z),(p,q,r),(s,t,u)=X
    d=(p-x)*(t-y)-(s-x)*(q-y)
    need(d>0)
    return (((r-z)*(y-t)+(u-z)*(q-y))/d,((r-z)*(s-x)+(u-z)*(x-p))/d,1),d


def independent(job,f,vertices):
    tri=job.tri[f].tolist()
    now=positions(job.xyz,tri)
    want=positions(job.target,tri)
    n,d=gradient(now)
    t,a=gradient(want)
    need(a==d and dot(n,t)>0)
    D=[]
    for i in vertices:
        # analytic derivative of cos(slope normal, reference) with positive denominator omitted
        dh=gradient([(x,y,z+int(i==k)*job.sign)for (x,y,z),k in zip(now,tri)])[0]
        deriv=dot(dh,t)*dot(n,n)-dot(dh,n)*dot(t,n)
        D.append(deriv)
    den=math.lcm(*(c.denominator for c in D))
    exact=[int(c*den)for c in D]
    common=math.gcd(*exact)
    need(common>0)
    return [v//common for v in exact]


def stress_check(jobs,row):
    ids=row['vertices']
    a,b=row['faces']
    ta,tb=[set(jobs[0].tri[f].tolist())for f in (a,b)]
    need(sorted(ta&tb)==row['edge'] and sorted(ta|tb)==ids)
    grad=[independent(job,f,ids) for f in (a,b)for job in jobs]
    need(len(grad)==4 and len(ids)==4 and all(sum(g)==0 for g in grad))
    w=row['weights']
    need(len(w)==4 and all(type(v)is int and v>0 for v in w))
    need(all(dot(w,z)==0 for z in zip(*grad)), 'positive dependence failed')
    # Row reduction is independent of the cofactor formula used by the search.
    work=[list(map(R,r))for r in grad]
    rank=0
    for col in range(4):
        p=next((k for k,r in enumerate(work)if k>=rank and r[col]),None)
        if p is None:
            continue
        work[rank],work[p]=work[p],work[rank]
        row0=work[rank]
        for k in range(rank+1,len(work)):
            ratio=work[k][col]/row0[col]
            work[k]=[z-ratio*x for z,x in zip(work[k],row0)]
        rank+=1
    need(rank==3)
    return rank


def rooted(x):
    step=10**32
    z=math.isqrt(x.numerator*step*step//x.denominator)
    return R(z,step),R(z+1,step)


def quad(v):
    """Mean square from three edge-midpoint evaluations."""
    return sum(((a+b)/2)**2 for a,b in itertools.combinations(v,2))/3


def mixed(p,q,j,n):
    return [x+R(code,n)*(y-x)for x,y,code in zip(p,q,j)]


def sites(a,b,tri,post):
    points=positions(a.xyz,tri)
    def gap(item):
        return [(R(float(item[i]))*1000-z)*a.sign for i,(_,_,z) in zip(tri,points)]
    return points,gap(a.target[:,2]),gap(b.target[:,2]),gap(post)


def combined_area(points,gap,sign):
    N,d=gradient([(x,y,z+h*sign)for (x,y,z),h in zip(points,gap)])
    return rooted(d*d*dot(N,N)/4)


def check_energy(cells,choice,key):
    """Reconstruct every finite state without Cells' integer normalization.

    Bound the area remainder and covariance independently. Computations use
    the two original depth columns and the Blender-equivalent relative key.
    """
    n=cells.n
    need(n==16)
    triples=[x for x in itertools.product(range(n+1),repeat=3)if max(x)-min(x)<=1]
    need(cells.codes==triples and len(triples)==113)
    k=R(choice['k'])
    tau=R(choice['tau'])
    need(k>0 and tau==R(52507,2500000))
    jobs=cells.m.jobs
    a,b=jobs
    post=io.endpoint(a,key)
    price={int(f):row for f,row in choice['prices'].items()}
    balance={}
    low=0
    penalty=R(0)
    fcost,upper=cells.costs(k,tau)
    for f in a.support.tolist():
        tri=a.tri[f].tolist()
        points,p,q,x=sites(a,b,tri,post)
        vals=price.get(f,[[0]*(n+1) for _ in range(3)])
        for i,arr in zip(tri,vals):
            for label,v in enumerate(arr):
                balance[i,label]=balance.get((i,label),0)+v
        top=list(map(max,p,q))
        bottom=list(map(min,p,q))
        widths=[(v-u)/n for u,v in zip(bottom,top)]
        D=R(0)
        for h,w in enumerate(widths):
            u,v=points[(h+1)%3],points[(h+2)%3]
            D+=w*rooted(sum((u[j]-v[j])**2 for j in (0,1)))[1]
        delta=lambda d:[s+(s-y)*tau/k for s,y in zip(x,d)]
        partial=lambda d:[(d0+sum(delta(d)))/6 for d0 in delta(d)]
        change=[max(abs(s),abs(t))for s,t in zip(partial(bottom),partial(top))]
        penalty+=quad(top)*D*D/(16*gradient(points)[1])+dot(change,widths)*D/8
        lower=None
        for num,code in enumerate(triples):
            d=mixed(p,q,code,n)
            g=quad(d)-(1+tau/k)*quad([s-t for s,t in zip(d,x)])-tau*(tau+k)
            al,ah=combined_area(points,d,a.sign)
            low0=g*(al if g>=0 else ah)*jr.SCALE
            high0=g*(ah if g>=0 else al)*jr.SCALE
            cost=fcost[f][num]
            # Distinct outward root approximations can differ by one grid unit.
            need(cost<=low0)
            need(high0-cost<2)
            v=low0+sum(r[i] for r,i in zip(vals,code))
            lower=v if lower is None else min(lower,v)
        low+=lower
    need(not any(balance.values()) and penalty*jr.SCALE<=sum(upper))
    high=low-penalty*jr.SCALE
    need(high>0)
    return dict(grid_per_triangle=len(triples),pairs=len(fcost)*len(triples),
               independent_net_floor=int(high),scale=jr.SCALE,terms=len(balance))


def proof(jobs,data,case):
    m=Atlas(jobs,R(1,16))
    change=data["variation"]["key"]
    need(len(change['positions'])==len(io.unpack(change['z'],'<f4')))
    key=io.key(jobs[0].xyz,change)
    need(change['sha256']==case['key'] and not m.violations(key))
    state=agreement.state(jobs,key)
    need(state['verified']and state['key_sha']==case['key'])
    cells=jr.Cells(m,key)
    proof=cells.verify(case['certificate'])
    need(proof['verified']and proof==case['proof'])
    check=check_energy(cells,case['certificate'],key)
    need(proof['net']<=check['independent_net_floor']<=proof['net']+3*proof['triangles'])
    gain=verified_gain(cells,case['field'])
    need(gain==case['score'] and float(R(proof['threshold']))<=gain['lower'])
    a,b=jobs
    observed=io.endpoint(a,key)
    lo=hi=before=after=R(0)
    signed={int(i):t for i,t in case['field'].items()}
    for f in a.support.tolist():
        tri=a.tri[f].tolist()
        pts,p,q,x=sites(a,b,tri,observed)
        d=mixed(p,q,[signed.get(i,0)for i in tri],16)
        low,high=combined_area(pts,d,a.sign)
        lo+=low
        hi+=high
        before+=low*quad(d)
        after+=high*quad([u-v for u,v in zip(d,x)])
    # The interval is obtained independently from mean-square mid-edge quadrature.
    delta=rooted(before/hi)[0]-rooted(after/lo)[1]
    need(R(str(gain['lower']))<=delta<=R(str(gain['upper'])))
    return dict(proof=proof,upper_witness=gain,independent_check=check,observed_mm=float(delta),
                signature=case['key'],endpoint_only=state['minimum_gain_mm'])


def verify(directory=HERE):
    item=pin(directory/'support.json')
    need(item['sha256']==SUPPORT)
    cert=read(directory/'support.json')
    records=[]
    relations=0
    energy=None
    for name,jobs,sample in entries(chart(directory)):
        data=cert['cases'][name]
        model=Atlas(jobs,R(0))
        found=ps.certificate(model)
        need(all(found[k]==data[k] for k in found))
        if found['circuits']:
            layout=ps.Collective(model)
            need(layout.receipt==data['layout'])
            for row in found['circuits']:
                stress_check(jobs,row)
                relations+=1
                if name=='L209v-smooth':
                    for stage in (sample['agreement']['motion'],sample['variation']['key']):
                        key=io.key(jobs[0].xyz,stage)
                        x=io.endpoint(jobs[0],key)
                        displacements={R(float(x[i]))-R(float(jobs[0].xyz[i,2])) for i in row['vertices']}
                        need(displacements=={0})
            need(ps.recheck(model,data['price'])==data['upper'])
            if name=='L107v-smooth':
                need(data['upper']['upper_mm']<=.021)
            records.append(dict(name=name,faces=[row['faces']for row in found['circuits']],upper=data['upper']))
        if name==cert['shared']['name']:
            energy=proof(jobs,sample,cert['shared'])
    need(len(cert['cases'])==60 and energy is not None and relations==4)
    return dict(pairs=60,relations=relations,positive=records,energy=energy)


if __name__=='__main__':
    ensure_isolated()
    result=verify()
    if len(sys.argv)>1:
        save(Path(sys.argv[1]),result)
    print(result)
