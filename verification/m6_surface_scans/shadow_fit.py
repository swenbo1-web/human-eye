"""Exploratory SDP for the near-cancellation case, no evidence accepted here.

The light distribution and a bounded-error candidate target may jointly
vary. All claims are rechecked without the optimizer or its packages.
"""
from pathlib import Path
import os,sys,itertools,time,math
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
import several as ms,ray_space as rs,mixed_bounds as mb
from paths import need,ensure_isolated


def engines(folder):
    global spa,cl
    sys.path.insert(0,str(Path(folder).resolve()))
    import scipy.sparse as spa
    import clarabel as cl



# Lift signs with free dimensions on shadows. Record values measured in 1.e-6 mm^2.
def tri(n):
 j,i=np.tril_indices(n)
 return i,j
def scale2(n):
 i,j=tri(n)
 return np.where(i==j,1.,math.sqrt(2))
def flat(A):
 i,j=tri(A.shape[-1])
 return A[...,i,j]*scale2(A.shape[-1])
def squaref(x,n):
 i,j=tri(n)
 m=np.zeros((n,n))
 m[i,j]=m[j,i]=x/scale2(n)
 return m
def Mtransfer(X):
 # row-to-row congruence. in values are packed |Q|, return packed |XQX'|
 i,j=tri(len(X));k,p=tri(X.shape[1])
 a=X[i[:,None],k]*X[j[:,None],p]+X[j[:,None],k]*X[i[:,None],p]
 return a*scale2(len(X))[:,None]*scale2(X.shape[1])[None,:]/2
