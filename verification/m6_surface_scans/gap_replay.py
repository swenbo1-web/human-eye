"""Measure the value of genuine information at fixed physical budgets, post hoc."""
from pathlib import Path
from collections import Counter
import sys,time,traceback
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,pin,save,read,verify,loaded,need,sources_lock,verify_sources,ensure_isolated
import verify_prospect as vp
import same_caps as sc
import prospect_protocol as pc
import pack

START='11807f1383af1478137bc155b1e63991edcb590a5af7e3bd54a0eebc91df493c'


def pair(a,d,k):
    j=pc.job(a,k)
    h=sorted(pc.ARMS,key=lambda arm:len(d['histories'][k][arm]))
    notes=[d['measurements'][d['histories'][k][arm][-1]]for arm in h]
    ans=[dict(row['prior_heights'])for row in notes]
    need(len(ans[0])<len(ans[1])and all(q['evidence']['status']=='constructed'for q in notes))
    both={**ans[0],**ans[1]}
    need(all(both[i]==z for i,z in ans[0].items())and set(both)<=set(pc.window(j)))
    keys=[pc.io.key(j.xyz,row['evidence']['row']['key'])for row in notes]
    return j,h,ans,both,keys


def compare(a,d,k,current):
    j,h,ans,both,keys=pair(a,d,k)
    y0,y1=keys
    accepted=sc.obtain(j,both,y0,current,512)
    # The true geometry enters *only* after the archival candidate has been computed.
    truth=vp.ec.truth(d,k,j)
    bounds=[]
    for visible,budget in [(ans[0],y0),(ans[0],y1),(both,y0)]:
        bounds.append(sc.fb.bound(j,visible,[],limit=budget,actual=truth))
    return dict(earlier=h[0],known=sorted(ans[0]),extra=sorted(set(both)-set(ans[0])),
                later=sorted(ans[1]),choice=accepted,certificates=bounds)


def run(root,dep,sub):
    check=pin(root/'PROSPECT_RECHECK.json')
    need(check['sha256']==START)
    info=loaded(check)
    a,d=vp.load()
    cases=[k for k in a['ordered']if k in info['earlier']+info['later']]
    need(len(cases)==6 and not info['different'])
    path=root/'prospect'/sub
    need(sub.startswith('gap_')and path.parent==root/'prospect')
    path.mkdir()
    capture=pin(root/'prospect/intake_001/REGISTERED.json')
    need(capture['sha256']==a['source'])
    registry=loaded(capture)
    plan=save(path/'LOCK.json',dict(config=pin(HERE/'GAP.md'),methods=sources_lock(list(HERE.glob('*.py'))),
                order=cases,aid=check,stamp=time.time_ns()))
    pc.ps.rt.intake.install(read(root/'runtime/DEPLOY.json'))
    pc.ps.rt.cones.runtime(dep)
    report={}
    for k in cases:
        view=pc.ps.ic.inf.view(root,registry,k)
        record=compare(a,d,k,view)
        report[k]=save(path/(k+'.json'),record)
        print(k,record['earlier'],record['choice']['status'],
              [w['bound']['upper_mm'] for w in record['certificates']],flush=True)
    verify_sources(loaded(plan)['methods'])
    stats=save(path/'RAW.json',dict(lock=plan,results=report))
    pack.export(path/'gap.json.gz',dict(schema=1,units='metres',raw=stats,parent=vp.DIGEST,
                cases={k:loaded(z)for k,z in report.items()}))
    return pin(path/'gap.json.gz')


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),sys.argv[3]))
