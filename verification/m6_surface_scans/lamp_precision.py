"""Refine active exposure prices near angular boundaries.

Projection onto the two-dimensional feasible slope figure gives proposals
only. The replay uses a full rational outer polygon and an upper envelope
over the entire polygon, irrespective of the separation heuristic.
"""
import numpy as np
import relief_exchange as ex
from paths import need


def pressure(v,states,w):
    price=np.asarray(w['face'])
    cost=np.zeros(len(states))
    for z in w['images']:
        p=z['weight']
        if p>0:
            i=states.index(dict(point=z['point'],samples=z['samples']))
            cost[i]+=p
    return price,cost


def radial(v,states,w,size=288,depth=11,refine=15,extra=None):
    """Worst slope and radial fraction, for a fixed slope price and a few active lamps."""
    price,cost=pressure(v,states,w)
    idx=cost>0
    beam=v.lights_unit[idx]
    weight=cost[idx]
    before=(v.pre[:,idx]*weight).sum(axis=1)[:,None]
    reference=v.radiance[:,idx]
    def value(t):
        n=v.N[:,None,:]+t@v.B.transpose(0,2,1)
        new=np.maximum(0.,(n@beam.T)/np.linalg.norm(n,axis=2)[:,:,None])
        side=((new-reference[:,None,:])**2@weight)
        out=(before-side)*v.area[:,None]-(t*price[:,None,:]).sum(axis=2)
        return out if extra is None else out-extra(t)
    rays=ex.rp.directions(size)
    dirs=np.broadcast_to(rays,(v.n,size,2))
    cap=v.radial(dirs)
    vec=cap[:,:,None]*dirs
    p=np.arange(depth+1,dtype=float)/depth
    z=np.empty((v.n,size,len(p)))
    for k,h in enumerate(p):
        z[:,:,k]=value(vec*h)
    # Begin with a coarsely separated family to avoid selecting just one
    # of two maximizing facets in the local convexification.
    chunks=12
    slab=size//chunks
    need(slab*chunks==size)
    ix=z.reshape(v.n,chunks,slab*len(p)).argmax(axis=2)
    heights=p[ix%len(p)]
    arc=(ix//len(p)+np.arange(chunks)*slab)*(2*np.pi/size)
    da,dr=2*np.pi/size,1/depth
    for it in range(refine):
        angles=arc[:,:,None]+da*np.tile([-1.,0.,1.],3)
        scale=np.clip(heights[:,:,None]+dr*np.repeat([-1.,0.,1.],3),0.,1.)
        unit=np.stack([np.cos(angles),np.sin(angles)],axis=-1).reshape(v.n,-1,2)
        u=unit*(scale.reshape(v.n,-1)*v.radial(unit))[:,:,None]
        merit=value(u).reshape(v.n,chunks,-1)
        where=np.arange(v.n)[:,None],np.arange(chunks),merit.argmax(axis=2)
        arc=angles[where]
        heights=scale[where]
        if it<refine-1:
            da*=.62
            dr*=.62
    raw=u.reshape(v.n,chunks,9,2)[where]
    score=merit[where]
    # At a face with two fixed vertices the direction set can be a
    # single ray. Reconstruct these rays with exact zero differences;
    # atan2 followed by sin/cos would perturb an equality by one ulp.
    exact=np.array([[-1.,-1.],[1.,0.],[0.,1.],[1.,1.],[-1.,0.],[0.,-1.]])
    e=np.broadcast_to(exact,(v.n,6,2))
    extreme=e*v.radial(e)[:,:,None]
    t=np.arange(depth+1,dtype=float)[None,None,:]/depth
    ray=np.broadcast_to(t,(v.n,6,depth+1))
    for it in range(refine):
        u=(extreme[:,:,None,:]*ray[:,:,:,None]).reshape(v.n,-1,2)
        y=value(u).reshape(*ray.shape)
        ind=np.arange(v.n)[:,None],np.arange(6),y.argmax(axis=2)
        peak=y[ind]
        radial=ray[ind]
        ray=np.clip(radial[:,:,None]+(.6**it/depth)*np.array([-1.,0.,1.]),0.,1.)
    return np.concatenate([raw,extreme*radial[:,:,None]],axis=1),np.hstack([score,peak])


def active(v,states,cells,w,n,rr):
    prices,weights=pressure(v,states,w)
    add,values=radial(v,states,w,size=n,depth=10,refine=rr)
    cost=0.
    worst=0.
    for f,((points,render),x,z)in enumerate(zip(cells,add,values,strict=True)):
        known=max(0.,np.max(render@weights-points@prices[f],initial=0.))
        valid=z>known+1.e-11
        d=max(0.,np.max(z,initial=0.)-known)
        cost+=d
        worst=max(worst,d)
        if np.any(valid):
            cells[f]=(np.vstack([points,x[valid]]),np.vstack([render,v.effects(f,x[valid])]))
    return cost,worst


def instrument(v,item):
    y=np.array(item['probe'])
    v.probes(ex.stroke.encode(v.j,y),y)
    return [dict(point=u['point'],samples=u['samples'])for u in item['witness']['images']],y


def candidates(v,states,y,density=30,extra=7):
    k=ex.stroke.encode(v.j,y)
    src=v.input.xyz.copy()
    src[:,2]=ex.post.io.endpoint(v.input,k)
    p=ex.rp.lamp_search.Trial(v.input.xyz,src,v.center,v.input.patch,v.radius)
    seen=set(tuple(t['point'])for t in states)
    for seed in (density,density+5):
        a=p.seek(3,seed=seed,extra=extra)
        seen.add(tuple(a['point']))
    lights=sorted(seen)
    values,shifts=p.estimate(lights,5)
    scored=[]
    for i in np.argsort(values):
        z=dict(point=list(lights[i]),samples=[[int(b),int(h)]for b,h in zip(p.nodes,shifts[i])if h])
        if z not in states and values[i]<-1.e-9:
            scored.append(z)
        if len(scored)>=5:
            break
    return min(values),scored


def price(v,states,y,n=288,times=4):
    v.lights(states)
    cells=v.sample(240,8)
    gap=1.
    result=[]
    for _ in range(times):
        w,u,tr=v.optimize(cells,cap=85,tol=.00000002,maximum=2.)
        nm=tr[-1]
        gap,hi=active(v,states,cells,w,n,20)
        current=nm[1]+nm[2]
        result.append((current,float(gap),float(hi),w,u))
        if gap<5.e-7:
            break
    return result


def rounds(j,ans,item,steps=4):
    v=ex.rp.Envelope(j,ans,ex.ag.zero(j))
    ex.fixed(v)
    states,y=instrument(v,item)
    for k in range(steps):
        group=price(v,states,y,times=5)
        best=min(group,key=lambda x:x[0]+x[1])
        cost,estimate,high,w,y=best
        probe,more=candidates(v,states,y)
        yield w,y,dict(cost=cost,support=estimate,max_face=high,light=float(probe),
                       states=len(states),new=len(more),iterations=[list(h[:3])for h in group])
        states.extend(more)
        if not more and k>1:
            break
        v.probes(ex.stroke.encode(v.j,y),y)
