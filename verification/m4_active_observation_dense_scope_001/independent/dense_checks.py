"""Independently check exact half-space exclusion, full-scene pixel ownership, surface identity and camera probes."""
from fractions import Fraction as Q
from hashlib import sha256
from pathlib import Path
import json,sys
import numpy as np
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PREVIOUS=ROOT.parent/'M4-ACTIVE-OBSERVATION-CROSS-PLANE-001'/'review/admin'
sys.path.insert(0,str(PREVIOUS))
from verify_holdout import observed,patch_review,prior,raster

def sha(p):return sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_bytes())
def dot(a,b):return sum(x*y for x,y in zip(a,b,strict=True))

def checked_probes(capture,producer):
    review=observed(capture,producer)
    stage=(producer.get('focus_occluder_edge') or {}).get('cross_plane') or {}
    scope=stage.get('geometry_scope')
    if not scope:return review
    basis=[tuple(map(Q,axis)) for axis in stage['chart_basis_world_exact']]
    forward=basis[2];anchor=tuple(map(Q,stage['anchor_world_exact']))
    planes=[forward]
    for axis in basis[:2]:
        assert dot(forward,axis)==0
        for side in (-1,1):
            raw=tuple(Q(stage['slope_limit'])*dot(axis,axis)*n+side*dot(forward,forward)*a for n,a in zip(forward,axis,strict=True))
            planes.append(tuple(x/max(map(abs,raw)) for x in raw))
    assert planes==[tuple(map(Q,p)) for p in scope['chart_planes_world_exact']]
    visible={o['host_id'] for o in capture['display_snapshot']['objects'] if o['visible_get']}
    rows={v['object_index']:v for v in scope['objects']}
    assert sorted(rows)==[i for i,m in enumerate(capture['meshes']) if m['object_id'] in visible]
    count=object_excluded=face_excluded=retained=visits=0
    for owner,row in rows.items():
        mesh=capture['meshes'][owner];faces=mesh['faces'];vertices=[tuple(map(Q,p)) for p in mesh['vertices']]
        count+=len(faces);assert len(faces)==row['input_faces']
        by_axis={}
        def sign(i):
            if i not in by_axis:by_axis[i]=[dot(planes[i],p)-dot(planes[i],anchor) for p in vertices]
            return by_axis[i]
        if row['aabb_plane_index'] is not None:
            assert max(sign(row['aabb_plane_index']))<0 and row['retained_faces']==0
            object_excluded+=len(faces);continue
        visits+=len(faces);used=set()
        for start,end,i in row['rejected_runs']:
            assert 0<=start<end<=len(faces) and 0<=i<len(planes)
            for face in range(start,end):
                assert face not in used and max(sign(i)[v] for v in faces[face])<0
                used.add(face)
        assert len(faces)-len(used)==row['retained_faces']
        retained+=row['retained_faces'];face_excluded+=len(used)
    assert (count,object_excluded,face_excluded,visits,retained)==tuple(scope[k] for k in ('input_faces','object_rejected_faces','partition_rejected_faces','cheap_face_visits','retained_faces'))
    assert count==retained+face_excluded+object_excluded
    if stage['state']=='face_limit':assert retained>stage['face_limit'] and stage['faces_scanned']==0
    if stage.get('selected_candidate'):
        ray=tuple(map(Q,producer['frames'][0]['pose']['target_to_eye_unit']))
        assert all(dot(pl,ray)>sum(map(abs,pl))/(1<<36) for pl in planes)
    review['scope']=dict(state=scope['state'],input_faces=count,object_excluded=object_excluded,partition_excluded=face_excluded,cheap_face_visits=visits,retained=retained,scanned=stage['faces_scanned'])
    return review

def run():
    index=HERE/'holdout_inputs/INDEX.json';admit=read(HERE.parent/'ADMISSION.json')
    assert sha(index)==admit['fixture_index_sha256'] and sha(HERE/'BASELINE_RECEIPTS.json')==admit['baseline_receipt_index_sha256'] and sha(HERE/'OPTICAL_BASELINE.json')==admit['optical_baseline_sha256']
    optical=read(HERE/'OPTICAL_BASELINE.json');bindings=read(HERE/'BASELINE_RECEIPTS.json');truth=read(HERE/'TRUTH.json')
    result={}; old=PREVIOUS/'qualified'
    for label,en in read(index).items():
        assert sha(HERE/'holdout_inputs'/(label+'.json'))==en['sha256']
        case=prior.source(label,HERE);cap=case['capture'];original=optical[label]['previous']
        oldcase=prior.source(original,old);reference=read(old/'holdout_runs/B'/original/'PRODUCER.json')
        pose=reference['frames'][0]['pose'];oi=reference['facts']['focus']['object']['object_index']
        own,src,z,_=raster(cap,pose);oo,ss,zz,_=raster(oldcase['capture'],pose)
        mask=(own==oi)&(src==0);mask_old=(oo==oi)&(ss==0)
        assert np.array_equal(mask,mask_old) and np.array_equal(z[mask],zz[mask]) and int(mask.sum())==optical[label]['reprojected_source_pixels']
        entry=result[label]=dict(oracle_pixels=int(mask.sum()),closed=truth[label]['closed'],same_full_frame_in_oracle=all(np.array_equal(a,b) for a,b in ((own,oo),(src,ss),(z,zz))))
        for arm in 'AB':
            dest=HERE/'holdout_runs'/arm/label
            if arm=='A':assert all(sha(dest/p)==h for p,h in bindings[label].items())
            producer,tx,rx=[read(dest/p) for p in ('PRODUCER.json','REQUEST.json','RESPONSE.json')]
            stats=patch_review.score(case,truth[label],producer,tx,rx)
            extra=checked_probes(cap,producer)
            entry[arm]=dict(pixels=stats['optic']['selected'],status=stats['status'],full_surface=stats['full_visibility'],anchor=stats['public']['anchor'],first_png=stats['geometry']['first_png'],png=stats['optic']['image_sha'],rasters=stats['rendered'],witness=stats['witness'],verified=extra,rx=sha(dest/'RESPONSE.json'))
        assert entry['A']['first_png']==entry['B']['first_png'] and entry['A']['witness']==entry['B']['witness']
        assert entry['A']['pixels']==optical[label]['actual_pixels'] and (not entry['closed'] or entry['B']['pixels']==0)
        assert entry['B']['pixels']>0 or entry['B']['status']=='unknown'
    prior.write(HERE/'BLIND_RESULT.json',result)
    print([(k,v['A']['pixels'],v['B']['pixels'],v['oracle_pixels']) for k,v in result.items()],flush=True)
if __name__=='__main__':run()
