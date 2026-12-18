"""One Blender-native pose per head, unedited coordinates. No other assets linked."""
import math, os, sys
import numpy as np
from pathlib import Path
import bpy
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plate as p

HEADS = ('GEO-head_animation_realistic','GEO-head_sculpting_realistic','GEO-head_stylized',
         'Head - Generic Topology','Head - Planar','GEO-head_primitve')
SHA = '3c121505651140ceb4d69fd1d8923f7788ffadd81672f5be14845a5f2c75c137'


def read_only(src,name):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    with bpy.data.libraries.load(str(src),link=False) as (registry,subset):
        p.require(name in registry.objects)
        subset.objects = [name]
    o = subset.objects[0]
    if o.type!='MESH':
        return None,dict(name=name,kind=o.type)
    v = np.empty(3*len(o.data.vertices),dtype='<f4')
    o.data.vertices.foreach_get('co',v)
    t = v.reshape(-1,3)
    lo,hi = t.min(axis=0).astype(float),t.max(axis=0).astype(float)
    return o,dict(name=name,kind=o.type,count=len(t),faces=len(o.data.polygons),
                  mods=[[m.name,m.type]for m in o.modifiers],lo=lo.tolist(),hi=hi.tolist(),
                  coords=p.digest(t.tobytes()))


def view(src,folder,k,name):
    o,r = read_only(src,name)
    if not o:
        return r
    geom = o.data.copy()
    ob = bpy.data.objects.new('Head',geom)
    s = bpy.context.scene
    s.collection.objects.link(ob)
    cam = bpy.data.cameras.new('View')
    s.camera = bpy.data.objects.new('Camera',cam)
    s.collection.objects.link(s.camera)
    ctr = (np.array(r['lo'])+r['hi'])/2
    width = max(np.array(r['hi'])-r['lo'])/.91
    s.camera.location = ctr+[0.,-2*width,0.]
    s.camera.rotation_euler = (math.pi/2,0,0)
    cam.type = 'ORTHO'
    cam.ortho_scale = width
    cam.clip_start,cam.clip_end = .01*width,4.*width
    s.render.engine = 'BLENDER_WORKBENCH'
    s.display.shading.color_type = 'SINGLE'
    s.display.shading.single_color = (.46,.51,.56)
    s.display.render_aa = '8'
    s.render.resolution_percentage = 100
    s.render.resolution_x = s.render.resolution_y = 512
    dest = folder/('F%d.png'%k)
    s.render.filepath = str(dest)
    bpy.ops.render.render(write_still=True)
    return dict(**r,center=ctr.tolist(),span=float(width),picture=p.digest(dest.read_bytes()))


if __name__=='__main__':
    src,folder = map(Path,sys.argv[-2:])
    p.require(p.digest(src.read_bytes())==SHA)
    heads = {f'F{i}':view(src,folder,i,k)for i,k in enumerate(HEADS,1)}
    print(p.save(folder/'HEADS.json',heads))
