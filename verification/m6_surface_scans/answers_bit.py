"""Can a single registered option be shared across all passing replies?

Derive the predicate from the proved positives, never from realized hidden
coordinates. Existing certificates with the same key are reused exactly.
Every other passing member is tested again with the boundary key.
"""
from pathlib import Path
from collections import defaultdict
import os,time,sys
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,pin,HERE,loaded,read,save,sources_lock,verify_sources,ensure_isolated
import verify_exchange as ve
import binary_witness as bw

ui=bw.ui
ls=bw.ls
io=bw.io
RX='38f0c4dfe552f57cb0a9d909f8622ee0dc97b7e2029f08e715b0df1c578c5904'
TD='12966eb08f8f9490d5cfb06e4a753ccb80ead8a7ea9b638ad9b0d8b5a62ced3e'


def actions():
    groups=defaultdict(dict)
    for (i,v,x),row in ve.evidence().items():
        if row['status']in ('constructed','twilight'):
            groups[i,v][x]=row['trial']['key']
    return groups


def rule(j,i,values):
    allowed=ls.pc.ps.alphabet(j,i)
    forward=1 if max(values)==max(allowed)else -1
    signal=min(values,key=lambda x:x*forward)
    need(set(values)=={x for x in allowed if (x-signal)*forward>=0})
    return (forward,signal),values[signal]


def run(root,dep,dst):
    need(dst.parent==root and dst.name.startswith('shares_'))
    dst.mkdir()
    t=time.perf_counter()
    need(pin(root/'EXCHANGE_RECHECK.json')['sha256']==RX and pin(root/'TWILIGHT_RECHECK.json')['sha256']==TD)
    refs=sources_lock([HERE/n for n in ('answers_bit.py','binary_witness.py','verify_exchange.py',
                        'verify_twilight.py','box_margin.py')])
    j,a,_,_,_=ui.br.inputs()
    groups=actions()
    need(len(groups)==12 and sum(map(len,groups.values()))==40)
    proposals=[]
    for (i,v),table in sorted(groups.items()):
        pred,key=rule(j,i,table)
        trials=[t for t,h in table.items()if h!=key]
        proposals.append(dict(i=i,v=v,condition=pred,key=key,to_check=trials))
    head=save(dst/'PRIOR.json',dict(proposals=proposals,sources=refs,control=RX,extra=TD))
    ui.cones.runtime(dep)
    ui.ex.post.intake.install(read(root/'runtime/DEPLOY.json'))
    view=ui.ex.post.live(root,ui.CASE)
    results=[]
    for b in proposals:
        i=b['i']
        v=b['v']
        for x in b['to_check']:
            s={n:u for n,u in a.items()if n!=v}|{i:x}
            try:
                item=bw.assess(j,s,b['key'],view)
                q=item['result']['angular']
                need(q['feasible_normals']and q['monotone'])
            except ValueError as exc:
                item=dict(status='open',message=str(exc))
            results.append(save(dst/f'{i}_{v}_{x}.json',dict(i=i,v=v,x=x,**item)))
            print(i,v,x,item['status'],round(time.perf_counter()-t,2),flush=True)
    verify_sources(refs)
    doc=save(dst/'END.json',dict(head=head,parts=results,seconds=time.perf_counter()-t))
    f=dst/'shares.json.gz'
    ui.pack.export(f,dict(schema=1,units='metres',source=doc['sha256'],proposals=proposals,
                          tests=[loaded(h)for h in results]))
    print(pin(f))


if __name__=='__main__':
    ensure_isolated()
    q=Path(sys.argv[1]).resolve()
    run(q,Path(sys.argv[2]).resolve(),(q/sys.argv[3]).resolve())
