"""Reveal all M target arrays only after observing the complete, sealed decisions."""
from pathlib import Path
from collections import Counter,defaultdict
from fractions import Fraction as F
import sys,time,traceback
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,pin,save,need,verify,loaded,read,verify_sources,ensure_isolated,hashed,encoded
import museum_inputs as mi
import museum_worker as mw
import museum_plan as plan
import museum_register as mr
import response_run as sensor
import response_score as score
import response_trial as rt
import stroke,pack,proof_io as io,validation_run as va
import verify_responses as audit


def seal(root,digest):
    folder=root/'museum/response_museum'
    ticket=pin(folder/'SEALED.json')
    need(ticket['sha256']==digest)
    log=loaded(ticket)
    cfg=loaded(log['lock'])
    verify_sources(cfg['steps'])
    need(cfg['study']==mr.GATE)
    return folder,ticket,log,cfg


def raw_index(root,digest):
    area,ticket,s,cfg=seal(root,digest)
    charts=io.unbox(verify(cfg['charts']),cfg['charts']['sha256'])
    original=loaded(s['references'])['cases']
    need(charts['ordered']==cfg['order'] and set(cfg['order'])==set(original))
    documents={k:loaded(s[k])for k in ('baseline','placement','observations','initial',
                                       'subsequent','additional','followup')}
    cases={}
    for k in cfg['order']:
        p=dict(baseline=loaded(documents['baseline']['ordered'][k]),arms={})
        for arm in plan.ARMS:
            label=k+'~'+arm
            visits=[]
            for stage,imgs,soln in [('placement','observations','initial'),
                                    ('subsequent','additional','followup')]:
                offers=documents[stage]['ordered']
                if label not in offers:
                    need(stage=='subsequent')
                    continue
                proposal=loaded(offers[label])
                row=dict(selection=proposal)
                if proposal['result']['status']=='proposed':
                    reads=loaded(documents[imgs]['issued'][label])
                    need(reads['ticket']['binding']==[q['file']['sha256']for q in original[k]])
                    decision=loaded(documents[soln]['ordered'][label])
                    row.update(response=reads,choice=decision)
                visits.append(row)
            p['arms'][arm]=visits
        cases[k]=p
    return area,ticket,cfg,charts,cases,original


def cold(root,digest):
    area,gate,cfg,charts,cases,original=raw_index(root,digest)
    dest=area/'response_reveal'
    dest.mkdir()
    export=save(dest/'PREDICTIONS.json',cases)
    jobs={}
    for k in cfg['order']:
        v=mw.jobs(charts,k)
        ids=np.flatnonzero(v[0].moving).tolist()
        jobs[k]=dict(ids=ids,call='reveal-'+k,records=original[k])
    req=save(dest/'MEASURE.json',jobs)
    begin=save(dest/'START.json',dict(locked=gate,inputs=export,requests=req,
                 script=pin(Path(__file__)),start_ns=time.time_ns(),output='ARRAYS.json'))
    sensor.record(dest,'reveal',cfg['blender'],'reveal',begin)
    secret=pin(root/'museum/PRIVATE.json')
    need(secret['sha256']==read(mr.base(root)/'SELECTION_LOCK.json')['secret_sha256'])
    return save(dest/'OPENED.json',dict(start=begin,secret=secret,
                    received=pin(dest/'ARRAYS.json'),closed_ns=time.time_ns()))


def authenticated(name,pair,seed,truth):
    ids,fields=plan.perturb(pair,seed,name)
    actual=score.realized(pair,truth)
    for ref,t,field,reply in zip(pair,actual,fields,truth['answers'],strict=True):
        z=ref.target.copy()
        z[ids,2]+=np.array(field)*.001
        need(np.array_equal(t.target,z.astype('f')))
        need(np.array_equal(t.moving,ref.moving) and np.array_equal(t.free,ref.free))
        need(np.array_equal(t.tri,ref.tri) and np.array_equal(t.xyz,ref.xyz))
        need(set(reply['indices'])==set(ids))
        need(float(np.max(abs(t.target[:,2]-ref.target[:,2])))*1000<.00601)
    return actual


