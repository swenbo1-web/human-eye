"""Head-only numerical acquisition from an independent Blender installation."""
from pathlib import Path
import os, sys
import bpy
import numpy as np
here = Path(__file__).resolve().parent
sys.path.insert(0,str(here))
from head_views import HEADS, SHA, read_only
import plate as p


def acquire(src,folder,k,layer,row):
    o,info = read_only(src,row['name'])
    p.require(info['coords']==row['coords'] and info['mods']==row['mods'])
    level = 0
    if layer=='cage':
        mesh = o.data
    else:
        sublevel = 2 if len(o.data.vertices)>1200 else 4
        if layer=='smooth':
            obj = bpy.data.objects.new('Pure subdivision',o.data.copy())
            m = obj.modifiers.new('Subdivision only','SUBSURF')
            m.levels = sublevel
            level = m.levels
        else:
            obj = o
            m, = obj.modifiers
            p.require(m.type=='MULTIRES')
            level = min(m.total_levels,sublevel)
            p.require(level>=1)
            m.levels = level
            m.show_viewport = True
        bpy.context.scene.collection.objects.link(obj)
        deps = bpy.context.evaluated_depsgraph_get()
        mesh = obj.evaluated_get(deps).data
        p.require(len(mesh.vertices)>len(o.data.vertices))
    x = np.empty(3*len(mesh.vertices),dtype='<f4')
    mesh.vertices.foreach_get('co',x)
    mesh.calc_loop_triangles()
    f = np.empty(3*len(mesh.loop_triangles),dtype='<i4')
    mesh.loop_triangles.foreach_get('vertices',f)
    faces = np.empty(len(mesh.loop_triangles),dtype='<i4')
    mesh.loop_triangles.foreach_get('polygon_index',faces)
    base=folder/(k+'_'+layer+'.npz')
    with base.open('xb') as b:
        np.savez_compressed(b,positions=x.reshape(-1,3),triangles=f.reshape(-1,3),polygons=faces)
    p.require(np.isfinite(x).all() and f.max()<len(x)//3)
    return dict(state='obtained',coords=p.digest(x.tobytes()),ordered=p.digest(f.tobytes()+faces.tobytes()),
                array=p.digest(base.read_bytes()),points=len(x)//3,triangles=len(f)//3,level=level)


def main():
    root,folder = map(Path,sys.argv[-2:])
    src = root/'human_001'/'staged.blend'
    p.require(p.digest(src.read_bytes())==SHA)
    spec = p.read(here/'heads.json')
    seed = p.read(root/'registrations_001/HEADS.json',spec['observed_sha256'])
    report = {}
    for k,config in sorted(seed.items()):
        p.require(HEADS[int(k[1])-1]==config['name'])
        for layer in spec['layers']+([spec['additional'][k]] if k in spec['additional']else[]):
            key = k+'_'+layer
            try:
                report[key] = acquire(src,folder,k,layer,config)
            except Exception as e:
                report[key] = dict(state='unavailable',reason=type(e).__name__)
                import traceback
                traceback.print_exc()
            print(key,report[key].get('points'),flush=True)
    p.require(p.digest(src.read_bytes())==SHA)
    print(p.save(folder/'CAPTURE.json',dict(items=report,pid=os.getpid(),source=SHA)))


if __name__=='__main__':
    main()
