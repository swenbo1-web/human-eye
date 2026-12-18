"""Recompute on actual reread grids. No editor invocation."""
import hashlib,sys,json,math
from pathlib import Path
from collections import Counter
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import ablation,judge as j,crosscheck as g
from crosscheck import MM,demand

PINS={'clear':'15cbe9461f1c1a0ea92e895cd64a0b17e2b3697efb1f8510db962ee2932bb4e8',
      'boundary':'8d45e45f850e359fa0093f8d4db6af561dfbc247e1a0e1849b9dc04700ae335b',
      'bench':'9ae8c1ea6b14773ea6e32c7eb97a4a15ec84879320049398f97d22f761804968'}


def read(folder,name):
    d=folder/('read_'+name+'_001')
    summary=j.load(d/'READ.json',PINS[name])
    trace=summary['trace']
    demand(summary['name']==name and [r['stage']for r in trace]==[16]+list(range(17)))
    demand(all(t['unchanged']and t['xy'] and t['identity']is not False and
               t['extremum_violations']==0 for t in trace))
    demand(trace[0]==trace[-1])
    demand(summary['distinct_choice_count']==summary['changed_cases']==0)
    demand(trace[1]['sha']==summary['seal']['coordinates']['draft'])
    demand(trace[-1]['sha']==summary['seal']['coordinates']['trial'])
    j.valid(d/'NATIVE.npz',summary['readback'])
    with np.load(d/'NATIVE.npz',allow_pickle=False)as f:
        y=f['y']
        diagonal=f['diagonals']
    demand(np.all(diagonal==diagonal[1])and np.array_equal(y[0],y[-1]))
    demand(y.shape==(18,len(summary['keys']),81)and diagonal.shape==y.shape[:2]+(64,))
    return {k:(v,d)for k,v,d in zip(summary['keys'],y[1:].transpose(1,0,2),diagonal[1])}


def alignment(raw,grid,order,diags):
    # Translate stored quad loop order back to the common material axes.
    a=grid[4:12,4:12].ravel()
    b=grid[5:13,5:13].ravel()
    q=raw[order[4:12,4:12].ravel()]
    direct=(q[:,0]==a)|(q[:,0]==b)
    demand(np.array_equal(direct,(q[:,2]==a)|(q[:,2]==b)))
    return (diags^(~direct).astype('u1')).tolist()


def angles_ok(a,b,t):
    # Exact comparison including sign. No claim that a partial slider
    # excursion has already achieved the final RMS benefit.
    l,r=g.dot(a,t),g.dot(b,t)
    if l<0:
        return r>=0 or r*r*g.norm(a)<=l*l*g.norm(b)
    return r>=0 and r*r*g.norm(a)>=l*l*g.norm(b)