def setup():
 class Frame:
  def __init__(self):
   self.c=[]
   self.b=[]
   self.blocks=[]
   self.con=[]
  def var(self,n,bias=0):
   n0=len(self.c);self.c.extend(np.broadcast_to(np.asarray(bias,float),n).tolist());return np.arange(n0,n0+n)
  def add(self,blocks,val,dim):
   b=np.asarray(val).ravel()
   l=len(self.b)
   for ids,c in blocks:
    idx=np.asarray(ids).ravel()
    if c is None:
      assert len(idx)==len(b)
      self.blocks.append((np.arange(l,l+len(idx)),idx,np.ones(len(idx))))
    elif np.isscalar(c):
      self.blocks.append((np.arange(l,l+len(idx)),idx,np.full(len(idx),c)))
    else:
      if spa.issparse(c):
       f=c.tocoo()
       self.blocks.append((l+f.row,idx[f.col],f.data))
      else:
       assert c.shape==(len(b),len(idx)),(c.shape,len(b),len(idx))
       i,j=np.nonzero(abs(c)>1e-12);self.blocks.append((i+l,idx[j],c[i,j]))
   self.b.extend(b.tolist())
   if dim==0:self.con.append(cl.ZeroConeT(len(b)))
   elif dim==-1:self.con.append(cl.NonnegativeConeT(len(b)))
   else:
    n=dim*(dim+1)//2;assert len(b)%n==0
    self.con.extend([cl.PSDTriangleConeT(dim)]*(len(b)//n))
  def solve(self,ver=False):
   i,j,e=map(np.concatenate,zip(*self.blocks))
   a=spa.csc_matrix((e,(i,j)),shape=(len(self.b),len(self.c)))
   b=np.array(self.b);c=np.array(self.c);n=len(c)
   settings=cl.DefaultSettings()
   settings.verbose=ver;settings.max_threads=1;settings.max_iter=80;settings.chordal_decomposition_enable=False
   print('start',a.shape,a.nnz,flush=True)
   so=cl.DefaultSolver(spa.csc_matrix((n,n)),c,a,b,self.con,settings)
   sol=so.solve()
   print(a.shape,sol.status,round(sol.obj_val,6),round(sol.solve_time,2),round(sol.r_prim,10),round(sol.r_dual,10),flush=True)
   self.status=str(sol.status)
   return np.array(sol.x)
 return Frame()


# Only fixes some extra cuts in the space of light directions.
# No target in the box is fixed or removed.
ANCHOR=[-1,1,1,-1,1,-1,1,-1,1,1,-1,1,1,-1,-1,-1,-1,1,-1,1,-1,-1,-1,-1,1,1,1,1,
        -1,-1,1,1,1,-1,1,-1,1,-1,-1,1,-1,1,-1,1,1,1,1,1,-1,-1,-1,1,-1,1,1,1,1,-1,
        -1,-1,-1,-1,-1,1]
GROUPS=[[(0,300000,1)],[(0,300000,-1),(0,150000,1)],
        [(0,150000,-1),(1,-15000,1)],[(0,150000,-1),(1,-15000,-1)]]


def normalize(x):
    return x/np.linalg.norm(x,axis=-1,keepdims=True)


def outer(a,b):
    v=a[...,None]*b[...,None,:]
    return (v+v.swapaxes(-1,-2))*.5


def positive(a):
    return np.maximum(0,a)


def basis(mat):
    u,s,_=np.linalg.svd(mat,full_matrices=False)
    return u[:,s>max(1.e-10,s[0]*1.e-10)]


def unpack(x):
    n=int((2*x.shape[-1])**.5)
    i,j=tri(n)
    a=np.empty((*x.shape[:-1],n,n))
    a[...,i,j]=a[...,j,i]=x/scale2(n)
    return a


def grid(n):
    return np.asarray(list(itertools.product(np.linspace(-1,1,n+1),repeat=3)))


def prep(n=8):
    row=next(r for r in ms.cases()if r[0]=='P171v-smooth')
    g=ms.trial(row,False)
    faces,_=mb.edges(row,ANCHOR,False)
    rays=rs.horizon(faces,3)
    R=np.array(rays,float)
    R/=R[:,2:3]
    T=np.array([[.1,.04,1],[.1,0.,0.],[0.,.1,0.]])
    Z=R@np.linalg.inv(T)
    pts=np.array(list(itertools.product((-3,3),(-3,3),(1,))))
    a=np.maximum(abs(g.e@pts.T),0).sum(1)
    reg=(g.v@pts.T-a>0).all(1)&(g.n@pts.T>0).all(1)&(g.w@pts.T>0).all(1)
    need(np.flatnonzero(~reg).tolist()==[2,3,31,78,82,85])
    X=positive(g.n@R.T)
    Y=positive(g.w@R.T)
    D=X-Y
    p=positive(-g.w[3]@R.T)-positive(-g.n[3]@R.T)
    phi=np.rint(np.stack((p/p.max(),D[2]))*1.e6).astype(np.int64)
    q=grid(n)
    # grid interpolation cost. Use 0.59 > 1/sqrt(3).
    alpha=.59*np.sum(g.e**2,axis=(1,2))/(g.v[:,2]**2*n*n)
    U=g.v[:,None]+np.einsum('fvi,kv->fki',g.e,q)
    raw=normalize(U)
    area=g.a*1.e6
    P=T@(g.n-g.w).T
    center=R[np.isclose(R[:,-1],1.)&(R[:,0]==3)&(R[:,1]==-3)]
    need(len(center)==1)
    e0=np.array([1.,0.,0.])
    base=outer(P.T[:,None,:],(g.n+g.w)[:,None,:]@T.T-2*raw@T.T)
    rg=np.maximum(.001,abs(P[0]))
    B=alpha[:,None,None]*(outer(P.T,P.T)/rg[:,None,None]+rg[:,None,None]*(T@T.T))
    norm_cost=(base-B[:,None])*area[:,None,None,None]
    # shared features for the two partial triangles on the same edge
    pair=basis(np.column_stack((Z,D[[2,3]].T)))*4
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
        test=normalize(g.v[i]+np.array(ANCHOR)[g.dst[i]]@g.e[i])
        nominal=positive(R@test)
        change=np.vstack((upper-nominal,lower-nominal))
        A=np.column_stack((d,change.T,*([pair]if i in (2,3)else [])))
        span=np.linalg.qr(Z)[0]
        F=np.column_stack((Z,5*basis(A-span@(span.T@A))))
        coord=np.linalg.pinv(F)
        need(np.max(abs(F@(coord@A)-A))<1.e-8)
        c=coord@d
        E=np.eye(len(c))[0]
        # numerical hints only. upper checked on every projected ray.
        v0=np.array([.484,.493,.023])@positive(np.array([[-3,3,1],[3,-3,1],[3,3,1]])@g.n[i])
        v1=np.array([.484,.493,.023])@positive(np.array([[-3,3,1],[3,-3,1],[3,3,1]])@g.w[i])
        ratio=max(.004,abs(v0-v1))
        penalty=alpha[i]*4.36*(outer(c,c)/ratio+ratio*outer(E,E))
        change_cost=area[i]*(-2*outer(c[None,:],change@coord.T)-penalty)
        shadow[int(i)]=dict(U=F,transfer=Mtransfer(coord@pair),loss=change_cost,
                base=area[i]*outer(d,x+y-2*nominal),ratio=ratio)
    return dict(q=q,A=norm_cost,light=R,features=Z,regular=np.flatnonzero(reg),dst=g.dst,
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
    temp=top.var(corr.shape[1]*(corr.shape[1]+1))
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
        if k in (2,3):
            share=a[:,[1,2]]if k==2 else -a[:,[0,2]]
            extra=[(temp,spa.kron(spa.csr_matrix(share),spa.csr_matrix(part['transfer'])))]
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
    for p in range(1+data['dst'].max()):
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
        if k in (2,3):
            share=a[:,[1,2]]if k==2 else -a[:,[0,2]]
            add=d@data['faces'][k]['transfer']
            op.append((temp,(share[:,:,None]*add[:,None,:]).reshape(len(s),-1)))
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
    if i in (2,3):
        shared=z[:,[1,2]]if i==2 else -z[:,[0,2]]
        w-=unpack((shared@state['shift'])@f['transfer'].T)
    return w


def simplex(m,init=None):
    # Minimize a conditionally PSD quadratic on a simplex by visiting
    # its active subsets. No conclusion follows from numerical convergence.
    n=len(m)
    a=np.zeros(n)
    if init is None:
        a[int(np.argmin(np.diag(m)))]=1.
    else:
        a[:]=init
    for step in range(n*4):
        g=m@a
        val=a@g
        if val-g.min()<=1.e-8:
            break
        j=np.argmin(g)
        free=np.where(a>0)[0].tolist()
        if j not in free:
            free.append(j)
        idx=np.asarray(free)
        t=np.eye(len(free))[1:]-np.eye(len(free))[0]
        h=t@m[np.ix_(idx,idx)]@t.T
        p=np.linalg.lstsq(h,t@g[idx],rcond=1.e-12)[0]
        q=-p@t
        if len(q)==0 or g[idx]@q>=-1.e-10:
            break
        if np.min(q)<0:
            alpha=min(1.,float(np.min(a[idx][q<0]/(-q[q<0]))))
        else:
            break
        a[idx]=np.maximum(0.,a[idx]+q*alpha)
        a[a<1.e-11]=0.
        a/=a.sum()
    return a


def tightest(mats,u):
    # Congruence [1,z] -> [1,z-z*]. The centered quadratic is PSD on
    # sum-zero directions. For full feasibility, also need one supporting
    # tangent nonnegative at every light ray.
    n=len(u)
    m=(u@mats)@u.T
    # Batched away-step on the simplex. Working set of rays is small.
    p=np.zeros((len(m),n))
    i=np.arange(len(m))
    p[i,np.argmin(np.diagonal(m,axis1=1,axis2=2),axis=1)]=1.
    for step in range(84):
        g=(m@p[:,:,None])[:,:,0]
        val=(p*g).sum(1)
        margin=2*g.min(1)-val
        if step==83:
            break
        a=np.argmin(g,1)
        b=np.argmax(np.where(p>0,g,-np.inf),1)
        step_len=np.minimum(p[i,b],np.maximum(0.,g[i,b]-g[i,a])/np.maximum(1.e-12,m[i,a,a]+m[i,b,b]-2*m[i,a,b]))
        p[i,b]-=step_len
        p[i,a]+=step_len
    for k in np.where(margin<.01)[0]:
        boost=simplex(m[k],p[k])
        value=m[k]@boost
        new=2*value.min()-value@boost
        if new>margin[k]:
            p[k]=boost
            margin[k]=new
    return margin,p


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
