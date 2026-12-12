"""Read locked public data only. Recompute the inverse via augmented least squares.
This checks the estimates, including the effect of the known taps. No truth access or edit."""
from pathlib import Path
import argparse
import sys
import json
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent/"fixture"))
from context108 import ROOT, VIEW, public, read, exact, pin, rgb

def lin(a):
    v=np.asarray(a,dtype=float)/255.
    return np.where(v<=.04045,v/12.92,((v+.055)/1.055)**2.4)

def enc(v):
    v=v.clip(0,1)
    return 255*np.where(v<=.0031308,v*12.92,1.055*v**(1/2.4)-.055)

def ridge(a,t):
    n=a.shape[1]
    return np.linalg.lstsq(np.vstack((a,.1*np.identity(n))),np.r_[t,np.zeros(n)],rcond=None)[0]

def check(key, entry):
    plan=read(exact(entry['estimate']))
    payload=read(exact(entry['detail']))
    views=payload['views']
    current=np.array(payload['current'])
    atlas=rgb(exact(public(key)[1]['colour_source']['current']['image']))
    full=np.array([r['delta_rgb'] for r in payload['rows']])
    cols={tuple(r['texel_top_left']):i for i,r in enumerate(payload['rows'])}
    n=len(cols)
    assert np.array_equal(current,np.array([atlas[y,x] for x,y in cols]))
    registration=np.array(payload['centres'])
    signal=registration[:,:,1]-registration[:,:,0]
    valid=((registration>0)&(registration<255)).all(axis=(1,2)) & (np.prod(signal,axis=1)>0)
    ratio=np.divide(lin(registration[:,:,1]),lin(registration[:,:,0]),where=registration[:,:,0]>0,
                    out=np.zeros_like(signal))
    center=np.rint(enc(lin(current)[:,None,:]*ratio).mean(1)-current)
    expected={'center':np.where(valid,center,0)}
    expected.update({k:np.zeros_like(current) for k in ('uncalibrated','calibrated','final')})
    raw=payload['inverse']
    assert np.array_equal(valid,raw['centre_available'])
    views_data=[]
    report={'source':entry['detail'],'eligible':plan['eligible'],'views':{},'channels':[]}
    for view in VIEW:
        data=views[view]['samples']
        h=np.zeros((len(data),n))
        observed=np.array([p[6] for p in data])
        assert observed.min()>0 and observed.max()<255
        mix=np.zeros((len(data),3))
        assert len(set(tuple(p[:2]) for p in data))==len(data)
        for i,r in enumerate(data):
            assert abs(sum(v for x,y,v in r[5])-1.)<1e-9
            for x,y,v in r[5]:
                mix[i]+=lin(atlas[y,x])*v
                if (x,y) in cols:
                    h[i,cols[x,y]]=v
        before,first,old=lin(observed).transpose((1,0,2))
        y=mix*(old/before-1.)
        effect=mix*(first/before-1.)
        stim=h@(lin(current+full)-lin(current))
        views_data.append((h,y,effect,stim))
        cnt=(h>0).sum(0)
        report['views'][view]=dict(min_count=int(cnt.min()),max_count=int(cnt.max()),known_weight_rows=int((h.sum(1)<1-1e-10).sum()),
                                  rejected=views[view]['rejected'])
    joint=np.vstack([a for a,*_ in views_data])
    possible=all(np.linalg.matrix_rank(h)==n for h,*_ in views_data) and np.linalg.cond(joint)<=10
    assert possible==plan['eligible']
    for c,channel in enumerate(raw['channels']):
        assert possible
        target=[]
        for vi,(h,y,effect,stim) in enumerate(views_data):
            u=stim[:,c]
            measured=effect[:,c]
            gain=None
            if np.linalg.norm(u)>1e-9 and np.count_nonzero(abs(u)>1e-10)>=3 and np.linalg.norm(measured)>0:
                corr=(u/np.linalg.norm(u))@(measured/np.linalg.norm(measured))
                if corr>=.5:
                    gain=float(np.linalg.lstsq(u[:,None],measured,rcond=None)[0][0])
            expected_gain=channel['response'][vi]['gain']
            assert (gain is None and expected_gain is None) or abs(gain-expected_gain)<1e-9
            target.append(gain)
        def rounding(d):
            x=lin(current[:,c])+d
            return np.rint(enc(x))-current[:,c],(x>=0)&(x<=1)
        nom=np.concatenate([y[:,c] for _,y,*_ in views_data])
        expected['uncalibrated'][:,c]=rounding(ridge(joint,nom))[0]
        if None in target or max(target)>2*min(target):
            assert channel['held_count']==n
            report['channels'].append(dict(gains=target,held=n,refit=False))
            continue
        calibrated=[y[:,c]/g for g,(_,y,*_) in zip(target,views_data)]
        q=np.concatenate(calibrated)
        a=ridge(joint,q)
        sides=[ridge(v[0],r) for v,r in zip(views_data,calibrated)]
        expected['calibrated'][:,c],inside=rounding(a)
        evidence=np.column_stack([*sides,signal[:,:,c]])
        free=valid[:,c] & inside & np.all(evidence*a[:,None]>0,axis=1)
        again=not free.all() and free.any()
        revised=np.zeros(n)
        if free.any():
            revised[free]=ridge(joint[:,free],q) if again else a[free]
        colour,inside=rounding(revised)
        accepted=free & inside & np.all(evidence*revised[:,None]>0,axis=1)
        expected['final'][accepted,c]=colour[accepted]
        assert channel['refit']==again and channel['held_count']==sum(~accepted)
        report['channels'].append(dict(gains=target,held=int(sum(~accepted)),refit=bool(again),
                                       cross_prediction_rms=channel['cross_prediction_rms']))
    for variant,arr in expected.items():
        assert np.array_equal(arr,[p['delta_rgb'] for p in plan['variants'][variant]]), (key,variant)
    report['four_integer_maps_equal']=True
    if possible:
        final=expected['final']
        strength=plan['offline_limits']
        wrong=np.count_nonzero((signal*final[:,None,:]<=0)&(final[:,None,:]!=0))
        assert wrong==strength['failures']['centre_sign']
        assert np.count_nonzero(abs(final)>abs(full))==strength['failures']['component_above_full']
        assert np.count_nonzero(np.linalg.norm(final,axis=1)>np.linalg.norm(full,axis=1))==strength['failures']['point_above_full']
        assert not np.any((current+final<0)|(current+final>255))
        report.update(evidence_checks=strength,distinct_estimated_vectors=len(np.unique(final,axis=0)),
                      peak_abs=int(abs(final).max()),first_peak_abs=int(abs(full).max()))
    print(key,report.get('distinct_estimated_vectors'),report.get('peak_abs'))
    return report

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--create',action='store_true')
    args=cli.parse_args()
    cases={k:v for n in ('B_LOCK','TEST_LOCK') for k,v in read(ROOT/(n+'.json'))['outputs'].items()}
    evidence={k:check(k,v) for k,v in cases.items()}
    out=ROOT/'intake'/'INDEPENDENT_INVERSE.json'
    if args.create:
        with out.open('x') as f:
            json.dump(evidence,f,indent=2,allow_nan=False)
    retained=read(out)
    for k,c in evidence.items():
        for now,old in zip(c['channels'],retained[k]['channels']):
            for g,a in zip(now['gains'],old['gains']):
                assert g==a or abs(g-a)<1e-9
            now['gains']=old['gains']
    assert retained==evidence
    print(pin(out))
