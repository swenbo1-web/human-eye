"""Disclosed pressure tests on new power-specific strokes. No model or asset writes."""
from pathlib import Path
import os,sys
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
import rig_native as native
from paths import HERE,need,read,verify_sources,sources_lock,save,pin,ensure_isolated
from mixed_render import P,io,ms
import numpy as np
import sky_challenge,mixture_seek,mixed_bounds as mb,pack
import reilluminate as rl
import shade_step as st
import several,veto_light as veto
PANEL='6393f623bd1ba339f5da1f72dcb59dd34afa29433a02ac147805a1d4abd15ee5'
PRIOR='d8edd832c76969966de9615ad4cc22d6d33650a7b097c0f9d11152f637e1a434'


def refit(root,row,margin):
    k,_,j,ans,_,c,r,_=row
    h0=veto.oldon(row)
    ob=st.Policy(j,ans,h0,3)
    ob.smooth()
    check=rl.Issue(j,ans,h0,rl.live(root,k),3)
    notes=[]
    for _ in range(6):
        key,p=ob.solve()
        need(p>.021)
        z=veto.after(row,key)
        need(several.whole(z,3,False)[1]==0)
        m=ms.trial(z,False)
        vals=[]
        for dirs,flag,v in st.adverse(m,3,tries=1):
            goal=c.copy()
            goal[m.nodes,2]+=.001*r[m.nodes]*flag
            vals.append(float(ob.add(key,goal,dirs,margin)))
        info,rec=check.reason(key)
        notes.append(dict(proposal=info,minimum_sampled=min(vals)))
        if rec:
            return dict(steps=notes,margin=margin,trial=rec)
    raise ValueError('open')


def mix(row,L):
    n=2048
    rays=np.array(L,float)
    rays/=rays[:,2:]
    ws=np.linspace(0,1,n+1)
    v,sign=mixture_seek.mix(ms.trial(row,False),np.tile(rays[None,:,:],(len(ws),1,1)),ws,4)
    i=int(np.argmin(v))
    need(0<i<n)
    a,b=L
    pair=[[x*i*b[2]for x in a],[x*(n-i)*a[2]for x in b]]
    w=dict(lights=pair,flags=sign[i].tolist())
    audit=mb.interval(*mb.edges(row,w['flags'],False),pair,3)
    need(audit['gain'][1]<0)
    return dict(weights=[i,n-i],record=w,audit=audit)


def run(q,dep,sub):
    need(sub.startswith('known_rig_')and Path(sub).name==sub)
    d=q/sub
    d.mkdir()
    rl.intake.install(read(q/'runtime/DEPLOY.json'))
    rl.cones.runtime(dep)
    lock=sources_lock([HERE/p for p in ('rig_reject.py','rig_native.py','sky_challenge.py',
            'veto_light.py','reilluminate.py','shade_step.py','mixed_bounds.py','scalar_panels.py')])
    sheet=pin(q/'refit_001/FINISH.json')
    need(sheet['sha256']==PRIOR)
    plan=save(d/'START.json',dict(methods=lock,prior=sheet,rig=native.DIGEST,panels=PANEL,post_hoc=True))
    entry=io.unbox(HERE/'rig.json.gz',native.DIGEST)
    rows={v[0]:v for v in several.cases()}
    doc=entry['record']
    origin=rows[P]
    def changed(t):
        return veto.after(origin,io.key(origin[2].xyz,t['row']['key']))
    probes={k:mix(changed(v['trial']),entry['lights'])for k,v in doc['refit'].items()}
    bad=sky_challenge.choose(changed(doc['closed']['record']),3,[])
    need(bad['status']=='adverse')
    info=dict(counters=probes,additional=bad,fixed=read(q/'refit_001/FINISH.json')['lights'])
    output={}
    for k,m in (('P160v-smooth',.0002),('X282v-smooth',.0006)):
        output[k]=refit(q,rows[k],m)
        print(k,len(output[k]['steps']),output[k]['trial']['row']['key']['sha256'],flush=True)
    verify_sources(lock)
    receipt=save(d/'RESULT.json',dict(info=info,tests=output,prior=plan))
    f=d/'rig_counter.json.gz'
    pack.export(f,dict(schema=1,units='metres',panels=PANEL,old=PRIOR,candidate=native.DIGEST,
                       source=receipt['sha256'],tests=output,**info))
    print(pin(f))


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3])
