"""Rejoin a closed response to the actual capture, its bound image files and source ordinals, including optically equivalent neighbouring fixtures."""
import base64
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from patch_inputs import prior
from finite_evidence import public_evidence

def check(area,cap,p,body,blocks):
    bind=p['binding'];f=p['facts']['focus']
    assert body['binding']==bind and body['facts']['focus']==f
    assert cap['revision']==bind['scene_revision'] and cap['host_identity']['document_epoch']==bind['document_epoch']
    assert cap['capture_state']==bind['capture_state']
    if f.get('region_ref') is not None:
        region=f['region_ref'];assert region['document_epoch']==bind['document_epoch'] and region['capture_generation']=={k:bind['capture_state'][k] for k in ('instance_id','epoch','revision')}
        oi=f['object']['object_index']
        assert cap['meshes'][oi]['object_id']==region['host_id'] and cap['host_identity']['object_instances'][region['host_id']]==region['instance_id']
        assert f['primary_source_triangle_index'] in region['source_triangle_indices']
    assert len(body.get('frames',[]))==len(p['frames'])==len(blocks)-1
    if not p['frames']:return []
    root=area.resolve(strict=True)
    expected_n=np.asarray([len(m['faces']) for m in cap['meshes']])
    offsets=np.concatenate(([0],np.cumsum(expected_n)))
    vis={r['host_id']:r['visible_get'] for r in cap['display_snapshot']['objects']}
    mask=[vis[m['object_id']] for m in cap['meshes']]
    source_fields=('scene_identity','mesh_order_identity','candidate_identity','frame_identity','image_ref','image_sha256',
                   'arrays_sha256','host_binding_sha256','source_revision','patch_mapping_identity','owner_mapping_identity')
    out=[]
    for img,raw,pr in zip(blocks[1:],p['frames'],body['frames'],strict=True):
        assert all(pr[k]==raw[k] for k in source_fields)
        assert raw['host_binding_sha256']==bind['binding_sha256'] and raw['source_revision']==cap['revision']
        assert bind['display_identity']==raw['display_identity']==raw['image_scope']['identity']
        assert sha256(json.dumps(raw['image_scope'],sort_keys=True,separators=(',',':')).encode()).hexdigest()==raw['image_scope_identity']
        names={}
        for key,hashkey in [('image_path','image_sha256'),('arrays_path','arrays_sha256')]:
            path=Path(raw[key]);assert path.is_absolute() and pr[key]==raw[key]
            actual=path.resolve(strict=True);assert actual.is_relative_to(root) and str(actual)==str(path)
            rawdata=actual.read_bytes();assert sha256(rawdata).hexdigest()==pr[hashkey]
            if key=='image_path':assert rawdata==base64.b64decode(img['data'],validate=True)
            names[key]=actual
        assert names['image_path'].with_suffix('.npz')==names['arrays_path']
        with np.load(names['arrays_path'],allow_pickle=False) as archive:
            for key in ('display_identity','image_scope_identity','patch_mapping_identity','owner_mapping_identity','owner_schema','triangle_id_scope'):
                assert archive[key].item()==raw[key]
            assert np.array_equal(archive['face_patch_offsets'],offsets)
            assert np.array_equal(archive['display_object_mask'],mask)
        public=public_evidence(body,img,cap)
        out.append(dict(image_sha=pr['image_sha256'],arrays_sha=pr['arrays_sha256'],frame_identity=pr['frame_identity'],
                        anchor=public['anchor'],source_revision=cap['revision']))
    return out

def artifact(k,arm):
    d=prior.source(k,HERE);area=HERE/'holdout_runs'/arm/k
    p=prior.read(area/'PRODUCER.json');rx=prior.read(area/'RESPONSE.json');bl=rx['result']['content']
    return area,d['capture'],p,json.loads(bl[0]['text']),bl

def corrupt(arm):
    primary=next(k for k in ('p01w','p01s','r02') if prior.read(HERE/'holdout_runs'/arm/k/'PRODUCER.json')['status']=='complete')
    base=artifact(primary,arm);area,cap,p,b,blocks=base
    sibling=artifact('p01s' if primary=='p01w' else 'p01w',arm)
    assert check(*base)
    receipts=[]
    def refuse(name,values):
        try:check(*values)
        except (AssertionError,ValueError,KeyError,OSError) as e:
            receipts.append(dict(control=name,rejected=type(e).__name__))
        else:raise AssertionError('accepted '+name)
    for label,key,value in [('other frame identity','frame_identity','other'),('other geometry source','source_revision','different'),
                            ('other scope digest','patch_mapping_identity','0'*64),('claimed PNG digest','image_sha256','0'*64)]:
        body=deepcopy(b);body['frames'][0][key]=value;refuse(label,(area,cap,p,body,blocks))
    refuse('equal physical triangle positions but different capture identity',(area,sibling[1],p,b,blocks))
    refuse('return sibling source files from a different closed run',(sibling[0],cap,p,b,blocks))
    for label,key,value in [('wrong target source ordinal','source_triangle_index',513),('wrong image row','row',0)]:
        prod,body=deepcopy(p),deepcopy(b)
        for a in (prod,body):a['facts']['focus']['sample']['sampled_pixel'][key]=value
        refuse(label,(area,cap,prod,body,blocks))
    prod,body=deepcopy(p),deepcopy(b)
    for a in (prod,body):a['facts']['focus']['region_ref']['capture_generation']=dict(cap['capture_state'],epoch=-1)
    refuse('stale capture generation with unchanged image',(area,cap,prod,body,blocks))
    return receipts
def main(arm):
    out={k:check(*artifact(k,arm)) for k in prior.read(HERE/'holdout_inputs/INDEX.json')}
    receipts=corrupt(arm)
    prior.write(HERE/(arm+'_FRAME_CUSTODY.json'),dict(cases=out,rejections=receipts))
    print(arm,len(out),len(receipts),sum(len(x) for x in out.values()))
if __name__=='__main__':main(sys.argv[1])
