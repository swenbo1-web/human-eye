"""Can a threshold bit replace a disclosed code for this surface and this objective?

This is an existence test at the same 16 prior answers. It is not an
a-priori rule for picking an address or manufacturing a trusted prior.
Two stages see different data. Each geometric proposal comes from the
boundary code and must work unmodified for every code on its passing side.
"""
from pathlib import Path
from fractions import Fraction as F
import sys,os,time
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
import verify_codes as vc
from verify_codes import ui,sw,ls,io,vr
from paths import need,HERE,pin,save,read,loaded,sources_lock,verify_sources,ensure_isolated
import numpy as np

# Same sign convention as the raw absolute height ticks, not the per-surface depth axis.
RULES={699:(1,-340),834:(-1,-324),849:(1,-1001)}


def relation(i,z):
    op,p=RULES[i]
    return (z-p)*op>=0


def menu():
    a=io.unbox(HERE/'interior_reply.json.gz',vc.lamp_last.FIRST)
    b=io.unbox(HERE/'last_reply.json.gz',vc.LAST)
    d={(o['i'],o['x']):o['result']['key']for o in a['details']if o['status']=='constructed'}
    d[b['i'],b['x']]=b['result']['result']['key']
    return {i:d[i,z]for i,(_,z)in RULES.items()}


def terms(j,ans,h):
    a=ls.pc.ps.model(j,ans)
    hp=ui.hp
    y=io.key(j.xyz,h)
    reading=ui.ball.rp.stress(a,ans,y)[0]
    k=F(round(reading.statistics(y)['rms_mm']*10**9),10**9)
    q=hp.cv.Curved(hp.chart(a,ls.pc.ps.rt.R),0)
    note=dict(k=str(k),compensation=hp.es.prices(q,q.terms(y,k)))
    table=hp.fc.verify(q,hp.cb.Band(a.jobs,[]),y,note)
    need(table['verified'])
    return dict(note=note,proof=table)


def assess(j,ans,h,view):
    m=ls.pc.ps.model(j,ans)
    history=terms(j,ans,h)
    y=io.key(j.xyz,h)
    covered=vr.coverage(j,ans,y,3)
    need(covered['minimum_pm']>0)
    seen=ui.ex.post.ur.approval(m,y,view)
    check=ui.ex.ag.state(m.jobs,y)
    need(check['verified']and seen['ok'])
    return dict(status='constructed',result=dict(angular=m.check(y),key=h,cover=covered,
                         balance=history,visible=seen,nominal=check['minimum_gain_mm']))


def run(root,dep,sub):
    t0=time.perf_counter()
    need(Path(sub).name==sub and sub.startswith('binary_'))
    dst=root/sub
    dst.mkdir()
    reads=set()
    def hook(event,args):
        if event=='open'and isinstance(args[0],str)and args[0].endswith('.json.gz'):
            reads.add(Path(args[0]).name)
    sys.addaudithook(hook)
    j,a,_,_,_=ui.br.inputs()
    keys=menu()
    methods=sources_lock([HERE/name for name in ('binary_witness.py','curved_budget.py','audit_lamp.py')])
    head=save(dst/'CONDITIONS.json',dict(prior=sorted(a.items()),methods=methods,conditions=RULES,
                    fixed_keys=keys,task='post-hoc'))
    ui.cones.runtime(dep)
    ui.ex.post.intake.install(read(root/'runtime/DEPLOY.json'))
    view=ui.ex.post.live(root,vc.ev.CASE)
    parts=[]
    for i,h in keys.items():
        for tick in ls.pc.ps.alphabet(j,i):
            if relation(i,tick):
                row=assess(j,a|{i:tick},h,view)
                parts.append(save(dst/(str(i)+'_'+str(tick)+'.json'),dict(i=i,x=tick,**row)))
                print(i,tick,h['sha256'][:8],row['result']['cover']['minimum_pm'],flush=True)
    verify_sources(methods)
    need(reads=={'later.json.gz',ls.W[0],'light_positions.json.gz','beam.json.gz',
                 'interior_reply.json.gz','last_reply.json.gz'})
    log=save(dst/'END.json',dict(inputs=head,parts=parts,reads=sorted(reads),seconds=time.perf_counter()-t0))
    f=dst/'binary.json.gz'
    ui.pack.export(f,dict(schema=1,units='metres',source=log['sha256'],conditions=RULES,
            rows=[loaded(p)for p in parts],prior=ls.W[1]))
    return pin(f)


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3]))
