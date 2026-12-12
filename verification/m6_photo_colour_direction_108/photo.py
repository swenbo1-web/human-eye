"""Retrospective identifiability probe. No candidate enters the plugin or becomes a new reference."""
from pathlib import Path
from hashlib import sha256
import json
import sys
import numpy as np

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'m6_photo_colour_response_107_review'))
import rays
from effects import KEYS,source,truth,score_texture


def decode(s):
    t=s/255.
    return np.where(t<=.04045,t/12.92,((t+.055)/1.055)**2.4)


def encode(t):
    t=np.clip(t,0.,1.)
    return 255.*np.where(t<=.0031308,12.92*t,1.055*t**(1/2.4)-.055)


def estimate(k):
    obs=[]
    group,signal,_,current,*_=rays.data(k,obs)
    a,_=source(k)
    where=np.array([r['texel_top_left'] for r in a['footprint']['proposed']])
    p,q=[np.stack([s[i] for s in obs],axis=1) for i in (1,2)]
    assert np.array_equal(q-p,signal)
    area=np.stack([s[3] for s in obs],axis=1)
    agree=(signal[:,0]*signal[:,1]>0)
    valid=(p.min(axis=1)>0)&(np.maximum(p,q).max(axis=1)<255)&agree
    estimates=dict(centre_difference=signal,linear_ratio=encode(decode(current[:,None,:])*decode(q)/decode(np.maximum(1.,p)))-current[:,None,:])
    audit=dict(eligible=len(where),area_min_median_max_by_view=np.quantile(area,[0,.5,1],axis=0).T.tolist(),
               both_valid=valid.sum(0).tolist(),signal_median_by_view=np.median(signal,axis=0).tolist())
    proposal={}
    for key,s in estimates.items():
        # Require both views, then average once. No clipping search or per-example selection.
        delta=np.where(valid,np.rint(s.mean(1)),0)
        proposal[key]=np.clip(current+delta,0,255).astype('u1')
    audit['digest']={m:sha256(img.tobytes()).hexdigest() for m,img in proposal.items()}
    return audit,where,current,valid,signal,proposal


def score(x):
    k,(audit,where,current,valid,signal,proposal)=x
    now,original=truth(k)
    i=where[:,1],where[:,0]
    assert np.array_equal(now[i],current)
    delta=original[i].astype('i2')-current
    audit['actual_delta_range']=[delta.min(0).tolist(),delta.max(0).tolist()]
    audit['material_direction_matches']=(valid&(signal[:,0]*delta>0)).sum(0).tolist()
    audit['opposite_direction']=(valid&(signal[:,0]*delta<0)).sum(0).tolist()
    audit['true_nonzero']=(delta!=0).sum(0).tolist()
    audit['methods']={}
    for name,img in proposal.items():
        after=now.copy()
        after[i]=img
        stats=score_texture(now,after,original)
        stats['exact_proposed_channels']=(img==original[i]).sum(0).tolist()
        audit['methods'][name]=stats
        del after
    return audit


if __name__=='__main__':
    known={k:estimate(k) for k in KEYS}
    out={k:score((k,v)) for k,v in known.items()}
    for k,item in out.items():
        print(k,'areas',[round(t[1],2) for t in item['area_min_median_max_by_view']],item['both_valid'],item['opposite_direction'],item['actual_delta_range'])
        for name,m in item['methods'].items():
            print(name,m['atlas'],m['neighbours']['after'])
    (here/'PHOTO.json').write_text(json.dumps(dict(retrospective=True,rendered=False,qualified_for_writing=False,cases=out),indent=2)+'\n',encoding='utf8',newline='\n')
