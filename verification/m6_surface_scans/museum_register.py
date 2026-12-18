"""M. Turn complete raw 116 measurements into pairs without exposing synthetic replies."""
from pathlib import Path
from collections import Counter
import time,sys,traceback
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,pin,verify,save,read,loaded,need,sources_lock,verify_sources,ensure_isolated
import museum_inputs as inputs
import validation_run as va
import intake,pack

GATE='85de3330de69833f67a8d4068e9b57681d46e4fcf89fe3ad9922ccaf916e9c54'
PLACES='e14085781ac9f7a81c487f865ef049593938832e2d15a1f0c4577392f7b5e21d'


def base(root):
    return root/'museum'/'validation'


def provenance(root):
    d=base(root)
    ref=pin(d/'trial01/MEASURED.json')
    raw=loaded(ref)
    conf=loaded(raw['lock'])
    need(conf['assignment']['sha256']==PLACES)
    sites=loaded(conf['assignment'])
    need(sites['lock']['sha256']==GATE)
    policy=loaded(sites['lock'])
    verify_sources(conf['files'])
    verify_sources(policy['files'])
    need(set(sites['order'])==set(raw['cases'])and len(raw['cases'])==54)
    return ref,sites,policy


def case(raw,name,dest,scenes):
    q=va.fixed_refs(raw,dest,name)
    eligible=[]
    result={}
    panels={}
    if q['status']=='issued':
        view,_,at=va.reopen(raw)
        for tag in ('split','smooth'):
            both=('base',tag)
            if any(q['inputs'][z]['status']!='candidate'for z in both):
                result[tag]='no_scope'
                continue
            a,b=[va.get_job(q['inputs'][k],at)for k in both]
            if not (np.array_equal(a.support,b.support)and np.array_equal(a.moving,b.moving) and
                    np.array_equal(a.free,b.free) and np.array_equal(a.locked,b.locked) and a.sign==b.sign):
                result[tag]='different_support'
                continue
            need(np.array_equal(a.xyz,view.world)and np.array_equal(b.xyz,a.xyz)and np.array_equal(a.tri,b.tri))
            if name not in scenes:
                scenes[name]=pack.surface(a,dict(default='base'))
            for job,role in zip((a,b),both):
                pack.add_target(scenes[name],role,job,q['inputs'][role]['request'])
            result[tag]='paired'
            eligible.append(name+'-'+tag)
            panels[tag]=dict(pair=[q['inputs'][role]['pair']for role in both],
                          support=len(a.support),free=len(a.free),size=int(a.moving.sum()),
                          registry=raw)
    return dict(intake=q,eligible=eligible,status=result,geometry=panels)


def register(root,label):
    need(Path(label).name==label and label.startswith('intake_'))
    out=root/'museum'/label
    out.mkdir()
    raw,sites,policy=provenance(root)
    intake.install(loaded(policy['runtime']))
    rules=inputs.tools()
    gate=save(out/'LOCK.json',dict(methods=rules,measure=raw,start_ns=time.time_ns(),plan=GATE))
    data=loaded(raw)
    keys=sites['order']
    records={}
    table=Counter()
    worlds={}
    paired={}
    overview={}
    for name in keys:
        before=time.perf_counter()
        reg=data['cases'][name]
        span=loaded(reg)
        try:
            note=case(reg,name,out,worlds)
        except Exception as exc:
            save(out/(name+'_FAULT.json'),dict(stage=span['stage'],error=str(exc),
                 traceback=traceback.format_exc()))
            raise
        origin=note['intake']
        table[origin['status']]+=1
        wire=pack.subset(origin.get('wire',{}),'calls','reason','unchanged','elapsed_s','writes','entered_scope')
        for v in note['eligible']:
            paired[v]=['base',v.split('-',1)[1]]
        overview[name]=dict(phase=span['stage'],status=origin['status'],wire=wire,
                seconds=span.get('elapsed_s'),targets=note['status'],
                entries={k:pack.subset(t,'status','reason')for k,t in origin.get('inputs',{}).items()})
        records[name]=save(out/(name+'.json'),dict(note,seconds=time.perf_counter()-before))
        print(name,origin['status'],note['eligible'],flush=True)
    verify_sources(rules)
    keep=[k for k in paired]
    close=save(out/'REGISTERED.json',dict(lock=gate,order=keys,selected=keep,cases=records,stats=table))
    pack.export(out/'museum.json.gz',dict(schema=1,units='metres',source=close['sha256'],
              measurements=raw['sha256'],statuses=overview,ordered=keep,worlds=worlds,pairs=paired))
    print(close,dict(table),len(keep),flush=True)


if __name__=='__main__':
    ensure_isolated()
    register(Path(sys.argv[1]).resolve(strict=True),sys.argv[2])
