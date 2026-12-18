"""Use the original sensor states, the adverse reference and the same power."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,save,read,loaded,ensure_isolated,sources_lock,verify_sources,pin
import lab
from quant_capture import SOURCE


def run(q,sub):
    need(sub.startswith('capture_pack_')and Path(sub).name==sub)
    d=q/sub
    d.mkdir()
    methods=sources_lock([HERE/i for i in ('CONTROL_LIGHT.md','pixel_intervals.py','control_host.py',
                    'control_capture.py','quant_capture.py','direct_lamp.py','native_probe.py','lab.py')])
    left=pin(q/'quant_photo_001/init/IMAGES.json')
    right=pin(q/'native_repair_001/314/EXPOSURES.json')
    need(left['sha256']=='9647275198092a7c83611342e78d740a271683550a0c76efbe7b6d6f512934d3')
    need(right['sha256']==SOURCE)
    row=loaded(left)
    files=row['assets']
    files['disclosed']=loaded(right)['files']['goal']
    before=loaded(row['original'])
    expected=before['expected']
    expected['disclosed']=read(q/'PIXEL_RECHECK.json')['cameras']['front']['shapes']['disclosed']['world']
    early=[[p,314,s,s!=32]for p in [50236,51750,52000,52250]for s in [32,512]]
    extra=[[52000,1277,8192,True]]
    prior=save(d/'PRIOR.json',dict(methods=methods,references=[left,right],early=early,extra=extra))
    record={}
    for phase,schedule in [('original',early),('high',extra)]:
        folder=d/phase
        folder.mkdir()
        stamp=save(folder/'ORDER.json',dict(schedule=schedule,rays=before['rays'],expected=expected,
                  files=files,prior=prior))
        host=lab.batch(folder,'paired',read(q/'runtime/DEPLOY.json')['blender'],HERE/'control_host.py',
                        stamp['path'],stamp['sha256'])
        note=pin(folder/'IMAGES.json')
        parsed=loaded(note)
        need(parsed['pid']==host['pid']and parsed['original']==stamp)
        record[phase]=dict(pictures=note,receipt=pin(folder/'paired.receipt.json'))
        print(phase,loaded(record[phase]['receipt'])['elapsed_s'],flush=True)
    verify_sources(methods)
    print(save(d/'SUMMARY.json',dict(plan=prior,batches=record)))


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(),sys.argv[2])
