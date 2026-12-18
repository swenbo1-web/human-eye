"""Private maker and cold reader for the non-centered observation challenge."""
from pathlib import Path
import sys
import numpy as np
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,pin,verify,read,save,hashed,loaded
from native_probe import info,stamps


def open_one(ticket,registration):
    import bpy
    path=verify(ticket)
    need(bpy.app.background and path.name in ('INPUT.blend','r0.blend','r1.blend'))
    need('FINISHED' in bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False,use_scripts=False))
    meta=loaded(registration)
    obj=bpy.context.scene.objects[meta['object_name']]
    need(len([x for x in bpy.context.scene.objects if x.type=='MESH'])==1 and not obj.modifiers
         and obj.data.shape_keys is None and obj.data.users==1)
    actual=info(obj)
    with np.load(verify(meta['native']),allow_pickle=False)as f:
        need(np.array_equal(actual['faces'],f['triangles']))
        target=f['world'].astype('d')
        need(np.array_equal(actual['world'][:,:2],target[:,:2]))
    return obj,actual,target


def make(root,config):
    import bpy
    out={}
    for name,item in config['cases'].items():
        need(len(name)==3 and name[0]=='U' and name[1:].isdecimal())
        folder=root/name
        folder.mkdir()
        row=[]
        for i,ref in enumerate(config['references']):
            note=loaded(ref)
            obj,state,z=open_one(note['source'],ref)
            need(np.array_equal(z,state['world']))
            dst=folder/f'r{i}.blend'
            ids=config['eligible']
            shift=np.asarray(item[i],dtype=float)
            need(len(ids)==len(set(ids)) and len(shift)==len(ids) and abs(shift).max()<=.006001)
            y=z.copy()
            y[ids,2]+=shift*.001
            obj.data.vertices.foreach_set('co',y.astype('f').ravel())
            obj.data.update()
            a=info(obj)
            need(np.array_equal(a['world'],y.astype('f')) and
                 all(np.array_equal(a[k],state[k])for k in ('faces','loops','slots')))
            bpy.context.preferences.filepaths.save_version=0
            need(not dst.exists() and dst.parent.parent==root)
            need('FINISHED' in bpy.ops.wm.save_as_mainfile(filepath=str(dst),copy=True,compress=True))
            row.append(dict(file=pin(dst),stamps=stamps(a),original=ref))
        out[name]=row
    save(root/'SOURCES.json',out)


def observe(root,sequence,precise=False):
    data=loaded(sequence['requests'])
    all_rows={}
    for name,item in data.items():
        entries=[]
        ids=item['ids']
        need(ids and all(type(i)is int for i in ids) and len(ids)==len(set(ids)))
        for side,r in enumerate(item['records']):
            obj,state,z=open_one(r['file'],r['original'])
            need(r['stamps']==stamps(state))
            new=state['world']
            error=abs(new[:,2].astype('d')-z[:,2])*1000.
            need(np.max(error)<.00601)
            if precise:
                changed=np.flatnonzero(error).tolist()
                entries.append(dict(source=r['file']['sha256'],indices=changed,
                     z_m=new[changed,2].astype('d').tolist(),count=len(changed)))
            else:
                scaled=new[ids,2].astype('d')*2**20
                ticks=scaled.round().astype('int64')
                need(abs(scaled-ticks).max()<=.5)
                entries.append(dict(source=r['file']['sha256'],values=ticks.tolist(),side=side))
        all_rows[name]=dict(answers=entries,ids=ids,call=item['call'])
    save(root/sequence['output'],all_rows)


if __name__=='__main__':
    op,src,sha=sys.argv[sys.argv.index('--')+1:]
    p=Path(src).resolve(strict=True)
    need(pin(p)['sha256']==sha and p.parent.name.startswith('response_'))
    req=read(p)
    if op=='make':
        make(p.parent,req)
    else:
        need(op in ('tick','reveal') and Path(req['output']).name==req['output'])
        observe(p.parent,req,op=='reveal')
