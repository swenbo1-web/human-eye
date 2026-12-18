"""Search for adverse illumination. Numerical candidates, not certificates."""
from pathlib import Path
import sys,os,itertools
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
from paths import need
import several as ms


def mix(g,pairs,weights,it=2):
    # Sum the two incident directions *after* each cosine is clamped.
    n=len(pairs)
    u=np.zeros((len(g.nodes),n))
    best=u.copy()
    value=np.full(n,np.inf)
    p,q=pairs.transpose(1,0,2)
    def irrad(m):
        return np.maximum(m@p.T,0.)*weights+np.maximum(m@q.T,0.)*(1.-weights)
    x,y=irrad(g.n),irrad(g.w)
    delta=g.a[:,None]*(x-y)
    for step in range(it+1):
        v=g.v[:,None,:]+np.einsum('fvi,fvd->fdi',g.e,u[g.dst])
        s=np.linalg.norm(v,axis=-1)
        t=v/s[:,:,None]
        ip=np.einsum('fdi,di->fd',t,p)
        iq=np.einsum('fdi,di->fd',t,q)
        z=np.maximum(ip,0.)*weights+np.maximum(iq,0.)*(1.-weights)
        phi=np.sum(delta*(x+y-2*z),axis=0)
        ok=phi<value
        best[:,ok]=u[:,ok]
        value[ok]=phi[ok]
        if step==it:
            break
        dz=((ip>0)*weights)[:,:,None]*p+((iq>0)*(1-weights))[:,:,None]*q-z[:,:,None]*t
        k=(-2*delta/s)[:,None,:]*np.einsum('fvi,fdi->fvd',g.e,dz)
        u[:]=0.
        np.add.at(u,g.dst.ravel(),k.reshape(-1,n))
        u=-np.sign(u)
    return value,best.T.astype(int)


def choose(g,coords,sz,it=2):
    all_phi=[]
    all_flags=[]
    for i in range(0,len(coords),128):
        c=np.asarray(coords[i:i+128],dtype=float)/sz
        pairs=np.ones((len(c),2,3))
        pairs[:,:,:2]=c[:,:4].reshape(-1,2,2)
        values,flags=mix(g,pairs,c[:,4],it)
        all_phi.extend(values.tolist())
        all_flags.extend(flags.tolist())
    return np.asarray(all_phi),all_flags


def grid(g,width,scale=32):
    # Optimize two coefficients exactly on the nominal quadratic restricted
    # to each grid pair, using the boundary if the quadratic is concave.
    p=np.array([[a/scale,b/scale,1.]for a,b in itertools.product(range(-width*scale,width*scale+1,8),repeat=2)])
    lum=lambda n:np.maximum(0.,n@p.T)
    t=lum(g.v/np.linalg.norm(g.v,axis=1)[:,None])
    x,y=lum(g.n)-t,lum(g.w)-t
    mat=(x.T*g.a)@x-(y.T*g.a)@y
    d=np.diag(mat)
    u=d[:,None]+d[None,:]-mat-mat.T
    w=np.clip((d-mat)/np.where(u<=0,1,u),0,1)
    w=np.where(u>0,w,d[None,:]>d[:,None])
    f=w*w*u+2*w*(mat-d)+d
    a,b=np.triu_indices(len(p))
    best=np.argsort(f[a,b])[:1200]
    return sorted({tuple(round(x*scale)for x in (*p[i,:2],*p[l,:2],w[i,l]))
                   for i,l in zip(a[best],b[best])})


def seek(g,width,measured,steps=9,keep=10):
    sz=32
    v=grid(g,width,sz)
    def allowed(c,s):
        return 0<=c[4]<=s and all(-width*s<=w<=width*s for w in c[:4])
    for k in range(steps+1):
        x,f=choose(g,v,sz,0 if measured else 3)
        ids=np.argsort(x,kind='stable')[:keep]
        win=[v[i]for i in ids]
        if k==steps:
            break
        # Coordinate sweeps and coupled weight-position perturbations.
        jump=max(1,4>>k)
        if k>=2:
            sz*=2
            win=[tuple(2*z for z in c)for c in win]
        off=[p for p in itertools.product((-jump,0,jump),repeat=5)if p.count(0)>=3]
        v=sorted({b for w in win for p in off if allowed(b:=tuple(r+s for r,s in zip(w,p)),sz)})
    a,b,c,d,e=win[0]
    return dict(value=float(x[ids[0]]),flags=f[ids[0]],
                lights=[[a*e,b*e,sz*e],[c*(sz-e),d*(sz-e),sz*(sz-e)]])


if __name__=='__main__':
    for row in ms.cases():
        for scope in [True,False]:
            n,m=ms.whole(row,3,scope)
            if m==0:
                continue
            record=seek(ms.trial(row,scope),3,scope,5)
            print(row[0],scope,m,round(record['value']*1e6,4),flush=True)