def actual_score(jobs,d):
    if d['status']!='constructed':
        return None
    y=io.key(jobs[0].xyz,d['row']['key'])
    a=score.effect(jobs,y)
    return dict(a,**audit.angles(jobs,y))


def calculate(root,outcome,label):
    area=root/'museum/response_museum/response_reveal'
    auth=pin(area/'OPENED.json')
    need(auth['sha256']==outcome)
    stage=loaded(auth)
    earlier=loaded(stage['start'])
    path,ticket,cfg,charts,cases,original=raw_index(root,earlier['locked']['sha256'])
    need(cases==loaded(earlier['inputs']))
    rows=loaded(stage['received'])
    seed=loaded(stage['secret'])['randomness']
    world=loaded(cfg['registration'])
    need(Path(label).name==label and label.startswith('score_'))
    out=area/label
    out.mkdir()
    start=save(out/'PROCESS.json',dict(open=auth,programs=mi.tools(),time_ns=time.time_ns()))
    results={}
    counts=defaultdict(Counter)
    for name in cfg['order']:
        t=time.perf_counter()
        src=mw.jobs(charts,name)
        actual=authenticated(name,src,seed,rows[name])
        work=cases[name]
        summary={}
        for arm,queries in work['arms'].items():
            arm_data=[]
            for i,v in enumerate(queries):
                if 'choice'not in v:
                    arm_data.append(None)
                    continue
                a=v['response']
                ids,m=plan.qualified(src,a)
                # Product binding was checked before exposure and independently above.
                tmp=dict(rows[name],call=a['ticket']['call'],ids=ids)
                audit.intact(src,actual,m,tmp,a['values'],ids)
                d=v['choice']['result']
                arm_data.append(actual_score(actual,d))
            summary[arm]=arm_data
            counts[arm][queries[-1].get('choice',queries[-1]['selection'])['result']['status']]+=1
        scene=name.split('-')[0]
        current,_,_=va.reopen(loaded(world['cases'][scene])['intake']['origin'])
        try:
            ideal=plan.oracle(actual,current)
        except (ValueError,RuntimeError,ArithmeticError,AssertionError)as exc:
            ideal=dict(status='unverified',reason=type(exc).__name__+' '+str(exc))
            save(out/(name+'_TRACE.json'),dict(traceback=traceback.format_exc()))
        counts['oracle'][ideal['status']]+=1
        prev=work['baseline']['result']
        prev_actual=actual_score(actual,prev)
        counts['baseline'][prev['status']]+=1
        doc=dict(actual=summary,baseline=prev_actual,perfect=ideal,seconds=time.perf_counter()-t)
        results[name]=save(out/(name+'.json'),doc)
        print(name,ideal['status'],[v[-1] is not None for v in summary.values()],flush=True)
    verify_sources(loaded(start)['programs'])
    done=save(out/'RESULTS.json',dict(counts=counts,process=start,results=results))
    print(dict(counts))
    def portable_entry(d):
        return {k:pack.subset(d,k)[k] for k in ('code','result','seconds')}
    for case in cases.values():
        case['baseline']=portable_entry(case['baseline'])
        for history in case['arms'].values():
            for row in history:
                for tag in ('selection','choice'):
                    if tag in row:
                        row[tag]=portable_entry(row[tag])
    pack.export(out/'measurements.json.gz',dict(schema=1,units='metres',source=done['sha256'],
              charts=cfg['charts']['sha256'],planned=ticket['sha256'],salt=seed,heldout=rows,
              cases=cases,scores={k:loaded(q)for k,q in results.items()}))
    return done


if __name__=='__main__':
    ensure_isolated()
    mode,main,dep,digest,*opts=sys.argv[1:]
    root=Path(main).resolve(strict=True)
    if mode=='open':
        print(cold(root,digest))
    else:
        need(mode=='score')
        rt.cones.runtime(Path(dep).resolve(strict=True))
        rt.intake.install(read(root/'runtime/DEPLOY.json'))
        print(calculate(root,digest,*opts))
