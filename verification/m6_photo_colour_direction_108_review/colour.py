"""Read only the frozen estimates, reference textures and paired ordinary evidence."""
from observe import R, HERE, pin, rgb, read
from pathlib import Path
import numpy as np
import json

def measure(current,original,rows):
    true=original.astype('i2')-current
    delta=np.zeros_like(true)
    x,y=np.array([row['texel_top_left'] for row in rows]).T
    delta[y,x]=np.array([row['delta_rgb'] for row in rows])
    assert min((current+delta).min(),(255-current-delta).min())>=0
    changed=(delta!=0).any(2)
    damaged=(true!=0).any(2)
    residual=true-delta
    result=dict(changed=int(changed.sum()),damaged=int(damaged.sum()),
           correct=int((damaged&~residual.any(2)).sum()),
           before_l1=int(abs(true).sum()),after_l1=int(abs(residual).sum()),
           worse_channels=int((abs(residual)>abs(true)).sum()),
           normal_changed=int((changed&~damaged).sum()),
           opposite=int((delta.astype('i4')*true<0).sum()))
    def edges(r):
        return np.concatenate([abs(np.diff(r,axis=axis)).sum(2).ravel() for axis in (0,1)])
    a,b=edges(true),edges(residual)
    result.update(edge_before=int(a.sum()),edge_after=int(b.sum()),edge_improved=int((b<a).sum()),
                  edge_worse=int((b>a).sum()),worst_edge_increase=int((b-a).max(initial=0)))
    return result

def audit():
    stamps=read(HERE/'LOCKS.json')
    receipt=read(R/'vault/AUTHORIZED.json')
    assert pin(receipt['development_lock'])==R/'B_LOCK.json'
    freeze=read(R/'vault/FREEZE.json')
    assert freeze['unix_ns']<stamps['B_LOCK']<receipt['unix_ns']<stamps['TEST_LOCK']
    record=read(R/'TEST_LOCK.json')['outputs']['unseen']
    assert pin(record['estimate'])==R/'estimates/unseen.json'
    cases=read(R.parent/'M6-PLUGIN-PHOTO-COLOUR-REFERENCE-105/vault/SCORE.json')
    cases['unseen']=read(pin(freeze['score']))
    out={}
    regions={}
    for name in ['lee','holdout','unseen']:
        case=read(R/'estimates'/(name+'.json'))
        current=rgb(pin(cases[name]['current']))
        orig=rgb(pin(cases[name]['clean']))
        regions[name]=set(map(tuple,np.argwhere(np.any(current!=orig,axis=2))))
        v=read(pin(case['forecast']))['value']
        proposals={'ordinary':v['footprint']['proposed'],**case['variants']}
        full=[dict(row,delta_rgb=row.get('full_delta_rgb',row['delta_rgb'])) for row in proposals['ordinary']]
        proposals['first_step']=full
        data=read(pin(case['diagnosis']['detail']))
        x,y=np.array([r['texel_top_left'] for r in full]).T
        assert np.array_equal(current[y,x],data['current'])
        assert len(set(zip(x,y)))==len(x)
        out[name]={k:measure(current,orig,rows) for k,rows in proposals.items()}
        a=out[name]
        print(name,[(k,t['after_l1'],t['edge_after']) for k,t in a.items()])
        print(a['final'])
    overlap={name:len(regions['unseen'] & regions[name]) for name in ('lee','holdout')}
    assert not any(overlap.values())
    return dict(cases=out,development_texels_in_common_with_unseen=overlap)

if __name__=='__main__':
    (HERE/'COLOUR.json').write_text(json.dumps(audit(),indent=2)+'\n',encoding='utf8',newline='\n')
