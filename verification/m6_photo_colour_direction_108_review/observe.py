"""Independent readback of M6 108. No product imports, training, edits, or new trials."""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
from pathlib import Path
from hashlib import sha256
from collections import Counter
import json
import numpy as np
from PIL import Image

R=Path('D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-DIRECTION-108')
HERE=Path(__file__).resolve().parent
read=lambda p:json.loads(Path(p).read_bytes())


def pin(item):
    p=Path(item['path'])
    assert sha256(p.read_bytes()).hexdigest()==item['sha256'],p
    return p


def rgb(p):
    if not p.is_file():
        deleted=R/'cleanup_108_receipts/ACTUAL_DELETIONS.jsonl'
        rel=p.relative_to(R).as_posix()
        row,=[v for v in map(json.loads,deleted.read_bytes().splitlines()) if v['file']['relative']==rel]
        assert row['basis']=='byte_identical_to_retained_source'
        assert row['file']['sha256']==row['recovery']['sha256']
        p=pin(row['recovery'])
    with Image.open(p) as im:
        return np.asarray(im.convert('RGB'))


def linear(im):
    y=im.astype(float)/255
    return np.where(y<=.04045,y/12.92,((y+.055)/1.055)**2.4)


def encode(v):
    v=np.clip(v,0.,1.)
    return 255*np.where(v<=.0031308,12.92*v,1.055*v**(1/2.4)-.055)


