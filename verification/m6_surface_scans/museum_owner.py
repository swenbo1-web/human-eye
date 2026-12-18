"""Ordered M progression. All choices sealed before the corresponding captures."""
from pathlib import Path
import sys,time,secrets
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,pin,save,need,verify,loaded,read,verify_sources,ensure_isolated
import lab,museum_inputs,museum_register as mr,museum_worker as mw,museum_plan as mp
import response_run as sensor
import proof_io as io


def create(root,where,catalog,stamp,code):
    policy=read(mr.base(root)/'SELECTION_LOCK.json')
    seed=pin(root/'museum/PRIVATE.json')
    need(seed['sha256']==policy['secret_sha256'])
    hidden=loaded(seed)['randomness']
    raw=io.unbox(verify(catalog),catalog['sha256'])
    origin=mr.base(root)/'trial01'
    setups={}
    for k in raw['ordered']:
        h,target=k.split('-')
        base=origin/h/'sources'
        inp=mw.jobs(raw,k)
        subset,fields=mp.perturb(inp,hidden,k)
        setups[k]=dict(ids=subset,changes=fields,references=[pin(base/j/'SOURCE.json')for j in ('base',target)])
    d=save(where/'UNSEEN.json',dict(origin=catalog,private_reference=seed['sha256'],jobs=setups,closed_ns=time.time_ns()))
    verify_sources(code)
    lab.batch(where,'make',stamp,HERE/'museum_host.py',verify(d),d['sha256'])
    return pin(where/'ISSUED.json')


def stage(root,dep,out,name,mode,work,lock,repeat=0):
    folder=out/name
    verify_sources(loaded(lock)['steps'])
    if not repeat:
        folder.mkdir()
        choices=save(folder/'INPUTS.json',work)
        ref=save(folder/'REQUEST.json',dict(mode=mode,charts=loaded(lock)['charts'],
              worklist=choices,registration=loaded(lock)['registration'],start_ns=time.time_ns()))
    else:
        ref=pin(folder/'REQUEST.json')
        need(mode==loaded(ref)['mode']and work==loaded(loaded(ref)['worklist']))
    ran=lab.python(folder,'worker'+str(repeat),HERE/'museum_worker.py',root,dep,verify(ref),ref['sha256'])
    if ran['returncode']:
        print(verify(ran['log']).read_text('utf8')[-1100:],flush=True)
    need(not ran['returncode'],name)
    verify_sources(loaded(lock)['steps'])
    outcome=pin(folder/'OUTCOMES.json')
    data=loaded(outcome)
    need(data['request']==ref and set(work)==set(data['ordered']))
    print(name,data['summary'],round(data['duration'],3),flush=True)
    return outcome


def ask(out,published,name,choices,binary,prior=None):
    d=out/name
    d.mkdir()
    selected=loaded(choices)['ordered']
    sources=loaded(published)['cases']
    to_send={}
    for k,q in selected.items():
        result=loaded(q)['result']
        if result['status']!='proposed':
            continue
        ids=result['ids']
        need(len(ids)<=mp.LIMIT and len(ids)==len(set(ids)))
        case,arm=k.split('~')
        need(result['arm']==arm)
        if prior is not None:
            old=loaded(prior[k])['ticket']
            need(arm=='R'and old['ids']==ids[:mp.FIRST]and len(ids)>mp.FIRST)
        to_send[k]=dict(ids=ids,records=sources[case],call=secrets.token_hex(16))
    request=save(d/'REQUESTS.json',to_send)
    capture=save(d/'CAPTURE.json',dict(requests=request,output='TICKS.json',choices=choices))
    sensor.record(d,'tick',binary,'tick',capture)
    answers=sensor.issue(loaded(request),read(d/'TICKS.json'))
    issued={}
    for k,val in answers.items():
        if prior is not None:
            old=loaded(prior[k])
            need(old['ticket']['binding']==val['ticket']['binding'] and
                 old['ticket']['call']!=val['ticket']['call'])
            for a,b in zip(old['values']['answers'],val['values']['answers'],strict=True):
                need(a['source']==b['source'] and a['values']==b['values'][:mp.FIRST])
        issued[k]=save(d/(k+'.json'),val)
    requests=sum(len(v['ids'])for v in to_send.values())
    print(name,len(issued),requests,flush=True)
    return save(d/'ISSUE.json',dict(capture=capture,issued=issued,total_returned=requests))


def gate(root,folder):
    charts=pin(folder/'museum.json.gz')
    evidence=pin(folder/'REGISTERED.json')
    baseline=loaded(evidence)
    need(baseline['lock']and io.unbox(verify(charts),charts['sha256'])['source']==evidence['sha256'])
    verify_sources(loaded(baseline['lock'])['methods'])
    raw,sites,policy=mr.provenance(root)
    need(raw==loaded(baseline['lock'])['measure'])
    version=loaded(policy['runtime'])
    return dict(charts=charts,registration=evidence,steps=museum_inputs.tools(),blender=version['blender'],
             order=baseline['selected'],study=mr.GATE,start_ns=time.time_ns())


def run(root,dep,label):
    need(Path(label).name==label and label.startswith('intake_'))
    workspace=root/'museum'
    where=workspace/'response_museum'
    where.mkdir()
    g=gate(root,workspace/label)
    cases=g['order']
    need(len(cases)==len(set(cases)) and len(cases)>0)
    lock=save(where/'LOCK.json',g)
    binary=g['blender']
    assets=create(root,where,g['charts'],binary,g['steps'])
    print('ready',len(cases),flush=True)
    first={k+'~'+arm:None for k in cases for arm in mp.ARMS}
    zero=stage(root,dep,where,'base','base',{k:None for k in cases},lock)
    placement=stage(root,dep,where,'s1','select',first,lock)
    data=ask(where,assets,'response_first',placement,binary)
    delivered=loaded(data)['issued']
    choice=stage(root,dep,where,'d1','decide',delivered,lock)
    unresolved={k:delivered[k]for k,p in loaded(choice)['ordered'].items()
          if k.endswith('~R')and loaded(p)['result']['status']in ('unknown','excluded')
          and len(loaded(delivered[k])['ticket']['ids'])==mp.FIRST}
    placement2=stage(root,dep,where,'s2','select',unresolved,lock)
    data2=ask(where,assets,'response_second',placement2,binary,delivered)
    choice2=stage(root,dep,where,'d2','decide',loaded(data2)['issued'],lock)
    verify_sources(g['steps'])
    stamp=dict(lock=lock,references=assets,baseline=zero,placement=placement,observations=data,initial=choice,
               subsequent=placement2,additional=data2,followup=choice2,time_ns=time.time_ns(),edit_allowed=False)
    return save(where/'SEALED.json',stamp)


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),sys.argv[3]))
