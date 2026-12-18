"""Counterfactuals and path regressions. No editor or source of authorization."""
from pathlib import Path
from math import degrees,atan
import hashlib,sys,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import contour,surface as sf,check_signed as audit,signed_fold as fold
import diagonal as diag,judge as j,crosscheck as g,native_audit as na
import recheck,capsule
from crosscheck import demand


def intentional(root):
    # The very same bytes are now the deliberate relief of an artist. Both
    # interpretations have the same observed ring, interior and supplement.
    key,(stages,split)=next(iter(na.read(root,'clear').items()))
    meta,reg,keys,healthy,bank,dur=j.archives(root,'dev',False)
    row=bank['adaptive'][key]
    clean=j.raw(healthy[keys[key][0]])
    shown=row['points']
    demand(all(shown[p][2]==-g.val(v) for p,v in zip(j.ALL,stages[0])))
    lo,record,_=sf.estimate(row['ring'],row['probes'].__getitem__)
    p=contour.certify(shown,lo)
    demand(json.loads(json.dumps(p))==row['decision']['plan'])
    authored=clean.copy()
    authored.update(shown)
    demand(all(clean[s]==authored[s] for s in j.RIM))
    demand(all(clean[s]==authored[s] for s in j.EXTRA))
    in_contract=[g.sensor(q)[2][0] for q in [clean,authored]]
    demand(in_contract==[True,False])
    excluded=sum(not lo[u][0]<=authored[u][2]<=lo[u][1]for u in j.INNER)
    demand(excluded==25)
    delta={tuple(u[:2]):u[2] for u in p['changes']}
    demand(len(delta)==25 and all(shown[v][2]+delta.get(v,0)==-g.val(h)
                                     for v,h in zip(j.ALL,stages[-1])))
    return dict(example=key,visible_height_digest=hashlib.sha256(stages[0].tobytes()).hexdigest(),
                assumed_source_fit=in_contract[0],authored_same_input_fit=in_contract[1],
                authored_outside_intervals=excluded,safe_if_intent_unknown=False,wrong_changes_if_applied=len(delta),
                peak_wrong_mm=max(map(abs,delta.values()))/sf.U,
                total_wrong_mm=sum(map(abs,delta.values()))/sf.U)


def corrupted():
    # Two explanations of the same ring. Only the extra point separates
    # them. Supplying it from the wrong surface defeats identification.
    def h(x,y):
        return sf.encode(round(sf.U*(x-3)*(x-4)*(y-3)*(y-4)*.45/1680))
    now={p:(p[0]*sf.U,p[1]*sf.U,h(*p)if p[0]<=-3 and p[1]>=-2 else 0)for p in sf.K}
    ring={p:now[p][2]for p in sf.RING}
    results=[]
    for wrong in [False,True]:
        reads=[]
        def ask(p):
            reads.append(p)
            return h(*p) if wrong else 0
        limits,e,_=sf.estimate(ring,ask)
        demand(reads==[(-2,8)]and bool(e['witness']))
        lo,hi=limits[0,0]
        demand((lo<=0<=hi)!=wrong)
        status=contour.certify(now,limits)['status']
        demand(status==('unresolved'if wrong else 'no_certain_change'))
        results.append(dict(wrong=wrong,query=reads[0],height_mm=(h(*reads[0])if wrong else 0)/sf.U,
                            centre_mm=[lo/sf.U,hi/sf.U],covers_zero=lo<=0<=hi,decision=status))
    return results


def angle_paths():
    def diff(a,b):
        return degrees(abs(atan(a)-atan(b)))
    records=[]
    for params,ok in [((1,-4,4,-1),False),((1,-4,0,0),True),((2,-5,5,-2),True)]:
        args=[(x,0,1)for x in params]
        demand(fold.complete(*args)==ok)
        try:
            audit.sweep(*args)
            found=True
        except ArithmeticError:
            found=False
        demand(found==ok)
        a,b,c,d=params
        angles=[diff(a,b),diff((a+c)/2,(b+d)/2),diff(c,d)]
        if not ok:
            demand(angles[2]==angles[0]and angles[1]-angles[0]>8)
        records.append(dict(params=params,three_angles_deg=angles,passes=found))
    return records


def signs():
    # A,C share a horizontal diagonal. Positive oriented (x,z) projection.
    def cell(u,v):
        return [(sf.U*a,sf.U*b,sf.U*h)for a,b,h in [(-1,0,0),(0,-1,u),(1,0,0),(0,1,v)]]
    steps=[]
    for h,k,tag in [((0,0),(0,0),'constant'), ((2,2),(2,2),'constant'),
                    ((0,0),(2,2),'forced'), ((0,0),(1,1),'indeterminate'),
                    ((4,0),(0,4),'crossing')]:
        a,b=cell(*h),cell(*k)
        verdict,split,margin=diag.certify(a,b)
        demand(verdict==tag)
        if tag=='crossing':
            demand(diag.certify(a,a)[1]==diag.certify(b,b)[1]==0)
            middle=cell(2,2)
            demand(diag.certify(middle,middle)[1]==1)
        steps.append(dict(initial=h,end=k,split=split,verdict=tag))
    return steps


def results(root):
    return dict(same_points=intentional(root),wrong_source=corrupted(),path=angle_paths(),
                endpoint_check=signs(),authorization=False)


if __name__=='__main__':
    p=Path(__file__).with_name('BOUNDARIES.json')
    r=results(capsule.open_ledger(recheck.HERE/'stencils.xz',recheck.CAP))
    print(json.dumps(r))
    if '--create'in sys.argv:
        print(j.save(p,r))
    else:
        demand(j.load(p)==json.loads(json.dumps(r)))
