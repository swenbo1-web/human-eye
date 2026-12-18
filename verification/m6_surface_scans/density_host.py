"""Build and reopen self-contained synthetic comparisons. No live connections."""
from pathlib import Path
import sys,os
sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.dont_write_bytecode=True
import numpy as np
from paths import need,loaded,pin,save,verify
import native_probe as pr


def blank(T,positions):
    import bpy
    from mathutils import Vector
    need('FINISHED'in bpy.ops.wm.read_factory_settings(use_empty=True))
    s=bpy.context.scene
    s.render.engine='BLENDER_WORKBENCH'
    s.render.resolution_x=s.render.resolution_y=640
    s.render.resolution_percentage=100
    s.unit_settings.system='METRIC'
    s.unit_settings.scale_length=1.
    mesh=bpy.data.meshes.new("Subdivided chart")
    mesh.from_pydata(positions.tolist(),[],T.tolist())
    mesh.update()
    obj=bpy.data.objects.new("Registered surface",mesh)
    s.collection.objects.link(obj)
    for tag,pos in [('oblique',(.125,0,.21650635094610965)),('front',(0,0,.25))]:
        cam=bpy.data.cameras.new(tag)
        cam.type='ORTHO'
        cam.ortho_scale=.10
        cam.clip_end=2
        cam.clip_start=.001
        o=bpy.data.objects.new(tag,cam)
        o.location=pos
        o.rotation_euler=Vector(pos).to_track_quat('Z','Y').to_euler()
        s.collection.objects.link(o)
        s.camera=o
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type=='VIEW_3D':
                rv=area.spaces.active.region_3d
                rv.view_location=(0,0,0)
                rv.view_rotation=s.camera.rotation_euler.to_quaternion()
                rv.view_distance=.08
                rv.view_perspective='ORTHO'
                area.spaces.active.clip_start=.0001
                area.spaces.active.overlay.show_overlays=False
    bpy.context.view_layer.objects.active=obj
    obj.select_set(True)
    return obj


def run(path,h,mode):
    import bpy
    need(bpy.app.background and not bpy.data.filepath and mode in ('build','cold'))
    att=pin(path)
    need(att['sha256']==h)
    plan=loaded(att)
    fresh=mode=='build'
    with np.load(verify(plan['arrays']),allow_pickle=False)as st:
        a,key,t,held,saved=(st[k]for k in ['source','key','faces','held','expected'])
    label="Research / "+plan['version']
    if fresh:
        obj=blank(t,a)
        pr.LAYERS['dense']=label
        switch=pr.layer(obj,'dense',key)
    else:
        result=loaded(plan['opened'])
        obj=pr.start(result['file'])
        switch=obj.data.shape_keys.key_blocks[1]
        need(switch.name==label and switch.value==1.)
    need(np.array_equal(pr.array(switch.data,'co',3),key))
    switch.value=0.
    off=pr.info(obj)
    need(np.array_equal(off['world'],a)and np.array_equal(off['faces'],t))
    samples={}
    tested=[1.,0.,1.]if fresh else [k/16 for k in range(17)]
    for w in tested:
        data,rec=pr.pack((obj,off,t),switch,key,w,held)
        need(not rec['different_from_predicted'])
        if w==1:
            need(np.array_equal(data['world'],saved))
        if str(w)in samples:
            need(rec==samples[str(w)])
        samples[str(w)]=rec
    if fresh:
        dst=path.parent/(plan['version']+'-research.blend')
        need(not dst.exists()and dst.parent==path.parent)
        bpy.context.preferences.filepaths.save_version=0
        need('FINISHED'in bpy.ops.wm.save_as_mainfile(filepath=str(dst),compress=True))
        file=pin(dst)
    else:
        need(all(result['readings'][k]==samples[k]for k in ('0.0','1.0')))
        file=pin(result['file']['path'])
        need(file==result['file'])
    save(path.parent/(mode+'.json'),dict(pid=os.getpid(),request=att,file=file,
          held=int(held.sum()),held_loops=int(np.sum(held[off['loops']])),readings=samples,
          code=bpy.app.build_hash.decode()))


if __name__=='__main__':
    request,digest,m=sys.argv[sys.argv.index('--')+1:]
    run(Path(request).resolve(),digest,m)
