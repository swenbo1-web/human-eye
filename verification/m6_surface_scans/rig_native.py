"""Store one additional development key and render under the exact historical rigs."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
import mixed_render as mr
import mixture_repeat as rep
import numpy as np
from paths import HERE,ensure_isolated,loaded,read,pin,save,verify_sources,sources_lock,need
import verify_relit as vr
import rig_proof

DIGEST='ed75706ad84e8c8772e36d1e98847801385014f167048db3201b841514d3bc43'
PRIOR='0bca247b9b6860935cf26fa564aa96ca48cdc7ea6038033e58a9d14fc24148c8'


def get():
    entry=mr.io.unbox(HERE/'rig.json.gz',DIGEST)
    row=next(z for z in mr.ms.cases()if z[0]==mr.P)
    _,_,j,ans,on,*_=row
    item=entry['record']['closed']
    need(not ans and entry['case']==mr.P and mr.photo_set(mr.P)['together']==entry['lights'])
    goal=vr.ls.old.truth(vr.actuals()['P'],mr.P,j)
    note=vr.check(j,goal,ans,on[:,2].astype(np.float32),item['record'],3)
    y=j.xyz.copy()
    y[:,2]=mr.io.endpoint(j,mr.io.key(j.xyz,item['record']['row']['key']))
    note['continuous']=rig_proof.verify(row[:4]+(y,)+row[5:],entry['lights'],item['rig'])
    need(note['continuous']==item['audit'])
    return item['record'],note


def run(root,sub):
    need(sub.startswith('native_repair_')and Path(sub).name==sub)
    folder=root/sub
    folder.mkdir()
    t=time.perf_counter()
    prior=pin(root/'repeat_mix_001/SUMMARY.json')
    first=pin(root/'mixture_photo_001/SUMMARY.json')
    need(first['sha256']==rep.OLD and prior['sha256']==PRIOR)
    methods=sources_lock([HERE/(p+'.py')for p in ('rig_native','rig_proof','mixed_host','mixed_render',
                     'direct_lamp','mixture_repeat','lamp_run','prospect_native','native_probe','bench','lab')])
    schedule=[[32,314],[32,1123],[128,42721]]
    head=save(folder/'PLAN.json',dict(prior=prior,first=first,candidate=DIGEST,methods=methods,order=schedule))
    action,note=get()
    book,source=mr.pn.vp.load()
    cases=loaded(read(root/'prospect/response_prospect/SEALED.json')['issued'])['cases']
    k=mr.P
    d=dict(source=source['source'],histories={k:{'rebalanced':['proof']}},measurements={'proof':dict(evidence=action)})
    result=mr.pn.store(root,folder,k,'rebalanced',book,d,dict(stages=[note['geometry']],ids=[]),cases[k],head)
    files=mr.lamp_run.raw_files(result)
    baseline=[loaded(first)['observed'][k]]+[loaded(prior)['tests'][n][k]for n in ('32','128')]
    shots={}
    count=0
    for (samples,seed),old in zip(schedule,baseline,strict=True):
        trial=mr.shoot(root,folder/str(seed),head,files,k,samples,seed)
        a,b=[loaded(loaded(f)['shots'])for f in (old,trial)]
        for role,arm in a['results'].items():
            if role!='after':
                need(a['states'][role]['arrays']==b['states'][role]['arrays'])
            for tag,record in arm.items():
                new=b['results'][role][tag]
                need(all(new[x]==record[x]for x in ('lights','camera')))
                if role!='after':
                    need(np.array_equal(mr.bench.rgba(record['file']),mr.bench.rgba(new['file'])))
                    count+=1
        shots[str(seed)]=trial
    verify_sources(methods)
    return save(folder/'SUMMARY.json',dict(inputs=head,real=result,observed=shots,
                unchanged_controls=count,audit=note,elapsed_s=time.perf_counter()-t))


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(),sys.argv[2]))
