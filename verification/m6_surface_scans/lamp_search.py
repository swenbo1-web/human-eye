"""Fast adversary for a given slope box. Only returns conjectured counterexamples."""
import numpy as np
from paths import need
from itertools import product
import stroke as so


class Trial:
    def __init__(self,xyz,on,center,patch,radius):
        mask=np.any((xyz[:,2]!=on[:,2])[patch],axis=1)
        self.tri=patch[mask]
        self.nodes=np.unique(self.tri)
        ix={i:k for k,i in enumerate(self.nodes)}
        self.dst=np.array([[ix[i]for i in f]for f in self.tri])
        self.n=so.normals(xyz,self.tri)
        self.w=so.normals(on,self.tri)
        n0=center[self.tri]*1000.
        p,q,r=n0.transpose(1,0,2)
        self.v=np.cross(q-p,r-p)
        self.a=self.v[:,2].copy()*.5
        need((self.a>0).all())
        gradients=[]
        for i in range(3):
            m=n0.copy()
            m[:,i,2]+=radius[self.tri[:,i]]
            s,t,u=m.transpose(1,0,2)
            gradients.append(np.cross(t-s,u-s)-self.v)
        self.e=np.array(gradients).transpose(1,0,2)

    def estimate(self,directions,iterations):
        l=np.array(directions,dtype=float)
        l/=np.linalg.norm(l,axis=1)[:,None]
        x=np.maximum(self.n@l.T,0.)
        y=np.maximum(self.w@l.T,0.)
        delta=self.a[:,None]*(x-y)
        h=np.zeros((len(self.nodes),len(l)))
        best=h.copy()
        value=np.full(len(l),np.inf)
        for it in range(iterations+1):
            v=self.v[:,None,:]+np.einsum('fvi,fvd->fdi',self.e,h[self.dst])
            s=np.linalg.norm(v,axis=-1)
            t=v/s[:,:,None]
            z=np.einsum('fdi,di->fd',t,l)
            q=np.sum(delta*(x+y-2*np.maximum(0.,z)),axis=0)
            index=q<value
            best[:,index]=h[:,index]
            value[index]=q[index]
            if it==iterations:
                break
            dh=-2*((z>0)*delta/s)
            dz=l[None,:,:]-z[:,:,None]*t
            g=dh[:,None,:]*np.einsum('fvi,fdi->fvd',self.e,dz)
            h[:]=0.
            np.add.at(h,self.dst.ravel(),g.reshape(-1,len(l)))
            h=-np.sign(h)
        return value,best.T.astype(int)

    def seek(self,radius,live=False,seed=32,extra=7,keep=7):
        # Search x/y in [-radius,radius] with the last coordinate positive.
        space={(x,y)for x,y in product(range(-seed,seed+1),repeat=2)}
        for step in range(extra+1):
            z=seed*(2**step)
            if step:
                space={(2*x+u,2*y+v) for x,y in win for u,v in product(range(-1,2),repeat=2)
                       if abs(2*x+u)<=z and abs(2*y+v)<=z}
            pts=sorted(space)
            value=[]
            choices=[]
            for s in range(0,len(pts),180):
                cells=[(x*radius,y*radius,z)for x,y in pts[s:s+180]]
                scores,choices0=self.estimate(cells,0 if live else 2)
                value.extend(scores.tolist())
                choices.extend(choices0.tolist())
            idx=np.argsort(value)[:keep].tolist()
            win=[pts[i]for i in idx]
        x,y=win[0]
        return dict(point=(x*radius,y*radius,z),value=value[idx[0]],flags=choices[idx[0]])
