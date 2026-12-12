"""Independent stress test. Read-only colour inputs. No product, image edits or asset writes."""
import sys
import hashlib
import os
import time
import json
from itertools import combinations
from tempfile import TemporaryDirectory
from pathlib import Path

import numpy as np
from PIL import Image

HERE=Path(__file__).resolve().parent
ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-COHERENT-PHOTO-COLOUR-106")
sys.path.insert(0,str(HERE.parent/"m6_selected_colour_footprint_099_review"))
from cold_evidence import blender, digest

read=lambda p:json.loads(p.read_bytes())
def load_rgb(p):
    with Image.open(p) as im:
        assert im.size==(1440,1440)
        return np.asarray(im.convert('RGB'),np.int16)


def signature(rgb):
    return hashlib.sha256(rgb.astype(np.uint8).tobytes()).hexdigest()


def prepare(label):
    slot=ROOT/'engineering'/('b_'+label+('_001' if label=='new' else '_002'))/'texture'
    forecast=read(slot/'FORECAST.json')['value']
    assert forecast['read_only'] and not forecast['writes']
    u=forecast['surround_reference']
    assert not forecast.get('assessment_ref') and not forecast.get('next_requests')
    fp=forecast['footprint']
    ids=sorted(set(i for row in fp['proposed'] for i in row['native_faces']))
    assert set(ids)<=set(read(slot/'ARMED.json')['local_refine']['skin_appearance']['writable_polygons'])
    group,=fp['coherent_support']['components']
    steps=[(0,0,0),group['effective_step_rgb'],group['step_rgb']]
    changed=[j for j,v in enumerate(steps[1]) if v]
    assert changed==[j for j,v in enumerate(steps[2]) if v]
    def encode(step,indices):
        return ''.join(str(step if j in indices else 0) for j in range(3))
    controls=['000',encode(1,changed),encode(2,changed)]
    modes=controls+[encode(t,indices) for t in (1,2)
                    for n in range(1,len(changed)) for indices in combinations(changed,n)]
    scene=read(slot/'RESULT.json')['asset']
    assert digest(Path(scene['path']))==scene['sha256']
    job={'source':scene['path'],'faces':ids,'masks':modes}
    paths={read(p)['pid']:p.parent for p in (slot/'delivery/.local_refine_views').glob('*/RENDER_RESULT.json')}
    for k,pid in [('half',u['render_process']['pid']),('full',u['uniform_half']['initial_render_process']['pid'])]:
        a=paths[pid]/'eligible-colour.png'
        assert a.is_file()
        job[k]=str(a)
    return job,steps,u,controls


def run(label):
    job,steps,u,controls=prepare(label)
    out=dict(subject=label,measured_previously=True,registered_faces=len(job['faces']),masks=job['masks'],
             controls=controls,sha256={k:digest(Path(job[k])) for k in ('source','half','full')})
    start=time.perf_counter()
    with TemporaryDirectory(prefix="m6-107-channel-") as name:
        tmp=Path(name)
        blender(HERE/"channel_blender.py",job,tmp)
        native=read(tmp/"result.json")
        out['native']=native
        results={}
        for mask in job['masks']:
            powers=[steps[int(code)][k] for k,code in enumerate(mask)]
            row=dict(step=powers,by_view={})
            for role in ('front','oblique'):
                before=load_rgb(tmp/('000_'+role+'.png'))
                after=load_rgb(tmp/(mask+'_'+role+'.png'))
                original,=[f for f in u['originals_delivery']['files'] if f['role']==role+'_registered_reference']
                assert digest(Path(original['path']))==original['sha256']
                old=load_rgb(original['path'])
                hashes=u['views'][role]['rgb_sha256']
                assert signature(before)==hashes['source'] and signature(old)==hashes['registered_reference']
                if mask in controls[1:]:
                    actual=(u['views'] if mask==controls[1] else u['uniform_half']['initial_views'])[role]['rgb_sha256']['candidate']
                    assert signature(after)==actual,(label,mask,role,signature(after),actual)
                pre,post=np.abs(before-old),np.abs(after-old)
                bad=(post>pre)
                where=np.argwhere(bad)
                row['by_view'][role]=dict(hash=signature(after),source_error=int(pre.sum()),candidate_error=int(post.sum()),
                        changed=int((after!=before).any(2).sum()),worse=bad.sum((0,1)).tolist(),
                        originally_matched=((pre==0)&bad).sum((0,1)).tolist(),
                        worst=int((post-pre).max()),witness=[[int(x),int(y),int(k),int(before[y,x,k]),int(after[y,x,k]),int(old[y,x,k])] for y,x,k in where])
            row['two_views_pass']=all(sum(r['worse'])==0 and r['source_error']>r['candidate_error'] for r in row['by_view'].values())
            results[mask]=row
        out['results']=results
        out['temp_files']=sum(f.is_file() for f in tmp.rglob('*'))
        out['temp_bytes']=sum(f.stat().st_size for f in tmp.rglob('*') if f.is_file())
    assert not tmp.exists()
    assert all(digest(Path(job[k]))==v for k,v in out['sha256'].items())
    out['wall_s']=time.perf_counter()-start
    out['temporary_directory_removed']=True
    out['inputs_unchanged']=True
    out['process_exited']=True
    return out


if __name__=="__main__":
    for label in sys.argv[1:]:
        dest=HERE/(label.upper()+"_CHANNEL.json")
        assert not dest.exists()
        print("Start",label,flush=True)
        result=run(label)
        dest.write_bytes((json.dumps(result,separators=(',',':'))+'\n').encode())
        print(label,[(k,v['two_views_pass'],[r['worse'] for r in v['by_view'].values()]) for k,v in result['results'].items()],flush=True)
