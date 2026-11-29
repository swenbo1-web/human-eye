"""Independent bit-exact camera comparisons for physically open, screened and closed targets."""
import sys
from pathlib import Path
from hashlib import sha256

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from chain_inputs import GROUPS,prior
import patch_oracle
from edge_oracle import shell
from scope_optics import raster,subject

def optical_check(group,truth):
    from human_eye_plugin.source_region import prepare_region
    split,weld=[prior.source(group+k,HERE) for k in 'sw']
    t=truth[group+'w']
    shape=patch_oracle.equisource(split,weld,t)
    outer=dict(t,height=t['height']+.09375)
    proofs=[shell(d['capture'],outer) for d in (split,weld)]
    assert proofs[0]==proofs[1] and proofs[0]['fully_closed']==t['closed']
    rot=np.array(t['rotation'])
    slope=t['height']/(t['front_edge']+.035)
    local={f'opening_{round(k*100):03d}':(1.,0.,k*slope) for k in (.24,.46,.65,.83,.91,1.3)}
    local.update(away=(-1.,0.,slope/2),side1=(0.,1.,slope/2),side2=(0.,-1.,slope/2),
                 above=(0.,0.,1.),oblique=(1.,.10,slope/2))
    directions=[(label,(rot@np.asarray(v)).tolist()) for label,v in local.items()]
    region={'region':{'object':{'name':t['target']},'source_triangle_indices':[0]}}
    preps=[prepare_region(d['capture'],region,_camera_directions=directions) for d in (split,weld)]
    counts={}; owner_index=subject(split['capture'],t['target'])
    for one,two in zip(*[p.cameras['views'] for p in preps],strict=True):
        assert all(one[k]==two[k] for k in ('name','view_matrix','projection_matrix','size_px'))
        a,b=[raster(d['capture'],pose) for d,pose in [(split,one),(weld,two)]]
        assert all(np.array_equal(a[k],b[k]) for k in range(3))
        counts[one['name']]=int(((a[0]==owner_index)&(a[1]==0)).sum())
    best=max(counts,key=counts.get)
    assert (counts[best]>=16)==(not t['closed']),(group,counts)
    if t['closed']:assert max(counts.values())==0
    pose=next(p for p in preps[1].cameras['views'] if p['name']==best)
    return dict(equivalent_source=shape,fully_closed=t['closed'],sill_fraction=t['external_sill_height_fraction'],
                continuous_outer_boundaries=proofs[0]['planes'],camera_pixels=counts,best_control=best,
                matched_split_weld_depth_owner_source_directions=len(counts),
                checked_frame=patch_oracle.rendered(group,preps[1],weld,pose,t,counts[best]))

if __name__=='__main__':
    sys.path.insert(0,str(Path(sys.argv[1]).resolve(strict=True)))
    patch_oracle.HERE=HERE
    truth=prior.read(HERE/'TRUTH.json');results={}
    for g in GROUPS:
        row=optical_check(g,truth);results[g]=row;print(g,row['camera_pixels'],flush=True)
    prior.write(HERE/'CALIBRATED.json',results)
