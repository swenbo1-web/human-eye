"""New background Blender process. No project code in the .blend files."""
import sys,os,json,hashlib
from pathlib import Path
sys.dont_write_bytecode=True
import bpy
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import native_inputs as n
from crosscheck import demand

SAVED='2da761372cff9b08cc6d0aa20f10ebe9def2f538693ba2e08954341cc829a81b'


def buf(container,key,cols,ty):
    a=np.empty(len(container)*cols,ty)
    container.foreach_get(key,a)
    return a.reshape(-1,cols)


def mesh(ob,step):
    kb=ob.data.shape_keys
    kb.key_blocks[n.KEY].value=step/16
    bpy.context.view_layer.update()
    obj=ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return obj,obj.data


def diagonal(m,faces,cells):
    m.calc_loop_triangles()
    tr=m.loop_triangles
    fac=buf(tr,'polygon_index',1,'<i4').ravel()
    v=buf(tr,'vertices',3,'<i4')
    demand(len(fac)==len(faces)*2)
    demand((fac[::2]==np.arange(len(faces))).all()and np.array_equal(fac[::2],fac[1::2]))
    q=faces[cells]
    a,b=v[2*cells],v[2*cells+1]
    def matches(t):
        return (t[:,:,None,:]==q[:,:, :,None]).any(axis=3)
    same=matches(a)&matches(b)
    demand(np.all(same.sum(axis=2)==2))
    demand(np.array_equal(same[:,:,0:2],same[:,:,2:4]))
    demand((matches(a)|matches(b)).all())
    return same[:,:,1].astype(np.uint8)


def check(root,source,dest,name,seal):
    path=source/(name+'.blend')
    n.j.valid(path,seal['sha'])
    reg,faces,start,end,original=n.sample(root,name)
    demand(seal==dict(sha=seal['sha'],bytes=path.stat().st_size,**reg['summary']))
    bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False,use_scripts=False)
    ctx=bpy.context
    ob,=[o for o in ctx.scene.objects if o.type=='MESH']
    keys=ob.data.shape_keys
    demand(keys.use_relative and list(keys.key_blocks.keys())==['Basis',n.KEY])
    demand(not ob.modifiers and not bpy.data.libraries and not bpy.data.texts)
    demand(keys.key_blocks[n.KEY].relative_key==keys.key_blocks[0])
    demand(keys.key_blocks[n.KEY].value==1)
    for key,coords in zip(keys.key_blocks,(start,end)):
        demand(buf(key.data,'co',3,'<f4').tobytes()==coords.tobytes())
    demand(buf(ob.data.vertices,'co',3,'<f4').tobytes()==start.tobytes())
    demand(buf(ob.data.loops,'vertex_index',1,'<i4').tobytes()==faces.tobytes())
    demand(np.all(buf(ob.data.polygons,'loop_total',1,'<i4')==4))
    indices=np.array([k['vertices']for k in reg['keys']])
    cell=np.array([k['polygons']for k in reg['keys']])
    target=original.copy()
    target[indices]=start[indices]
    demand(np.array_equal(target,start))
    omit=np.all(start==end,axis=1)
    trace=[]
    positions=[]
    diagonals=[]
    low=np.minimum(start,end)
    high=np.maximum(start,end)
    begin=start[indices].astype('f8')
    delta=end[indices].astype('f8')-begin
    for s in [16]+list(range(17)):
        obj,m=mesh(ob,s)
        xyz=buf(m.vertices,'co',3,'<f4')
        # Retain the measured values even if intermediate native rounding fails.
        state=dict(stage=s,sha=n.sha(xyz.tobytes()),
                   identity=bool(xyz.tobytes()==(end if s==16 else start).tobytes())if s in(0,16)else None,
                   unchanged=bool(np.array_equal(xyz[omit],start[omit])),
                   xy=bool(np.array_equal(xyz[:,::2],start[:,::2])),
                   extremum_violations=int(((xyz<low)|(xyz>high)).sum()),
                   moved=int(np.any(xyz!=start,axis=1).sum()))
        pts=xyz[indices]
        state['max_ideal_deviation_mm']=float(np.max(np.abs(pts-(begin+s*delta/16)))*1000.)
        d=diagonal(m,faces,cell)
        positions.append(pts[:,:,1].copy())
        diagonals.append(d)
        trace.append(state)
    demand(trace[0]==trace[-1])
    demand(n.sha(path.read_bytes())==seal['sha'])
    other=dest/'NATIVE.npz'
    with other.open('xb')as f:
        np.savez_compressed(f,y=np.array(positions),diagonals=np.array(diagonals))
    diag=np.array(diagonals)
    out=dict(pid=os.getpid(),host=bpy.app.version_string,trace=trace,name=name,
             seal=seal,readback=n.sha(other.read_bytes()),
             keys=[k['key']for k in reg['keys']],
             distinct_choice_count=int(np.any(diag!=diag[1],axis=0).sum()),
             changed_cases=int(np.any(diag!=diag[1],axis=(0,2)).sum()))
    print('diagnosis',name,trace[1],trace[-1],out['changed_cases'],out['distinct_choice_count'])
    return n.j.save(dest/'READ.json',out)


if __name__=='__main__':
    root,folder,dest,name=sys.argv[-4:]
    seals=n.j.load(Path(folder)/'SAVED.json',SAVED)
    print(check(Path(root),Path(folder),Path(dest),name,seals[name]))
