"""Development optimizer for fixed sun directions with arbitrary powers.

At a given power mixture let each face choose a distribution on local
height triples. Price consistency of their common vertex means. A worst
distribution exposes a new supporting constraint for spatial reallocation.
All derivatives, signs and finite cuts are only a proposal.
"""
import itertools
import numpy as np
import shade_step as st
from paths import need


class Game:
    def __init__(self,policy,rays,sub=6):
        self.policy=ob=policy
        self.sub=sub
        self.lights=ln=np.asarray(rays,float)
        ln/=ln[:,2:]
        self.src=np.maximum(0,ob.u@ln.T/np.linalg.norm(ob.u,axis=1,keepdims=True))
        self.n=len(ob.faces)
        self.grid=grid=np.asarray(list(itertools.product(np.linspace(-1,1,sub+1),repeat=3)))
        j=ob.j
        m=ob.q.point[ob.faces]*1000.
        a,b,c=m.transpose(1,0,2)
        v=np.cross(b-a,c-a)
        variation=[]
        for side in range(3):
            z=m.copy()
            z[:,side,2]+=ob.q.radius[ob.faces[:,side]]
            a,b,c=z.transpose(1,0,2)
            variation.append(np.cross(b-a,c-a)-v)
        e=np.stack(variation,axis=1)
        vec=v[:,None,:]+np.einsum('fvi,kv->fki',e,grid)
        limit=abs(e@ln.T).sum(1)[:,None,:]/sub
        field=vec@ln.T
        t=st.unit(vec)@ln.T
        lo=np.where(field<-limit,0.,np.where(field>limit,t,np.minimum(t,0.)))
        eps=.59*np.sum(e*e,axis=(1,2))/(v[:,2]**2*sub*sub)*4.36
        self.hi=np.maximum(t,0)+eps[:,None,None]
        self.lo=lo-eps[:,None,None]
        self.init=np.tile(np.min(abs(grid),1)>.99999,(self.n,1))
        self.layout=[]
        for i in np.unique(ob.faces):
            f,r=np.where(ob.faces==i)
            self.layout.append(np.array(f*4+1+r,np.int32))

    def price(self,rows,active=None):
        import highspy
        vals=self.grid
        n=self.n
        act=self.init.copy()if active is None else active
        for turn in range(20):
            h=highspy.Highs()
            h.setOptionValue("output_flag",False)
            h.setOptionValue("threads",1)
            K=n*4
            cost=np.tile([-1.,0,0,0],n)
            v=np.full(K,1.e7)
            h.addCols(K,cost,-v,v,0,np.zeros(K+1,np.int32),np.zeros(0,np.int32),np.zeros(0))
            i,k=np.where(act)
            side=np.column_stack([np.ones(len(i)),vals[k]]).ravel()
            ix=(i[:,None]*4+np.arange(4)[None,:]).ravel().astype(np.int32)
            h.addRows(len(i),np.full(len(i),-1.e20),rows[i,k],len(side),np.arange(len(i)+1,dtype=np.int32)*4,ix,side)
            for idx in self.layout:
                h.addRow(0.,0.,len(idx),idx,np.ones(len(idx)))
            h.run()
            need(h.getModelStatus()==highspy.HighsModelStatus.kOptimal,'pricing LP unavailable')
            answer=h.getSolution()
            sol=np.asarray(answer.col_value).reshape(-1,4)
            e=rows-sol[:,1:]@vals.T
            score=e.min(1).sum()
            upper=sol[:,0].sum()
            if upper-score<.002:
                break
            act[np.arange(n)[:,None],np.argsort(e,axis=1)[:,:4]]=True
        weights=np.zeros_like(rows)
        weights[i,k]=-np.array(answer.row_dual[:len(i)])
        need(np.max(abs(weights.sum(1)-1.))<1.e-5)
        return score,upper,sol,weights,act

    def anchored(self,key):
        ob=self.policy
        x=st.ba.displacement(ob.j,key)[ob.q.ids]
        m=ob.u+ob.J@x
        n=np.linalg.norm(m,axis=1,keepdims=True)
        w=m/n
        proj=w@self.lights.T
        self.y=np.maximum(0.,proj)
        self.deriv=((self.lights[None,:,:]-proj[:,:,None]*w[:,None,:])*
                    (proj>0)[:,:,None]/n[:,None,:])
        self.x=x
        self.active=self.init.copy()

    def term(self,l,r):
        x,y=self.src,self.y
        z=x+y
        d=x-y
        base=.5*((d@l)*(z@r)+(d@r)*(z@l))
        cost=(d@l)[:,None]*r[None]+(d@r)[:,None]*l[None]
        weight=np.maximum(cost[:,None]*self.lo,cost[:,None]*self.hi).sum(2)
        return self.policy.area[:,None]*(base[:,None]-weight)*1.e6

    def update(self,r,margin):
        ob=self.policy
        lower,upper,sol,weights,self.active=self.price(self.term(r,r),self.active)
        target=np.where(((self.src-self.y)@r)[:,None]>=0.,self.hi@r,self.lo@r)
        average=np.sum(target*weights,axis=1)
        gradient=np.einsum('f,frj,r,fji->i',2*ob.area*(average-self.y@r),
                               self.deriv,r,ob.J,optimize=True)
        scale=np.abs(gradient).max()
        need(scale>1.e-10)
        ob.q.additional.append((-gradient/scale,(upper*1.e-6-gradient@self.x-margin)/scale))
        return float(lower*1.e-6),float(upper*1.e-6)

    def pursue(self,margin=.00010,rounds=19,other=0.):
        # At this stage the search sees neither a stored true target nor a camera score.
        ob=self.policy
        for i in range(rounds):
            key,predicted=ob.solve()
            if predicted<.02099:
                return
            self.anchored(key)
            pts=(.500,.497,.503,.490,.510)
            lows=[self.update(np.array([s,1.-s]),margin)for s in pts]
            geo=st.ba.displacement(ob.j,key)
            entry=dict(round=i,predicted=predicted,margin=min(z[0]for z in lows),
                    moved=int(np.count_nonzero(geo)),total=float(geo.sum()))
            if other>0.:
                entry['other_suns']=ob.challenge(key,other)
            ob.log.append(entry)
            yield key
