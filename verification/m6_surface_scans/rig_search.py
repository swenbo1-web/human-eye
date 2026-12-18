"""Post-hoc repair for the actual two-light reversal, arbitrary proportions."""
from pathlib import Path
import os,sys,time
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
from fractions import Fraction as F
import numpy as np
import rig_proof as proof,rig_price as rp,veto_light as veto
import shade_step,lighting_sources,pack,several as ms
import reilluminate as rl,cones,intake,mixed_render
from paths import need,read,HERE,pin,save,verify_sources,sources_lock,ensure_isolated


def light_cut(z,game,lights,depth=15):
    table=proof.Cages(z,lights,game.sub)
    faces={tuple(tri):t for t,tri in enumerate(game.policy.faces.tolist())}
    used=[faces[tuple(f[0])]for f in table.rules]
    segments=[]
    todo=[(F(0),F(1),0)]
    cache={}
    local=game.init.copy()
    floor=1.e10
    while todo:
        a,b,k=todo.pop()
        terms=[]
        for i,j in ((a,a),(a,b),(b,b)):
            if (i,j)not in cache:
                c,d=(np.array([float(p),1-float(p)])for p in (i,j))
                value,upper,t,_,local=game.price(game.term(c,d),local)
                prices=np.rint(t[used,1:]*1.e6).astype(np.int64)
                cache[i,j]=(value,pack.frame(prices,'<i8'))
            amount,receipt=cache[i,j]
            if amount<.003:
                if k>=depth or i==j:
                    return None,(str(i),str(j),float(amount))
                m=(a+b)/2
                todo.extend([(m,b,k+1),(a,m,k+1)])
                break
            terms.append(receipt)
        else:
            segments.append([str(b),terms])
    doc=dict(bins=game.sub,panels=segments)
    return doc,proof.verify(z,lights,doc)


def run(q,sub,dep):
    d=(q/sub).resolve()
    need(q==d.parent and sub.startswith('light_repair_'))
    d.mkdir()
    intake.install(read(q/'runtime/DEPLOY.json'))
    cones.runtime(dep)
    case=veto.CASE
    lights=mixed_render.photo_set(case)['together']
    src=sources_lock([HERE/t for t in ('veto_light.py','shade_step.py','rig_proof.py','rig_price.py',
                                        'rig_search.py','mixed_render.py','arc_envelope.py')])
    sheet=pin(q/'refit_001/FINISH.json')
    start=save(d/'PLAN.json',dict(case=case,inputs=sheet,lights=lights,src=src,development=True,
            objective='first strictly covered with predicted margin over 100e-6',bins=4,max_rounds=12))
    initial=next(t for t in ms.cases()if t[0]==case)
    row=initial[:7]+(None,)
    old=veto.oldon(row)
    j,ans=row[2:4]
    view=rl.live(q,case)
    # A separate domain certificate for the smaller square. Never
    # silently substitute it for a rejected larger-domain experiment.
    refit={}
    for radius in [2,3]:
        p=read(q/f'refit_001/method_{radius}.json')
        key=ms.io.key(j.xyz,p['key'])
        gate=rl.Issue(j,ans,old,view,radius)
        info,record=gate.reason(key)
        print('repeat',radius,info['outcome'],flush=True)
        refit[str(radius)]=dict(info=info,trial=record)
    plan=shade_step.Policy(j,ans,old,3)
    plan.smooth(3.)
    game=rp.Game(plan,lights,4)
    check=rl.Issue(j,ans,old,view,3)
    t=time.perf_counter()
    reduced=None
    for key in game.pursue(.00028,rounds=12):
        item=plan.log[-1]
        print(item,flush=True)
        if item['margin']<.0001:
            continue
        info,record=check.reason(key)
        item['check']=info
        if not record:
            continue
        z=veto.after(row,key)
        packet,audit=light_cut(z,game,lights)
        item['rig']=audit
        if packet:
            reduced=dict(record=record,rig=packet,audit=audit)
            break
    data=dict(refit=refit,log=plan.log,closed=reduced,elapsed=time.perf_counter()-t)
    verify_sources(src)
    complete=save(d/'RESULT.json',data)
    need(reduced,'no certificate')
    file=d/'rig.json.gz'
    pack.export(file,dict(schema=1,units='metres',prior=sheet['sha256'],case=case,
                  record=data,lights=lights,source=complete['sha256']))
    print(pin(file),reduced['audit'])


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(),sys.argv[3],Path(sys.argv[2]).resolve())
