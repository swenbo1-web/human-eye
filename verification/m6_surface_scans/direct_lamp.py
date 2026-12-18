"""Separate factory Blender diagnostic. Do not edit or save an open project."""
from pathlib import Path
import math,os,sys,time
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,loaded,pin,save,verify
import native_probe as probe


def setup(obj,samples):
    import bpy
    sc=bpy.context.scene
    need(not any(o.type=='LIGHT'for o in sc.objects))
    sc.render.engine='CYCLES'
    c=sc.cycles
    c.device='CPU'
    c.samples=samples
    c.seed=314
    c.use_adaptive_sampling=False
    c.use_denoising=False
    c.max_bounces=0
    c.pixel_filter_type='BOX'
    sc.render.use_compositing=False
    sc.render.use_sequencer=False
    sc.render.image_settings.file_format='PNG'
    sc.render.image_settings.color_mode='RGB'
    sc.render.image_settings.color_depth='8'
    sc.render.dither_intensity=0.
    sc.view_settings.view_transform='Raw'
    sc.view_settings.look='None'
    sc.view_settings.exposure=0.
    sc.view_settings.gamma=1.
    sc.render.film_transparent=False
    world=bpy.data.worlds.new('No environment')
    world.use_nodes=True
    world.node_tree.nodes.get('Background').inputs['Strength'].default_value=0.
    sc.world=world
    mat=bpy.data.materials.new('Unit matte control')
    mat.use_nodes=True
    tree=mat.node_tree
    tree.nodes.clear()
    bs=tree.nodes.new('ShaderNodeBsdfDiffuse')
    bs.inputs['Color'].default_value=(1.,1.,1.,1.)
    bs.inputs['Roughness'].default_value=0.
    tree.links.new(bs.outputs[0],tree.nodes.new('ShaderNodeOutputMaterial').inputs[0])
    need(len(obj.material_slots)==1)
    obj.data.materials[0]=mat
    sun=bpy.data.lights.new('Direct','SUN')
    sun.energy=math.pi
    sun.angle=0.
    sun.use_shadow=False
    ob=bpy.data.objects.new('Direct',sun)
    sc.collection.objects.link(ob)
    topology=(len(obj.data.polygons),sum(bool(f.use_smooth)for f in obj.data.polygons))
    return sc,ob,dict(scale=sc.view_settings.view_transform,shadow=sun.use_shadow,samples=c.samples,
        filter=c.pixel_filter_type,seed=c.seed,radiant=sun.energy,angle=sun.angle,bounces=c.max_bounces,
        faces=topology[0],smooth=topology[1],version=list(bpy.app.version))


def emit(src,digest):
    import bpy
    from mathutils import Vector
    need(bpy.app.background and not bpy.data.filepath)
    lock=pin(src)
    need(lock['sha256']==digest and src.name=='EXPOSURE.json')
    spec=loaded(lock)
    dest=src.parent
    start=time.perf_counter()
    photos={}
    states={}
    for which,orig in spec['files'].items():
        need(which in ('before','after','goal','alternative','repeat'))
        obj=probe.start(orig)
        prior=probe.info(obj)
        sc,lamp,states[which]=setup(obj,spec['samples'])
        photos[which]={}
        for name,axis in spec['lighting'].items():
            need(name.isalnum()and len(name)<26)
            lamp.rotation_euler=Vector(axis).to_track_quat('Z','Y').to_euler()
            for camera in spec['views']:
                need(camera in ('front','oblique'))
                sc.camera=sc.objects[camera]
                bpy.context.view_layer.update()
                direction=list(lamp.matrix_world.to_3x3().col[2])
                path=dest/(which+'_'+name+'_'+camera+'.png')
                need(not path.exists())
                sc.render.filepath=str(path)
                status=bpy.ops.render.render(write_still=True)
                need('FINISHED'in status)
                photos[which][name+'_'+camera]=dict(file=pin(path),direction=direction,
                    camera=[list(row)for row in sc.camera.matrix_world])
        record=states[which]
        need(probe.identical(prior,probe.info(obj)) and verify(orig))
        record['arrays']=probe.stamps(prior)
    save(dest/'IMAGES.json',dict(method=lock,pid=os.getpid(),photos=photos,states=states,
                                  wall_s=time.perf_counter()-start))


if __name__=='__main__':
    src,h=sys.argv[sys.argv.index('--')+1:]
    emit(Path(src),h)
