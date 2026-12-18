"""Score the separate mesh after fixing all answers, including no-ops."""
from pathlib import Path
import sys,hashlib,gzip,json
from collections import Counter
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import judge as j
import check_signed as test
import clearance as contact
from crosscheck import demand,sensor,MM


def source(root,lock,study,seal,dense):
    config=j.load(root/'CHALLENGE_LOCK.json',lock)
    for k,pin in config['program'].items():
        j.valid(j.HERE/k,pin)
    end=j.load(study/'FINISHED.json',seal)
    demand(end['method']==lock and set(end['runs'])==set(config['arms']))
    src=study/'inputs'
    stamp=j.load(src/'FROZEN.json',end['inputs'])
    registry=j.load(src/'REGISTRATION.json',stamp['registry'])
    keys=j.load(src/'PRIVATE.json',stamp['key'])
    j.valid(src/'CLEAN.npz',stamp['cells'])
    with np.load(src/'CLEAN.npz')as f:
        pool=dict(f)
    demand(len(keys)==stamp['cases']==len(pool)*8)
    for uid in pool:
        demand(sorted(v[1]for v in keys.values()if v[0]==uid)==sorted(config['conditions']))
    mesh=None
    if dense:
        prefix=root/'external_001'
        item,=j.load(prefix/'SOURCE.json',stamp['source'])['rows']
        demand(item['file']==stamp['input_hash']and item['quality']==6 and item['limit']
               and item['type']=='CATMULL_CLARK'and not any(item['crease'].values()))
        j.valid(prefix/item['mesh'],item['file'])
        with np.load(prefix/item['mesh'])as f:
            mesh=dict(f)
        for uid in pool:
            grid,order=j.raw_grid(mesh,int(uid.split('_')[-1]))
            demand(pool[uid].tobytes()==mesh['xyz'][grid].tobytes())
    return config,end,stamp,registry,keys,pool,mesh


def wire(dir,how,seal,request,keys):
    d=dir/how
    record=j.load(d/'CLOSED.json',seal)
    demand(j.load(d/'START.json',record['start'])==dict(source=request,method=how))
    demand(record['exit']==0 and record['cases']==len(keys))
    answers=json.loads(gzip.decompress(j.valid(d/'OUTPUT.gz',record['out'])))
    rows=gzip.decompress(j.valid(d/'WIRE.gz',record['wire'])).splitlines()
    demand(rows[0]==b'<"ready"')
    i=1
    def pull(want):
        nonlocal i
        row=rows[i]
        i+=1
        demand(row[:1]==want)
        return json.loads(row[1:])
    results={}
    for k in sorted(keys):
        known=pull(b'>')
        demand(len(known)==56 and all(type(v)is int for v in known))
        n=pull(b'<')
        extra={}
        if 'measure'in n:
            g=tuple(n['measure'])
            demand(how!='no_guard' and len(n)==1 and g in j.EXTRA)
            extra[g]=pull(b'>')
            n=pull(b'<')
        demand(n['traces']==list(map(list,extra)))
        batch=pull(b'>')
        demand(len(batch)==81 and all(len(u)==3 for u in batch))
        result=pull(b'<')
        demand(answers[k]==dict(survey=n,**result))
        results[k]=dict(ring=dict(zip(j.RIM,known)),survey=n,probes=extra,
                        points=dict(zip(j.ALL,map(tuple,batch))),decision=result)
    demand(i==len(rows)and set(answers)==set(keys))
    return results


def individual(name,case,z,model,context,polygons):
    method='unassisted' if name=='no_guard' else 'adaptive'
    draft=case['points']
    demand(all(draft[p][:2]==z[p][:2]for p in j.ALL))
    bad={p for p in j.RIM if draft[p]!=z[p]}
    demand(any(all((x<=-3,y<=-3,x>=3,y>=3)[side]for x,y in bad)for side in range(4)))
    step=case['decision']['plan']
    report=dict(status=step['status'],reason=case['survey']['reason'],extra=len(case['probes']),
                fit=model,ns=case['decision']['elapsed'],measure_ns=case['survey']['elapsed'])
    try:
        stats,claim=j.check_read(method,case,z,draft)
        result=test.verify(z,draft,claim,step)
    except ArithmeticError as exc:
        report.update(fault=str(exc),accepted=False)
        return report
    if step['status']=='no_certain_change':
        demand(all(claim[p][0]<=draft[p][2]<=claim[p][1]for p in j.INNER))
    if step['status']=='candidate':
        if context is not None:
            c=contact.piece(context,polygons,draft,step['changes'])
            report['sweep']=c
        report.update(route=step['route'],steps=step['scale'],peak_mm=step['peak_mm'],
                      total_mm=step['total_mm'])
    valid=bool(model and step['status']=='candidate'and
               not report.get('sweep',{}).get('unresolved'))
    report.update(bound=stats,accepted=valid,proof=result)
    return report


def evaluate(root,lock,folder,seal,dense=True):
    cfg,end,stamp,reg,keys,pool,mesh=source(root,lock,folder,seal,dense)
    arms={n:wire(folder,n,r,end['inputs'],keys)for n,r in end['runs'].items()}
    report={}
    fits={}
    if dense:
        lo,hi=contact.bounds(mesh)
    for uid,geometry in pool.items():
        z=j.raw(geometry)
        fits[uid]=sensor(z)
        model=all(a for a,b in fits[uid])
        ctx=contact.prepare(mesh,int(uid.split('_')[-1]),lo,hi) if dense else None
        for k,(name,condition,rot,sign)in keys.items():
            if name!=uid:
                continue
            start=arms['adjusted'][k]['points']
            ref=arms['adjusted'][k]
            ref_s=ref['survey'].copy()
            ref_s.pop('elapsed')
            center=sum(start[p]!=z[p]for p in j.INNER)
            demand((center==0)==(condition in cfg['negative']))
            out={}
            for arm,bundle in arms.items():
                entry=bundle[k]
                demand(entry['points']==start and entry['ring']==ref['ring'])
                if arm!='no_guard':
                    read=entry['survey'].copy()
                    read.pop('elapsed')
                    demand(read==ref_s and entry['probes']==ref['probes'])
                out[arm]=individual(arm,entry,z,model,ctx,len(lo)if dense else 0)
            report[k]=dict(source=uid,kind=condition,core_damage=center,arms=out)
    demand(len(report)==len(keys))
    print('slots',len(pool),'/',stamp['planned'],'in model',sum(all(a for a,b in v)for v in fits.values()))
    for arm in arms:
        rows=[item['arms'][arm]for item in report.values()]
        print(arm,len(rows),sum(q['extra']for q in rows),Counter(
            (q['status'],q['accepted'],q.get('fault'))for q in rows))
    return dict(records=report,witnesses=fits)


def simple(table):
    import copy
    x=copy.deepcopy(table)
    for r in x['records'].values():
        for q in r['arms'].values():
            if 'sweep'in q:
                demand(not q.pop('sweep')['unresolved'])
    return x


if __name__=='__main__':
    root,lock,folder,seal=sys.argv[1:5]
    dense='--local'not in sys.argv
    v=evaluate(Path(root),lock,Path(folder),seal,dense)
    to=Path(folder)/'INDEPENDENT.json'
    if '--create'in sys.argv:
        demand(dense)
        print(j.save(to,v))
    elif dense:
        demand(j.load(to)==v)
    else:
        demand(simple(j.load(to))==v)
