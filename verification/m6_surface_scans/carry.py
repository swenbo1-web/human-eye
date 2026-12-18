"""Transfer a guarantee across a particular subdivision with a shared source.

Gain is measured in 1e-12 square scene mm. Positions are integer multiples of
1/S metre. The norm error never substitutes for a pixel guarantee.
"""
from itertools import product
from math import isqrt
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,ensure_isolated,HERE,save,hashed,encoded
import numpy as np
import lamp_proof as lamp
import match_plates as mt
import material_energy as me
import verify_match as vm
import sky_target,sky_bound
import mixed_bounds as mb
from match_plates import rc,ms
import verify_sky as vs
from collections import Counter

S=rc.S
D=lamp.D
K=1<<44
BITS=lamp.BITS


def length_limit(p,q):
    a,b=p[2],q[2]
    need(a>0 and b>0)
    u=p[0]*b-q[0]*a
    v=p[1]*b-q[1]*a
    if u==v==0:
        return 0
    return 1+isqrt((u*u+v*v)*K*K//(a*b)**2)


def worst(p,q,err):
    # A common set of scalar uncertainties moves both slopes.
    # Triangle inequality only on the independent child rounding errors.
    return max(length_limit(lamp.add(p,lamp.metric(err[0],s)),
                            lamp.add(q,lamp.metric(err[1][:3],s)))for s in BITS
               )+sum(1+isqrt((v[0]**2+v[1]**2)*K*K//q[2]**2)for v in err[1][3:])


def vec(x,t):
    return lamp.det(*(x[i]for i in t))


def extreme(P,r,t):
    # e_i = (z directed perturbation of the raw normal). The same vertex
    # has the same uncertainty variable even on different child faces.
    a,b,c=t
    out={}
    for i,u,v in ((a,b,c),(b,c,a),(c,a,b)):
        gx=P.points[v][1]-P.points[u][1]
        gy=P.points[u][0]-P.points[v][0]
        for j,w in P.slope[i].items():
            h=P.radius[j]*w
            need(h%128==0 and j in r)
            out[j]=lamp.add(out.get(j,lamp.ZERO),(gx*(h//128),gy*(h//128),0))
        if P.pad[i]:
            need(i>=P.origin)
            out[i]=(gx*P.pad[i],gy*P.pad[i],0)
    ids=list(r)+sorted(set(out)-set(r))
    return tuple(ids),tuple(out.get(i,lamp.ZERO)for i in ids)


def check_noise(P,r,t,ids,e):
    z0=vec(P.points,t)
    for i,u in zip(ids,e):
        q=[]
        for j in t:
            a,b,c=P.points[j]
            dz=(P.radius[i]*P.slope[j][i]//128 if i<P.origin else P.pad[i]*(i==j))
            q.append((a,b,c+dz))
        need(lamp.vdiff(lamp.det(*q),z0)==u)


def triangles(row,plan):
    B,TT,pp,goal,hits=mt.product(row,plan)
    self=B.R
    j=self.j
    R=mt.rb.bounds(mt.it.cr.rs.assemble(row),row[3],'combined')
    meter=me.Budget(self,R)
    mask=np.isin(pp,j.support)
    T=TT[mask]
    parent=pp[mask]
    need(len(T)==len(j.patch)+2*(len(self.base)-j.n))
    return self,R,meter,goal,T,parent


def directions(p):
    return [lamp.add(p[0],lamp.metric(p[1],u)) for u in BITS]


def debit(plates,known=False):
    B,R,m,goal,T,parent=plates
    if known:
        center=[tuple(rc.component(u)for u in t)for t in goal]
    else:
        center=m.points
    charge=0
    count=0
    unit_max=[0,0,0]
    for tri,idx in zip(T.tolist(),parent.tolist(),strict=True):
        r=tuple(R.j.tri[idx].tolist())
        if not any(m.start[v]!=m.stop[v] for v in r):
            need(all(m.start[v]==m.stop[v]for v in tri))
            continue
        if tuple(tri)==r:
            continue
        count+=1
        a,b,c=(vec(grid,r)for grid in (m.start,m.stop,center))
        p,q,t=(vec(grid,tri)for grid in (m.start,m.stop,center))
        ea=length_limit(a,p)
        eb=length_limit(b,q)
        if known:
            et=length_limit(c,t)
            resids=length_limit(a,c)+length_limit(b,c)
        else:
            u=extreme(m,r,r)[1]
            v=extreme(m,r,tri)[1]
            et=worst(c,t,(u,v))
            resids=max(length_limit(a,v)+length_limit(b,v)for v in directions((c,u)))
        unit_max=[max(lhs,rhs)for lhs,rhs in zip(unit_max,(ea,eb,et))]
        delta=length_limit(a,b)
        move=ea+eb
        # Expected irradiance is Lipschitz under any nonnegative mixture.
        # |d's'-ds| <= |d'-d||s| + |d'||s'-s|, on the actual child area.
        cost=move*resids+(delta+move)*(move+2*et)
        # Reference parent contributions are distributed according to
        # exact material subareas. Child areas use the actual stored XY.
        x,y,z=([m.slope[v][r[1]],m.slope[v][r[2]]]for v in tri)
        ratio=(y[0]-x[0])*(z[1]-x[1])-(z[0]-x[0])*(y[1]-x[1])
        need(0<ratio<=8192)
        charge+=(128*128*p[2]*cost+abs(ratio*a[2]-128*128*p[2])*delta*resids)
    return dict(changed_cells=count,largest=unit_max,fees=[lamp.up((1+2*w*w)*charge*10**18,
                       2*128**2*(K*S)**2)for w in (1,2,3)])


def cone(raw,err):
    # Preserve the uncertainty sharing in the old height coordinates.
    # Never turn a new midpoint into a new instrument reading.
    q=lamp.dot(raw,raw)
    base=lamp.normal(raw)
    products=[lamp.dot(raw,v)for v in err]
    b=sum(map(abs,products))
    need(q>b)
    tangents=[tuple(lamp.trunc(q*u-d*v,q**3)for u,v in zip(w,raw))
                  for w,d in zip(err,products)]
    corners=[lamp.metric(err,s)for s in product((-1,1),repeat=len(err))]
    big=max(q*lamp.dot(w,w)-lamp.dot(w,raw)**2 for w in corners)
    a=lamp.up(D*big,2*(q-b)**2)
    d=max(lamp.up(D*b,q-b),lamp.up(D*b+q*a,q+b))
    rem=tuple(1+len(err)+lamp.up(a*(abs(base[i])+1)+d*sum(abs(h[i])+1 for h in tangents))
              for i in range(3))
    return tangents,base,rem,(a,d),raw,err


def table(plates,exact=False,disconnected=False):
    B,R,m,goal,T,parent=plates
    center=m.points if not exact else [tuple(rc.component(x)for x in t)for t in goal]
    faces=[]
    for tri,idx in zip(T.tolist(),parent.tolist()):
        r=tuple(R.j.tri[idx].tolist())
        current=vec(m.start,tri)
        final=vec(m.stop,tri)
        need(current[2]==final[2]>0)
        if current==final:
            continue
        ids,err=extreme(m,r,tri)
        check_noise(m,r,tri,ids,err)
        if exact:
            ids,err=tuple(tri),(lamp.ZERO,)*3
        if disconnected and not exact:
            ids=tuple(tri)
            err=lamp.target([center[i]for i in tri],[m.weight[i] for i in tri])[-1]
        raw=vec(center,tri)
        witness=object.__new__(lamp.Face)
        witness.update(ids,lamp.normal(current),lamp.normal(final),current[2],raw,err,cone(raw,err))
        faces.append(witness)
    return faces


def mean_check(rows,width,max_depth=9,budget=1300,min_depth=0):
    corrections=[]
    signs=[]
    for f in rows:
        caps=sky_bound.amplitude(f,width)
        if caps is not None:
            terms=sky_target.chart(f,width)
            if terms is not None and sum(len(u)for _,u in signs)+len(terms)<=9:
                signs.append((f,terms))
            else:
                corrections.append((f,caps))
    base=lamp.Priced(None,[f.zlit for f in rows])
    todo=[(0,lamp.box(width))]
    least=None
    n=0
    while todo:
        depth,frame=todo.pop()
        pts=[lamp.lift(v)for v in frame]
        n+=1
        price=sum(sky_bound.correction(f,p,pts,width)for f,p in corrections)
        terms=sky_target.extra(signs,pts,width)
        result=sky_target.lower(base,pts,terms,price) if terms else base.lower(pts,price)
        if result<=0 and depth>=3:
            # sharp_errors uses three derivatives. For more parameters the
            # denominator allowance below is reconstructed with len(h).
            result=sky_target.lower(base,pts,terms,price,errors(rows,pts))
        gain=10**18*result//(4*(D*S*frame[0][2])**2)
        if gain>0 and depth>=min_depth:
            least=gain if least is None else min(least,gain)
        elif depth<max_depth and n<budget:
            todo.extend((depth+1,p)for p in lamp.quarters(frame))
        else:
            return dict(status='open',count=n,region=frame)
    return dict(status='covered',count=n,lower=least,
                partial=len(signs)+len(corrections))


def errors(rows,pts):
    out=[]
    for f in rows:
        alpha,beta=f.curves
        line=[]
        k=len(f.h)
        for p,_,L in pts:
            d=lamp.dot(lamp.vdiff(f.n,f.w),p)
            z=lamp.dot(f.z,p)
            m=lamp.dot(lamp.add(f.n,f.w),p)-2*z
            g=sum(abs(lamp.dot(r,p))for r in f.h)
            e=(4+2*k)*L+2*lamp.up(beta*(g+k*L))
            lo=e+2*lamp.up(alpha*max(0,L-z))
            hi=e+2*lamp.up(alpha*max(0,L+z))
            line.append((d,abs(m)+2*g+max(lo,hi),lo,hi))
        out.append((f.a,line))
    return out


def ray_fee(plates,width):
    """Sharper bound for a disclosed target, no single shared partition needed.

    On one child only, consider all incident illumination distributions.
    Splitting along six possible light/dark boundaries makes the change in
    each error affine. The deficit in gain is bi-affine in a pair of rays.
    We may relax each child to its own pair on its own finite arrangement.
    """
    import ray_space as rs
    B,R,m,goal,T,parent=plates
    g=[tuple(rc.component(u)for u in t)for t in goal]
    total=0
    count=largest=0
    for tri,p in zip(T.tolist(),parent.tolist()):
        f=R.j.tri[p].tolist()
        if set(f)==set(tri):
            continue
        row=[tuple(vec(z,f0)for z in (m.start,m.stop,g))for f0 in (f,tri)]
        if all(now==then for now,then,_ in row):
            continue
        a,b,c=([m.slope[i][f[1]],m.slope[i][f[2]]]for i in tri)
        det=(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
        need(0<det<=128**2//2)
        data=rs.horizon(row,width)
        uplink=[]
        for ray in data:
            def pair(n,v,t):
                def units(q):
                    x=max(0,lamp.dot(q,ray))*K
                    return isqrt(x*x//(lamp.dot(q,q)*ray[2]**2))
                u=units(t)
                return units(n)-u,units(v)-u
            uplink.append([pair(*r)for r in row])
        def upper(x,y):
            return x*y+abs(x)+abs(y)+1
        def bound(a,b):
            ((s,t),(u,v))=a
            ((p,q),(x,y))=b
            return (row[0][0][2]*det*(upper(s,p)+upper(t,-q))+
                    row[1][0][2]*128**2*(upper(u,-x)+upper(v,y)))
        total+=max(bound(a,b)for i,a in enumerate(uplink)for b in uplink[:i+1])
        count+=len(data)*(len(data)+1)//2
        largest=max(largest,len(data))
    return dict(pairs=count,vertices=largest,upper=lamp.up(total*10**18,2*(128*K*S)**2))


def one_light(plates):
    # For each original height the affine contribution on a child can be
    # calculated exactly. The last dot-product uses a unit light. Account
    # for the child z rounding by an isotropic Lipschitz debit after the
    # all-directions minimum, outside the height monotonicity argument.
    import audit_lamp as al
    B,R,m,goal,T,parent=plates
    pieces=[]
    cost=0
    for tri,p in zip(T.tolist(),parent.tolist()):
        u,v,t=(vec(grid,tri)for grid in (m.start,m.stop,m.points))
        if u==v:
            continue
        ids=R.j.tri[p].tolist()
        labels,c=extreme(m,ids,tri)
        check_noise(m,ids,tri,labels,c)
        pieces.append(al.Piece(u,v,t,c[:3],ids))
        cost+=u[2]*length_limit(u,v)*sum(
            1+isqrt((x*x+y*y)*K*K//t[2]**2) for x,y,_ in c[3:])
    result=al.box(pieces,S,'square_3',quota=5000,depth=15)
    fee=lamp.up(cost*10**18,(S*K)**2)
    if result['status']=='covered':
        result['net']=result['lower_pm']-fee
    return result|{'rounding_fee':fee}


def witness(row,plates,width,known,record):
    # Extreme continuous heights in a previous proof may not be native
    # values. Move inward to a genuine binary32 height with the same tick.
    from fractions import Fraction as F
    B,R,m,goal,T,parent=plates
    target=row[-1].copy()
    j=row[2]
    ids=sorted({i for tri in j.patch.tolist()if any(m.start[v]!=m.stop[v]for v in tri)for i in tri})
    if not known:
        for i,u in zip(ids,record['flags'],strict=True):
            need(u in (-1,0,1))
            z=(R.mean[i]+R.radius[i]*u)/S
            a=np.float32(z)
            if i in row[3]and round(F(float(a))*2**20)!=row[3][i]:
                a=np.nextafter(a,np.float32(row[3][i]/2**20))
            target[i,2]=float(a)
    for i in sorted({t for tri in j.patch.tolist()for t in tri}):
        if i in row[3]:
            need(round(F(float(target[i,2]))*2**20)==row[3][i])
        need(abs(rc.component(target[i,2])-R.mean[i])<=R.radius[i])
    y=goal.copy()
    need(np.array_equal(target,mt.mg.xyz(target)))
    y[:j.n]=target
    for h in range(j.n,len(B.P)):
        value=sum(rc.component(target[i,2])for i in B.P[h])
        z=np.float32(value/(128*S))
        diff=abs(rc.component(z)*128-value)
        other=min(abs(rc.component(np.nextafter(z,np.float32(t)))*128-value)
                 for t in (-np.inf,np.inf))
        need(diff<other or (diff==other and int(z.view('u4'))%2==0))
        y[h,2]=z
    if known:
        need(np.array_equal(y,goal))
    g=[tuple(rc.component(v)for v in q)for q in y]
    tests=[tuple(vec(z,t)for z in (m.start,m.stop,g))for t in T.tolist()]
    tests=[r for r in tests if r[0]!=r[1]]
    lights=record['lights']
    gain=mb.interval(tests,S,lights,width)['gain']
    individual=[mb.interval(tests,S,[l],width)['gain'][0]for l in lights]
    return dict(mixed=gain,alone=individual,hash=mt.mg.token(y),beams=lights)


def get_record(archives,k,n):
    primary,secondary,extra,_,_=archives
    cur=primary[k]['rows'][n]
    if cur['claim']=='adverse':
        return cur['data']['search']
    q=secondary[k][n]
    if q['method']=='extreme':
        return q['note']
    return extra[k+'_'+str(cur['width'])]['record']


def carry_case(row,plan,old,archive):
    k=row[0]
    plates=triangles(row,plan)
    fee={tag:debit(plates,tag=='fixed') for tag in ['fixed','unknown']}
    table_cache={}
    single_debit=lamp.up(fee['unknown']['fees'][2],19)
    if old['alone_minimum_pm']>single_debit:
        single=dict(strategy='reuse',net=old['alone_minimum_pm']-single_debit)
    else:
        single=dict(strategy='local',**one_light(plates))
    results=[]
    for i,z in enumerate(old['outputs']):
        w=z['width']
        measured=z['known']
        tag='fixed'if measured else 'unknown'
        value=fee[tag]['fees'][w-1]
        if z['result']=='adverse':
            ch=witness(row,plates,w,measured,get_record(archive,k,i))
            evidence=dict(strategy='rounded-negative',result='adverse'if ch['mixed'][1]<0
                    and min(ch['alone'])>0 else 'open',check=ch)
        else:
            proof=z.get('check',{})
            lower=proof.get('minimum_pm',proof.get('lower_pm',0))
            if z['method']=='linear':
                lower=old['alone_minimum_pm']
            need(lower>=0)
            if lower>value:
                evidence=dict(strategy='continuous',result='covered',net=lower-value)
            else:
                if tag not in table_cache:
                    table_cache[tag]=table(plates,measured)
                faces=table_cache[tag]
                if all(sky_bound.amplitude(f,w)is None for f in faces):
                    certified=single.get('net',-1)>0
                    evidence=dict(strategy='linear',result='covered'if certified else 'open',
                                      net=single.get('net',-1))
                else:
                    covered=mean_check(faces,w)
                    evidence=dict(strategy='new-moment',result=covered['status'],check=covered)
                    if measured and covered['status']=='open':
                        check=ray_fee(plates,w)
                        delta=lower-check['upper']
                        evidence=dict(strategy='bilinear',result='covered'if delta>0 else'open',
                                          check=check,net=delta)
        results.append(dict(width=w,known=measured,prior=z['result'],**evidence))
    return dict(fees=fee,single=single,results=results)

def compile_table():
    from time import perf_counter
    from paths import sources_lock
    plan=ms.io.unbox(HERE/'reached.json.gz',vm.DATA)['cases']
    roots=vs.verify()
    bank=vs.load()
    at=perf_counter()
    result={}
    for row in ms.cases():
        k=row[0]
        result[k]=z=carry_case(row,plan[k]['plan'],roots['cases'][k],bank)
        print(k,z['single'].get('net'),*[r['strategy'][0]+r['result'][0] for r in z['results']],flush=True)
    return dict(sources=sources_lock([HERE/f for f in ('carry.py','CARRY.md','sky_bound.py',
                 'sky_target.py','lamp_proof.py','audit_lamp.py','verify_match.py','verify_sky.py')]),
                basis=vm.DATA,illumination=vs.SOURCES,seconds=perf_counter()-at,cases=result)


if __name__=='__main__':
    ensure_isolated()
    q=Path(sys.argv[1]).resolve()
    d=q/sys.argv[2]
    need(d.resolve().parent==q)
    d.mkdir()
    need((q/'MATCH_RECHECK.json').is_file())
    obj=compile_table()
    import pack
    pack.export(d/'carry.json.gz',obj)
