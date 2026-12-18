"""Numerical angular prices for an alternative spatial distribution.
A known P180 development case. No exact target needed.
"""
from pathlib import Path
import os,sys,time,itertools
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
import shadow_fit as sf,shadow_tangent as st
from shadow_fit import (setup,basis,angular_bound,Mtransfer,normalize,grid,
   unpack,flat,outer,positive,ms,rs,mb,scale2,tightest,need)
import proof_io as io
from paths import save,pin,read,HERE,sources_lock,verify_sources,ensure_isolated

R3='a414871c170bf33700261c544668bf7562e3b6f7d1b77907f99795c86e8f1fa5'
def source(base):
    r=next(v for v in ms.cases()if v[0]=='P180v-smooth')
    k=read(base/'refit_001/method_3.json')['key']
    need(k['sha256']==R3)
    y=r[2].xyz.copy()
    y[:,2]=io.endpoint(r[2],io.key(y,k))
    return r[:4]+(y,)+r[5:7]+(None,)


def prep(row,anchor,n=8):
    g=ms.trial(row,False)
    allf,_=mb.edges(row,anchor,False)
    ids=np.asarray([i for i,v in enumerate(allf)if v[0]!=v[1]])
    faces=[allf[i]for i in ids]
    for tag in ('n','w','v','a','e','dst'):
        setattr(g,tag,getattr(g,tag)[ids])
    rays=rs.horizon(faces,3)
    R=np.array(rays,float)
    R/=R[:,2:3]
    T=np.array([[.1,.04,1],[.1,0.,0.],[0.,.1,0.]])
    Z=R@np.linalg.inv(T)
    pts=np.array(list(itertools.product((-3,3),(-3,3),(1,))))
    a=np.maximum(abs(g.e@pts.T),0).sum(1)
    reg=(g.v@pts.T-a>0).all(1)&(g.n@pts.T>0).all(1)&(g.w@pts.T>0).all(1)

    X=positive(g.n@R.T)
    Y=positive(g.w@R.T)
    D=X-Y
    phi=np.rint(D*1.e6).astype(np.int64)
    q=grid(n)
    # grid interpolation cost. Use 0.59 > 1/sqrt(3).
    alpha=.59*np.sum(g.e**2,axis=(1,2))/(g.v[:,2]**2*n*n)
    U=g.v[:,None]+np.einsum('fvi,kv->fki',g.e,q)
    raw=normalize(U)
    area=g.a*1.e6
    P=T@(g.n-g.w).T

    base=outer(P.T[:,None,:],(g.n+g.w)[:,None,:]@T.T-2*raw@T.T)
    rg=np.maximum(.001,abs(P[0]))
    B=alpha[:,None,None]*(outer(P.T,P.T)/rg[:,None,None]+rg[:,None,None]*(T@T.T))
    norm_cost=(base-B[:,None])*area[:,None,None,None]

    pair=Z
    shadow={}
    for i in np.flatnonzero(~reg):
        x,y,d=X[i],Y[i],D[i]
        signed=raw[i]@R.T
        zbase=g.v[i]@R.T
        radius=abs(g.e[i]@R.T).sum(0)
        lo=np.minimum(0.,(zbase-radius)/g.v[i,2])
        hi=np.maximum(0.,(zbase+radius)/g.v[i,2])
        # noncorner chord enclosure, retain the exact clipping at the corners
        s=hi/np.maximum(1.e-20,hi-lo)
        clip=(abs(R[:,:2])>2.999999999).all(1)
        chord=s*(signed-lo)
        upper=np.where(clip,positive(signed),chord)
        lit=g.w[i]@R.T
        lower=np.where(lit>1.e-8,signed,np.where(lit<-1.e-8,0.,signed-upper))
        need(np.min(upper-positive(signed))>=-1.e-10)
        test=normalize(g.v[i]+np.array(anchor)[g.dst[i]]@g.e[i])
        nominal=positive(R@test)
        change=np.vstack((upper-nominal,lower-nominal))
        A=np.column_stack((d,change.T))
        span=np.linalg.qr(Z)[0]
        F=np.column_stack((Z,5*basis(A-span@(span.T@A))))
        coord=np.linalg.pinv(F)
        need(np.max(abs(F@(coord@A)-A))<1.e-8)
        c=coord@d
        E=np.eye(len(c))[0]
        # numerical hints only. upper checked on every projected ray.
        v0=g.n[i,2]
        v1=g.w[i,2]
        ratio=max(.004,abs(v0-v1))
        penalty=alpha[i]*4.36*(outer(c,c)/ratio+ratio*outer(E,E))
        change_cost=area[i]*(-2*outer(c[None,:],change@coord.T)-penalty)
        shadow[int(i)]=dict(U=F,transfer=Mtransfer(coord@pair),loss=change_cost,
                base=area[i]*outer(d,x+y-2*nominal),ratio=ratio)
    return dict(anchor=anchor,q=q,A=norm_cost,light=R,features=Z,regular=np.flatnonzero(reg),dst=g.dst,
                d=D,cuts=phi,share=pair,faces=shadow,origin=X+Y)


