"""Additional controlled variants. Sealed holdout material is opened only after development lock."""
from pathlib import Path
import sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from release105 import *


def render(d,label,scene,views,roles):
    import bpy
    result=deepcopy(views)
    for role in roles:
        filename=d/(label+'_'+role+'.png')
        assert not filename.exists()
        scene.camera=scene.objects[role]
        scene.render.filepath=str(filename)
        start=time.perf_counter_ns()
        assert bpy.ops.render.render(write_still=True)=={'FINISHED'}
        result[role].update(file=pin(filename),elapsed_ns=time.perf_counter_ns()-start)
    return result


def control(kind,scene,obj,node,entry,ref,d):
    base=read(OLD/'PUBLIC.json')['cases']
    v=base['texture']['views']
    hist=ref['views']
    if kind in ('foreground','shared'):
        before=deepcopy(entry['views'])
        signs,_=arrays(d,entry,obj,kind+'_pre_control')
        ctx=context(scene,obj,node,entry,signs)
        def extra():
            objname='Independent UV user' if kind=='shared' else 'Foreground card'
            extra=scene.objects[objname]
            assert (extra.data.materials[0]==obj.data.materials[0])==(kind=='shared')
            return dict(name=objname,vertices=[list(p.co) for p in extra.data.vertices],
                        world=np.array(extra.matrix_world).tolist(),material=extra.data.materials[0].name,
                        uv=[[list(u.uv) for u in layer.data] for layer in extra.data.uv_layers])
        initial=extra()
        replace(obj,node,check(ref['colour_source']['current']['image']))
        after=render(d,kind+'_registration',scene,hist,VIEWS)
        assert ctx==context(scene,obj,node,entry,signs) and initial==extra()
        put(d/(kind+'_CARD.json'),dict(other=initial,context_unchanged=True))
        return before,after
    if kind=='single':
        return v,dict(front=hist['front'],oblique=v['oblique'])
    if kind=='contradiction':
        replace(obj,node,VAULT/(d.name+'_CONTROL.png'))
        return v,render(d,kind+'_registration',scene,hist,['oblique'])
    assert kind in ('light','held')
    return render(d,kind+'_site',scene,entry['views'],VIEWS),hist


def main(d,name):
    data=read(OLD/'PUBLIC.json')
    if name=='controls':
        other=read(OLD/'CONTROLS.json')['cases']
        records={}
        for i,label in enumerate(['foreground','shared','healthy','light','single','contradiction']):
            cur=other.get(label,data['cases']['healthy' if label in ('light','healthy') else 'texture'])
            ref=data['cases']['healthy']
            records[label]=export(d,OUT/d.name/('q%02d'%i),label,cur,ref,
                cur['colour_source']['current']['image'],None if label=='healthy' else control)
        put(d/'CONTROLS.json',dict(cases=records,box=data['box']))
    else:
        assert name=='held'
        lock=read(VAULT/'RELEASE_AUTHORIZED.json')
        assert lock['both_development_outputs_locked'] is True
        saved=read(check(read(VAULT/'FREEZE.json')['frozen']))
        entry=export(d,OUT/d.name/'session','held',data['lee']['texture'],
                data['lee']['healthy'],saved['current'],control)
        put(d/'HOLDOUT.json',dict(lee=dict(texture=entry),lee_box=data['lee_box']))


def issue(label,name):
    if name=='controls':
        from PIL import Image
        records=read(OLD/'PUBLIC.json')['cases']
        cur,healthy=[np.array(Image.open(check(records[q]['colour_source']['current']['image'])),dtype=np.int16)
                     for q in ('texture','healthy')]
        altered=np.clip(2*cur-healthy,0,255).astype(np.uint8)
        assert np.any(altered!=cur)
        assert not np.any((altered-cur).astype(np.int32)*(cur-healthy).astype(np.int32)<0)
        dest=VAULT/(label+'_CONTROL.png')
        with dest.open('xb') as handle:
            Image.fromarray(altered).save(handle,format='PNG')
        key='CONTROLS.json'
    else:
        assert name=='held' and read(VAULT/'RELEASE_AUTHORIZED.json')['both_development_outputs_locked'] is True
        key='HOLDOUT.json'
    d=launch(label,Path(__file__).resolve(),name)
    verify(d,read(d/key))
    print(copy(pin(d/key),OUT/key))


if __name__=='__main__':
    if '--' in sys.argv: main(Path(sys.argv[-2]),sys.argv[-1])
    else: issue(sys.argv[1],sys.argv[2])
