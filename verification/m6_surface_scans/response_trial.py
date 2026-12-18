"""Select from nominal inputs and six reissued readings, blind to other responses."""
from pathlib import Path
from fractions import Fraction as F
import sys,time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,pin,save,loaded,read,need,ensure_isolated,hashed,encoded
import reading_close as rc
import finite_reading as fr
import uncertainty_run as u
import band_run as br
import proof_io as io
import certified_band as cb
import stroke
import agreement
import cones,pack,intake

TAG='G23-smooth'
R=F(1,2000)
IDS=[2839,2554,2564,2792,2126,1747]


def baseline():
    cases=io.unbox(HERE/'reading.json.gz',rc.READING)['cases']
    original=cases[TAG]
    need(IDS==original['pins'])
    jobs=next(items for k,items,old in u.inputs() if k==TAG)
    note=original['tests'][str(R)]['result']
    import verify_band as vb
    key,_=vb.result_key(fr.reading(jobs,IDS,R),note,False)
    return jobs,key


def adjusted(job,ids,target_z):
    domain=set(np.flatnonzero(job.moving).tolist())
    need(len(ids)==len(set(ids))==len(target_z)and set(ids)<=domain)
    target=job.target.copy()
    target[ids,2]=target_z
    t=stroke.Problem(job.xyz,target,job.tri,sorted(domain),job.support,job.sign)
    need(np.array_equal(t.free,job.free))
    return t


def pending(jobs,item,ticket):
    """A public answer needs its own in-memory call context. No file references accepted."""
    need(type(item)is dict and set(item)=={'call','ids','answers'})
    need(item['call']==ticket['call']and item['ids']==ticket['ids'])
    need(len(set(item['ids']))==len(item['ids']) and all(type(i)is int for i in item['ids']))
    need(type(item['answers'])is list and len(item['answers'])==2)
    need(hashed(encoded(item))==ticket['payload'])
    observed=[]
    for side,(j,a) in enumerate(zip(jobs,item['answers'])):
        need(type(a)is dict and set(a)=={'source','values','side'})
        need(type(a['side'])is int and a['side']==side and a['source']==ticket['binding'][side])
        need(type(a['values'])is list and len(a['values'])==len(item['ids']))
        centers=[]
        for i,v in zip(item['ids'],a['values']):
            need(type(v)is int and -2**22<v<2**22)
            z=F(v,2**20)
            need(abs(z-F(float(j.target[i,2])))*1000+R<=cb.EPS,'outside registered interval')
            centers.append(float(z))
        observed.append(adjusted(j,item['ids'],centers))
    return tuple(observed)


def replan(jobs,ids,current):
    guard=fr.reading(jobs,ids,R)
    note=br.attempt(guard,current,512)
    if note['status']=='unknown'and 'key'in note:
        note['adverse']=rc.test(jobs,ids,R,note)
    return note


def summarize(m,y):
    state=agreement.state(m.jobs,y)
    record=u.record(m,y)
    return dict(nominal=state['minimum_gain_mm'],safety=state['verified'],
                robust=bool(state['verified']and record.get('proved')),record=record)


def decision(jobs,key,request,ticket,current):
    need(ticket['ids']==IDS)
    t=time.perf_counter()
    new=pending(jobs,request,ticket)
    guard=fr.reading(new,IDS,R)
    whole=cb.Band(new,sorted(guard.base))
    prior=summarize(guard,key)
    e=time.perf_counter()
    optimistic=br.attempt(whole,current,512)
    if optimistic['status']=='constructed':
        y=io.key(new[0].xyz,optimistic['key'])
        optimistic['stress']=summarize(guard,y)
    a=time.perf_counter()
    protected=replan(new,IDS,current)
    b=time.perf_counter()
    return dict(call=request['call'],inherited=prior,centers=optimistic,
         intervals=protected,seconds=dict(inherit=e-t,centers=a-e,intervals=b-a))


def gate(d):
    current=d['status']
    if current=='unknown' and 'adverse'in d and d['adverse']['state']=='excluded':
        return 'excluded'
    return current


def do_trial(root,dep,src,digest):
    need(src.name=='DELIVERED.json'and pin(src)['sha256']==digest)
    data=read(src)
    outputs=src.parent/'decisions'
    outputs.mkdir()
    jobs,y=baseline()
    intake.install(read(root/'runtime/DEPLOY.json'))
    cones.runtime(dep)
    current=u.snapshot(root,TAG)
    need(len(data)==16)
    rows={}
    for name,item in sorted(data.items()):
        need(name in {f'U{i:02d}'for i in range(16)})
        d=decision(jobs,y,item['values'],item['ticket'],current)
        rows[name]=save(outputs/(name+'.json'),d)
        print(name,d['inherited']['robust'],d['centers']['status'],
              d['centers'].get('stress',{}).get('robust'),gate(d['intervals']),flush=True)
    print(save(src.parent/'DECISIONS.json',dict(delivered=pin(src),cases=rows,
          time_ns=time.time_ns(),script=pin(Path(__file__)),edit_authority=False)))


if __name__=='__main__':
    ensure_isolated()
    do_trial(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),
             Path(sys.argv[3]).resolve(strict=True),sys.argv[4])
