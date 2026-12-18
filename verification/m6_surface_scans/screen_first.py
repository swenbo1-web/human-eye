"""Post hoc prefix simulation on original C and H. Never use the next value to decide to stop."""
from pathlib import Path
from collections import Counter
import time,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,ensure_isolated,pin,save,read,need,loaded,sources_lock,verify_sources
import shared_reading as sr
import screening as sn
import continuation as cc
import pack
import verify_prospect as vp
from screening import az,fb
from anticipation import pc

FIRST='001ba84800836cccd06af708a6bc5c443cf19a1725c23da17798dc254a7866e2'


def grade(m,price):
    a=time.perf_counter()
    common=cc.common(m,price)
    centers=float(cc.value(m,common,'centers'))
    b=time.perf_counter()
    physical=float(cc.value(m,common,'physical'))
    c=time.perf_counter()
    second,side=sr.prepared(m,price)
    value=float(cc.value(m,second,'centers'))
    e=time.perf_counter()
    direct=float(cc.value(m,second,'physical'))
    best=min(physical,centers,value,direct)
    return dict(unshared=centers,physical=physical,shared=value,actual=direct,table=side,
                minimum=best,additional_s=[b-a,c-b,e-c,time.perf_counter()-e])


def query(j,known,allowed):
    t=time.perf_counter()
    m=az.chart(j,known,allowed)
    steps=az.ss.reduce(m)
    a=time.perf_counter()
    price=sn.build(m,count=32)
    b=time.perf_counter()
    entry=grade(m,price)
    return dict(price=price,stress=steps,model=fb.compact(m),seconds=[a-t,b-a],grade=entry)


def after_zero(j,row):
    m=az.chart(j,{},pc.window(j))
    az.ss.replay(m,row['stress'])
    need(sn.az.du.up(sn.checked(m,row['price']))==row['upper_mm'])
    return grade(m,row['price'])


def work(a,d,name,arm,base,cache,keep):
    j=pc.job(a,name)
    expected=pc.window(j)
    saved=[]
    history=d['histories'][name][arm]
    for n,h in enumerate(history):
        note=d['measurements'][h]
        q=dict(note['prior_heights'])
        state=note['evidence']['status']
        need(note['step']==len(q)and state in ('constructed','excluded'))
        stamp=None
        if state=='constructed' or n==len(history)-1:
            action='pass'if state=='constructed'else 'end'
        else:
            if q:
                order=tuple(sorted(q.items()))
                stamp=cache.get((name,order))
                if stamp is None:
                    stamp=h
                    row=query(j,dict(order),expected)
                    keep(h,row)
                    cache[(name,order)]=stamp
                best=keep(stamp,None)['grade']['minimum']
            else:
                best=base['minimum']
            action='stop'if best<=.021 else 'ask'
        saved.append(dict(record=h,read=len(q),check=stamp,outcome=action))
        if action!='ask':
            break
    return saved


def run(root,dep,folder):
    need(folder.startswith('screen_')and Path(folder).name==folder)
    path=root/'prospect'/folder
    path.mkdir()
    a,d=vp.load()
    pc.ps.rt.cones.runtime(dep)
    entries=pc.io.unbox(HERE/'polar.json.gz',FIRST)['prices']
    lock=save(path/'LOCK.json',dict(prior=FIRST,stamp=time.time_ns(),source=vp.DIGEST,
                type='retrospective on P',methods=sources_lock(list(HERE.glob('*.py')))))
    cache={}
    raw={}
    def keep(h,entry):
        if entry is not None:
            raw[h]=save(path/(h+'.json'),entry)
        return loaded(raw[h])
    output={}
    for name in a['ordered']:
        score=after_zero(pc.job(a,name),entries[name])
        cells={arm:work(a,d,name,arm,score,cache,keep)for arm in pc.ARMS}
        print(name,round(score['minimum'],5),*[str(t[-1]['read'])+t[-1]['outcome']for t in cells.values()],flush=True)
        output[name]=save(path/(name+'.json'),dict(scores=score,cells=cells))
    verify_sources(loaded(lock)['methods'])
    summary=save(path/'SUMMARY.json',dict(method=lock,output=output,test=raw))
    pack.export(path/'stopped.json.gz',dict(schema=1,units='metres',raw=summary['sha256'],source=FIRST,
             cases={k:loaded(v)for k,v in output.items()},checked={k:loaded(v)for k,v in raw.items()}))
    return pin(path/'stopped.json.gz')


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),sys.argv[3]))
