"""Finish only the three unclosed certificates from area_close.

The centre of the residual range was useful for proposing a cardinality,
but did not prove it necessary. At a neighbouring residual a smaller
solution was found. Search for that solution rather than discounting it.
"""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,pin,loaded,need,sources_lock,verify_sources,ensure_isolated
import area_run as first
import area_close as ac
import area_information as ai
import finite_cells as fc
import sparse_finish as sf
import pin_search as ps
import energy_questions as eq
import finite_reading as fr
import surface_error as se
import energy_support as es
import proof_io as io
import cones,pack


def next_best(jobs,y,row):
    edge=ai.local(jobs,y)
    side=min((ev['proof']['margin_mm4'],side)for side,ev in enumerate(row['read']['energy']))[1]
    t=fc.Residual(jobs,y,side,edge)
    s=t.minimize(t.fixed)
    size,_,_,_=ps.roots(t,s)
    cap=size-1
    cells=t.family(s)
    todo=[t.sectors(cells)]
    while todo:
        a,b=todo.pop()
        candidate=ps.optimize(t,t.upper(cells,a,b),cap)
        if candidate['upper']<=0:
            continue
        if b-a<=1:
            break
        mid=(a+b)//2
        todo.extend([(mid,b),(a,mid)])
    else:
        raise ValueError('no smaller candidate')
    ids=candidate['sel']
    need(len(ids)==cap and all(set(ids)&set(e) for e in edge))
    signs=t.minimize(ids,s)
    _,r=eq.strength(t,signs,ids)
    m=fr.reading(jobs,ids,ai.obs.R)
    guard=m.check(y)
    need(guard['monotone']and guard['feasible_normals'])
    tight=fc.lower(t,ids,r)
    other=es.certify(se.Budget(m,1-side),y)
    need(tight['proof']['verified']and other['proof']['verified'])
    negative=sf.exclude(t,s,cap-1)
    return dict(count=cap,locations=ids,side=side,guard=guard,positive=tight,other=other,
                adversary=s,excluded=negative,former=size,discovery_cell=[a,b])


def run(root,dep,name):
    need(Path(name).name==name and name.startswith('area_resume'))
    out=root/name
    out.mkdir()
    old=root/'area_close01'
    record=pin(old/'LOCK.json')
    firstkey='H12-smooth'
    paths={firstkey:pin(old/(firstkey+'.json'))}
    need(record['sha256']=='8cc73e344f5433aede67422d896942672cbab86f446814a54905f9ccdf57dc88')
    need(paths[firstkey]['sha256']=='f9e62f2e760d76ac4107dfb497e46694698659848ff4b7ea05ba6bc4a10d4631')
    verify_sources(loaded(record)['method'])
    plan=save(out/'LOCK.json',dict(previous=record,stamp=time.time_ns(),extra=pin(Path(__file__)),
        failure='L110v-smooth lower exclusion had a positive leaf. Keep the completed first entry.',
        stdout='sector [90774,90775], previous proposed size 19, counterproposal size 18'))
    cases=io.unbox(HERE/'area.json.gz',ac.AREA)['cases']
    cones.runtime(dep)
    for k,jobs,full,y in first.all_answers():
        note=cases[k]['new']
        if k in paths or 'extended'not in note:
            continue
        method=next_best if k=='L110v-smooth' else ac.finish
        item=method(jobs,y,note)
        paths[k]=save(out/(k+'.json'),item)
        print(k,item['count'],len(item['excluded']),flush=True)
    verify_sources(loaded(record)['method'])
    need(len(paths)==4)
    summary=save(out/'RESULTS.json',dict(lock=plan,rows=paths))
    pack.export(out/'area_close.json.gz',dict(schema=1,units='metres',source=summary['sha256'],
                 cases={k:loaded(p)for k,p in paths.items()}))
    print(summary)


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3])
