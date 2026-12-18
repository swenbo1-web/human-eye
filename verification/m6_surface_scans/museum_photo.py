"""Open previously sealed synthetic references read-only and render in fresh factory Blender."""
from pathlib import Path
import os,sys
import numpy as np
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,pin,save,loaded,verify
import native_probe as test
import response_host as sensor


def check(f,digest):
    import bpy
    p=pin(f)
    d=loaded(p)
    need(p['sha256']==digest and f.name=='RENDER.json'and bpy.app.background and not bpy.data.filepath)
    views={}
    for n,info in enumerate(d['targets']):
        obj,state,z=sensor.open_one(info['file'],info['original'])
        need(test.stamps(state)==info['stamps'])
        current=loaded(d['current'])
        src=loaded(info['original'])
        need(src['object_name']==current['object_name'])
        for view in ('front','oblique'):
            q,r=[{k:v for k,v in obj['views'][view].items()if k not in ('file','image_ref')}for obj in (src,current)]
            need(q==r)
        label='true'+str(n)
        views[label]=test.take(f.parent,label)
        need(test.identical(state,test.info(obj))and verify(info['file']))
    save(f.parent/'VIEWED.json',dict(request=p,images=views,pid=os.getpid()))


if __name__=='__main__':
    f,digest=sys.argv[sys.argv.index('--')+1:]
    check(Path(f),digest)
