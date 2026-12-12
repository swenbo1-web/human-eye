"""Use the first measured response from 107. Diagnostic only. No extra fit frames."""
from sampling import run, rays, np, sha256, json, here, decode, encode, source, truth, score_texture
from effects import sha


def fit(k):
    shots=[]
    info,keys,uncalibrated=run(k,shots)
    assert info['digest']==rays.read(here/'SUPPORT.json')['cases'][k]['digest']
    slot=rays.ROOT/'engineering'/('b_'+k+'_001')/'texture'
    forecast=source(k)[0]
    stage=forecast['surround_reference']['uniform_half']
    folder,=[p.parent for p in slot.rglob('RENDER_RESULT.json') if rays.read(p)['pid']==stage['initial_render_process']['pid']]
    obs=[]
    group,signal,_,current,*_=rays.data(k,obs)
    active=np.array(group['step_rgb'])
    full=decode(current+active)-decode(current)
    constraints=[]
    gains=[]
    for (role,name),(H,d,(x,y,M,p)) in zip([('front','front'),('oblique','target_angle')],shots):
        img=rays.rgb(folder/'candidate'/(name+'.png'))
        assert sha(img)==stage['initial_views'][role]['rgb_sha256']['candidate']
        D=M*(decode(img[y,x])/np.maximum(decode(np.array(1.)),decode(p))-1.)
        U=H@full
        factors=np.divide(np.sum(D*U,axis=0),np.sum(U*U,axis=0),out=np.ones(3),where=active!=0)
        assert (factors>0).all()
        constraints.append(d/factors)
        gains.append(factors.tolist())
    H=np.vstack([s[0] for s in shots])
    corrected=np.linalg.solve(H.T@H+.01*np.eye(len(keys)),H.T@np.vstack(constraints))
    estimate=np.rint(encode(decode(current)+corrected)).astype('u1')
    models={'fit':uncalibrated,'calibrated':estimate}
    stats=dict(estimated_gain_by_view=gains,assumed_unity=(active==0).tolist(),
               digest={n:sha(m) for n,m in models.items()},sign_conflicts={n:(((m-current)[:,None,:]*signal<=0)&(m!=current)[:,None,:]).any(1).sum(0).tolist() for n,m in models.items()})
    return stats,keys,current,models


if __name__=='__main__':
    records={k:fit(k) for k in ('lee','holdout')}
    scores={}
    for k,(r,keys,current,models) in records.items():
        base,original=truth(k)
        at=keys[:,1],keys[:,0]
        assert np.array_equal(base[at],current)
        r['scores']={}
        for name,values in models.items():
            post=base.copy()
            post[at]=values
            r['scores'][name]=score_texture(base,post,original)
        scores[k]=r
        print(k,r['estimated_gain_by_view'],r['sign_conflicts'],r['scores']['calibrated'])
    (here/'GAIN.json').write_text(json.dumps(dict(retrospective=True,cases=scores),indent=2)+'\n',encoding='utf8',newline='\n')
