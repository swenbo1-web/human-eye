"""Factory-only measurement of the SAME render result at two code depths."""
from pathlib import Path
import os,sys,math,time
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,verify,pin,save,loaded
import numpy as np
import native_probe as probe
import direct_lamp as dl


def run(ticket,signature):
    import bpy
    from mathutils import Vector
    root=ticket.parent
    src=pin(ticket)
    need(bpy.app.background and not bpy.data.filepath and src['sha256']==signature)
    plan=loaded(src)
    files=dict(plan['assets'])
    newgoal=root/'goal.blend'
    if 'goal'in files:
        need(verify(files['goal']).name=='goal.blend')
    else:
        need(not newgoal.exists()and plan['phase']=='init')
        mesh=probe.start(files['before'])
        now=probe.info(mesh)
        need(mesh.data.shape_keys is None)
        goal=np.load(verify(plan['candidate']),allow_pickle=False)
        need(goal.dtype==np.float32 and np.array_equal(goal[:,:2],now['world'][:,:2]))
        mesh.data.vertices.foreach_set('co',goal.ravel())
        mesh.data.update()
        need(np.array_equal(probe.info(mesh)['world'],goal))
        bpy.context.preferences.filepaths.save_version=0
        need('FINISHED'in bpy.ops.wm.save_as_mainfile(filepath=str(newgoal),copy=True,compress=True))
        files['goal']=pin(newgoal)
    results={}
    arrays={}
    for role in ('before','after','goal','repeat'):
        item=files[role]
        obj=probe.start(item)
        earlier=probe.info(obj)
        arrays[role]=values=probe.stamps(earlier)
        need(values['world']==plan['expected'][role])
        sc,sun,params=dl.setup(obj,32)
        need(params['filter']=='BOX'and not params['shadow']and params['scale']=='Raw')
        need(sc.render.resolution_percentage==100 and sc.render.resolution_x==sc.render.resolution_y==640)
        sc.camera=sc.objects['front']
        group=[sun,sun.copy()]
        group[1].data=sun.data.copy()
        sc.collection.objects.link(group[1])
        for lamp,ray,p in zip(group,plan['rays'],plan['strength'],strict=True):
            lamp.rotation_euler=Vector(ray).to_track_quat('Z','Y').to_euler()
            lamp.data.energy=math.pi*p
        bpy.context.view_layer.update()
        settings=[dict(axis=list(l.matrix_world.to_3x3().col[2]),energy=l.data.energy)for l in group]
        data=results[role]={}
        for name,count,seed,roi in plan['schedule']:
            step=time.perf_counter()
            sc.cycles.samples=count
            sc.cycles.seed=seed
            need(sc.cycles.samples==count)
            sc.render.use_border=roi
            sc.render.use_crop_to_border=roi
            if roi:
                sc.render.border_min_x=sc.render.border_min_y=7/16
                sc.render.border_max_x=sc.render.border_max_y=9/16
            sc.render.image_settings.color_depth='16'
            need('FINISHED'in bpy.ops.render.render(write_still=False))
            rendered=bpy.data.images['Render Result']
            entry={}
            for bit in ('16','8'):
                path=root/f'{role}_{name}_{bit}.png'
                need(not path.exists())
                sc.render.image_settings.color_depth=bit
                rendered.save_render(str(path),scene=sc)
                entry[bit]=pin(path)
            data[name]=dict(files=entry,seed=seed,samples=count,roi=roi,lights=settings,
                camera=[list(row)for row in sc.camera.matrix_world],t_s=time.perf_counter()-step)
        need(probe.identical(earlier,probe.info(obj)))
        verify(item)
    save(root/'IMAGES.json',dict(assets=files,original=src,arrays=arrays,records=results,pid=os.getpid()))


if __name__=='__main__':
    name,sig=sys.argv[sys.argv.index('--')+1:]
    run(Path(name).resolve(strict=True),sig)
