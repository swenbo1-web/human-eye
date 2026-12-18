"""Two-view constant power control, isolated host; render-only."""
from pathlib import Path
import os,sys,math,time
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,verify,pin,save,loaded
import native_probe as probe
import direct_lamp as dl


def run(ticket,signature):
    import bpy
    from mathutils import Vector
    root=ticket.parent
    src=pin(ticket)
    need(bpy.app.background and not bpy.data.filepath and src['sha256']==signature)
    plan=loaded(src)
    results={}
    for role,item in plan['files'].items():
        obj=probe.start(item)
        earlier=probe.info(obj)
        need(probe.stamps(earlier)['world']==plan['expected'][role])
        sc,sun,params=dl.setup(obj,32)
        need(params['filter']=='BOX'and not params['shadow']and params['scale']=='Raw')
        need(sc.render.resolution_percentage==100 and sc.render.resolution_x==sc.render.resolution_y==640)
        group=[sun,sun.copy()]
        group[1].data=sun.data.copy()
        sc.collection.objects.link(group[1])
        for lamp,ray in zip(group,plan['rays'],strict=True):
            lamp.rotation_euler=Vector(ray).to_track_quat('Z','Y').to_euler()
        shots=results[role]={}
        for power,seed,samples,roi in plan['schedule']:
            strength=power/100000.
            for lamp,p in zip(group,[strength,1-strength],strict=True):
                lamp.data.energy=math.pi*p
            sc.cycles.samples=samples
            sc.cycles.seed=seed
            need(sc.cycles.samples==samples)
            sc.render.use_border=roi
            sc.render.use_crop_to_border=roi
            if roi:
                sc.render.border_min_x=sc.render.border_min_y=7/16
                sc.render.border_max_x=sc.render.border_max_y=9/16
            for view in ('front','oblique'):
                name=f'{power}_{samples}_{view}'
                step=time.perf_counter()
                sc.camera=sc.objects[view]
                bpy.context.view_layer.update()
                settings=[dict(axis=list(l.matrix_world.to_3x3().col[2]),energy=l.data.energy)for l in group]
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
                shots[name]=dict(files=entry,seed=seed,samples=samples,roi=roi,lights=settings,
                    camera=[list(row)for row in sc.camera.matrix_world],t_s=time.perf_counter()-step)
        need(probe.identical(earlier,probe.info(obj)))
        verify(item)
    save(root/'IMAGES.json',dict(original=src,records=results,pid=os.getpid()))


if __name__=='__main__':
    name,sig=sys.argv[sys.argv.index('--')+1:]
    run(Path(name).resolve(strict=True),sig)