def stage(slot):
    out=read(slot/'FORECAST.json')
    rpc=out['rpc_id']
    def frames(name):
        path=slot/'production'/(name+'.jsonl')
        with path.open('rb') as stream:
            return {x['id']:x for x in map(json.loads,stream) if 'id' in x}
    tx,rx=frames('TX'),frames('RX')
    assert set(tx)==set(rx)
    calls=[z['params']['arguments'].get('op') for z in tx.values() if z['method']=='tools/call']
    assert tx[rpc]['params']['arguments']==out['request']
    v=json.loads(rx[rpc]['result']['content'][0]['text'])
    assert v==out['value']
    r=read(slot/'RESULT.json')
    if 'photo_direction_research' not in v:
        return None
    assert v['read_only'] and v['writes']==0 and v['trial_unused']
    d=v['photo_direction_research']
    assert not d['write_authority'] and not d['trial_consumed']
    def state(stage):
        s=read(slot/('NATIVE_'+stage+'.json'))['response']['result']['result']
        return json.loads(s.split('_NATIVE=',1)[1])
    assert state('BEFORE')==state('AFTER_FORECAST')==state('FINAL')
    assert r['native_unchanged'] and r['source_unchanged'] and r['credit_after']
    cfg=read(pin(r['actual_config']))['local_refine']['skin_appearance']
    metrics=dict(ops=calls,forecast_rpc=rpc,status=d['status'],legacy_ticket=bool(v.get('assessment_ref')),
                 state_unchanged=True,seconds=r['wall_ns']/1e9)
    if not d.get('detail'):
        metrics['reason']=d.get('reason')
        return metrics
    p=pin(d['detail'])
    raw=read(p)
    assert d['response']==raw['response']
    rows=raw['rows']
    keys=np.array([a['texel_top_left'] for a in rows])
    x,y=keys.T
    now=np.array(raw['current'])
    step=np.array([a['delta_rgb'] for a in rows])
    assert all(set(row['native_faces'])<=set(cfg['writable_polygons']) for row in rows)
    atlas=rgb(p.parent/'eligible-colour.png').copy()
    assert np.array_equal(atlas[y,x],now+step)
    atlas[y,x]=now
    ht,wd=atlas.shape[:2]
    lut={tuple(key):i for i,key in enumerate(keys)}
    audit=raw['inverse']
    with np.load(pin(cfg['current_native'])) as mesh:
        tr=mesh['world']
        world=mesh['points'].astype(float)@tr[:3,:3].T+tr[:3,3]
        faces=mesh['faces']
        uv=mesh['uv'].reshape(-1,3,2).astype(float)
    Hs=[];targets=[];effects=[];metrics['views']={}
    for role,file in [('front','front'),('oblique','target_angle')]:
        frames=raw['views'][role]['samples']
        xy=np.array([row[:2] for row in frames])
        assert len(set(map(tuple,xy)))==len(xy)
        a,b=xy.T
        f=np.array([row[2] for row in frames])
        cfg1=cfg['photos'][role]
        cfg2=cfg['reference']['photos'][role]
        cam=cfg1['camera']
        assert cfg2['camera']==cam
        matrix=np.asarray(cam['world_camera'])
        size=np.asarray(cam['full_resolution'])
        tri=world[faces[f]]
        screen=((tri-matrix[:3,3])@matrix[:3,:2])*[1,-1]*size[0]/cam['scale']+.5*size
        systems=np.concatenate([screen,np.ones((*screen.shape[:2],1))],axis=2)
        rhs=np.column_stack([xy+.5,np.ones(len(xy))])
        bc=np.linalg.solve(systems.swapaxes(1,2),rhs[...,None])[...,0]
        assert bc.min()>1.e-5
        points=(bc[:,:,None]*tri).sum(1)
        exact_uv=(bc[:,:,None]*uv[f]).sum(1)
        position_error=np.linalg.norm(points-np.array([row[3] for row in frames]),axis=1).max()
        uv_error=np.abs(exact_uv-np.array([row[4] for row in frames])).max()
        assert position_error<.000002 and uv_error<=2**-20
        image_uv=exact_uv*[wd,-ht]+[-.5,ht-.5]
        mapped=np.floor(image_uv).astype(int)
        W=np.zeros((len(frames),len(rows)))
        base=np.zeros((len(frames),3))
        worst=0.
        for i,row in enumerate(frames):
            taps=row[5]
            assert len(taps)==4
            for u,v,c in taps:
                dx,dy=image_uv[i]-[u,v]
                assert abs(dx)<=1 and abs(dy)<=1
                weight=(1-abs(dx))*(1-abs(dy))
                worst=max(worst,abs(weight-c))
                j=lut.get((u,v))
                if j is not None:
                    assert int(f[i]) in rows[j]['native_faces']
                    W[i,j]=weight
                base[i]+=weight*linear(atlas[v,u])
        assert worst<1.e-7 and (W.sum(1)>0).all()
        imgs=[]
        for name,path in [('source',pin(cfg1['file'])),('candidate',p.parent/'candidate'/(file+'.png')),('registered_reference',pin(cfg2['file']))]:
            pic=rgb(path)
            assert sha256(pic.tobytes()).hexdigest()==raw['sources'][role]['rgb_sha256'][name]
            imgs.append(pic[b,a])
        assert np.array_equal(np.stack(imgs,axis=1),np.array([row[-1] for row in frames]))
        orig,trial,history=map(linear,imgs)
        assert np.all(orig>0)
        Hs.append(W)
        targets.append(base*(history/orig-1))
        effects.append(base*(trial/orig-1))
        metrics['views'][role]=dict(samples=len(xy),max_position_m=float(position_error),
                    max_uv=float(uv_error),max_weight=float(worst))
    H=np.concatenate(Hs)
    for name,h in zip(['front','oblique','joint'],Hs+[H]):
        r=audit['sampling'][name]
        assert np.allclose(h.sum(0),r['mass'],rtol=0,atol=1.e-7)
        assert np.linalg.matrix_rank(h)==r['rank']
        if r['rank']==len(keys):
            assert np.isclose(r['condition'],np.linalg.cond(h),rtol=1.e-7)
    valid=all(q['rank']==len(keys) for q in audit['sampling'].values()) and np.linalg.cond(H)<=10
    assert bool(valid)==d['eligible']==audit['eligible']
    metrics.update(texels=len(keys),rank=[r['rank'] for r in d['sampling'].values()],
                   joint_condition=d['sampling']['joint']['condition'],detail_sha256=d['detail']['sha256'])
    if valid:
        metrics['channels']={}
        final=np.zeros_like(now)
        seed=linear(now)
        step_linear=linear(now+step)-seed
        pairs=np.array(raw['centres'])
        sig=pairs[:,:,1]-pairs[:,:,0]
        def fit(h,v):
            # Augmented least squares instead of the product normal equations.
            return np.linalg.lstsq(np.vstack([h,.1*np.eye(h.shape[1])]),np.r_[v,np.zeros(h.shape[1])],rcond=None)[0]
        for j,name in enumerate('RGB'):
            z=audit['channels'][j]
            gains=[]
            for i,view in enumerate(Hs):
                delta=view@step_linear[:,j]
                response=effects[i][:,j]
                count=int((abs(delta)>1.e-10).sum())
                observed=z['response'][i]
                assert count==observed['excited']
                if count<3 or (delta@delta)<=1.e-18:
                    assert observed['gain'] is None
                    continue
                g=np.linalg.lstsq(delta[:,None],response,rcond=None)[0].item()
                if g>0 and delta@response>=.5*np.linalg.norm(delta)*np.linalg.norm(response):
                    assert np.isclose(g,observed['gain'],rtol=1.e-7)
                    gains.append(g)
                else:
                    assert observed['gain'] is None
            if len(gains)!=2 or max(gains)>2*min(gains):
                assert z['status']=='unknown_gain' and z['held_count']==len(keys)
                metrics['channels'][name]=dict(unverified=len(keys))
                continue
            target=[v[:,j]/g for v,g in zip(targets,gains)]
            single=np.column_stack([fit(h,t) for h,t in zip(Hs,target)])
            for i in range(2):
                xerr=np.sqrt(np.mean((Hs[i]@single[:,1-i]-target[i])**2))
                assert np.isclose(xerr,z['cross_prediction_rms'][i],rtol=1.e-6,atol=1.e-9)
            t=np.concatenate(target)
            sol=fit(H,t)
            values=pairs[:,:,:,j].reshape(len(keys),-1)
            allowed=((values>0)&(values<255)).all(1)&(np.min(sig[:,:,j]*sol[:,None],1)>0)
            allowed&=(np.min(single*sol[:,None],1)>0)&(seed[:,j]+sol>=0)&(seed[:,j]+sol<=1)
            bad=set(np.flatnonzero(~allowed))
            assert bad=={idx for ids in z['fixed_by'].values() for idx in ids}
            if bad:
                sol[~allowed]=0.
                if allowed.any():sol[allowed]=fit(H[:,allowed],t)
            accepted=allowed&(np.min(sig[:,:,j]*sol[:,None],1)>0)&(np.min(single*sol[:,None],1)>0)
            accepted&=(seed[:,j]+sol>=0)&(seed[:,j]+sol<=1)
            sol[~accepted]=0.
            final[:,j]=np.rint(encode(seed[:,j]+sol)).astype(int)-now[:,j]
            assert int((~accepted).sum())==z['held_count']
            metrics['channels'][name]=dict(gains=gains,unverified=z['held_count'])
        assert np.array_equal(final,np.array(audit['estimates']['final']))
        assert int(abs(final).sum())==audit['offline_limits']['proposed_total_l1']
        assert int((abs(final)>abs(step)).sum())==audit['offline_limits']['failures']['component_above_full']
        metrics['limits']=audit['offline_limits']
        metrics['final_digest_int32']=sha256(final.astype('<i4').tobytes()).hexdigest()
    else:
        assert not np.any(audit['estimates']['final'])
    return metrics


if __name__=='__main__':
    data={}
    import sys
    slots=sys.argv[1:] or read(HERE/'LOCKS.json')['labels']
    for name in slots:
        result=stage(R/'engineering'/name/'texture')
        if result is not None:
            data[name]=result
            print(name,result['status'],result.get('texels'),result.get('joint_condition'),flush=True)
    if not sys.argv[1:]:
        (HERE/'OBSERVATIONS.json').write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n',encoding='utf-8',newline='\n')
