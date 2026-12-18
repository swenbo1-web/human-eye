"""Restore a small interior margin after a price relaxation.

Alternate adversarial solar directions and shared height errors. Retain
a bundle of adverse scenes, linearize their true normalized losses, and
take a trust-region step. This is a numerical proposal, never a certificate.
"""
import numpy as np
import light_adjust as ba
import radiance_price as rp
import lamp_search
import agreement as ag
import stroke
import proof_io as io
import reilluminate as ri
from paths import need


def stage(v,y):
    h=stroke.encode(v.j,y)
    on=v.j.xyz.copy()
    on[:,2]=io.endpoint(v.j,h)
    probe=lamp_search.Trial(v.j.xyz,on,v.center,v.j.patch,v.radius)
    rays=probe.seek(3,seed=22,extra=5)
    return h,probe,rays


class Bundle:
    def __init__(self,j,answers,view):
        self.recheck=ri.Issue(j,answers,ag.zero(j),view,3,'original')
        self.m=self.recheck.m
        self.j=self.m.jobs[0]
        self.full=j
        self.ans=answers
        self.view=view
        self.q=ba.Rebalance(j,answers,ag.zero(j),limit='original',n=2048)
        self.v=rp.Envelope(j,answers,ag.zero(j))
        self.faces=j.tri[j.actual_faces]
        self.ids=self.q.ids
        self.local=self.j.index[self.ids]
        self.states={}
        self.gallery={}
        self.logs=[]
        self.u,self.J,_,order=ba.fp.slopes(self.j,self.ids,ag.zero(self.j))
        plane=self.j.mm.copy()
        plane[:,2]=0.
        self.area=stroke.area(plane,order)
        need(self.area.min()>0)
        self.current=self.u/np.linalg.norm(self.u,axis=1)[:,None]
        self.faces=order
        self.unit=1.

    def acquire(self,y,memo):
        h,probe,ray=stage(self.v,y)
        directions=list(dict.fromkeys([tuple(ray['point'])]+list(self.gallery)+[tuple(d)for d in memo]))
        values,best=probe.estimate(directions,4)
        for index in np.argsort(values)[:14]:
            key=directions[index]
            self.gallery[key]=True
            names=tuple((int(i),int(a))for i,a in zip(probe.nodes,best[index])if a)
            label=key,names
            if label not in self.states:
                source=self.v.center.copy()
                for i,s in names:
                    source[i,2]+=.001*self.v.radius[i]*s
                r=np.array(key,dtype=float)
                r/=np.linalg.norm(r)
                g=np.maximum(0.,stroke.normals(source,self.faces)@r)
                self.states[label]=r,g
        self.v.probes(h,y)
        return min(values)

    def rays(self,x):
        u=self.u+self.J@x
        length=np.linalg.norm(u,axis=1)
        w=u/length[:,None]
        rays,target=map(np.array,zip(*self.states.values()))
        base=np.maximum(0,rays@self.current.T)
        proj=rays@w.T
        delta=np.maximum(0,proj)-target
        val=((base-target)**2-delta**2)@self.area
        grad=(rays[:,None,:]-proj[:,:,None]*w)/length[:,None]
        factor=(-2*self.area*delta)*(proj>0)
        g=np.einsum('kf,kfj,fji->ki',factor,grad,self.J,optimize=True)
        return val,g

    def trial(self,x,rad,goal):
        q=self.q
        H=q.P
        pv,dv=self.rays(x)
        g=self.v.g[self.local]
        q.bounds=[(g@H,self.v.bias-goal)]
        q.bounds.extend((grad@H*self.unit,(v-grad@x)*self.unit)for v,grad in zip(pv,dv))
        B=np.eye(len(x))
        cap=np.r_[x+rad,rad-x]
        I=np.vstack([B,-B])
        for _ in range(50):
            A,b,_=q.active.problem()
            sol,val=q.best(np.vstack([A,I]),np.r_[b,cap])
            pt=H@sol
            if not q.active.separate(pt):
                break
        else:
            raise ValueError('unsettled direction')
        h=q.layout.encoded(q.ids,ba.tr.inner_key(q.m.jobs,q.ids,pt))
        return h,val

    def solve(self,start,rays,steps=16,offset=.000125):
        x=np.zeros(len(self.j.free))
        x[self.local]=start[self.local]
        rad=.002
        best=-1.
        anchor=x.copy()
        measured=set()
        for i in range(steps):
            self.acquire(x,rays)
            guards,derivs=self.rays(x[self.local])
            gain=float(self.v.bias+self.v.g@x)
            margin=min(float(min(guards))*self.unit,gain-.021-offset)
            item=dict(iteration=i,trust=rad,states=len(self.states),objective=margin,
                      worst=float(min(guards)),gain=gain)
            self.logs.append(item)
            if i and margin>0:
                h=self.q.layout.encoded(self.j.free,stroke.encode(self.j,x))
                if h.tobytes()not in measured:
                    measured.add(h.tobytes())
                    info,record=self.recheck.reason(h)
                    item['checked']=info
                    if record:
                        return record
            if margin>=best-1.e-7:
                best=margin
                anchor=x.copy()
            elif i:
                anchor_val=min(min(self.rays(anchor[self.local])[0])*self.unit,
                               self.v.bias+self.v.g@anchor-.021-offset)
                if margin<anchor_val:
                    x=anchor.copy()
                    rad=max(2.e-6,rad*.55)
                    best=anchor_val
                else:
                    best=margin
                    anchor=x.copy()
            if i and i%3==0:
                rad=max(2.e-6,rad*.62)
            for _ in range(6):
                h,lp=self.trial(x[self.local],rad,.021+offset)
                if not self.q.repair(h):
                    break
            item['predict']=float(lp)
            x=ba.displacement(self.j,h)[self.j.free]
        return None
