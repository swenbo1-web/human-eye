"""Index coarse faces and orient each descendant grid using connectivity only."""
from collections import defaultdict, deque
from pathlib import Path
import json,hashlib
import numpy as np


def must(b,why='patch inconsistency'):
    if not b:
        raise ValueError(why)


def digest(b):
    return hashlib.sha256(b).hexdigest()


def data(file,sha=None):
    b=Path(file).read_bytes()
    must(sha is None or digest(b)==sha,'file changed')
    return json.loads(b)


def write(file,doc):
    buf=(json.dumps(doc,allow_nan=False,sort_keys=True,separators=(',',':'))+'\n').encode('ascii')
    with Path(file).open('xb')as f:
        f.write(buf)
    return digest(buf)


class Patch:
    def __init__(self,offset,ids,labels,faces,level,sharp=False):
        self.m=1<<level
        self.faces=faces
        self.labels=labels
        self.sharp=sharp
        self.coarse=[]
        self.rings=defaultdict(set)
        self.link=defaultdict(set)
        self.adj=defaultdict(set)
        for j,(s,t) in enumerate(zip(offset[:-1],offset[1:])):
            q=tuple(map(int,ids[s:t]))
            must(len(q)>=3 and len(set(q))==len(q))
            self.coarse.append(q)
            for u,w in zip(q,q[1:]+q[:1]):
                self.rings[u].add(j)
                self.link[u].add(w)
                self.link[w].add(u)
                self.adj[u,w].add(j)
        must(len(labels)==len(faces) and len(self.coarse)>0 and faces.shape[1]==4)
        must(labels.min()==0 and labels.max()==len(self.coarse)-1)
        self.order=np.argsort(labels,kind='stable')
        self.ranges=np.r_[0,np.cumsum(np.bincount(labels))]

    @classmethod
    def load(cls,folder,ref):
        src=Path(folder)/ref['mesh']
        must(digest(src.read_bytes())==ref['file'])
        with np.load(src,allow_pickle=False)as z:
            topo=cls(z['offset'],z['ids'],z['labels'],z['faces'],ref['level'],
                     any(ref['crease'].values()))
            points=z['xyz']
            must(digest(points.tobytes())==ref['coords'])
        return topo,points

    def regular(self,j):
        if self.sharp or len(self.coarse[j])!=4:
            return False
        sides=set()
        for u in self.coarse[j]:
            if len(self.rings[u])!=4 or len(self.link[u])!=4:
                return False
            sides.update(self.rings[u])
            for v in self.link[u]:
                if len(self.adj[u,v])!=1 or len(self.adj[v,u])!=1:
                    return False
        return (len(sides)==9 and all(len(self.coarse[t])==4 for t in sides)
                and len({x for t in sides for x in self.coarse[t]})==16)

    def children(self,j):
        return self.order[self.ranges[j]:self.ranges[j+1]]

    def grid(self,j):
        # In an m by m edge grid, the distances to the first two corners
        # are u+v and m-u+v. Require every child to match the implied orientation.
        m=self.m
        faces=self.faces[self.children(j)].tolist()
        must(len(faces)==m*m and len(self.coarse[j])==4)
        a,b,c,d=self.coarse[j]
        graph=defaultdict(set)
        oriented=set()
        for q in faces:
            for u,v in zip(q,q[1:]+q[:1]):
                must((u,v)not in oriented)
                oriented.add((u,v))
                graph[u].add(v)
                graph[v].add(u)
        must(len(graph)==(m+1)**2 and {x for x in graph if len(graph[x])==2}=={a,b,c,d})
        def bfs(start):
            found={start:0}
            todo=deque([start])
            while todo:
                cur=todo.popleft()
                for u in graph[cur]:
                    if u not in found:
                        found[u]=1+found[cur]
                        todo.append(u)
            return found
        am,bm=bfs(a),bfs(b)
        grid=np.full((m+1,m+1),-1,dtype=int)
        for v in graph:
            twice=m+am[v]-bm[v]
            x=twice//2
            y=am[v]-x
            must(2*x==twice and 0<=x<=m and 0<=y<=m and grid[y,x]==-1)
            grid[y,x]=v
        must(grid[m,m]==c and grid[m,0]==d and grid.min()>=0)
        for r,t in zip(grid[:-1].tolist(),grid[1:].tolist()):
            for u,w,x,y in zip(r,r[1:],t,t[1:]):
                must(all(l in oriented for l in ((u,w),(w,y),(y,x),(x,u))))
        return grid
