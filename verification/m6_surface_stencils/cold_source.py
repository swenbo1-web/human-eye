"""Read-only files. Check the original h-vertex array in factory Blender memory."""
from pathlib import Path
import sys,os
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import bpy,numpy as np
import native_inputs as n,external_native,cold_read as cold,loop_order
from crosscheck import demand


def split(root,kind):
    first=kind=='first'
    path=root/('physical_001'if first else 'external_physical_001')
    signed=n.j.load(path/'SAVED.json',loop_order.PINS[kind])
    if first:
        signed=signed['bench']
        record=n.sample(root,'bench')
    else:
        record=external_native.inputs(root)[0]
    info,faces,a,b,untouched=record
    demand(n.sha(untouched.tobytes())==signed['coordinates']['source'])
    demand(n.sha(faces.tobytes())==signed['topology'])
    work=path/'bench.blend'
    n.j.valid(work,signed['sha'])
    bpy.ops.wm.open_mainfile(filepath=str(work),load_ui=False,use_scripts=False)
    ob,=[ob for ob in bpy.context.scene.objects if ob.type=='MESH']
    demand(not ob.modifiers)
    ob.shape_key_clear()
    ob.data.vertices.foreach_set('co',untouched.ravel())
    ob.data.update()
    bpy.context.view_layer.update()
    mesh=ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    demand(cold.buf(mesh.vertices,'co',3,'<f4').tobytes()==untouched.tobytes())
    demand(cold.buf(mesh.loops,'vertex_index',1,'<i4').tobytes()==faces.tobytes())
    cells=np.arange(len(faces)).reshape(-1,64)
    choice=cold.diagonal(mesh,faces,cells)
    n.j.valid(work,signed['sha'])
    return dict(mesh=signed['coordinates']['source'],topology=signed['topology'],
                split=n.sha(choice.tobytes()),cases=len(info['keys']),
                bd={row['key']:np.flatnonzero(x).tolist()for row,x in zip(info['keys'],choice)if x.any()})


if __name__=='__main__':
    root,target=map(Path,sys.argv[-2:])
    cases={k:split(root,k)for k in ['first','public']}
    print(n.j.save(target/'SOURCE.json',dict(groups=cases,pid=os.getpid(),version=bpy.app.version_string)))