def single(seq,diag,record,change,z):
    start=record['points']
    limits=dict(zip(j.ALL,record['survey']['limits']))
    move={(x,y):d for x,y,d in change['changes']}
    active={v for cell,c in enumerate(diag)for v in (4*cell+2*c,4*cell+2*c+1)}
    demand(len(active)==128)
    rho=[[0,0]for _ in range(17)]
    old=[g.normal(f,start)for f in g.facets]
    truth=[g.normal(f,z)for f in g.facets]
    affected=[i for i,f in enumerate(g.facets)if any(p in move for p in f)]
    options={}
    for i in affected:
        f=g.facets[i]
        options[i]=[g.normal(f,{p:(*start[p][:2],h)for p,h in zip(f,vals)})
                    for vals in __import__('itertools').product(*(limits[p]for p in f))]
    adj=[(a,b,float(g.degrees_between(old[a],old[b])))for a,b in g.edges
         if a in affected or b in affected]
    wgt,before,after=0,0,0
    stat=dict(fold_deg=0.,native_deg=0.,reference_normal_loss=0.,
              corner_loss=0,truth_loss=0,native_loss=0,sweeps=0,sites=len(move),movement_mm=0.)
    def tangle(t,y):
        return abs(g.degrees_between(t,y))
    for t,measured in enumerate(seq):
        pnow={}
        for p,h in zip(j.ALL,measured):
            x,y,v=start[p]
            actual=-g.val(h)
            w=move.get(p,0)
            demand(min(v,v+w)<=actual<=max(v,v+w))
            demand(t not in (0,16)or (actual==v+t*w//16))
            demand((z[p][2]-actual)*(actual-v)>=0)
            demand(all((u-actual)*(actual-v)>=0 for u in limits[p])or actual==v)
            stat['movement_mm']=max(stat['movement_mm'],abs(actual-(v+t*w//16))/MM)
            pnow[p]=(x,y,actual)
        if not t:
            continue
        normals=old.copy()
        for i in affected:
            normals[i]=g.normal(g.facets[i],pnow)
            if normals[i]==old[i]:
                continue
            if not angles_ok(old[i],normals[i],truth[i]):
                stat['truth_loss']+=1
                stat['native_loss']+=int(i in active)
                stat['reference_normal_loss']=max(stat['reference_normal_loss'],
                    tangle(normals[i],truth[i])-tangle(old[i],truth[i]))
            if any(not angles_ok(old[i],normals[i],w)for w in options[i]):
                stat['corner_loss']+=1
                rho[t][0]+=1
        for a,b,initial in adj:
            f=g.degrees_between(normals[a],normals[b])-initial
            stat['fold_deg']=max(stat['fold_deg'],f)
            if a in active and b in active:
                stat['native_deg']=max(stat['native_deg'],f)
            if f>8:
                rho[t][1]+=1
            stat['sweeps']+=1
        if t==16:
            for ids in g.cells.values():
                q,=[pair for pair in ids if pair[0]in active]
                d,u,v,_,_=g.rms_terms(old,q,start,pnow,z,limits)
                wgt+=d
                before+=u
                after+=v
    stat.update(rms_before=math.sqrt(before/wgt)/MM,rms_after=math.sqrt(after/wgt)/MM)
    stat['gain_mm']=stat['rms_before']-stat['rms_after']
    demand(stat['gain_mm']>=change['guaranteed_mm']-1e-11)
    if any(max(h)for h in rho):
        stat['at_step']=rho
    return stat


def run(root):
    data=read(root,'bench')
    for name in ('clear','boundary'):
        for k,(h,d)in read(root,name).items():
            demand(np.array_equal(h,data[k][0])and np.array_equal(d,data[k][1]))
    plans,_=ablation.load_method(root,'contour')
    results={}
    for group in j.PINS:
        meta,reg,keys,healthy,bank,times=j.archives(root,group,False)
        for model in reg:
            selected=[k for k in data if k in keys and keys[k][0].split('_')[0]==model]
            if not selected:
                continue
            source=j.geometry(root,group,model)
            dirs={}
            for k in selected:
                uid=keys[k][0]
                if uid not in dirs:
                    dirs[uid]=j.raw_grid(source,int(uid.split('_')[-1]))
                vals,picks=data[k]
                diag=alignment(source['faces'],*dirs[uid],picks)
                change=plans[k]['plan']
                z=j.raw(healthy[uid])
                results[k]=single(vals,diag,bank['adaptive'][k],change,z)
            print('actual',model,len(selected),flush=True)
    demand(set(results)==set(data))
    print('max', {k:max(d[k]for d in results.values())for k in next(iter(results.values()))if k!='at_step'})
    print('violations',Counter((q['corner_loss']>0,q['truth_loss']>0,q['native_loss']>0,q['fold_deg']>8)
                               for q in results.values()))
    return results


if __name__=='__main__':
    root=Path(sys.argv[1])
    values=run(root)
    target=root/'NATIVE_SCORE.json'
    if '--create'in sys.argv:
        print(j.save(target,values))
    else:
        demand(values==j.load(target))
        print('all actual scores reproduced')
