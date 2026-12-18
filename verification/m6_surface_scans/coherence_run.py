"""Local, post hoc tolerance ladder. No Blender start, asset write, or model."""
import sys
from pathlib import Path
from fractions import Fraction as F
import time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,pin,verify,read,save,loaded,sources_lock,verify_sources,ensure_isolated,HERE
import agreement_run as dr
import paired_inputs as pi
import mixture_search as broad
import scope_shift as ss
import coherence as co
import transition_search as tr
import energy_support
import lattice
import lattice_audit
import normal_run
import stroke_run
import cones
import intake

STEPS=(F(1,16),F(1,1024),F(1,256),F(1,64),F(1,4))


def method(root):
    box=pin(root/"mix01/RESULTS.json")
    need(box["sha256"]=="7a4016206161f49a9d6e2a0a7f9caf85921e1e2fd9af6a3c556bed85df6c368f")
    base=loaded(loaded(box)["lock"])
    verify_sources(base["files"])
    current=base["files"].copy()
    current.update(sources_lock(HERE/n for n in ("coherence.py","lattice.py","lattice_audit.py",
         "energy_support.py","transition_search.py","coherence_tests.py","coherence_run.py","COHERENCE.md")))
    need(base["prior"]==broad.locked(root))
    return dict(scripts=current,origin=box,sites=base["prior"]["cases"],sides=[128,512],
        primary=str(STEPS[0]),radii=list(map(str,STEPS)),prior_use="all observations known, post hoc",
        pilot="G13 preliminary. 1/16 weight diameter, redundant points removed after 16 vs 14 assertion. "
              "Earlier first solve did not consider distinct-vertex common-translation encoding.")


def audit_families(layout):
    count=0
    j=layout.m.jobs[0]
    for g in layout.enclosures.values():
        values=[j.sign*lattice.integer(j.xyz[i,2])for i in g['ids']]
        count+=lattice_audit.check(values,g['domain_cap'],g['representable_cap'],g['representable_delta_cap'])
    return count


def one(jobs,r,folder,name,current,sides=128):
    start=time.perf_counter()
    m=co.Atlas(jobs,r)
    layout=lattice.Layout(m)
    note=dict(variation=str(r),native_layout=layout.receipt,faces=len(m.rows),
              cardinality=len(m.choices),geometry_edit_authorized=False,
              lattice_audit_nodes=audit_families(layout),status="unresolved",sides=sides)
    try:
        potential=tr.outer(m,n=512,layout=layout)
    except (ValueError,ArithmeticError) as e:
        note['outer_fail']=str(e)
        ids=np.array(sorted(layout.eligible),dtype=int)
        prices=dict(objective=[dict(side=0,weight=1,probe={})],face=[])
        potential=dict(upper=m.bounds(prices,layout),price=prices)
    note.update(dual=potential,dual_s=time.perf_counter()-start)
    if potential['upper']['upper_mm']<=.021:
        note["status"]="excluded"
    else:
        attempts,key=tr.inner(m,layout.start,sides=sides,layout=layout)
        note["generation"]=attempts
        if key is not None:
            need(not m.violations(key)and attempts['state']['verified'])
            need(attempts['state']['minimum_gain_mm']<=potential['upper']['upper_mm']+2.e-12)
            note['saved_numeric']=normal_run.save_keys(folder/(name+'.npz'),jobs[0],dict(D=key))
            if attempts['state']['minimum_gain_mm']>.021:
                trial=energy_support.certify(m,key)
                note['energy']=trial
                if trial['proof']['verified']:
                    need(np.array_equal(jobs[0].xyz,current.world) and np.array_equal(jobs[0].tri,current.faces))
                    vis=[stroke_run.endpoint(j,current,key)for j in jobs]
                    note["visibility"]=vis
                    if all(q['ok'] for q in vis):
                        note["status"]="constructed"
    note["elapsed_s"]=time.perf_counter()-start
    return note


def run(root,dep,part):
    cones.runtime(dep)
    intake.install(read(root/"runtime/DEPLOY.json"))
    chosen=method(root)
    dest=root/part
    dest.mkdir()
    freeze=save(dest/"LOCK.json",dict(**chosen,time_ns=time.time_ns()))
    cases={n:{} for n in chosen['sites']}
    tasks={n:dr.pair(root,*n.split("-"))[0] for n in cases}
    snapshots={}
    for r in STEPS:
        for k in sorted(tasks):
            group=k.split('-')[0]
            if group not in snapshots:
                snapshots[group]=pi.current(root,group)
            label=k+'_'+str(r.denominator)
            note=one(tasks[k],r,dest,label,snapshots[group])
            cases[k][str(r)]=save(dest/(label+'.json'),note)
            print(k,r,note['status'],note['dual']['upper']['upper_mm'],
                  note.get('generation',{}).get('state',{}).get('minimum_gain_mm'),
                  round(note["elapsed_s"],2),flush=True)
    need(chosen==method(root))
    for name,rows in cases.items():
        lo=max([F(v)for v,x in rows.items() if loaded(x)['status']=='constructed']+[F(0)])
        hi=min([F(v)for v,x in rows.items() if loaded(x)['status']=='excluded']+[F(1)])
        need(lo<hi)
    return save(dest/'RESULTS.json',dict(lock=freeze,cases=cases))


if __name__=='__main__':
    ensure_isolated()
    print(run(*[Path(s).resolve(strict=True)for s in sys.argv[1:3]],sys.argv[3]))
