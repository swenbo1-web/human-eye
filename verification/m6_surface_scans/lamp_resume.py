"""Offline extension of one fixed-answer swap, no second instrument acquisition."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,loaded,read,save,pin,need,ensure_isolated,sources_lock,verify_sources
import lamp_owner as owner
import lab,pack

OLD='05f24dce15b7f5e15063c932029dfed2504718c03ef51f4a98822061e9dd83f7'
JOB='42aebb316397ef3c1c0d31184817e37c735e9d610f8349a60af32d6a92cbd234'


def allowed(raw):
    notes=loaded(raw)
    for f in notes['unusual']:
        p=Path(f)
        need(p.parent==HERE/'__pycache__' and p.suffix=='.pyc' and not p.exists())
    need(all(not f.endswith('.json.gz') or Path(f)==HERE/owner.ls.X[0]for f in notes['ledger']))
    return notes['outcome']


def run(root,dep,name):
    source=root/'exchange_light_001'
    before=read(source/'swap/RESULT.json')
    need(before['output']['sha256']==OLD)
    a=pin(source/'swap/INPUT.json')
    need(a['sha256']==JOB)
    first=allowed(before['output'])
    need(first['status']=='open')
    need(Path(name).name==name and name.startswith('swap_refined_'))
    out=root/name
    out.mkdir()
    files=sources_lock([HERE/t for t in ('lamp_worker.py','lamp_solo.py','lamp_refine.py',
                       'lamp_resume.py','relief_exchange.py','reilluminate.py')])
    verify_sources(read(source/'REQUIREMENTS.json')['methods'])
    b=save(out/'INPUT.json',loaded(a))
    need(loaded(a)==loaded(b)and a['sha256']==b['sha256'])
    worker=lab.python(out,'worker',HERE/'lamp_solo.py',root,dep,b['path'],b['sha256'])
    need(worker['returncode']==0)
    new=pin(out/'OUTPUT.json')
    second=allowed(new)
    result=save(out/'BATCH.json',dict(solve=worker,owner=before['owner'],output=new))
    data=owner.finish({'swap':result})
    verify_sources(files)
    need(first['log']==second['log'])
    print(first['status'],second['status'],len(second['attempts']),flush=True)
    record=save(out/'SUMMARY.json',dict(methods=files,previous=before['output'],
                 observed=loaded(before['owner'])['received'],receipt=result,extra_reads=0))
    pack.export(out/'swap.json.gz',dict(schema=1,units='metres',source=record['sha256'],
             prior=owner.PRIOR,first=first,changed=[owner.DROP,owner.EXTRA],cases=data))
    return pin(out/'swap.json.gz')


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3]))
