"""Blender current scene only. No skin repair, legacy material or scoring data."""
from pathlib import Path
import sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from base106 import *


def ray(scene,skin,p,expected,tag):
    import bpy
    from mathutils import Vector
    p=np.array(p)
    result={}
    for v in VIEWS:
        cam=scene.objects[v]
        matrix=np.array(cam.matrix_world)
        axis=matrix[:3,2]
        xy=720+((p-matrix[:3,3])@matrix[:3,:2])*[1,-1]*1440/cam.data.ortho_scale
        start=p+np.dot(matrix[:3,3]-p,axis)*axis
        ok,hit,_,index,obj,_=scene.ray_cast(bpy.context.evaluated_depsgraph_get(),Vector(start),-Vector(axis))
        assert ok
        offset=float(np.linalg.norm(np.array(hit)-p)*1e3)
        if tag=='blocked' and v=='front':
            assert obj.original.name=='Foreground card' and abs(offset-3)<1e-3
        else:
            assert obj.original==skin and index==expected and offset<1e-3
        result[v]=dict(first=obj.original.name,face=index,world_hit=list(hit),distance_mm=offset,xy=xy.tolist())
    return result


def measure(scene,skin,selection,blocked):
    return {name:ray(scene,skin,selection[name]["world"],selection[name]['face'],
                     'blocked' if blocked and name=='sample' else 'before')
            for name in ('center','sample')}


def run(d):
    import bpy
    import prepare094 as base
    job=read(d/'TASK.json')
    pins=job['current']
    in_reads=set()
    def watch(event,args):
        if event!='open' or not isinstance(args[0],str): return
        p=Path(args[0])
        if p.is_relative_to(ROOT.parent):
            mode=str(args[1])
            if not any(k in mode for k in ('w','x','a')):
                in_reads.add(str(p))
                if not (p.is_relative_to(d) or p.is_relative_to(output) or str(p)==pins['native']['path'] or str(p)==pins['blend']['path']):
                    raise PermissionError("Unexpected input to Blender preparation: "+str(p))
    output=OUT/d.name/'session'
    sys.addaudithook(watch)
    scene,skin,node=openfile(pins)
    oldsign,oldnp=arrays(d,pins,skin,'input')
    original=context(scene,skin,node,pins,oldsign)
    assert oldsign==pins['native_signatures']
    new=deepcopy(pins)
    new['colour_source']['current']=dict(image=job['texture'],packed_sha256=job['texture']['sha256'])
    replace(skin,node,check(job['texture']))
    choice=job.get('control')
    rays={}
    if choice is not None:
        rays['before']=measure(scene,skin,choice,False)
        mat=bpy.data.materials.new("Matte foreground")
        mat.diffuse_color=(.09,.1,.11,1)
        card=base.textural_plate(scene,"Foreground card",choice['quad'],mat)
        bpy.context.view_layer.update()
        assert np.array_equal([list(p.co) for p in card.data.vertices],choice['quad'])
        rays['after']=measure(scene,skin,choice,True)
    file=output/'INPUT.blend'
    assert not file.exists()
    scene.render.filepath="//"+"_"*512
    scene.render.filepath="//current.png"
    bpy.context.preferences.filepaths.save_version=0
    assert bpy.ops.wm.save_as_mainfile(filepath=str(file),relative_remap=False,compress=False)=={'FINISHED'}
    new['blend']=pin(file)
    scene,skin,node=openfile(new)
    if choice is not None:
        rays['cold']=measure(scene,skin,choice,True)
        assert rays['after']==rays['cold']
    sign,_=arrays(d,pins,skin,'reopened')
    reopened=context(scene,skin,node,new,sign)
    assert original==reopened
    assert sign==oldsign
    assert list(bpy.utils.blend_paths(absolute=False,packed=True))==['//TEXTURE.png']
    assert not list(bpy.utils.blend_paths(absolute=False,packed=False))
    assert [im for im in bpy.data.images if im.source!='VIEWER']==[node.image]
    assert not bpy.data.libraries and not bpy.data.texts and not bpy.data.node_groups
    assert not skin.data.shape_keys and not skin.modifiers and not skin.animation_data
    assert len(skin.data.materials)==1
    pics=scenarios105.render(d,'present',scene,new['views'],VIEWS)
    put(d/'STAGED.json',dict(blend=new['blend'],texture=job['texture'],observed=sign,original_context=original,
        reopened_context=reopened,packed_files=['//TEXTURE.png'],no_external_images=True,rays=rays,
        pictures=pics,observed_python_reads_under_runs=sorted(in_reads),blender=bpy.app.version_string))


if __name__=='__main__':
    run(Path(sys.argv[-1]))
