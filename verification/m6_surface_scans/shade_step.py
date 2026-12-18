"""Redistribute a one-axis stroke before committing a new preview.

The search sees the prior chart, the same instrument replies and the old
key. It never needs the hidden surface. All constraints are rechecked
after quantizing. A nonpositive search result makes no exclusion claim.
"""
import numpy as np
import itertools
import light_adjust as ba
import stroke,proof_io as io
from paths import need
import ray_split
import sky_challenge as sc
import lamp_search as lse
import agreement as ag
import mixture_seek

SIGNS=np.asarray(list(itertools.product((-1,1),repeat=3)))


def unit(n):
    return n/np.linalg.norm(n,axis=-1,keepdims=True)


def prob(m):
    x=np.asarray(m,float)
    return x/x[:,2].sum()


def grid(p,width,w=8):
    # Add intersections of the current horizons and the light square,
    # and internal intersections involving any active face. Truncation
    # for large meshes affects the search only.
    edges=np.array([[x,y,1.]for x,y in itertools.product((-width,width),repeat=2)])
    m=p[np.min(p@edges.T,axis=1)<0]
    rows=np.vstack(([[1,0,width],[0,1,width],[-1,0,width],[0,-1,width]],m))
    i,j=np.triu_indices(len(rows),1)
    z=np.cross(rows[i],rows[j])
    z=z[(abs(z[:,2])>0)&(np.max(abs(z[:,:2]),axis=1)<=width*abs(z[:,2]))]
    q=z/z[:,2:]
    if len(q)>1400:
        q=q[::(len(q)+1399)//1400]
    return np.unique(np.round(np.vstack([q,edges,[[0.,0.,1.]]]),13),axis=0)


def adverse(g,width,tries=4,seed=12):
    # Alternate searches over the light simplex and the target heights.
    # Generate several cuts per adversarial path, including weakly active
    # scenes. No floating-point search is used in place of certification.
    basis=grid(np.vstack([g.n,g.w,unit(g.v)]),width)
    flag=np.zeros(len(g.nodes))
    rng=np.random.default_rng(seed)
    x=np.maximum(0.,basis@g.n.T)
    y=np.maximum(0.,basis@g.w.T)
    s=np.sqrt(g.a)[None,:]
    for i in range(tries+1):
        t=unit(g.v+np.einsum('fvi,fv->fi',g.e,flag[g.dst]))
        if i:
            p=grid(t,width)
            b=np.vstack([basis,p])
            X=np.vstack([x,np.maximum(0,p@g.n.T)])
            Y=np.vstack([y,np.maximum(0,p@g.w.T)])
        else:
            b,X,Y=basis,x,y
        u=np.maximum(0.,b@t.T)
        a,d=(X-u)*s,(Y-u)*s
        if i==0:
            initial=ray_split.worst2(a,d)[0]
        else:
            initial=np.r_[prev[:len(basis)],np.zeros(len(b)-len(basis))]
            if initial.sum()<=0. or i%3==0:
                initial=ray_split.worst2(a,d)[0]
            else:
                initial/=initial.sum()
        probs,val,*_=ray_split.optimize(a,d,initial,100)
        lights=b[probs>0]*probs[probs>0,None]
        yield lights,flag,val
        prev=probs
        nf=np.array(sc.greedy(g,lights,[flag]+rng.choice([-1,1],size=(3,len(flag))).tolist()))
        if np.array_equal(nf,flag):
            break
        flag=nf


class Policy:
    def __init__(self,j,answers,previous,width,limit='point',n=1024):
        self.width=width
        self.j=j
        self.ans=answers
        self.old=previous
        self.q=q=ba.Rebalance(j,answers,previous,limit,n)
        u,J,_,faces=ba.fp.slopes(q.j,q.ids,ag.zero(q.j))
        self.u=u
        self.J=J
        self.faces=faces
        m=j.mm.copy()
        m[:,2]=0
        self.area=stroke.area(m,faces)
        xyz=q.point[faces]*1000.
        mat=np.linalg.inv(xyz[:,1:,:2]-xyz[:,:1,:2])@np.array([[1.,-1.,0.],[1.,0.,-1.]])
        points=xyz[:,None,:,2]+q.radius[faces][:,None,:]*SIGNS
        corners=np.einsum('bij,bkj->bki',mat,points)
        self.reach=np.maximum(abs(u[:,:2]).sum(-1),np.max(abs(corners).sum(-1),1))*width
        self.cost=0
        self.log=[]

    def smooth(self,threshold=1.):
        # Only active where the input, every permitted target and the
        # candidate have positive dot products against the entire cone.
        q=self.q
        hold=self.reach>=threshold-1.e-7
        freeze=np.isin(q.ids,np.unique(self.faces[hold]))
        q.additional.append((freeze.astype(float),0.))
        for a,b in itertools.product((-1,1),repeat=2):
            l=np.array([a,b,0])
            q.additional.extend(zip((l@self.J)[~hold],
                                (threshold/self.width-1.e-7-self.u@l)[~hold]))
        self.cost=int(sum(freeze))

    def add(self,key,goal,lights,margin):
        p=prob(lights)
        now=ba.displacement(self.j,key)[self.q.ids]
        u=self.u+self.J@now
        h=np.linalg.norm(u,axis=1)
        w=u/h[:,None]
        a=unit(self.u)
        v=stroke.normals(goal,self.faces)
        proj=w@p.T
        lum=lambda x:np.maximum(x@p.T,0.).sum(1)
        prior,target,new=map(lum,(a,v,w))
        f=self.area
        val=f@((prior-target)**2-(new-target)**2)
        guide=((proj>0)@p-new[:,None]*w)/h[:,None]
        grad=-2.*np.einsum('f,fk,fkj->j',f*(new-target),guide,self.J,optimize=True)
        scale=np.max(abs(grad))
        if scale>1.e-12:
            self.q.additional.append((-grad/scale,(val-margin-grad@now)/scale))
        return val

    def challenge(self,key,margin=.0002,tries=4,dual=False):
        q=self.q
        z=self.j.xyz.copy()
        z[:,2]=io.endpoint(self.j,key)
        g=lse.Trial(self.j.xyz,z,q.point,self.j.patch,q.radius)
        need(len(g.nodes)>0)
        def watch(p,flag):
            goal=q.point.copy()
            goal[g.nodes,2]+=.001*q.radius[g.nodes]*flag
            return self.add(key,goal,p,margin)
        low=None
        for p,flag,v in adverse(g,self.width,tries):
            val=watch(p,flag)
            need(abs(val-v)<1.e-8,(val,v))
            low=min(val,low if low is not None else val)
        if dual:
            scene=mixture_seek.seek(g,self.width,False,4)
            low=min(low,watch(scene['lights'],scene['flags']))
        return float(low)

    def solve(self):
        for _ in range(8):
            key,val=self.q.proposal()
            if val<.02099 or not self.q.repair(key):
                break
        else:
            raise ArithmeticError('normal rounding')
        return key,float(val)

    def generate(self,margin=.00035,rounds=16,tries=4,dual=False):
        q=self.q
        key=self.old
        for i in range(rounds):
            low=self.challenge(key,margin,tries,dual)
            key,nom=self.solve()
            self.log.append(dict(round=i,prior_worst=low,predicted=nom))
            if nom<.02099:
                return
            yield key
