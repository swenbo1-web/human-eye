"""Factory-only instrument for a single precomputed decision bit.

This is a calibrated measurement experiment on owned synthetic copies.
A positive signal does not create an edit capability. The transcript has
no height, decision parameters or filesystem metadata. Audit is separate.
"""
from pathlib import Path
import sys
import numpy as np
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,pin,save,read,loaded,verify,hashed,encoded
from response_host import open_one,info,stamps


def write_variants(here,family):
    import bpy
    ports={}
    bpy.context.preferences.filepaths.save_version=0
    for name,changes in family['modifications'].items():
        ref=family['reference']
        obj,state,old=open_one(ref['file'],ref['original'])
        need(stamps(state)==ref['stamps'] and len(changes)==1)
        z=state['world'].copy()
        for index,t in changes:
            need(t==float(np.float32(t)))
            z[index,2]=t
        need(np.max(abs(z.astype('d')-old))*1000<=.008)
        obj.data.vertices.foreach_set('co',z.ravel())
        obj.data.update()
        actual=info(obj)
        need(np.array_equal(actual['world'],z)and all(np.array_equal(state[k],actual[k])
                for k in ('slots','loops','faces')))
        folder=here/name
        need(folder.parent==here)
        folder.mkdir()
        dst=folder/'r0.blend'
        need(not dst.exists())
        need('FINISHED'in bpy.ops.wm.save_as_mainfile(filepath=str(dst),copy=True,compress=True))
        ports[name]=dict(file=pin(dst),original=ref['original'],stamps=stamps(actual))
    save(here/'ARTIFACTS.json',ports)


def instrument(here,request):
    ref=request['reference']
    obj,state,old=open_one(ref['file'],ref['original'])
    schema=loaded(request['calibration'])
    i=request['position']
    need(type(i)is int)
    need(stamps(state)==ref['stamps'] and ref['original']==schema['registration'])
    need(np.max(abs(state['world'].astype('d')-old))*1000<=.008)
    spec=schema['items'][str(i)]
    ordered=[b for b,t in schema['prior']]+[i]
    need(len(ordered)==len(set(ordered))==17)
    heights=state['world'][ordered,2].astype('d')
    ticks=np.rint(heights*(1<<20)).astype('int64').tolist()
    same=ticks[:-1]==[x for v,x in schema['prior']]
    z=ticks[-1]
    valid=abs(old[i,2]-z/(1<<20))*1000<=.0075
    reason=None
    if not same:
        reason='prior_changed'
    elif not valid:
        reason='out_of_contract'
    reply=None
    if reason is None:
        direction,cut=spec['predicate']
        reply=bool((z-cut)*direction>=0)
    # The return is latched by the caller before the separate diagnostic is read.
    out=save(here/'OBSERVATION.json',dict(request=request['request'],compatible=reply))
    save(here/'PRIVATE.json',dict(why=reason,locations=ordered,ticks=ticks,depths_m=heights.tolist(),
                    current=ref['file']['sha256'],calibration=request['calibration']['sha256'],
                    outcome=out['sha256'],state=stamps(info(obj))))


if __name__=='__main__':
    import bpy
    operation,r,sig=sys.argv[sys.argv.index('--')+1:]
    p=Path(r).resolve(strict=True)
    need(pin(p)['sha256']==sig and p.name=='READ.json'and bpy.app.background)
    if operation=='build':
        need(p.parent.name=='calibration')
        write_variants(p.parent,read(p))
    else:
        need(operation=='read'and p.parent.name.startswith('slot_'))
        instrument(p.parent,read(p))
