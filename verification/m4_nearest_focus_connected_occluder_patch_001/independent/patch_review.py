"""Reconstruct full-scene projected targets, owner/source masks, optical depth and exact surface witnesses from each real public response."""
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from patch_inputs import PAIRS,OLD_CASES,prior
from edge_review import score_one
from scope_optics import subject,raster

def score(data,truth,producer,tx,rx):
    assert tx['params']=={'name':'human_eye_scene_observe','arguments':data['arguments']} and tx['id']==rx['id']
    assert not rx['result'].get('isError')
    blocks=rx['result']['content'];body=json.loads(blocks[0]['text'])
    assert not any(s in blocks[0]['text'] for s in ('"vertices_world"','"frame_points"','"outward_world_exact"','"excluded_spans"'))
    r=score_one(data,truth,producer,body,blocks)
    assert r['rendered']<=2 and r['full_visibility']=='unknown'
    # Only directions and pixels actually returned in the public response are counted as positive.
    if 'optic' in r:
        assert r['optic']['selected']==r['public']['selected_pixels']
        assert r['optic']['all_objects_owner_or_source_mismatches']==0
        assert (r['status']=='complete')==(r['optic']['selected']>=16 and r['public']['anchor'] is not None)
    r['public_bytes']=len(blocks[0]['text'].encode());r['PNG_bytes']=sum(len(__import__('base64').b64decode(q['data'])) for q in blocks[1:])
    return r

def run(arm):
    rows={};truth=prior.read(HERE/'TRUTH.json')
    for k in prior.read(HERE/'holdout_inputs/INDEX.json'):
        d=prior.source(k,HERE);root=HERE/'holdout_runs'/arm/k
        prod=prior.read(root/'PRODUCER.json');tx,rx=[prior.read(root/n) for n in ['REQUEST.json','RESPONSE.json']]
        row=score(d,truth[k],prod,tx,rx);row['clock']=prior.read(root/'CLOCK.json')
        row['rx_sha256']=sha256((root/'RESPONSE.json').read_bytes()).hexdigest();rows[k]=row
        print(k,row['status'],row.get('optic',{}).get('selected'),flush=True)
    assert len(rows)==len(OLD_CASES)+len(PAIRS)*2
    prior.write(HERE/(arm+'_REVIEW.json'),rows)

def paired(arm):
    """Apply each observed camera to both meshes and verify equality of optical masks independently of success."""
    rows=prior.read(HERE/(arm+'_REVIEW.json'));out={}
    for g in PAIRS:
        keys=[g+t for t in 'sw']
        sources=[prior.source(k,HERE) for k in keys]
        p=[prior.read(HERE/'holdout_runs'/arm/k/'PRODUCER.json') for k in keys]
        r=[rows[k] for k in keys]
        assert r[0]['witness']==r[1]['witness'] and r[0]['geometry']['first_png']==r[1]['geometry']['first_png']
        cams=[('first',p[0]['constructed_frames'][0]['pose']),('split_final',p[0]['frames'][0]['pose']),('welded_final',p[1]['frames'][0]['pose'])]
        masks={}
        for name,pose in cams:
            scenes=[raster(d['capture'],pose)[:3] for d in sources]
            for x,y in zip(*scenes,strict=True):assert np.array_equal(x,y)
            own,src,z=scenes[0]
            oi=subject(sources[0]['capture'],r[0]['target']);sel=(own==oi)&(src==0)
            masks[name]=dict(source_pixels=int(sel.sum()),source_mask_sha=sha256(np.packbits(sel).tobytes()).hexdigest(),
                             all_owners_sha=sha256(own.tobytes()).hexdigest(),all_sources_sha=sha256(src.tobytes()).hexdigest(),
                             all_depth_sha=sha256(z.tobytes()).hexdigest())
        assert masks['split_final']['source_pixels']==r[0]['optic']['selected'] and masks['welded_final']['source_pixels']==r[1]['optic']['selected']
        out[g]=dict(statuses=[v['status'] for v in r],pixels=[v['optic']['selected'] for v in r],same_first_png=r[0]['geometry']['first_png'],
                    same_returned_pose=r[0]['geometry']['delivered_direction']==r[1]['geometry']['delivered_direction'],
                    same_returned_image=r[0]['optic']['image_sha']==r[1]['optic']['image_sha'],directions=[v['geometry']['delivered_direction'] for v in r],
                    reprojected=masks,owner_source_depth_all_equal=True)
    prior.write(HERE/(arm+'_PAIRS.json'),out)
if __name__=='__main__':
    run(sys.argv[1]);paired(sys.argv[1])
