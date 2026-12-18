"""Factory-startup, autoexec disabled. Read the four sealed projects without saving."""
from pathlib import Path
import os,sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import bpy,numpy as np
import native_inputs as n, cold_read as cold, switch_check as audit
from crosscheck import demand


def validate(root,path,stamp,read,idx):
    name=path.stem
    n.j.valid(path,stamp['sha'])
    reference=n.j.load(read/'READ.json',idx)
    demand(stamp==reference['seal'])
    n.j.valid(read/'NATIVE.npz',reference['readback'])
    with np.load(read/'NATIVE.npz',allow_pickle=False)as z:
        expected=z['diagonals']
    bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False,use_scripts=False)
    ob,=[o for o in bpy.context.scene.objects if o.type=='MESH']
    demand(not bpy.data.texts and not bpy.data.libraries and not ob.modifiers)
    ks=ob.data.shape_keys
    demand(ks.use_relative and list(ks.key_blocks.keys())==['Basis',n.KEY])
    demand(ks.key_blocks[1].value==1. and ks.key_blocks[1].relative_key==ks.key_blocks[0])
    vertices=ob.data.vertices
    demand(len(vertices)==stamp['points'] and len(ob.data.polygons)==stamp['polygons'])
    demand(n.sha(cold.buf(vertices,'co',3,'<f4').tobytes())==stamp['coordinates']['draft'])
    for i,slot in enumerate(('draft','trial')):
        demand(n.sha(cold.buf(ks.key_blocks[i].data,'co',3,'<f4').tobytes())==stamp['coordinates'][slot])
    quads=cold.buf(ob.data.loops,'vertex_index',1,'<i4').reshape(-1,4)
    demand(n.sha(quads.tobytes())==stamp['topology'])
    demand(np.all(cold.buf(ob.data.polygons,'loop_total',1,'<i4')==4))
    if name=='bench':
        cells=np.arange(len(quads),dtype='i4').reshape(-1,64)
    else:
        info=n.sample(root,name)[0]
        cells=np.array([q['polygons']for q in info['keys']])
    ncellchecks=0
    for k,rec in enumerate(reference['trace']):
        obj,m=cold.mesh(ob,rec['stage'])
        sha=n.sha(cold.buf(m.vertices,'co',3,'<f4').tobytes())
        demand(sha==rec['sha'])
        split=cold.diagonal(m,quads,cells)
        demand(np.array_equal(split,expected[k]))
        ncellchecks+=int(split.size)
    demand(ks.key_blocks[1].value==1.)
    n.j.valid(path,stamp['sha'])
    return dict(name=name,sha=stamp['sha'],stages=len(reference['trace']),
                verified_quads_per_stage=int(cells.size),verified_splits=ncellchecks,
                changes=reference['changed_cases'],vertices=len(vertices))


def readback(root):
    items=[]
    for group,pin in [('physical_001',cold.SAVED),('external_physical_001',audit.loop_order.PINS['public'])]:
        source=root/group
        ext=group.startswith('external')
        sealed=n.j.load(source/'SAVED.json',pin)
        for name,stamp in ({'bench':sealed}if ext else sealed).items():
            data=root/('external_read_001'if ext else 'read_'+name+'_001')
            proof=validate(root,source/(name+'.blend'),stamp,data,
                audit.CURRENT if ext else cold_stamp(name))
            items.append(dict(group=group,**proof))
    demand(len(items)==4 and [t['changes']for t in items]==[0,0,0,4])
    return dict(pid=os.getpid(),version=bpy.app.version_string,records=items)


def cold_stamp(name):
    return audit.na.PINS[name]


if __name__=='__main__':
    root,target=map(Path,sys.argv[-2:])
    print(n.j.save(target/'FOUR.json',readback(root)))
