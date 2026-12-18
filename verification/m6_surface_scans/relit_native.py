"""Cold controls for both named X382 surfaces, in separate private hosts."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,loaded,read,pin,save,sources_lock,verify_sources,ensure_isolated
import verify_relit as vr
import early_verify as ev
import later_native as ln
import lamp_run
import numpy as np
import bench

VALID='66ec9842d5c90c083048f6bc2c1f4d92022c49e321722f26c8de0c17e571737d'
LIGHTS=dict(axis=[0,0,1],safe=[-2,0,1],left=[-11,0,4],right=[11,0,4])


def store(out,root,k,action,result,a,d,ids,targets,stamp,arm):
    g=dict(histories={k:{arm:['new']}},measurements={'new':dict(evidence=action)},source=d['source'])
    seq=dict(stages=[result],ids=list(ids))
    return ln.store(root,out,k,arm,a,g,seq,targets[k],stamp)


def run(root,sub):
    need(Path(sub).name==sub and sub.startswith('relit_'))
    log=pin(root/'RELIT_RECHECK.json')
    need(log['sha256']==VALID)
    mark=loaded(log)
    need(mark['source']==vr.DIGEST)
    out=root/sub
    out.mkdir()
    files=sources_lock([HERE/s for s in ('direct_lamp.py','relit_native.py','reilluminate.py',
                  'verify_relit.py','later_native.py','native_probe.py','bench.py','museum_photo.py',
                  'lamp_run.py','lab.py')])
    held=pin(root/'x/prospect/native_W_001/SUMMARY.json')
    need(held['sha256']==lamp_run.COLD)
    light=save(out/'BOTH.json',dict(known=True,files=files,frozen=log,old=held,
                 settings=LIGHTS,shots=['front','oblique'],at_ns=time.time_ns()))
    rows,records=vr.load()
    a=vr.io.unbox(HERE/vr.ls.X[0],vr.ls.X[1])
    d=vr.actuals()['X']
    x=root/'x'
    targets=loaded(read(x/'prospect/response_prospect/SEALED.json')['issued'])['cases']
    result={}
    for k in ('X382v-base','X382v-smooth'):
        p=out/k
        p.mkdir()
        j,ans,y,_=records[k]
        t=vr.ls.old.truth(d,k,j)
        arms={}
        for arm in ('reduce_range',) if k.endswith('base')else ('uniform','point'):
            h=rows[k][arm]['trial']
            check=ev.geometric(j,t,ans,h)
            need(check==mark['cases'][k][arm]['geometry'])
            arms[arm]=store(p,x,k,h,check,a,d,ans,targets,light,arm)
        if k.endswith('base'):
            old=loaded(held)['results'][k]
            origin=lamp_run.raw_files(old)
            origin['alternative']=loaded(arms['reduce_range'])['stored']
            roles={'after':'original','alternative':'reduce_range'}
        else:
            origin=lamp_run.raw_files(arms['uniform'])
            origin['alternative']=loaded(arms['point'])['stored']
            roles={'after':'uniform','alternative':'point'}
        q=lamp_run.take(root,p/'lamps',origin,lighting=LIGHTS)
        if k.endswith('base'):
            ref=loaded(loaded(read(root/'lamps_001/SUMMARY.json')['cases'][k])['images'])['photos']
            new=loaded(loaded(q)['images'])['photos']
            for who in ref:
                for name,z in ref[who].items():
                    need(np.array_equal(bench.rgba(z['file']),bench.rgba(new[who][name]['file'])))
        result[k]=dict(actions=arms,roles=roles,scores=q)
    verify_sources(files)
    return save(out/'SUMMARY.json',dict(setup=light,results=result))


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(),sys.argv[2]))
