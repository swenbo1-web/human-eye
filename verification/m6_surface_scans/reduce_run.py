"""Owner-only. Never open the current Blender session. Do not render an external input."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,pin,save,read,loaded,ensure_isolated,verify_sources,sources_lock
import lab
OLD='174ba9974cfe43276d8b67848a3179e2fb324b99fd2d7dabb7ec189d899de20b'


def run(root,sub,pilot):
    d=root/sub
    need(d.resolve().parent==root and sub.startswith('acc_'))
    d.mkdir()
    prev=pin(root/'quant_photo_001/SUMMARY.json')
    need(prev['sha256']==OLD)
    data=loaded(loaded(prev)['cases']['init']['proof'])
    scope=loaded(data['original'])
    group=data['records']['before']['tile']
    file=sources_lock([HERE/i for i in ('REDUCTION.md','reduce_host.py','reduce_run.py','lab.py',
                                         'direct_lamp.py','native_probe.py')])
    schedule=[['zero',0,1],['one',1,1],['left',0,256],['right',256,256]]
    windows=8 if pilot else 64
    total=windows*512
    if pilot:
        keys=['before']
    else:
        keys=['before','after','goal']
    schedule+=[['plain',0,total]]+[[f'p{i:03d}',i*512,512]for i in range(windows)]
    lock=save(d/'PRIOR.json',dict(source=prev,seed=314,lights=group['lights'],files=data['assets'],
              hashes=scope['expected'],total=total,requests=schedule,pilot=pilot,rays=scope['rays'],
              strength=scope['strength'],order=keys,methods=file))
    binary=read(root/'runtime/DEPLOY.json')['blender']
    evidence={}
    for k in keys:
        f=d/k
        f.mkdir()
        hint=save(f/'READ.json',dict(role=k,plan=lock))
        h=lab.batch(f,'measure',binary,HERE/'reduce_host.py',hint['path'],hint['sha256'])
        output=pin(f/'FILMS.json')
        notes=loaded(output)
        need(notes['pid']==h['pid']and notes['inputs']==hint)
        timing=pin(f/'measure.receipt.json')
        print(k,len(notes['outputs']),loaded(timing)['elapsed_s'],flush=True)
        evidence[k]=dict(raw=output,stats=timing)
    verify_sources(file)
    print(save(d/'SUMMARY.json',dict(audit=lock,receipts=evidence)))


if __name__=='__main__':
    ensure_isolated()
    need(sys.argv[3]in ('development','measure'))
    run(Path(sys.argv[1]).resolve(),sys.argv[2],sys.argv[3]=='development')
