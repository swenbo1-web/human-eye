"""Fresh CPU Cycles renders, actual SUN instances, each state reopened unmodified."""
from pathlib import Path
import sys,math,os,time
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import save,pin,loaded,need,verify
import direct_lamp as dl
import native_probe as probe


def emit(src,signature):
    import bpy
    from mathutils import Vector
    plan=pin(src)
    need(plan['sha256']==signature and src.name=='EXPOSURES.json'and bpy.app.background)
    cfg=loaded(plan)
    here=src.parent
    stats={}
    shots={}
    then=time.perf_counter()
    for role,asset in cfg['files'].items():
        obj=probe.start(asset)
        prior=probe.info(obj)
        sc,sun,scope=dl.setup(obj,cfg['samples'])
        sc.cycles.seed=cfg['seed']
        scope['seed']=sc.cycles.seed
        need(scope['smooth']==0)
        stats[role]=scope
        shots[role]={}
        for name,lamp in cfg['lights'].items():
            need(name.isalnum())
            total=sum(math.hypot(*p)for p in lamp)
            group=[sun]
            for k in range(1,len(lamp)):
                light=sun.copy()
                light.data=sun.data.copy()
                sc.collection.objects.link(light)
                group.append(light)
            for g,p in zip(group,lamp):
                g.rotation_euler=Vector(p).to_track_quat('Z','Y').to_euler()
                g.data.energy=math.pi*math.hypot(*p)/total
            for view in cfg['views']:
                need(view in ('front','oblique'))
                sc.camera=sc.objects[view]
                bpy.context.view_layer.update()
                record=[dict(axis=list(g.matrix_world.to_3x3().col[2]),power=g.data.energy,
                       shadow=g.data.use_shadow,angle=g.data.angle)for g in group]
                need(len([o for o in sc.objects if o.type=='LIGHT'])==len(group))
                p=here/f'{role}_{name}_{view}.png'
                need(not p.exists())
                sc.render.filepath=str(p)
                step=time.perf_counter()
                need('FINISHED'in bpy.ops.render.render(write_still=True))
                shots[role][f'{name}_{view}']=dict(lights=record,file=pin(p),elapsed_s=time.perf_counter()-step,
                      camera=[list(row)for row in sc.camera.matrix_world])
            for g in group[1:]:
                bpy.data.objects.remove(g,do_unlink=True)
        need(probe.identical(prior,probe.info(obj)) and verify(asset))
        scope['arrays']=probe.stamps(prior)
    save(here/'IMAGES.json',dict(order=plan,pid=os.getpid(),results=shots,states=stats,total_s=time.perf_counter()-then))


if __name__=='__main__':
    x,h=sys.argv[sys.argv.index('--')+1:]
    emit(Path(x).resolve(strict=True),h)
