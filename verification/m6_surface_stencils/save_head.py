"""No linked assets. Save only new disposable test geometry in our run."""
from pathlib import Path
import math,sys,hashlib
sys.dont_write_bytecode=True
import bpy
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import native_inputs as n
from crosscheck import demand


def camera(sc,co,w):
    data=bpy.data.cameras.new('Inspection')
    obj=bpy.data.objects.new('Inspection',data)
    sc.collection.objects.link(obj)
    sc.camera=obj
    data.type='ORTHO'
    data.ortho_scale=w
    data.clip_start,data.clip_end=.002,2.
    obj.location=co+[0.,-.6,0.]
    obj.rotation_euler=(math.pi/2,0,0)
    obj.hide_set(True)
    sc.render.engine='BLENDER_WORKBENCH'
    sc.display.shading.color_type='SINGLE'
    sc.display.shading.single_color=(.50,.56,.61)
    sc.display.shading.light='STUDIO'
    sc.display.render_aa='8'
    sc.render.resolution_percentage=100
    sc.render.resolution_x=sc.render.resolution_y=768
    sc.render.image_settings.file_format='PNG'
    sc.render.image_settings.color_mode='RGB'
    sc.render.filepath='//'
    sc.unit_settings.system='METRIC'
    sc.unit_settings.length_unit='MILLIMETERS'
    sc.unit_settings.scale_length=1.
    for area in bpy.context.screen.areas:
        if area.type=='VIEW_3D':
            sp=area.spaces.active
            sp.overlay.show_overlays=False
            sp.region_3d.view_perspective='CAMERA'
            sp.region_3d.view_camera_zoom=5.0
            sp.clip_start=.0001
        if area.type=='PROPERTIES':
            area.spaces.active.context='DATA'


def build(folder,out,name):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ctx=bpy.context
    ctx.preferences.filepaths.save_version=0
    info,faces,start,end,clean=n.sample(folder,name)
    mesh=bpy.data.meshes.new('Stored quads')
    mesh.vertices.add(len(start))
    mesh.vertices.foreach_set('co',start.ravel())
    mesh.loops.add(faces.size)
    mesh.loops.foreach_set('vertex_index',faces.ravel())
    mesh.polygons.add(len(faces))
    mesh.polygons.foreach_set('loop_start',np.arange(0,4*len(faces),4,dtype='<i4'))
    mesh.polygons.foreach_set('use_smooth',np.zeros(len(faces),dtype=bool))
    mesh.update(calc_edges=True,calc_edges_loose=True)
    demand(len(mesh.polygons)==len(faces))
    ob=bpy.data.objects.new('Numerical probe' if name=='bench'else 'Controlled head',mesh)
    ctx.scene.collection.objects.link(ob)
    ctx.view_layer.objects.active=ob
    ob.select_set(True)
    basis=ob.shape_key_add(name='Basis',from_mix=False)
    layer=ob.shape_key_add(name=n.KEY,from_mix=False)
    layer.relative_key=basis
    layer.data.foreach_set('co',end.ravel())
    layer.value=1.
    ob.active_shape_key_index=1
    if name!='bench':
        ids=info['keys'][0]['vertices']
        center=start[ids[40]].astype(float)
        diameter=float(np.max(np.ptp(start[ids],axis=0)))
        camera(ctx.scene,center,diameter*2.0)
        group=ob.vertex_groups.new(name='25 allowed vertices')
        group.add([ids[x+9*y]for y in range(2,7)for x in range(2,7)],1.,'REPLACE')
    ctx.view_layer.update()
    file=out/(name+'.blend')
    demand(not file.exists()and file.resolve().parent==out.resolve())
    demand('FINISHED'in bpy.ops.wm.save_as_mainfile(filepath=str(file),compress=True,check_existing=True))
    return dict(sha=n.sha(file.read_bytes()),bytes=file.stat().st_size,**info['summary'])


if __name__=='__main__':
    root,out,labels=sys.argv[-3:]
    results={}
    for title in labels.split(','):
        results[title]=build(Path(root),Path(out),title)
        print(title,results[title],flush=True)
    n.j.save(Path(out)/'SAVED.json',results)
