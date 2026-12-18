"""Algorithms for proposals only. All signs and bounds verified by edge_cover."""
import numpy as np
import edge_cover as ec
import slope_prices as sq
import terminator as tm
from paths import need

ex=sq.ex
sc=ec.sc


def grow(v,z,high=11):
    anchors=[]
    for f,p in enumerate(z):
        extra=[p]
        xx,xy,yy,x,y,c=[d[f]for d in v.curves]
        s,t=p
        residual=2*(x*s+y*t)-xx*s*s-2*xy*s*t-yy*t*t
        gx=xx*s+xy*t-x
        gy=xy*s+yy*t-y
        norm=np.hypot(gx,gy)
        relative=residual/(norm+1.e-20)
        for index in np.argsort(relative)[:2]:
            if relative[index]>.0025 or norm[index]<1.e-15:
                continue
            tan=np.array([-gy[index],gx[index]])/norm[index]
            for a in range(high):
                for side in (-1,1):
                    q=p+(.000035*1.84**a)*side*tan
                    for _ in range(3):
                        r,h=q
                        left=xx[index]*r+xy[index]*h
                        right=xy[index]*r+yy[index]*h
                        violation=(left-2*x[index])*r+(right-2*y[index])*h
                        delta=np.array([left-x[index],right-y[index]])
                        q=q-delta*(.5*violation/max(1.e-18,delta@delta))
                    extra.append(q)
        anchors.append(extra)
    return anchors


def keys(v,z,b):
    return [[[int(round(x*b.L)),int(round(y*b.L))]for x,y in row]for row in grow(v,z)]


def local(v,y):
    u=np.r_[y,0.][v.mapping]
    return u[:,1:]-u[:,:1]


def check(v,w,y,route=(),settings=(1100,22000,6)):
    b=sc.Bound(v.input,v.answers,w)
    ec.qc.force(b,v.m.closure()['layers'])
    quad=ec.qc.edges(b,w['curves'])
    anchors=keys(v,local(v,y),b)
    out,parts=ec.charge(b,quad,route,anchors,*settings)
    return dict(price=w,anchors=anchors,settings=list(settings),bound=out),parts


def initial(j,s,b,pack=None):
    v=ex.rp.Envelope(j,s,ex.ag.zero(j))
    ex.fixed(v)
    states,y=sq.lp.instrument(v,b)
    if pack and 'chosen'in pack:
        cell=pack['series'][pack['chosen']]
        for item in cell['price']['images']:
            d=dict(point=item['point'],samples=item['samples'])
            if d not in states:
                states.append(d)
        y=np.array(cell['y'])
        v.probes(ex.stroke.encode(v.j,y),y)
    return v,states,y


def challenge(v,states,y,top=7):
    # Add independent grazing directions and their own adverse targets.
    h=ex.stroke.encode(v.j,y)
    field=tm.rays(v.input,v.answers,h)
    active=[x['point']for x in states]
    selected=tm.separate(field,active)
    coarsest=field.seek(3,seed=38,extra=6)['point']
    dirs=np.asarray([*active,coarsest,*[g['point']for _,g in selected[:3]]])
    scores,f=field.estimate(dirs,6)
    need(len(scores))
    new=[]
    for i in np.argsort(scores):
        if scores[i]>-1.e-9:
            break
        d=dict(point=dirs[i].tolist(),
               samples=[[int(t),int(a)]for t,a in zip(field.nodes,f[i])if a])
        if d not in states+new:
            new.append(d)
        if len(new)==top:
            break
    return float(min(scores)),new