def angular_bound(top,data,assignment,reg_rows,loss=0.003,epsilon=.002):
    nreg=len(reg_rows)
    h=np.array(data['q'])
    base=top.var(nreg*6).reshape(nreg,6)
    measures=top.var(6)
    top.add([(measures,-1.)]+[(b,None)for b in base],np.zeros(6),0)
    reg=data['regular']
    idx=np.arange(nreg*4).reshape(-1,4)
    m=np.array([[p,q]for p,f in enumerate(reg)for q in sorted(reg_rows[int(f)])])
    p,ids=m.T
    nr=len(ids)
    h1=np.column_stack((np.ones(nr),h[ids]))
    mat=spa.csr_matrix((h1.ravel(),idx[p].ravel(),np.arange(nr+1)*4),shape=(nr,nreg*4))
    selection=np.column_stack((base,assignment[reg].reshape(nreg,-1)))
    with_guard=data['A'][reg[p],ids]-loss*np.eye(3)
    top.add([(selection,spa.kron(mat,spa.eye(6)) )],flat(with_guard),3)
    return base,measures


def extend(top,data,assn,selectors):
    corr=data['share']
    temp=top.var(0)
    light=data['light']
    holder=np.zeros((len(light),len(light)))
    q=data['q']
    params={}
    costs=[]
    for k,part in data['faces'].items():
        u=part['U']
        n=u.shape[1]
        j=n*(n+1)//2
        pick=top.var(j)
        s=np.asarray(sorted(selectors[k]),int)
        a=q[s%len(q)]
        den=top.var(len(s)*n)
        top.add([(den,-spa.kron(spa.eye(len(s)),spa.csr_matrix(u)))],np.zeros(len(s)*len(u)),-1)
        b=flat(outer(np.eye(n),np.eye(n)[0])).T
        extra=[]
        top.add(extra+[(den,spa.kron(spa.eye(len(s)),spa.csr_matrix(b))),
            (pick,spa.kron(np.ones((len(s),1)),spa.eye(j))),
            (assn[k],spa.kron(spa.csr_matrix(a),spa.csr_matrix(Mtransfer(np.eye(n)[:,:3]))))],
            flat(part['loss'][s]-.01*np.eye(n)),n)
        params[k]=pick
        costs.append((pick,-Mtransfer(u)))
        holder+=part['base']
    return params,temp,costs,holder


