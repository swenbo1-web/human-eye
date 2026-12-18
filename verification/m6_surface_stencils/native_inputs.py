"""Bridge for isolated numerical tests on the actual extracted quads."""
import sys,hashlib
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import judge as j
import ablation
from crosscheck import MM,demand

FOLLOW='bfbe66a054e2fb63daa19b512235999fac55081a896e8e129f541489732b922d'
HEADS={'clear':('dev','941700d62bb773e1139f'),'boundary':('transfer','41e25b1701161368afb2')}
KEY='Conditional repair'
NAMES=('draft','trial','source')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def coords(P):
    return np.array([[x/(1000*MM),-z/(1000*MM),y/(1000*MM)] for x,y,z in P],dtype='<f4')


def sample(root,name):
    selected,order,matrix=[],[],[]
    changes,sent=ablation.load_method(root,'contour')
    table=j.load(root/'FOLLOW_SCORE.json',FOLLOW)
    hardware=name=='bench'
    group,key=('','')if hardware else HEADS[name]
    for g in j.PINS:
        if not hardware and g!=group:
            continue
        data=table[g]['records']
        groups={}
        for k,r in data.items():
            if r['status']!='candidate'or (not hardware and k!=key):
                continue
            label=r['uid'].split('_')[0]
            groups.setdefault(label,[]).append((k,r))
        for m in sorted(groups):
            z=j.geometry(root,g,m)
            dense=z['xyz']
            raw=z['faces']
            for k,r in sorted(groups[m]):
                p=int(r['uid'].split('_')[-1])
                grid,quads=j.raw_grid(z,p)
                ids=grid[4:13,4:13].ravel()
                cells=quads[4:12,4:12].ravel()
                old=sent[k][0]
                new=[v.copy()for v in old]
                step=changes[k]['plan']
                for x,y,d in step['changes']:
                    new[(y+4)*9+x+4][2]+=d
                u=coords(old)
                v=coords(new)
                demand(np.array_equal(u[:,[0,2]],dense[ids][:,[0,2]]))
                demand(list(map(j.g.coord,u))==list(map(tuple,old)))
                demand(list(map(j.g.coord,v))==list(map(tuple,new)))
                if hardware:
                    shift=81*len(selected)
                    remap={int(i):l+shift for l,i in enumerate(ids)}
                    face=np.array([[remap[i]for i in f]for f in raw[cells].tolist()],dtype='<i4')
                    part=(u,v,dense[ids])
                    mat=np.arange(shift,shift+81)
                    cell=np.arange(len(selected)*64,len(selected)*64+64)
                else:
                    start=dense.copy()
                    start[ids]=u
                    end=dense.copy()
                    end[ids]=v
                    part=(start,end,dense)
                    face=raw
                    mat=ids
                    cell=cells
                order.append(face)
                matrix.append(part)
                selected.append(dict(key=k,uid=r['uid'],vertices=mat.tolist(),polygons=cell.tolist()))
    demand(len(selected)==(388 if hardware else 1))
    xyz=[np.ascontiguousarray(np.concatenate(a),dtype='<f4')for a in zip(*matrix)]
    topology=np.ascontiguousarray(np.concatenate(order),dtype='<i4')
    summaries={k:sha(v.tobytes())for k,v in zip(NAMES,xyz)}
    return dict(keys=selected,summary=dict(name=name,coordinates=summaries,polygons=len(topology),
                topology=sha(topology.tobytes()),points=len(xyz[0]))),topology,*xyz
