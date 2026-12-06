"""Angle-defect measurements on an ordered, connected triangle surface. Lengths use source world units."""
from heapq import heappop,heappush
import math
import numpy as np

RADII=(.01,.02,.04)
MAX_FACES=4096
class Surface:
    def __init__(self,vertices,triangles):
        self.v=v=np.asarray(vertices,dtype=np.float64)
        self.f=f=np.asarray(triangles,dtype=np.int64)
        if v.ndim!=2 or v.shape[1]!=3 or f.ndim!=2 or f.shape[1]!=3 or not 0<len(f)<=300000 or not 0<len(v)<=160000 or not np.isfinite(v).all() or f.min()<0 or f.max()>=len(v):
            raise ValueError("invalid_or_oversize_ordered_source")
        nv=len(v);nf=len(f);ids=np.arange(nf)
        xyz=v[f]; area=np.linalg.norm(np.cross(xyz[:,1]-xyz[:,0],xyz[:,2]-xyz[:,0]),axis=1)*.5
        nfids=np.tile(ids,3)
        length=nv
        edges=np.concatenate([f[:,[i,(i+1)%3]] for i in range(3)])
        ends=np.sort(edges,axis=1);keys=ends[:,0]*length+ends[:,1];ix=np.argsort(keys,kind="stable")
        k,starts,counts=np.unique(keys[ix],return_index=True,return_counts=True)
        lo=k//length;hi=k%length;good=counts==2
        bad=np.zeros(nv,bool)
        bad[lo[~good]]=True;bad[hi[~good]]=True
        _,face_class,freq=np.unique(np.sort(f,axis=1),axis=0,return_inverse=True,return_counts=True)
        bad[f[(area<=0)|(freq[face_class.reshape(-1)]!=1)].ravel()]=True
        self.bad=bad;self.fan={}
        delta=np.full(nv,2*math.pi)
        for i in range(3):
            p=xyz[:,(i+1)%3]-xyz[:,i];q=xyz[:,(i+2)%3]-xyz[:,i]
            np.subtract.at(delta,f[:,i],np.arctan2(np.linalg.norm(np.cross(p,q),axis=1),np.einsum("ij,ij->i",p,q)))
        self.delta=delta
        source_ids=nfids[ix];left=source_ids[starts[good]];right=source_ids[starts[good]+1]
        parent=list(range(nf));size=[1]*nf
        def find(v):
            while parent[v]!=v:
                parent[v]=parent[parent[v]];v=parent[v]
            return v
        for x,y in zip(left.tolist(),right.tolist()):
            x,y=find(x),find(y)
            if x!=y:
                if size[x]<size[y]: x,y=y,x
                parent[y]=x;size[x]+=size[y]
        comp=np.array([find(i) for i in range(nf)])
        self.scales=np.sqrt(np.bincount(comp,weights=area))[comp];self.comp=comp
        flat=f.ravel();si=np.argsort(flat,kind="stable")
        self.inc=(np.r_[0,np.cumsum(np.bincount(flat,minlength=nv))],np.repeat(ids,3)[si])
        self.adj=[[] for _ in range(nv)]
        for a,b,w in zip(lo[good].tolist(),hi[good].tolist(),np.linalg.norm(v[lo[good]]-v[hi[good]],axis=1).tolist()):
            self.adj[a].append((b,w));self.adj[b].append((a,w))
    def valid(self,u,inc):
        if self.bad[u]:return False
        if u in self.fan:return self.fan[u]
        # A valid interior vertex has one circular link, also excluding bow-ties.
        link={}
        for face in self.f[inc].tolist():
            others=[v for v in face if v!=u]
            if len(others)!=2:return False
            a,b=others;link.setdefault(a,[]).append(b);link.setdefault(b,[]).append(a)
        if not link or any(len(l)!=2 for l in link.values()):self.fan[u]=False;return False
        seen=set();stack=[next(iter(link))]
        while stack:
            x=stack.pop()
            if x not in seen:seen.add(x);stack.extend(link[x])
        self.fan[u]=len(seen)==len(link);return self.fan[u]
    def measure(self,t,xyz):
        f=self.f;v=self.v;xyz=np.asarray(xyz,dtype=float);base=self.scales[t]
        if not base>0:return {"usable":False,"reason":"invalid_component","scales":[]}
        radii=np.asarray(RADII)*base;outer=2*radii[-1]
        q=[];dist={}
        for j in f[t]:
            j=int(j);d=float(np.linalg.norm(v[j]-xyz));dist[j]=d;heappush(q,(d,j))
        visited=set();dv=[];values=[];first_bad=float("inf");cut=float("inf");o,rows=self.inc
        while q:
            d,u=heappop(q)
            if d!=dist[u]:continue
            if d>outer:break
            inc=rows[o[u]:o[u+1]];new=set(map(int,inc))-visited
            if len(visited)+len(new)>MAX_FACES:cut=d;break
            visited.update(new)
            if not self.valid(u,inc):first_bad=min(first_bad,d);break
            dv.append(d);values.append(self.delta[u])
            for w,c in self.adj[u]:
                k=d+c
                if k<=outer and k<dist.get(w,math.inf):
                    dist[w]=k;heappush(q,(k,w))
        d=np.array(dv);z=np.array(values);tab=[]
        for radius in radii:
            x=d/radius;inner=(x<1);ann=(x>1)&(x<2)
            row={"r":float(radius),"core":int(inner.sum()),"ring":int(ann.sum())}
            if 2*radius>=first_bad:reason="boundary_or_nonmanifold"
            elif 2*radius>=cut:reason="face_budget"
            elif row["core"]<6 or row["ring"]<12:reason="insufficient_samples"
            else:reason="measured"
            row["reason"]=reason
            if reason=="measured":
                core=z[inner]*(1-x[inner]**2);ring=-z[ann]*(1-np.abs(x[ann]-1.5)/.5)
                c,s=float(core.sum()),float(ring.sum());mc,ms=float(np.abs(core).max()),float(np.abs(ring).max())
                row.update(C=c,S=s,C_term=mc,S_term=ms,lo=max(0.,min(c-mc,s-ms)),hi=max(0.,min(c+mc,s+ms)))
            tab.append(row)
        usable=[x for x in tab if "lo" in x]
        return {"usable":bool(usable),"lower":max((x["lo"] for x in usable),default=None),"upper":max((x["hi"] for x in usable),default=None),
                "touched_faces":len(visited),"settled_vertices":len(dv),"scales":tab}
