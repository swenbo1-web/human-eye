"""Rebuild the equal-coverage comparisons, geometry checks and lower bounds."""
from pathlib import Path
from collections import Counter
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,need,ensure_isolated,encoded,hashed
import match_proof as mp
from match_plates import vc,vi,rb,it,nb,rc,b,pc,ba,ms
import match_plates as mt
import material_energy as me
from verify_refinement import tri_options,verified
import numpy as np

DATA='10819628ac8fea6c8dec33a04fd18828a1304a0a52a9855e9ee4d090396fbed9'


def exercise(R,board,y):
    for stage in ('constrained','greedy','joint'):
        mask=board.emit(y['sets'][stage])[0]
        need(not mask[list(R.unusable)].any())
    fixed=(R.mean,R.pad,R.radius)
    cuts=0
    for p in board.active:
        for m,cells in board.allowed[p].items():
            for tri in cells:
                need(tri_options(p,R,tri,fixed))
                cuts+=1
    return cuts


def inspect(row,item):
    k=row[0]
    R0=it.cr.rs.assemble(row)
    plan=item['plan']
    need(hashed(encoded(plan)+b'\n')==item['commitment'])
    domain=mp.domain_check(row)
    R=rb.bounds(R0,row[3],'combined')
    mp.rows(R,row,'combined')
    chart=b.Board(R)
    y=plan['scheme']
    loss=chart.cap({},y['price'])
    need(loss==y['bound']==chart.value(y['sets']['joint']))
    need(chart.longest()==y['sets']['longest'] and chart.edges==y['sets']['full'])
    need(it.cr.greedy(chart,chart.longest())==y['sets']['constrained'])
    need(it.cr.greedy(chart,chart.edges)==y['sets']['greedy'])
    tests=exercise(R,chart,y)
    for label,idx in plan['inside'].items():
        face=tuple(R.j.tri[int(label)].tolist())
        w,n=it.candidates()[idx]
        need(vc.sa.verify_one(R,face,w,idx,it.pool(R,face)))
        need(it.child(R0,face,w,idx,*it.pool(R0,face))=='usable')
    record=mt.compare(row,plan)
    need(record==item['evaluation'])
    obj,T,p,g,count=mt.product(row,plan)
    q=record['whole']
    need(q['covered']==len(R.considered()))
    need(mp.da.shape_test(obj.R.base,obj.R.y,g,T,q['actual'])==0)
    prices=mp.price(R,k)
    need(q['added']==prices['lower'])
    # Rounding, response and reference areas are covered simultaneously.
    L=me.Budget(obj.R,R)
    faces=T[np.isin(p,R.j.support)]
    reserve=L.test(faces)
    stronger=L.test(faces,delta=me.TAU+(me.S+249999999)//250000000)
    need(reserve['joint']>0 and stronger['joint']>0 and stronger['threshold_fm']==21004000000)
    limit=reserve['joint']*10**21//reserve['denominator']
    return dict(cover=count,decisions=tests,guards=domain,obstruction=prices,
                lower_square_1e15=limit,uncoupled_positive=reserve['separate']>0,
                strengthened_fm=stronger['threshold_fm'])


def run():
    tick=time.perf_counter()
    doc=ms.io.unbox(HERE/'reached.json.gz',DATA)
    verified(doc['methods'])
    counts=Counter()
    tests={}
    for row in ms.cases():
        k=row[0]
        data=doc['cases'][k]
        rec=inspect(row,data)
        counts.update(covered=rec['cover'],minimum=rec['obstruction']['lower'],
                 signs=rec['decisions'],guards=rec['guards'])
        tests[k]=rec
        print(k,rec['cover'],rec['obstruction']['lower'],rec['lower_square_1e15'],flush=True)
    need(len(tests)==29 and tests.keys()==doc['cases'].keys())
    print(counts)
    return dict(cases=tests,totals=dict(counts),seconds=time.perf_counter()-tick,source=DATA)


if __name__=='__main__':
    ensure_isolated()
    answer=run()
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),answer))
