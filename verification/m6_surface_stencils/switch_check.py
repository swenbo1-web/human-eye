"""Cross-check the native endpoint samples AND the trajectory contract.
Dynamic cells retain their original refusal in the mechanical test.
"""
from pathlib import Path
import sys,math,hashlib,json,gzip,struct
from collections import Counter
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import judge as j,crosscheck as g,diagonal as d,native_audit as na
import ablation,loop_order,reuse
from crosscheck import demand,MM

ORDER='2f9919e5aa21fd0f99bf5115ab945a0d6772d98e6009aba6540c36eedac8026c'
BRACKET='78878d056286899ebb07f1070697ed71f4749f551b0a64991dc5107346c6df09'
CURRENT='32317fb1290c25c065b02ada778eee66d7ef3bf1b447ef0c80a62db0f5d53351'
REFERENCE='ecfc20c2c6f09c14c0d096df86a3cf31a812906690d9541cff6ee8db2261e8ea'


def tuples(root,kind):
    prefix='read_bench_001'if kind=='first'else'external_read_001'
    where=root/prefix
    saved=root/('physical_001'if kind=='first'else'external_physical_001')
    summary=j.load(saved/'SAVED.json',loop_order.PINS[kind])
    if kind=='first':
        summary=summary['bench']
    ref=j.load(where/'READ.json',na.PINS['bench']if kind=='first'else CURRENT)
    table=json.loads(gzip.decompress(j.valid(root/'ORDER.json.gz',ORDER)))[kind]
    demand(ref['seal']==summary and table['keys']==ref['keys'])
    loops=np.array(table['cells'],dtype='<i4')
    full=loops+np.arange(len(loops),dtype='<i4')[:,None,None]*81
    demand(hashlib.sha256(full.tobytes()).hexdigest()==summary['topology'])
    j.valid(where/'NATIVE.npz',ref['readback'])
    with np.load(where/'NATIVE.npz')as z:
        y=z['y']
        diag=z['diagonals']
    demand(diag.shape==(18,len(loops),64) and y.shape==(18,len(loops),81))
    demand(np.array_equal(y[0],y[-1])and np.array_equal(diag[0],diag[-1]))
    demand(all(x['identity']is not False and x['unchanged']and x['xy']
               and x['extremum_violations']==0 for x in ref['trace']))
    if kind=='first':
        actions,rows=ablation.load_method(root,'contour')
        data={}
        for group in j.PINS:
            _,_,keys,healthy,bank,_=j.archives(root,group,False)
            for k,(uid,name,*_)in keys.items():
                data[k]=(bank['adaptive'][k],actions[k]['plan'],j.raw(healthy[uid]))
    else:
        _,keys,pool,_,arms=reuse.read(root,False)
        data={k:(r,r['decision']['plan'],j.raw(pool[keys[k][0]]))for k,r in arms['adjusted'].items()}
    demand(set(ref['keys'])=={k for k,(_,plan,_)in data.items()if plan['status']=='candidate'})
    joined=[]
    for i,k in enumerate(ref['keys']):
        record,plan,z=data[k]
        grid=record['points']
        final=grid.copy()
        for x,b,step in plan['changes']:
            a,h,v=grid[x,b]
            final[x,b]=(a,h,v+step)
        joined.append((k,loops[i].tolist(),y[1:,i],diag[1:,i],record,plan,z,final))
    return joined


def compare(s,t,axes):
    weight=total=0
    for idx,q in enumerate(axes):
        if idx%8 not in range(1,7)or idx//8 not in range(1,7):
            continue
        P=[s[0][p]for p in q]
        Q=[t[0][p]for p in q]
        w=d.area(P)
        demand(w>0)
        total+=w*d.overlay(P,int(s[1][idx]),Q,int(t[1][idx]))
        weight+=w
    return math.sqrt(total/weight)/MM


def angles(grid,diags,axes):
    incidence={}
    for q,t in zip(axes,diags):
        h=q[int(t):]+q[:int(t)]
        for tri in [h[:3],[h[0],h[2],h[3]]]:
            p=g.normal(tri,grid)
            for a,b in zip(tri,tri[1:]+tri[:1]):
                edge=tuple(sorted((a,b)))
                incidence.setdefault(edge,[]).append(p)
    return {e:g.degrees_between(*pair)for e,pair in incidence.items()if len(pair)==2}


