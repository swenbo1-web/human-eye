"""Offline Workbench renders. Render the signed saved states before
constructing a separate clean reference mesh only in the private host."""
from pathlib import Path
import sys,math,json
sys.dont_write_bytecode=True
import bpy, mathutils
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import native_inputs as n
from crosscheck import demand
from cold_read import SAVED,mesh,buf


def expose(root,src,folder,name):
    seal=n.j.load(src/'SAVED.json',SAVED)[name]
    path=src/(name+'.blend')
    n.j.valid(path,seal['sha'])
    bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False,use_scripts=False)
    sc=bpy.context.scene
    ob,=[ob for ob in sc.objects if ob.type=='MESH']
    co=buf(ob.data.vertices,'co',3,'<f4')
    lo=co.min(0).astype(float)
    hi=co.max(0).astype(float)
    ctr=np.array(sc.camera.location,dtype=float)+[0,.6,0.]
    span=sc.camera.data.ortho_scale
    box=(lo+hi)/2
    sc.render.engine='BLENDER_WORKBENCH'
    sc.render.resolution_x=sc.render.resolution_y=800
    sc.display.render_aa='16'
    sc.render.film_transparent=False
    results=[]
    width=float(max(hi-lo)*1.08)
    poses=[('full',box,width,0.),('front',ctr,span,0.),('angle',ctr,span,32.)]
    def photos(slot):
        for title,orig,scale,yaw in poses:
            theta=math.radians(yaw)
            shift=mathutils.Vector((math.sin(theta),-math.cos(theta),0.))*0.6
            camera=sc.camera
            camera.location=mathutils.Vector(orig)+shift
            camera.rotation_euler=(-shift).to_track_quat('-Z','Y').to_euler()
            camera.data.ortho_scale=scale
            file=folder/f'{name}_{title}_{slot}.png'
            demand(not file.exists())
            sc.render.filepath=str(file)
            demand('FINISHED'in bpy.ops.render.render(write_still=True))
            results.append(dict(file=file.name,source=slot,view=title,width_m=scale,yaw_deg=yaw,
                           pose=[list(row)for row in camera.matrix_world],sha=n.sha(file.read_bytes())))
    for slot,s in [('draft',0),('trial',16)]:
        obj,m=mesh(ob,s)
        xyz=buf(m.vertices,'co',3,'<f4')
        demand(n.sha(xyz.tobytes())==seal['coordinates'][slot])
        photos(slot)
    info,faces,_,_,clean=n.sample(root,name)
    # Only used as a visual control after both candidate states were rendered.
    ob.shape_key_clear()
    ob.data.vertices.foreach_set('co',clean.ravel())
    ob.data.update()
    bpy.context.view_layer.update()
    demand(n.sha(buf(ob.data.vertices,'co',3,'<f4').tobytes())==seal['coordinates']['source'])
    photos('source')
    demand(n.sha(path.read_bytes())==seal['sha'])
    return results


if __name__=='__main__':
    root,src,folder=map(Path,sys.argv[-3:])
    records={name:expose(root,src,folder,name)for name in n.HEADS}
    print(n.j.save(folder/'FRAMES.json',records))