def assemble(data,branch,regular,partials,extra=()):
    top=setup()
    assn=top.var(data['dst'].size*6).reshape(*data['dst'].shape,6)
    main=top.var(1,-1.)
    for p in np.unique(data['dst']):
        top.add([(i,1.)for i in assn[data['dst']==p]],np.zeros(6),0)
    base,total=angular_bound(top,data,assn,regular)
    support,temp,cost,holder=extend(top,data,assn,partials)
    Z=data['features']
    # Extra equations only remove known-empty joint light states.
    active=[]
    for dim,bound,sign in branch:
        delta=(data['cuts'][dim]-bound)*sign/1.e6
        var=top.var(len(delta))
        top.add([(var,-1.)],np.zeros(len(var)),-1)
        cost.append((var,flat(outer(np.eye(len(delta)),delta)).T))
        active.append(var)
    ids=list(data['faces'])
    U=basis(np.column_stack((Z,data['d'][ids].T,data['origin'][ids].T)))
    n=U.shape[1]
    gr=top.var(n*(n+1)//2)
    top.add([(gr,-1.)],np.zeros(len(gr)),n)
    top.add(cost+[(total,-Mtransfer(Z)),(main,scale2(len(Z))[:,None]),(gr,Mtransfer(U))],
            flat(holder),-1)
    for each in extra:
        k,s0,vec=each
        s=np.asarray(s0).astype(int)
        a=data['q'][s%len(data['q'])]
        d=flat(outer(vec,vec))
        op=[(support[k],d),
            (assn[k],(a[:,:,None]*flat(outer(vec[:,:3],vec[:,:3]))[:,None,:]).reshape(len(s),-1))]
        top.add(op,((flat(data['faces'][k]['loss'][s])-flat(np.eye(vec.shape[1])*.01))*d).sum(1),-1)
    trial=top.solve()
    return dict(support={i:trial[p]for i,p in support.items()},scale=trial[main][0],status=top.status,
            coefficients=trial[assn],regular=trial[base],shift=trial[temp].reshape(2,-1),
            active=[trial[t]for t in active],gram=U@unpack(trial[gr])@U.T,branch=branch)


def kernel(data,state,i):
    f=data['faces'][i]
    z=np.tile(data['q'],(2,1))
    w=f['loss']-unpack(state['support'][i])[None]
    w[:,:3,:3]-=unpack(z@state['coefficients'][i])
    return w


def deficit(data,result):
    q=data['q']
    u=result['coefficients']
    w=result['regular']
    reg=data['regular']
    v=data['A'][reg]-unpack(w[:,None]+np.einsum('fki,mk->fmi',u[reg],q))
    a=np.linalg.eigvalsh(v)[...,0]
    out={}
    for k,record in data['faces'].items():
        upper=kernel(data,result,k)
        ev,vec=np.linalg.eigh(upper[:,1:,1:])
        price=ev[:,0]
        margin,p=tightest(upper,record['U'])
        out[k]=dict(variance=price,margin=margin,p=p,direction=vec[:,:,0])
    return a,out


def execute(data,branch,limit=12,save=None):
    g=data['q']
    init=np.flatnonzero(np.min(abs(g),1)>.9999)
    sub={int(k):set(init)for k in data['regular']}
    partial={i:set(init)|set(init+len(g))for i in data['faces']}
    cuts=[]
    start=time.perf_counter()
    for it in range(limit):
        v=assemble(data,branch,sub,partial,cuts)
        if v['scale']<0:
            print('negative',v['scale'],branch,flush=True)
            return v
        error,costs=deficit(data,v)
        worst=np.min(error,1)
        hz=[]
        for k in costs:
            hz.append([float(costs[k][s].min())for s in ('variance','margin')])
        print(it,round(v['scale'],4),'margins',round(worst.min(),6),round(np.minimum(worst,0.).sum(),6),
               'partial',np.round(hz,4).tolist(),'sec',round(time.perf_counter()-start,1),flush=True)
        if save is not None:
            save(it,v,error,costs)
        for key,row in zip(data['regular'],error,strict=True):
            take=np.argsort(row)[:2]
            sub[int(key)].update(take[row[take]<.001])
        if np.min(worst)>=.0002 and np.min(hz)>.0001:
            return v
        for k,doc in costs.items():
            for field in ('margin','variance'):
                err=doc[field]
                ids=np.argsort(err)
                ids=ids[err[ids]<.003]
                if not len(ids):
                    continue
                # Either a point on the simplex or a balancing tangent.
                if field=='margin':
                    vec=doc['p'][ids]@data['faces'][k]['U']
                else:
                    vec=np.column_stack((np.zeros(len(ids)),doc['direction'][ids]))
                v0=vec/np.linalg.norm(vec,axis=-1,keepdims=True)
                selected=[]
                if len(ids):
                    for j,t in enumerate(v0):
                        if not selected or max(abs(v0[selected]@t))<.9985:
                            selected.append(j)
                        if len(selected)>=6:
                            break
                    cuts.append((k,ids[selected],vec[selected]))
                if it%3==1:
                    partial[k].add(ids[0])
    return v

def test(q,d,limit,anchor=None,n=8,branch=()):
    global spa
    sf.engines(q/'convex_tools')
    spa=sf.spa
    sf.simplex=st.simplex
    need(q==d.parent and d.name.startswith('arc_env_'))
    d.mkdir()
    row=source(q)
    if anchor is None:
        anchor=[0]*len(ms.trial(row,False).nodes)
    data=prep(row,anchor,n)
    print(len(data['light']),[(t,x['U'].shape[1])for t,x in data['faces'].items()],flush=True)
    source0=sources_lock([HERE/'arc_envelope.py',HERE/'shadow_fit.py',HERE/'shadow_tangent.py'])
    save(d/'START.json',dict(anchor=anchor,n=n,steps=limit,sources=source0,branch=branch))
    def report(it,v,err,stats):
        vals={f'key{k}':a for k,a in v['support'].items()}
        for k in ('scale','coefficients','regular','shift','active','gram','branch'):
            vals[k]=np.asarray(v[k])
        np.savez_compressed(d/f'raw_{it}.npz',**vals)
    sol=execute(data,branch,limit,report)
    verify_sources(source0)
    print(save(d/'END.json',dict(scale=float(sol['scale']),status=sol['status'])))


if __name__=='__main__':
    ensure_isolated()
    q=Path(sys.argv[1]).resolve()
    test(q,q/sys.argv[2],int(sys.argv[3]))