def mixed(q0,clean,last,axes,picks,y):
    old=angles(q0,picks[0],axes)
    source=[]
    for q in axes:
        quad=[clean[p]for p in q]
        s,f,_=d.certify(quad,quad)
        demand(s=='constant')
        source.append(f)
    t=(clean,source)
    rms=[compare((a,b),t,axes)for a,b in [(q0,picks[0]),(last,picks[-1])]]
    fold=0.
    introduced=[]
    for i in range(1,17):
        now={p:(*q0[p][:2],-g.val(s))for p,s in zip(j.ALL,y[i])}
        act=angles(now,picks[i],axes)
        fold=max(fold,max(act[e]-old[e]for e in set(act)&set(old)))
        introduced.extend(act[e]for e in set(act)-set(old))
    return dict(same_edges_max_increase_deg=fold,
                replacement_edge_peak_deg=max(introduced,default=None),
                rms=rms,delta_mm=rms[0]-rms[1])


def judge_cell(points,final,diags,axis,index):
    before=[points[p]for p in axis]
    after=[final[p]for p in axis]
    reason,split,ratio=d.certify(before,after)
    demand(split==diags[0],('initial',index))
    if reason=='constant':
        demand(all(x==split for x in diags),'unsafe prediction')
    if reason=='forced':
        demand(diags[-1]!=split,'endpoint mismatch')
    return reason,ratio


def summary(root,name):
    records=tuples(root,name)
    measured=j.load(root/'NATIVE_SCORE.json',REFERENCE)if name=='first'else {}
    scores={}
    for k,loops,y,picks,row,trial,truth,end in records:
        axes=[[j.ALL[i]for i in q]for q in loops]
        statuses=[]
        ratios=[]
        canonical=[]
        for j0,q in enumerate(axes):
            i,u=(j0%8)-4,(j0//8)-4
            expected=[(i,u),(i+1,u),(i+1,u+1),(i,u+1)]
            demand(any(q==expected[r:]+expected[:r]for r in range(4)))
            canonical.append(int(picks[0,j0])^(expected.index(q[0])%2))
            reason,r=judge_cell(row['points'],end,picks[:,j0],q,j0)
            statuses.append(reason)
            ratios.append(r)
        changed=np.flatnonzero(np.any(picks!=picks[0],axis=0)).tolist()
        rec=measured[k] if k in measured else na.single(y,canonical,row,trial,truth)
        out=dict(classes=dict(Counter(statuses)),margin_over_roundoff=min(ratios),switched=changed,
                 stationary_reference=rec)
        if changed:
            out['mixed']=mixed(row['points'],truth,end,axes,picks,y)
            out['affected']=[(i,statuses[i])for i in changed]
        out['stable']=(all(s=='constant'for s in statuses)and not changed and
                       rec['fold_deg']<=8 and rec['corner_loss']==rec['truth_loss']==0)
        scores[k]=out
    return scores


def exact_switches(root,rows):
    result={}
    obs=j.load(root/'switch_001/BRACKETS.json',BRACKET)
    traces=obs['pairs']
    group={r[0]:r for r in tuples(root,'public')}
    for t in traces:
        k=t['k']
        _,loops,positions,choice,state,_,_,end=group[k]
        demand(t['corners']==loops[t['cell']]and t['cell']in rows[k]['switched'])
        old,new=t['low'],t['high']
        demand(new['actual']==old['actual']+1 and new['split']!=old['split'])
        demand(t['trace'][-2:]==[old,new]and t['trace'][-5:-3]==[old,new])
        def real(u):
            return struct.unpack('<f',struct.pack('<I',u))[0]
        def actual(step):
            vs=list(map(g.coord,step['xyz']))
            wt=real(step['actual'])
            demand(wt>=0 and wt<=1 and step['request']==step['actual'])
            for p,b in zip(t['corners'],vs):
                key=j.ALL[p]
                a=state['points'][key]
                c=end[key]
                demand(a[:2]==b[:2]==c[:2])
                value=d.R(a[2])+d.R(wt)*(c[2]-a[2])
                demand(abs(value-b[2])<=d.influence(a[2],c[2]))
            return vs
        for step in t['trace']:
            actual(step)
        jump=d.jump(actual(old),actual(new),old['split'],new['split'])
        result[k]=dict(cell=t['cell'],low=real(old['actual']),high=real(new['actual']),
                       weights_checked=len(t['trace']),**jump)
    demand(set(result)=={k for k,r in rows.items()if r['switched']})
    return result


def report(root):
    for_submission={'first':summary(root,'first'),'public':summary(root,'public')}
    for group,rows in for_submission.items():
        cnt=Counter()
        for row in rows.values():
            cnt.update(row['classes'])
        print(group,len(rows),cnt,'settled',sum(r['stable']for r in rows.values()),flush=True)
    for_submission['observed']=exact_switches(root,for_submission['public'])
    return for_submission


if __name__=='__main__':
    root=Path(sys.argv[1])
    doc=report(root)
    path=root/'SWITCH_SCORE.json'
    if '--create'in sys.argv:
        print(j.save(path,doc))
    else:
        demand(j.load(path)==json.loads(json.dumps(doc)))
        print('motion checks complete')
