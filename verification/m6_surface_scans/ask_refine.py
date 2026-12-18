"""Check a fixed legal adversarial field for each unresolved budget."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,ensure_isolated,sources_lock,verify_sources,save,loaded,need
import proof_io as io
import band_finish as bf
import precise_run as pr
import uncertainty_run as ur
import certified_band as cb
import transition_search as tr
import pack
import cones


def restrict_field(m,side,y):
    j=m.jobs[side]
    field=bf.field(m,side,y)
    z=io.key(j.xyz,field)
    # One unbounded derivative seed on L108v-smooth would invalidate
    # registration of two small changes. Keep those heights nominal.
    invalid=(j.sign*(z.astype('d')-j.xyz[:,2])*1000<=.021)&j.moving
    z[invalid]=j.target[invalid,2]
    return pack.change(j,z),int(sum(invalid))


def stress(jobs,pins,side,key):
    m=cb.Band(jobs,pins)
    field,n=restrict_field(m,side,key)
    shifted,note=bf.shifted(jobs,m.known,side,field)
    receipt=tr.outer(shifted,4096,cb.Strict(shifted))['price']
    bound=cb.dual(shifted,receipt)
    return dict(side=side,nominal_kept=n,field=field,info=note,price=receipt,
           upper=bound,state='excluded' if bound['upper_mm']<=.021 else 'unknown')


def supplement(jobs,item):
    key=io.key(jobs[0].xyz,item['key'])
    side=min((s["proof"]["margin_mm4"],i)for i,s in enumerate(item['proof']['energy']))[1]
    return stress(jobs,item['pins'],side,key)


def run(root,dep,name,other=None):
    need(name.startswith('stress_') and Path(name).name==name)
    dest=root/name
    dest.mkdir()
    data=io.unbox(HERE/('precise.json.gz' if other else 'ask.json.gz'),other or pr.ASK)['cases']
    methods=sources_lock([HERE/'ASK.md']+list(HERE.glob('*.py')))
    lock=save(dest/'LOCK.json',dict(method=methods,source=other or pr.ASK,posthoc=True,stamp=time.time_ns()))
    cones.runtime(dep)
    table={}
    start=time.perf_counter()
    for k,jobs,key in ur.inputs():
        group=data[k]['tests'] if other else data[k]
        for label,note in group.items():
            if note.get('status')!='unknown':
                continue
            tag=k+'_'+label
            if note.get('proof',{}).get('energy'):
                item=supplement(jobs,note)
                print(tag,item['upper']['upper_mm'],flush=True)
            else:
                item=dict(state='unknown',reason='missing_initial_motion')
            table[tag]=save(dest/(tag+'.json'),item)
    verify_sources(methods)
    entry=save(dest/'RESULTS.json',dict(plan=lock,time_s=time.perf_counter()-start,rows=table))
    pack.export(dest/'stress.json.gz',dict(schema=1,units='metres',source=entry['sha256'],
        cases={k:loaded(v) for k,v in table.items()}))
    return entry


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),*sys.argv[3:]))
