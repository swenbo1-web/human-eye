"""Check swept cells against the full measured head, using exact support
planes. Separations are disjunctions. An inconclusive pair is never a pass.
"""
import sys,math
from collections import Counter
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
import ablation,judge as j
from crosscheck import demand,val,MM


def sat(A,B,xy):
    """Any separating line will do. A shared vertex or shared edge is legal.
    Test the extremal vertices along the separator for boundary-only contact."""
    common=set(A)&set(B)
    demand(len(common)<=2)
    for loop in (A,B):
        for a,b in zip(loop,loop[1:]+loop[:1]):
            dx,dy=xy[a][0]-xy[b][0],xy[a][1]-xy[b][1]
            if dx==dy==0:
                continue
            def perp(p):
                return dy*xy[p][0]-dx*xy[p][1]
            x=[perp(p)for p in A]
            y=[perp(p)for p in B]
            if max(x)<min(y)or max(y)<min(x):
                demand(not common)
                return 'line'
            if max(x)!=min(y) and max(y)!=min(x):
                continue
            limit=max(x)if max(x)==min(y)else max(y)
            def parallel(u):
                return dx*xy[u][0]+dy*xy[u][1]
            m=[parallel(u)for u in A if perp(u)==limit]
            n=[parallel(u)for u in B if perp(u)==limit]
            l,h=max(min(m),min(n)),min(max(m),max(n))
            if l>h:
                demand(not common)
                return 'interval'
            if not common:
                continue
            t=[parallel(u)for u in common]
            if l==min(t)and h==max(t):
                # Every extremal point mapping onto the contact must be a
                # topological neighbour, even for a collinear fourth corner.
                good=True
                for f in (A,B):
                    others=[parallel(u)for u in f if u not in common and perp(u)==limit]
                    if others and (len(t)>1 or min(others)<=l<=max(others)):
                        good=False
                if good:
                    if len(t)==2:
                        demand(all(any({a,b}==common for a,b in zip(q,q[1:]+q[:1]))for q in (A,B)))
                    return 'point' if len(t)==1 else 'edge'
    return None


def bounds(raw):
    lo=np.full((len(raw['faces']),2),np.inf,dtype='<f4')
    hi=-lo
    loc=raw['xyz'][:,[0,2]]
    for j in range(4):
        x=loc[raw['faces'][:,j]]
        lo=np.minimum(lo,x)
        hi=np.maximum(hi,x)
    return lo,hi


def prepare(raw,ii,lo,hi):
    grid,quads=j.raw_grid(raw,ii)
    ids=grid[4:13,4:13].reshape(-1)
    cells=quads[5:11,5:11].reshape(-1)
    idx=np.flatnonzero(np.all((hi>=lo[cells].min(0))&(lo<=hi[cells].max(0)),axis=1))
    xy={}
    heights={}
    faces={}
    for f in idx:
        faces[f]=q=raw['faces'][f].tolist()
        for a in q:
            if a not in xy:
                x,y,z=raw['xyz'][a]
                xy[a]=(val(x),val(z))
                heights[a]=val(-y)
    pairs={}
    for f in cells:
        keep=idx[np.all((hi[idx]>=lo[f])&(lo[idx]<=hi[f]),axis=1)]
        pairs[f]={o:sat(faces[f],faces[o],xy)for o in keep if o!=f}
    return ids,faces,heights,pairs


def piece(context,npfaces,points,steps):
    ids,faces,depth,pairs=context
    start=depth.copy()
    end=depth.copy()
    for p,a in zip(j.ALL,ids):
        start[a]=end[a]=points[p][2]
    moved=set()
    for x,y,d in steps:
        a=ids[9*(4+y)+x+4]
        end[a]+=d
        moved.add(a)
    seen=set()
    nope=[]
    report=Counter()
    sep=[]
    for f,others in pairs.items():
        if moved.isdisjoint(faces[f]):
            continue
        report['travelling']+=1
        report['bounds']+=npfaces-1-len(others)
        old=[z[v]for v in faces[f]for z in (start,end)]
        for o,why in others.items():
            pair=tuple(sorted([int(f),int(o)]))
            if pair in seen:
                report['symmetric']+=1
                continue
            seen.add(pair)
            if why:
                report[why]+=1
                continue
            other=[z[v]for v in faces[o]for z in (start,end)]
            diff=max(min(old)-max(other),min(other)-max(old))
            if diff>0:
                sep.append(diff/MM)
                report['depth']+=1
            else:
                nope.append(pair)
                report['unknown']+=1
    demand(report['travelling']*(npfaces-1)==sum(report.values())-report['travelling'])
    return dict(counts=dict(report),unresolved=nope,depth_margin_mm=min(sep,default=None))


def run(root):
    results={}
    evidence,_=ablation.load_method(root,'contour')
    for group in j.PINS:
        _,reg,keys,_,bank,_=j.archives(root,group,False)
        for model in reg:
            subset=[k for k,r in keys.items()if r[0].startswith(model+'_') and
                    evidence[k]['plan']['status']=='candidate']
            if not subset:
                continue
            geometry=j.geometry(root,group,model)
            lo,hi=bounds(geometry)
            by_name={}
            for k in subset:
                _,_,pid=keys[k][0].split('_',2)
                parent=int(pid.split('_')[-1])
                if parent not in by_name:
                    by_name[parent]=prepare(geometry,parent,lo,hi)
                results[k]=piece(by_name[parent],len(lo),bank['adaptive'][k]['points'],
                                 evidence[k]['plan']['changes'])
            print(model,len(subset),sum(bool(results[k]['unresolved'])for k in subset),flush=True)
    print('inconclusive',sum(bool(r['unresolved'])for r in results.values()))
    return results


if __name__=='__main__':
    root=Path(sys.argv[1])
    out=run(root)
    where=root/'CLEARANCE.json'
    if '--create'in sys.argv:
        print(j.save(where,out))
    else:
        demand(j.load(where)==out)
        print('full mesh support planes reproduced')
