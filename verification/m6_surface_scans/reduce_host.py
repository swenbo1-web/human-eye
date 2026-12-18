"""Read-only scratch role, fixed total samples; store linear EXR films."""
from pathlib import Path
import os,sys,time,math
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import pin,need,save,verify,loaded
import native_probe as pr
import direct_lamp as dl


def run(path,sha):
    import bpy
    from mathutils import Vector
    need(bpy.app.background and not bpy.data.filepath)
    receipt=pin(path)
    need(path.name=='READ.json'and receipt['sha256']==sha)
    item=loaded(receipt)
    plan=loaded(item['plan'])
    k=item['role']
    source=plan['files'][k]
    obj=pr.start(source)
    v=pr.info(obj)
    need(pr.stamps(v)['world']==plan['hashes'][k])
    sc,sun,control=dl.setup(obj,plan['total'])
    pair=(sun,sun.copy())
    pair[1].data=sun.data.copy()
    sc.collection.objects.link(pair[1])
    for lamp,ray,n in zip(pair,plan['rays'],plan['strength'],strict=True):
        lamp.rotation_euler=Vector(ray).to_track_quat('Z','Y').to_euler()
        lamp.data.energy=math.pi*n
    sc.render.use_border=sc.render.use_crop_to_border=True
    sc.render.border_min_x=sc.render.border_min_y=7/16
    sc.render.border_max_x=sc.render.border_max_y=9/16
    sc.camera=sc.objects['front']
    sc.render.image_settings.file_format='OPEN_EXR'
    sc.render.image_settings.color_mode='RGB'
    sc.render.image_settings.color_depth='32'
    sc.render.image_settings.exr_codec='NONE'
    sc.cycles.seed=plan['seed']
    bpy.context.view_layer.update()
    config=[dict(axis=list(x.matrix_world.to_3x3().col[2]),energy=x.data.energy)for x in pair]
    need(config==plan['lights'])
    data={}
    for name,start,size in plan['requests']:
        target=path.parent/(name+'.exr')
        need(name.isalnum() and not target.exists())
        sc.cycles.use_sample_subset=size<plan['total']
        sc.cycles.sample_offset=start
        sc.cycles.sample_subset_length=size
        need(0<=start and start+size<=sc.cycles.samples==plan['total'])
        need(sc.cycles.sample_offset==start and sc.cycles.sample_subset_length==size)
        sc.render.filepath=str(target)
        step=time.perf_counter()
        need('FINISHED'in bpy.ops.render.render(write_still=True))
        data[name]=dict(file=pin(target),offset=sc.cycles.sample_offset,length=sc.cycles.sample_subset_length,
                     subset=sc.cycles.use_sample_subset,seed=sc.cycles.seed,total=sc.cycles.samples,
                     wall_s=time.perf_counter()-step)
    need(pr.identical(v,pr.info(obj)) and verify(source))
    save(path.parent/'FILMS.json',dict(pid=os.getpid(),role=k,inputs=receipt,settings=control,
           lamps=config,version=bpy.app.version_string,build=bpy.app.build_hash.decode(),outputs=data))


if __name__=='__main__':
    name,digest=sys.argv[sys.argv.index('--')+1:]
    run(Path(name).resolve(strict=True),digest)