def iterations(v,states,cycles=5,route=(),clip=.008,rounds=22):
    history=[]
    for t in range(cycles):
        v.lights(states)
        search=Branch(v,clip,route) if route else sq.Pricing(v,clip=clip)
        search.h.setOptionValue('primal_feasibility_tolerance',2.e-9)
        search.h.setOptionValue('dual_feasibility_tolerance',2.e-9)
        w,y,note=search.propose_all(rounds)
        value,add=challenge(v,states,y)
        record=dict(y=y.tolist(),price=w,data=note,loss=float(value),add=add)
        history.append(record)
        yield record
        states.extend(add)
        v.probes(ex.stroke.encode(v.j,y),y)
        if not add and t>=2:
            break


class Branch(sq.Pricing):
    """Condition local slope columns on a finite list of edge tests.

    Route constraints only change the affected faces. Their feasible set
    may no longer contain zero. A negative local intercept must be allowed.
    """
    def __init__(self,v,clip,route):
        super().__init__(v,clip=clip)
        self.route=route
        sample=dict(probe=v.probe.tolist(),goal=v.adv,face=np.zeros((v.n,2)).tolist(),
                    images=[dict(point=[0,0,1],weight=0.,samples=[])])
        b=sc.Bound(v.input,v.answers,sample)
        ec.qc.force(b,v.m.closure()['layers'])
        self.parts={}
        self.current=[]
        for f,num in enumerate(b.faces):
            lines=ec.constraints(b,num,route)
            if not lines:
                continue
            domain=ec.domain(b,num,route,[],8)
            if len(domain)==0:
                raise ArithmeticError('empty local domain')
            points=np.array(domain,dtype=float)/b.L
            self.parts[f]=points
            target=2*v.n+f
            need(self.h.changeColBounds(target,-10.,10.)==self.ok)
        need(self.parts)

    def constraints(self,f,branch):
        v=self.v
        exposure=v.effects(f,branch)
        if not len(branch):
            return np.empty((0,self.size))
        out=np.zeros((len(branch),self.size))
        out[:,2*f:2*f+2]=-branch
        out[:,2*v.n+f]=-1.
        out[:,self.d:self.p]=exposure
        out[:,self.p:]=-sq.squared(branch)@self.T[f]
        return out

    def store(self,cells):
        first=[]
        for f,cloud in self.parts.items():
            # Interior cloud and boundary columns. Feasibility of a trial
            # point is unimportant: the final bound is checked on the full
            # rational set, including every point missed by this heuristic.
            center=cloud.mean(axis=0)
            if len(cloud)>1:
                dense=np.concatenate([cloud,np.roll(cloud,1,axis=0)*.5+.5*cloud])
            else:
                dense=cloud
            if len(dense)<128:
                a=np.linspace(0.,1.,65)[:,None,None]
                dense=(a*dense+(1.-a)*np.roll(dense,1,axis=0)).reshape(-1,2)
            r=np.linspace(0,1,23)[:,None,None]
            choices=(r*dense+(1.-r)*center).reshape(-1,2)
            cells[f]=choices,self.v.effects(f,choices)
            first.extend(self.constraints(f,np.asarray([center])))
        first=np.asarray(first)
        self.add(first,np.zeros(len(first)))
        super().store(cells)

    def propose(self,active=False):
        if not active:
            return super().propose()
        v=self.v
        def cost(x):
            return (sq.squared(x)*self.q[:,None,:]).sum(axis=2)
        u,val=sq.lp.radial(v,v.S,self.witness,size=240,depth=11,refine=20,extra=cost)
        cuts=[]
        gap=0.
        for f in range(v.n):
            if f in self.parts:
                t=self.X[f]
                values=self.Y[f]@self.l-t@self.r[f]-self.R[f]@self.q[f]
                index=int(np.argmax(values))
                branch=t[index:index+1]
                error=values[index]-self.c[f]
            else:
                error=val[f].max()-self.c[f]
                branch=np.unique(u[f,val[f]>self.c[f]+1.e-9],axis=0)
            if error>1.e-9:
                gap+=error
                cuts.extend(self.constraints(f,branch))
        self.add(np.asarray(cuts),np.zeros(len(cuts)))
        return gap,len(cuts)
