"""Fresh host. Bracket actual diagonal changes at consecutive storable
positive slider weights. Bisection preserves opposite labels, even if some
other switches occur. No search for alternate treatments or amplitudes.
"""
import sys,struct,os
from pathlib import Path
sys.dont_write_bytecode=True
import bpy
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from cold_read import buf,diagonal
import judge as j
from crosscheck import demand
PIN='32317fb1290c25c065b02ada778eee66d7ef3bf1b447ef0c80a62db0f5d53351'
SAVE='26dc7ce568193cf515bf46784e5018c9afa820092bf15ab84475eed6189edc10'


def asint(q):
    return struct.unpack('<I',struct.pack('<f',q))[0]


def real(k):
    return struct.unpack('<f',struct.pack('<I',k))[0]


def collect(root):
    doc=root/'external_read_001'
    record=j.load(doc/'READ.json',PIN)
    keys=record['keys']
    j.valid(doc/'NATIVE.npz',record['readback'])
    with np.load(doc/'NATIVE.npz')as z:
        obs=z['diagonals'][1:]
    src=root/'external_physical_001'
    seal=j.load(src/'SAVED.json',SAVE)
    path=src/'bench.blend'
    j.valid(path,seal['sha'])
    bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False,use_scripts=False)
    ctx=bpy.context
    ob,=[o for o in ctx.scene.objects if o.type=='MESH']
    key=ob.data.shape_keys.key_blocks[1]
    faces=buf(ob.data.loops,'vertex_index',1,'<i4').reshape(-1,4)
    out=[]
    for t,i,f in np.argwhere(obs[1:]!=obs[:-1]).tolist():
        row=64*i+f
        vertices=faces[row]
        trace=[]
        def read(k):
            key.value=real(k)
            ctx.view_layer.update()
            evalob=ob.evaluated_get(ctx.evaluated_depsgraph_get())
            m=evalob.data
            d=diagonal(m,faces,np.array([[row]],dtype=int))
            xyz=buf(m.vertices,'co',3,'<f4')[vertices]
            step=dict(request=k,actual=asint(key.value),split=int(d[0,0]),xyz=xyz.tolist())
            demand(step['actual']==k)
            trace.append(step)
            return step
        low,high=read(asint(t/16)),read(asint((t+1)/16))
        demand(low['split']==obs[t,i,f]and high['split']==obs[t+1,i,f])
        while high['actual']-low['actual']>1:
            step=read((low['actual']+high['actual'])//2)
            if step['split']==low['split']:
                low=step
            else:
                high=step
        # Replay the two actual states after returning to zero.
        for _ in range(2):
            read(0)
            demand(read(low['actual'])==low and read(high['actual'])==high)
        row=dict(k=keys[i],stage=t,island=i,cell=f,corners=(vertices-i*81).tolist(),
                 low=low,high=high,trace=trace)
        print(keys[i],f,real(low['actual']),real(high['actual']),flush=True)
        out.append(row)
    j.valid(path,seal['sha'])
    return dict(binary=bpy.app.version_string,pid=os.getpid(),original=PIN,pairs=out)


if __name__=='__main__':
    root,folder=map(Path,sys.argv[-2:])
    print(j.save(folder/'BRACKETS.json',collect(root)))
