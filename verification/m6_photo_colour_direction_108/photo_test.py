"""Measure two fixed photo estimates in the real unmodified Lee cameras. No access to the old material."""
import sys
import hashlib
import os
import time
import json
from tempfile import TemporaryDirectory
from pathlib import Path

import numpy as np
from PIL import Image

HERE=Path(__file__).resolve().parent
ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107")
sys.path.insert(0,str(HERE.parent/"m6_selected_colour_footprint_099_review"))
from cold_evidence import blender, digest
from photo import estimate, rays

read=lambda p:json.loads(p.read_bytes())
def load_rgb(p):
    with Image.open(p) as im:
        assert im.size==(1440,1440)
        return np.asarray(im.convert('RGB'),np.int16)


def signature(rgb):
    return hashlib.sha256(rgb.astype(np.uint8).tobytes()).hexdigest()


def run(label,mode="PHOTO"):
    assert label in ('lee','holdout')
    start=time.perf_counter()
    slot=ROOT/'engineering'/('b_'+label+'_001')/'texture'
    forecast=read(slot/'FORECAST.json')['value']
    assert forecast['read_only'] and not forecast['writes']
    u=forecast['surround_reference']
    assert not forecast.get('assessment_ref') and not forecast.get('next_requests')
    fp=forecast['footprint']
    ids=sorted(set(i for row in fp['proposed'] for i in row['native_faces']))
    cfg=read(slot/'ARMED.json')['local_refine']['skin_appearance']
    assert set(ids)<=set(cfg['writable_polygons'])
    frozen=read(HERE/(mode+'.json'))['cases'][label]
    if mode=='PHOTO':
        audit,where,current,valid,signal,proposals=estimate(label)
    else:
        assert mode=='GAIN'
        from calibrate import fit
        audit,where,current,proposals=fit(label)
    assert frozen['digest']==audit['digest']
    src=rays.OLD/'source/primary_001'/label/'texture/TEXTURE.png' if label=='lee' else rays.PRIOR/'vault/INPUT.png'
    assert digest(src)==cfg['current_texture_sha256']
    lut=rays.rgb(src)
    yx=where[:,1],where[:,0]
    assert np.array_equal(lut[yx],current)
    scene=read(slot/'RESULT.json')['asset']
    assert digest(Path(scene['path']))==scene['sha256']
    job={'source':scene['path'],'faces':ids,'masks':['000']+list(proposals)}
    out=dict(subject=label,retrospective=True,read_only=True,registered_faces=len(ids),
             digest=audit['digest'],source=scene['sha256'],current=digest(src))
    out['mode']=mode
    with TemporaryDirectory(prefix="m6-108-lee-photo-") as name:
        tmp=Path(name)
        for k,values in proposals.items():
            # A temporary, byte-quantized lookup table for the matched Blender material.
            a=lut.copy()
            a[yx]=values
            table=tmp/(k+".png")
            Image.fromarray(a).save(table)
            assert np.array_equal(a,rays.rgb(table))
            job[k]=str(table)
        blender(HERE/"photo_shader.py",job,tmp)
        native=read(tmp/"result.json")
        out['native']=native
        results={}
        for mask in job['masks']:
            row=dict(by_view={})
            for role in ('front','oblique'):
                before=load_rgb(tmp/('000_'+role+'.png'))
                after=load_rgb(tmp/(mask+'_'+role+'.png'))
                original,=[f for f in u['originals_delivery']['files'] if f['role']==role+'_registered_reference']
                assert digest(Path(original['path']))==original['sha256']
                old=load_rgb(original['path'])
                hashes=u['views'][role]['rgb_sha256']
                assert signature(before)==hashes['source'] and signature(old)==hashes['registered_reference']
                pre,post=np.abs(before-old),np.abs(after-old)
                bad=(post>pre)
                where=np.argwhere(bad)
                row['by_view'][role]=dict(hash=signature(after),source_error=int(pre.sum()),candidate_error=int(post.sum()),
                        changed=int((after!=before).any(2).sum()),worse=bad.sum((0,1)).tolist(),
                        originally_matched=((pre==0)&bad).sum((0,1)).tolist(),
                        worst=int((post-pre).max()),witness=[[int(x),int(y),int(k),int(before[y,x,k]),int(after[y,x,k]),int(old[y,x,k])] for y,x,k in where[:8]],worse_pixels=int(bad.any(2).sum()))
            row['two_views_pass']=all(sum(r['worse'])==0 and r['source_error']>r['candidate_error'] for r in row['by_view'].values())
            results[mask]=row
        out['results']=results
        out['temp_files']=sum(f.is_file() for f in tmp.rglob('*'))
        out['temp_bytes']=sum(f.stat().st_size for f in tmp.rglob('*') if f.is_file())
    assert not tmp.exists()
    assert digest(Path(scene['path']))==scene['sha256'] and digest(src)==cfg['current_texture_sha256']
    out['wall_s']=time.perf_counter()-start
    out['temporary_directory_removed']=True
    out['inputs_unchanged']=True
    out['process_exited']=True
    return out


if __name__=="__main__":
    mode="GAIN" if "--gain" in sys.argv else "PHOTO"
    for label in [v for v in sys.argv[1:] if v!="--gain"]:
        dest=HERE/(label.upper()+"_"+mode+".json")
        assert not dest.exists()
        print("Start",label,flush=True)
        result=run(label,mode)
        dest.write_bytes((json.dumps(result,separators=(',',':'))+'\n').encode())
        print(label,[(k,v['two_views_pass'],[r['worse'] for r in v['by_view'].values()]) for k,v in result['results'].items()],flush=True)
