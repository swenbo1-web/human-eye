"""Price one binary split decision per shared edge, coupled to local face tilings."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
import cones
import refine_prices as rp
import refine_cones as rc
import density_audit as da
from paths import need

Q=1<<24


def options(face,mid,m):
    # Cyclic order and the first pattern follow mesh_grid.midpoint.
    n=m.bit_count()
    if not n:
        return [[face]]
    if n==3:
        a,b,c=face
        i,j,k=mid
        out=[[(a,i,k),(b,j,i),(c,k,j),(i,j,k)]]
        for h in range(3):
            a,b,c=face[h:]+face[:h]
            i,j,k=mid[h:]+mid[:h]
            out.append([(a,i,k),(i,b,j),(i,j,c),(i,c,k)])
        return out
    h=([1,2,4]if n==1 else [3,6,5]).index(m)
    a,b,c=face[h:]+face[:h]
    i,j,k=mid[h:]+mid[:h]
    if n==1:
        return [[(a,i,c),(i,b,c)]]
    return [[(i,b,j),(a,i,c),(i,j,c)],[(i,b,j),(a,i,j),(a,j,c)]]


def admitted(R,p,m,cells):
    if not all(R.good(t) for t in cells):
        return False
    return not any(i in R.unusable for t in cells for i in t)


def code(mid,keep):
    return sum((1<<i)for i,z in enumerate(mid)if z in keep)


class Board:
    def __init__(self,R):
        self.R=R
        self.active=sorted(R.considered())
        self.faces=list(map(tuple,R.j.tri.tolist()))
        self.ids={tuple(pair[::2]):i for i,pair in enumerate(R.P.tolist())
                  if pair[0]==pair[1]<pair[2]==pair[3]}
        self.mid={p:tuple(self.ids[tuple(sorted(e))]for e in rp.cycle(self.faces[p])) for p in self.active}
        self.edges=sorted(set(v for a in self.mid.values()for v in a))
        need(self.edges==sorted(self.ids.values()))
        self.around={p:tuple(self.ids.get(tuple(sorted(e)))for e in rp.cycle(self.faces[p]))
                     for p in set().union(*(R.star[v]for v in self.edges))}
        self.protected=set(map(int,R.j.risk))
        self.forbid={v for v in self.edges if self.protected & R.star[v]}
        self.allowed={}
        for p in self.active:
            grant={}
            for m in range(8):
                if any(v in self.forbid for i,v in enumerate(self.mid[p])if m>>i&1):
                    continue
                for cells in options(self.faces[p],self.mid[p],m):
                    if admitted(R,p,m,cells):
                        grant[m]=cells
                        break
            need(0 in grant)
            self.allowed[p]=grant
        self.W=len(self.edges)+1

    def longest(self):
        def length(v):
            i,j=self.R.P[v][::2]
            return sum((x-y)**2 for x,y in zip(self.R.x0[i],self.R.x0[j]))
        return sorted(set(max(self.mid[p],key=length) for p in self.active))

    def emit(self,choice,default=False):
        R=self.R
        ids=set(choice)
        mask=np.r_[np.ones(R.j.n,bool),np.zeros(len(R.P)-R.j.n,bool)]
        mask[choice]=True
        ix=mask.cumsum()-1
        raw=[]
        parent=[]
        hits=lost=0
        for p,t in enumerate(self.faces):
            cells=[t]
            if p in self.around:
                mids=self.around[p]
                m=code(mids,ids)
                if m:
                    cells=options(t,mids,m)[0]
                    if p in self.mid:
                        hits+=1
                        if not default:
                            cells=self.allowed[p][m]
                        if not admitted(R,p,m,cells):
                            lost+=1
            raw.extend(cells)
            parent.extend([p]*len(cells))
        raw=np.asarray(raw,'i4')
        need(mask[raw].all())
        T=ix[raw].astype('i4')
        p=np.asarray(parent,'i4')
        da.mapping(T,p,R.P[mask],R.j.tri,R.j.n)
        return mask,T,p,hits,lost

    def masks(self,fixed,p):
        return [m for m in self.allowed[p]if all(v not in fixed or (m>>i&1)==fixed[v]
                                               for i,v in enumerate(self.mid[p]))]

    def cap(self,fixed,price):
        # Add the edge consensus equations to the objective. Maximise
        # independently over each face and over each shared split bit.
        need(len(price)==3*len(self.active)and all(type(d)is int for d in price))
        edge={v:-Q for v in self.edges}
        h=0
        for a,p in enumerate(self.active):
            for i,v in enumerate(self.mid[p]):
                edge[v]+=price[3*a+i]
            h+=max((Q*self.W if m else 0)-sum(price[3*a+i] for i in range(3)if m>>i&1)
                   for m in self.masks(fixed,p))
        h+=sum(edge[v]*fixed[v] if v in fixed else max(0,edge[v])for v in self.edges)
        return h//Q

    def lp(self,fixed,integers=False):
        import highspy as hp
        H=cones.make_solver()
        bad=hp.HighsStatus.kError
        n=len(self.edges)
        lhs=np.tile(np.array([0.,0.,0.,1.]),len(self.active))
        cost=[1.]*n
        ids={u:i for i,u in enumerate(self.edges)}
        cols=[[]for _ in ids]
        lo=[fixed.get(v,0)for v in self.edges]
        hi=[fixed.get(v,1)for v in self.edges]
        for a,p in enumerate(self.active):
            for i,v in enumerate(self.mid[p]):
                cols[ids[v]].append((4*a+i,-1))
            for m in self.masks(fixed,p):
                cols.append([(4*a+3,1)]+[(4*a+i,1)for i in range(3)if m>>i&1])
                lo.append(0)
                hi.append(1)
                cost.append(-self.W if m else 0)
        ind,val=zip(*(x for col in cols for x in col))
        ptr=np.r_[0,np.cumsum(list(map(len,cols)))].astype('i4')
        need(H.addRows(len(lhs),lhs,lhs,0,[],[],[])!=bad)
        need(H.addCols(len(cols),np.asarray(cost,'d'),np.array(lo,'d'),np.array(hi,'d'),
                       len(ind),ptr,np.array(ind,'i4'),np.array(val,'d'))!=bad)
        if integers:
            need(H.changeColsIntegrality(n,np.arange(n,dtype='i4'),np.ones(n,np.uint8))!=bad)
            H.setOptionValue('mip_rel_gap',0.)
        need(H.run()!=bad and H.getModelStatus()==hp.HighsModelStatus.kOptimal)
        sol=H.getSolution()
        x=np.asarray(sol.col_value[:n])
        keep=[v for i,v in enumerate(self.edges)if x[i]>.5]
        f=-H.getObjectiveValue()
        if integers:
            return keep
        w=(-np.asarray(sol.row_dual)).reshape(-1,4)[:,:3].ravel()
        price=np.rint(w*Q).astype('i8').tolist()
        bound=self.cap(fixed,price)
        index=[(abs(t-.5),v)for v,t in zip(self.edges,x)if min(t,1-t)>1.e-6]
        return f,price,bound,keep,min(index)[1]if index else None

    def value(self,choice):
        keep=set(choice)
        need(keep.issubset(self.edges)and len(keep)==len(choice))
        hit=0
        for p in self.active:
            m=code(self.mid[p],keep)
            need(m in self.allowed[p])
            hit+=int(m>0)
        return hit*self.W-len(choice)
