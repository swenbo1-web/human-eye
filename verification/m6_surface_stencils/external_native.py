"""Native readback of the separate holdout. Preserve the ordered loops
and local coordinates exactly in a small set of unconnected test islands.
These are never used as a model of contact between distinct experiments.
"""
from pathlib import Path
import sys,hashlib
sys.dont_write_bytecode=True
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import native_inputs as n, reuse, native_audit
from crosscheck import demand


def inputs(root):
    score,keys,pool,mesh,arms=reuse.read(root,True)
    results={}
    faces=[]
    selected=[]
    matrix=[]
    for k,t in sorted(score['records'].items()):
        if not t['arms']['adjusted']['accepted']:
            continue
        row=arms['adjusted'][k]
        uid=t['source']
        p=int(uid.split('_')[-1])
        grid,quads=n.j.raw_grid(mesh,p)
        verts=grid[4:13,4:13].ravel()
        ids=quads[4:12,4:12].ravel()
        u=row['points']
        v=u.copy()
        for x,y,w in row['decision']['plan']['changes']:
            a,b,h=u[x,y]
            v[x,y]=(a,b,h+w)
        orig=mesh['xyz'][verts]
        demand(np.array_equal(orig,pool[uid][4:13,4:13].reshape(-1,3)))
        matrix.append((n.coords(list(u.values())),n.coords(list(v.values())),orig))
        idx=len(selected)
        remap=dict(zip(verts.tolist(),range(idx*81,idx*81+81)))
        f=mesh['faces'][ids]
        faces.append([[remap[p]for p in q]for q in f.tolist()])
        selected.append(dict(key=k,vertices=list(range(81*idx,81*idx+81)),
                             polygons=list(range(64*idx,64*idx+64))))
        results[k]=(row,n.j.raw(pool[uid]),grid,quads)
    xyz=[np.concatenate(m)for m in zip(*matrix)]
    topology=np.array(faces,dtype='<i4').reshape(-1,4)
    dig={a:n.sha(x.tobytes())for a,x in zip(n.NAMES,xyz)}
    summary=dict(name='bench',points=len(xyz[0]),polygons=len(topology),topology=n.sha(topology.tobytes()),
                 coordinates=dig)
    return (dict(keys=selected,summary=summary),topology,*xyz),results,mesh


def host(root,action,where,pin):
    import cold_read,save_head,types
    output,rows,mesh=inputs(root)
    private=types.SimpleNamespace(**{s:getattr(n,s)for s in dir(n)if not s.startswith('_')})
    private.sample=lambda r,tag: output
    def adapted(function):
        return types.FunctionType(function.__code__,dict(function.__globals__,n=private))
    if action=='save':
        proof=adapted(save_head.build)(root,where,'bench')
        print(n.j.save(where/'SAVED.json',proof))
    elif action=='read':
        doc=root/'external_physical_001'
        verify=n.j.load(doc/'SAVED.json',pin)
        print(adapted(cold_read.check)(root,doc,where,'bench',verify))
    else:
        raise ValueError('unknown host mode')


def audit(root,pin):
    _,rows,mesh=inputs(root)
    where=root/'external_read_001'
    rec=n.j.load(where/'READ.json',pin)
    n.j.valid(where/'NATIVE.npz',rec['readback'])
    demand(rec['keys']==list(rows) and rec['changed_cases']==0)
    demand([s['stage']for s in rec['trace']]==[16]+list(range(17)))
    for s in rec['trace']:
        demand(s['identity']is not False and s['unchanged']and s['xy']and s['extremum_violations']==0)
    with np.load(where/'NATIVE.npz')as f:
        stages,diag=f['y'],f['diagonals']
    demand(np.array_equal(stages[0],stages[-1])and np.all(diag==diag[0]))
    cases={}
    for i,(k,(packet,truth,grid,quads))in enumerate(rows.items()):
        align=native_audit.alignment(mesh['faces'],grid,quads,diag[1,i])
        cases[k]=native_audit.single(stages[1:,i],align,packet,packet['decision']['plan'],truth)
    print(len(cases),'rms',min(r['gain_mm']for r in cases.values()),
          'worst',{k:max(r[k]for r in cases.values())for k in
                   ('fold_deg','native_deg','corner_loss','truth_loss','native_loss','movement_mm')})
    return cases


if __name__=='__main__':
    if '--'in sys.argv:
        root,action,dest,pin=sys.argv[-4:]
        host(Path(root),action,Path(dest),pin)
    else:
        root=Path(sys.argv[1])
        result=audit(root,sys.argv[2])
        file=root/'EXTERNAL_NATIVE.json'
        if '--create'in sys.argv:
            print(n.j.save(file,result))
        else:
            demand(n.j.load(file)==result)
