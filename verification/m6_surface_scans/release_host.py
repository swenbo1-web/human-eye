"""Separate factory-process recheck of the local study assets. Never saves a Blender file."""
from pathlib import Path
import sys,os,time
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,pin,verify,loaded,save
import native_probe as npb


def read_one(f,record):
    import bpy
    asset=record['file']
    obj=npb.start(asset)
    keys=obj.data.shape_keys
    need(keys.use_relative and len(keys.key_blocks)==2)
    block=keys.key_blocks[1]
    need(block.relative_key==keys.key_blocks[0]and block.value==1.)
    ref=loaded(record['cold'])
    if record['kind']=='area':
        need(ref['file']==asset)
        states=[ref['readings'][str(q/16)]for q in range(17)]
    else:
        need(ref['model']==asset and ref['before']==ref['samples']['0']['stamps'])
        states=[ref['samples'][str(q)]for q in range(17)]
        need(ref['restored']==states[16])
    key=npb.stamps(npb.info(obj))
    need(key==states[16]['stamps'])
    for i,expect in enumerate(states):
        block.value=i/16
        got=npb.stamps(npb.info(obj))
        need(expect['weight']==block.value and got==expect['stamps'],f+' state '+str(i))
        need(not expect['held_incident_changed']and not expect['held_moved'])
        for k in ('vertex','corner'):
            need(not expect[k]['held_changed'])
    need(npb.stamps(npb.info(obj))==key and verify(asset))
    return dict(file=asset['sha256'],keys=block.name,held=ref['held'],moved=states[-1]['changed'],
                tested=len(states),off=states[0]['stamps'],on=key,source=record['cold']['sha256'])


def main(src,signature):
    import bpy
    need(bpy.app.background and not bpy.data.filepath and src.name=='selection.json')
    p=pin(src)
    need(p['sha256']==signature)
    start=time.perf_counter()
    data=loaded(p)
    rows={}
    for f,rec in data['records'].items():
        file=verify(rec['file'])
        need(file.is_relative_to(src.parent.parent)and file.suffix=='.blend'and
             file.relative_to(src.parent.parent).as_posix()==f)
        rows[f]=read_one(f,rec)
        print('checked',f,flush=True)
    save(src.parent/'OPEN.json',dict(version=list(bpy.app.version),build=bpy.app.build_hash.decode(),
            files=rows,seconds=time.perf_counter()-start,pid=os.getpid(),input=p))


if __name__=='__main__':
    x,d=sys.argv[sys.argv.index('--')+1:]
    main(Path(x).resolve(strict=True),d)
