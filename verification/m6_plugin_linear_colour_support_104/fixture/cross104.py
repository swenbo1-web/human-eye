"""Cross-check frozen predictions against ordinary receipts, including unchanged nearest-neighbor copies."""
from time import perf_counter
import sys
from pathlib import Path
import numpy as np
from context104 import ROOT, FIX, PREV, PUBLIC, pin, read, save, exact


def match(character):
    baseline=FIX/'PRE_001'/(character+'_Linear.json')
    truth=FIX/'ORDER_001'/(character+'_Linear.json')
    rays=FIX/'CENTRES_001'/(character+'.json')
    historical=FIX/'PRE_001'/(character+'_Closest.json')
    old=read(baseline)
    actual=read(truth)
    near=read(historical)
    centre=read(rays)
    assert {k for k in actual if old[k]!=actual[k]}=={'registration','elapsed_s'}
    assert not actual['rejected'] and not centre['rejected']
    width=actual["registration"]["dimension"]
    key='cases' if character=='artec' else 'lee'
    entry=read(PUBLIC)[key]['texture']
    prior=read(PREV/'engineering/inputs/PUBLIC.json')[key]['texture']
    for k in ('material_slot','uv_map','writable_faces','protected_faces','object_name','units_m','frame'):
        assert entry[k]==prior[k]
    for role in ('current','reference'):
        assert entry['colour_source'][role]['image']['sha256']==prior['colour_source'][role]['image']['sha256']
    assert set(entry['writable_faces'])==set(actual['licensed_faces'])
    area={k:set() for k in ('linear','closest')}
    for label,q in zip(('linear','closest'),(actual,near)):
        for row in q['parts']:
            area[label].add((row['face'],*row['texel_top']))
    assert area['closest']<=area['linear']
    with np.load(exact(entry['native']),allow_pickle=False) as native:
        locations=native['points']
        matrix=native['world']
        faces=native['faces']
        uv=native['uv'].reshape(-1,3,2).astype(float)
    records=[]
    for index in sorted({piece[0] for piece in area['linear']}):
        triangle=locations[faces[index]].astype(float)@matrix[:3,:3].T+matrix[:3,3]
        normal=np.cross(triangle[1]-triangle[0],triangle[2]-triangle[0])
        normal/=np.linalg.norm(normal)
        a,b,c=uv[index]
        determinant=np.linalg.det(np.stack((b-a,c-a)))
        incidence={role:float(normal@np.asarray(cam["world_camera"])[:3,2]) for role,cam in entry['views'].items()}
        assert min(incidence.values())>0.1 and abs(determinant)>1e-12
        records.append(dict(face=index,winding_view_cosine=incidence,signed_uv_determinant=determinant))
    for role in ('front','oblique'):
        for k in ('scale','world_camera','full_resolution','crop'):
            assert entry['views'][role][k]==prior['views'][role][k]
        assert entry['views'][role]['file']['sha256']!=prior['views'][role]['file']['sha256']
    slots=(('b_save_001','b_closest_001') if key=='cases' else ('b_lee_001','b_closest_lee_001'))
    checks=[]
    for slot,q in zip(slots,(actual,near)):
        source=ROOT/'engineering'/slot/'texture'/'FORECAST.json'
        observed=read(source)['value']['footprint']
        assert observed['coverage_complete'] and observed['associated_texels']==q['changed']
        proposals={tuple(row['texel_top_left']):row['native_faces'] for row in observed['proposed']}
        allowed={tuple(row['top_left']):row['faces'] for row in q['owners'] if not row['reasons']}
        assert proposals==allowed
        assert sorted(q['rejected'])==sorted(row['texel_top_left'] for row in observed['retained'])
        for view,proof in observed['visible_whole_footprints'].items():
            assert proof['candidate_parts']==q['clipped'] and not q['visibility'][view]['issues']
            assert proof['work']['box_rows']==q['visibility'][view]['bounds']
        example=None
        if 'linear_sampling' in observed:
            sampling=observed['linear_sampling']
            assert sampling['ray_hits']==len(centre['observations'])*2
            official=sampling['example']
            row,=[r for r in centre['observations'] if r['face']==official['face'] and r['texel_top']==official['texel_top_left']]
            delta={}
            for view,r in row['rays'].items():
                got=official['rays'][view]
                distance=float(np.max(abs(np.array(got['uv'])-np.array(r['uv_bottom'])/width)))
                assert distance<=2**-20 and r['target_weight']>0 and got['weight']>0
                delta[view]=dict(uv_Linf=distance,abs_weight_delta=abs(r['target_weight']-got['weight']))
            example=dict(ordinary=official,independent=row,delta=delta)
        checks.append(dict(original=pin(source),mode=q['assumed'],verified_all_faces_of_every_proposal=True,
                           example=example,public_retained=observed['retained'],checked=len(allowed)))
    floor_different={v:sum(z['rays'][v]['texel_top']!=z['texel_top'] for z in centre['observations']) for v in ('front','oblique')}
    return dict(inputs=[pin(x) for x in (baseline,truth,historical,rays)],archived_geometry_same_all_parts=True,
        native_face_records=records,new_face_cell_pairs=sorted(area['linear']-area['closest']),
        witness_rays_positive_with_floor_at_different_texel=floor_different,
        max_uv_Linf=centre['max_uv_Linf'],min_contribution=centre['min_weight'],checks=checks)


if __name__=="__main__":
    start=perf_counter()
    out={}
    for name in ('artec','lee'):
        out[name]=match(name)
        print(name,len(out[name]['new_face_cell_pairs']),out[name]['witness_rays_positive_with_floor_at_different_texel'])
    save(FIX/sys.argv[1],dict(cases=out,runtime_s=perf_counter()-start,source=pin(Path(__file__))))
