"""Revisit the strict witness the simple area interval could not resolve."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,save,pin,loaded,read,ensure_isolated,sources_lock,verify_sources
import proof_io as io
import observed_run as obs
import finite_cells as fc
import finite_reading as fr
import area_information as ai
import surface_error as se
import energy_support as es
import energy_questions as eq
import uncertainty_run as study
import agreement as ag
import cones,intake,pack

VALUE='0983698f726076fae1a12535c9e6d51c0021cfba2dcd009e4d73155795689cb2'


def full(jobs,m,pins,y,side):
    t=fc.Residual(jobs,y,side,())
    signs=t.minimize(pins)
    value,residual=eq.strength(t,signs,pins)
    return fc.lower(t,pins,residual)


def tighten(jobs,test,view):
    ids=test['pins']
    guard=fr.reading(jobs,ids,obs.R)
    key=io.key(jobs[0].xyz,test['key'])
    q=guard.check(key)
    need(q==test['proof']['affected']and q['monotone']and q['feasible_normals'])
    state=ag.state(jobs,key)
    need(state['verified'])
    entries=[]
    for side,c in enumerate(test['proof']['energy']):
        if c['proof']['verified']:
            entries.append(dict(kind='same'))
        else:
            check=full(jobs,guard,ids,key,side)
            need(check['proof']['verified'])
            entries.append(dict(kind='sharp',**check))
    sight=study.approval(guard,key,view)
    need(sight['ok'])
    return dict(visibility=sight,energy=entries,nominal=state['minimum_gain_mm'],key=state['key_sha'])


def run(root,dep,name):
    need(Path(name).name==name and name.startswith('value_close'))
    dest=root/name
    dest.mkdir()
    data=io.unbox(HERE/'value.json.gz',VALUE)['cases']
    methods=sources_lock([HERE/'VALUE.md']+list(HERE.glob('*.py')))
    lock=save(dest/'LOCK.json',dict(source=VALUE,posthoc=True,procedures=methods,stamp=time.time_ns()))
    cones.runtime(dep)
    intake.install(read(root/'runtime/DEPLOY.json'))
    rows={}
    for k,jobs,_ in study.inputs():
        if k in data:
            for label,test in data[k]['tests'].items():
                if test.get('supplement',{}).get('state')=='unknown':
                    item=tighten(jobs,test,study.snapshot(root,k))
                    rows[k+'_'+label]=save(dest/(k+'_'+label+'.json'),item)
    verify_sources(methods)
    index=save(dest/'RESULTS.json',dict(lock=lock,rows=rows))
    pack.export(dest/'resolved.json.gz',dict(schema=1,units='metres',source=index['sha256'],
                     cases={k:loaded(p)for k,p in rows.items()}))
    print(index)


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3])
