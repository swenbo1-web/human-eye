"""Same scenes, changed Cycles seed and sample count. Neither occurs in the fit."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,save,verify_sources,sources_lock,HERE,verify,loaded,pin,ensure_isolated
import mixed_render as m

OLD='cf065fd12d97552c52f465e9e26b96b434b1e487e93e106b1e36db14193501d0'


def run(q,sub):
    need(sub.startswith('repeat_mix_')and Path(sub).name==sub)
    path=q/sub
    path.mkdir()
    t=time.perf_counter()
    prior=pin(q/'mixture_photo_001/SUMMARY.json')
    need(prior['sha256']==OLD)
    book=loaded(prior)
    cases=book['real']
    methods=sources_lock([HERE/p for p in ('mixture_repeat.py','mixed_render.py','lamp_run.py',
            'mixed_host.py','direct_lamp.py','native_probe.py','bench.py','lab.py')])
    schedule=[[32,1123],[128,42721]]
    plans=save(path/'PLAN.json',dict(methods=methods,prior=prior,order=schedule))
    items={}
    for steps,seed in schedule:
        output=path/str(steps)
        output.mkdir()
        batch={}
        for k in (m.P,m.X):
            files=m.lamp_run.raw_files(cases[k])
            shots=m.shoot(q,output/k,plans,files,k,steps,seed)
            ctrl=loaded(book['observed'][k])
            now=loaded(shots)
            a,b=loaded(ctrl['shots']),loaded(now['shots'])
            for role,arm in a['results'].items():
                need(a['states'][role]['arrays']==b['states'][role]['arrays'])
                for tag,record in arm.items():
                    new=b['results'][role][tag]
                    need(all(new[d]==record[d]for d in ['lights','camera']))
            batch[k]=shots
        items[str(steps)]=batch
    verify_sources(methods)
    return save(path/'SUMMARY.json',dict(prior=plans,tests=items,elapsed_s=time.perf_counter()-t))


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(),sys.argv[2]))
