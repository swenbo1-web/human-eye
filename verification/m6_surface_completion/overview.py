"""Display only the six raw geometry directions, in fixed order, for study registration."""
import math, os, sys
from pathlib import Path
import numpy as np
import bpy
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plate as p
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'m6_surface_scans'))
import decode

# In row-major order, the top row looks from +Z, +X, +Y and bottom from the negatives.
ORIENT = [[1,2,3],[-3,2,1],[1,-3,2],[-1,2,-3],[3,2,-1],[1,3,-2]]


def matrix(axes):
    t = np.array(axes)
    a = np.eye(3)[abs(t)-1]*np.sign(t)[:,None]
    p.require(np.linalg.det(a)>0)
    return a


def build(name,x,tri,output):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.engine = 'BLENDER_WORKBENCH'
    s.display.shading.light = 'STUDIO'
    s.display.shading.color_type = 'SINGLE'
    s.display.shading.single_color = (.58,.53,.47)
    s.display.render_aa = '5'
    s.render.resolution_percentage = 100
    s.render.resolution_x,s.render.resolution_y = 1200,800
    cam = bpy.data.cameras.new('projection')
    cam.type = 'ORTHO'
    cam.ortho_scale = 3.
    ob = s.camera = bpy.data.objects.new('fixed views',cam)
    ob.location = (0,0,2)
    s.collection.objects.link(ob)
    lo,hi = x.min(0),x.max(0)
    span = np.max(hi-lo)/.94
    ctr = (hi+lo)/2
    tri_list = tri.tolist()
    for i,axes in enumerate(ORIENT):
        v = (x-ctr)@matrix(axes).T/span
        v += (i%3-1,.5-i//3,0)
        mesh = bpy.data.meshes.new('Scan')
        mesh.from_pydata(v.tolist(),[],tri_list)
        obj = bpy.data.objects.new('View '+str(i),mesh)
        s.collection.objects.link(obj)
    s.render.filepath = str(output/(name+'.png'))
    bpy.ops.render.render(write_still=True)
    return dict(center=ctr.tolist(),span=float(span),directions=ORIENT,
                scan=decode.summary(x.astype('<f4'),tri))


if __name__=='__main__':
    src,out = map(Path,sys.argv[sys.argv.index('--')+1:])
    lib = decode.bridge(Path(bpy.app.binary_path))
    result = {}
    for key in decode.entries():
        x,t = decode.get_mesh(src,key,lib)
        result[key] = build(key,x.astype(float),t,out)
    print(p.save(out/'REGISTRATION_MAP.json',result))
