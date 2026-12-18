"""Independent held-out scoring. Inputs, actual decisions and the original clean grid."""
from pathlib import Path
import sys,time,hashlib,math
from collections import defaultdict,Counter
from fractions import Fraction as F
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import oracle as o
from oracle import must,UNIT,data as load

KEY = {'mean':'raw','constant':'raw','relative':'relative','cautious':'cautious',
       'box':'relative','triple':'triple'}


def whole(z):
    val=0
    for y in range(9):
        for x in range(9):
            i = 9*y+x
            if 0<x<8:
                val+=(z[i-1]-2*z[i]+z[i+1])**2
            if 0<y<8:
                val+=(z[i-9]-2*z[i]+z[i+9])**2
            if x*y:
                val+=2*(z[i]-z[i-1]-z[i-9]+z[i-10])**2
    return val


def radii(blocks):
    clean = [o.excess(z)for z in blocks]
    weights = [whole(z)-v+1024 for z,v in zip(blocks,clean)]
    must(min(weights)>=1024)
    est = []
    for i in range(9):
        other = [j for j in range(9) if j!=i]
        a = max(clean[j] for j in other)
        b = weights[i]*max(clean[j]/weights[j] for j in other)
        est.append({'raw':o.ceilroot(a),'relative':o.ceilroot(b),
                    'cautious':o.ceilroot(9*b/4),'triple':o.ceilroot(9*b)})
    for grouping in est[0]:
        must(sum(c>r[grouping]**2 for c,r in zip(clean,est))<=1)
    return est,clean


def charts(row):
    raw = row['heights']
    blocks = []
    for pos in range(9):
        y,x = divmod(pos,3)
        blocks.append([raw[9*y+j][9*x+i] for j in range(9) for i in range(9)])
    return blocks


def tally(counter,res,quality,covers):
    counter['planned']+=1
    counter[res['result']]+=1
    counter['inside']+=int(covers)
    if quality is None:
        return
    counter['with_cover']+=int(covers)
    counter['quad']+=int('quadratic'in res['certificate'])
    for k,w in [('qualified',quality['qualified']),('adverse_area',not quality['area']),
                ('worse',quality['gain']<0),('angle',quality['normal']),
                ('overstep',quality['overstep']),('healthy_moved',quality['held_contaminated'])]:
        counter[k] += int(bool(w))
    counter['moved']+=res['certificate']['moved']
    counter['bad_points']+=len(quality['overstep'])
    counter['bad_faces']+=len(quality['normal'])


def audit(material,tasks,keys,decisions,versions=KEY,verbose=False):
    must(tasks.keys()==keys.keys()==decisions.keys())
    truths = {k:charts(v)for k,v in material.items()}
    boundary = {k:radii(t)for k,t in truths.items()}
    panel = defaultdict(Counter)
    raw = {}
    rows = Counter()
    for n,k in enumerate(sorted(keys),1):
        group,i,kind = keys[k]
        rows[group,i]+=1
        job = tasks[k]
        target = truths[group][i]
        expected,g = boundary[group]
        must(job['radii']==expected[i] and job['pitch']==material[group]['pitch'])
        cur = job['z']
        must((kind=='control')==(cur==target))
        must(whole(cur)-o.excess(cur)==whole(target)-g[i],'different outer data')
        must(all(cur[u]==target[u] for u in range(81) if u not in o.J))
        item = dict(excess_mm=math.sqrt(g[i])/UNIT,group=group,site=i,kind=kind,scores={})
        for mode,cal in versions.items():
            res = decisions[k][mode]
            must(res['model']==(mode if mode in ('mean','box')else 'joint'))
            rad = job['radii'][cal]
            cover = g[i] <= (rad**2 if mode!='mean' else 0)
            h = dict(z=cur,pitch=job['pitch'],radius=rad)
            q = o.validate(h,res,target)
            if cover and q:
                must(q['qualified'])
            item['scores'][mode]=dict(included=cover,check=q)
            root = 'control' if kind=='control' else 'changed'
            parts = group.split('_')
            cat = 'control' if root=='control' else kind.removesuffix('Up').removesuffix('Down')
            keys0 = ['all',root,'cause_'+cat,root+'_pitch_'+str(job['pitch']),
                     root+'_object_'+parts[0],root+'_layer_'+parts[1]]
            for sub in keys0:
                tally(panel[sub+'/'+mode],res,q,cover)
        if decisions[k]['relative']['result']=='construct':
            narrower = np.array([math.isqrt((job['radii']['relative']**2*a)//o.D)
                                 for a in o.R.diagonal()],dtype=object)
            de = -o.R@(o.K@np.array(cur,dtype=object))
            _,_,upper = o.forced(de,job['radii']['relative'],narrower)
            item['inner_box_excluded'] = bool(upper<=o.TERR**2)
        raw[k] = item
        if verbose and n%500==0:
            print(n,'/',len(keys),flush=True)
    must(len(rows)==9*len(truths) and len(set(rows.values()))==1)
    return dict(counts={k:dict(v)for k,v in panel.items()},items=raw)


def run(ins,sha,pred,receipt,orig,out):
    out.mkdir()
    d = load(ins/'INPUTS.json',sha)
    summary = load(pred/'CLOSED.json',receipt)
    regs = load(pred/'LOCK.json',summary['before'])
    must(regs['tasks']==d['jobs']and summary['tasks']==d['cases'])
    docs = [load(path,stamp) for path,stamp in
            [(orig/'SAMPLES.json',d['samples']),(ins/'TASKS.json',d['jobs']),
             (ins/'KEYS.json',d['key']),(pred/'DECISIONS.json',summary['decisions'])]]
    start = time.perf_counter()
    record = audit(*docs,verbose=True)
    counts = record['counts']
    items = o.write(out/'ACTUAL.json',record['items'])
    print('actual',items,flush=True)
    for k in sorted(counts):
        if k.split('/')[0] in ('control','changed'):
            c=counts[k]
            print(k,c.get('construct',0),c.get('with_cover',0),c.get('qualified',0),c.get('angle',0),c.get('overstep',0))
    cross = sum(v.get('inner_box_excluded',0) for v in record['items'].values())
    print('relative_yes_box_no',cross)
    checks = {name:hashlib.sha256((Path(__file__).parent/name).read_bytes()).hexdigest()
              for name in ('score.py','oracle.py')}
    tallied = dict(counts=counts,seconds=time.perf_counter()-start,actual=items,cases=len(docs[1]),
                   yes_proven_box_no=cross,radii=sha,predictions=receipt,source=checks)
    print(o.write(out/'CHECKED.json',tallied))


if __name__=='__main__':
    ins,sha,pred,receipt,orig,out=sys.argv[1:]
    run(Path(ins),sha,Path(pred),receipt,Path(orig),Path(out))
