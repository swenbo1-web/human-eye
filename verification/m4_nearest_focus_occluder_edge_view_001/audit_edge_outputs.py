"""Independently audit the inferred physical edges, rotated directions and deliberate source/frame misbindings."""
from copy import deepcopy
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from edge_inputs import prior
from edge_certificate import proof
from scope_optics import raster,subject
from finite_evidence import public_evidence

def load(k,arm):
    root=HERE/'holdout_runs'/arm/k
    return prior.read(root/'PRODUCER.json')

def negative():
    import json
    case='r02';d=prior.source(case,HERE);cap=d['capture'];p=load(case,'B')
    S='focus_occluder_edge';s=p[S];chosen=s['selected_candidate'];c=s['candidates'][chosen]
    path=s['components'][c['component_index']];seed=path['seed_source_triangle_index'];other,=set(path['source_triangle_indices'])-{seed}
    faces=cap['meshes'][path['object_index']]['faces'];shared=sorted(set(faces[seed])&set(faces[other]));assert len(shared)==2
    sample=next(i for i,v in enumerate(s['frame_points']) if v['state']=='verified_foreground')
    hit=next(i for i,v in enumerate(c['samples']) if v['target_hit'])
    out=[]
    def refuse(label,fn):
        try:fn()
        except (AssertionError,KeyError,ValueError,IndexError) as e:out.append(dict(control=label,rejected_by=type(e).__name__))
        else:raise AssertionError('accepted invalid evidence: '+label)
    def edit(route,value):
        altered=deepcopy(p);node=altered
        for k in route[:-1]:node=node[k]
        node[route[-1]]=value;return altered
    for label,route,value in [
       ('first frame from another generation',[S,'first_frame','frame_identity'],'unrelated'),
       ('first-frame NPZ digest',[S,'first_frame','arrays_sha256'],'0'*64),
       ('region refers to another source',[S,'source_ref'],{}),
       ('foreground source ordinal',[S,'frame_points',sample,'owner_source_triangle_index'],other),
       ('foreground depth moved in front',[S,'frame_points',sample,'depth_m'],s['frame_points'][sample]['depth_m']-.01),
       ('wrong target depth at actual ray',[S,'frame_points',sample,'target_depth_m_exact'],'1/8'),
       ('wrong source seed in connected roof',[S,'components',0,'seed_source_triangle_index'],other),
       ('omit connected source row',[S,'components',0,'source_triangle_indices'],[seed]),
       ('interior triangulation diagonal as exterior edge',[S,'candidates',chosen,'edge_vertex_indices'],shared),
       ('reverse outward support',[S,'candidates',chosen,'outward_world_exact'],[str(-Fraction(x)) for x in c['outward_world_exact']]),
       ('axial clearance of another surface',[S,'components',0,'axial_clearance_exact'],'1/2'),
       ('forged lateral clearance',[S,'candidates',chosen,'required_lateral_exact'],'55'),
       ('weaken world-scaled rounding guard',[S,'candidates',chosen,'lateral_guard_exact'],'0'),
       ('add a fixed shallow direction',[S,'candidates',chosen,'proposed_ray_world_exact'],['1','0','1/4']),
       ('use other sampled camera',[S,'candidates',chosen,'pose','target_to_eye_unit'],[0,0,1]),
       ('sample names wrong foreground owner',[S,'candidates',chosen,'samples',hit,'owner_object_index'],path['object_index']),
       ('sample swaps source',[S,'candidates',chosen,'samples',hit,'owner_source_triangle_index'],513),
       ('sample wrong optical depth',[S,'candidates',chosen,'samples',hit,'depth_m'],c['samples'][hit]['depth_m']+.2),
       ('overstate sparse hits',[S,'candidates',chosen,'hits'],c['hits']+1),
       ('understate localized rays',[S,'edge_local_samples'],s['edge_local_samples']-1),
       ('understate total ray count',['work','focus_total_probe_samples'],p['work']['focus_total_probe_samples']-1),
       ('substitute unrelated second camera',['frames',0,'pose','target_to_eye_unit'],[0,0,1]),
    ]:
        refuse(label,lambda:proof(cap,edit(route,value)))
    packet=prior.read(HERE/'holdout_runs/B/r02/RESPONSE.json')['result']['content'];body=json.loads(packet[0]['text'])
    actual=public_evidence(body,packet[1],cap);assert actual['anchor']
    for label,key,val in [('wrong public source triangle','source_triangle_index',513),('sample assigned to unrelated pixel row','row',0)]:
        test=deepcopy(body);pt=test['facts']['focus']['sample']['sampled_pixel'];assert key in pt and pt[key]!=val
        pt[key]=val;refuse(label,lambda:public_evidence(test,packet[1],cap))
    return out

def crossed_views():
    from human_eye_plugin.source_region import prepare_region
    cases=['h01','h02','h03','h04'];matrix={};vectors={}
    for origin in cases:
        p=load(origin,'B')
        if p['status']=='complete' and p.get('focus_occluder_edge',{}).get('selected_candidate'):
            vectors[origin]=p['frames'][0]['pose']['target_to_eye_unit']
    for k in cases:
        d=prior.source(k,HERE);cap=d['capture'];m=d['arguments']['query']['objects'][0]['name'];oi=subject(cap,m)
        views=prepare_region(cap,{'region':{'object':{'name':m},'source_triangle_indices':[0]}},
                    _camera_directions=list(vectors.items())).cameras['views'] if vectors else []
        row={}
        for v in views:
            own,src,_,_=raster(cap,v);row[v['name']]=int(np.sum((own==oi)&(src==0)))
        if k in vectors:
            b=load(k,'B');assert row[k]==b['facts']['focus']['sample']['selected_surface_pixels']
        matrix[k]=row
    return dict(reprojected_source_counts=matrix,actual_selected_directions=vectors)

def run():
    result={}
    for k in prior.read(HERE/'holdout_inputs/INDEX.json'):
        d=prior.source(k,HERE);a,b=load(k,'A'),load(k,'B')
        assert a['facts']['focus']['nearest_surface']==b['facts']['focus']['nearest_surface'] or (
            a['facts']['focus']['primary_source_triangle_index']==b['facts']['focus']['primary_source_triangle_index'] and
            prior.read(HERE/'A_REVIEW.json')[k].get('witness')==prior.read(HERE/'B_REVIEW.json')[k].get('witness'))
        assert not a.get('focus_occluder_edge')
        fa,fb=a['constructed_frames'],b['constructed_frames'];assert bool(fa)==bool(fb)
        if fa:
            assert fa[0]['view_name']==fb[0]['view_name']=='SCENE'
            assert fa[0]['image_sha256']==fb[0]['image_sha256']
            with np.load(fa[0]['arrays_path'],allow_pickle=False) as x,np.load(fb[0]['arrays_path'],allow_pickle=False) as y:
                for key in ('depth','owners','triangle_ids','face_patch_offsets'):assert np.array_equal(x[key],y[key])
        result[k]=dict(initial_pixels_A_B_equal=bool(fa),certificate=proof(d['capture'],b))
        print(k,result[k]['certificate'] and result[k]['certificate']['state'],flush=True)
    controls=negative();pair=crossed_views()
    prior.write(HERE/'EDGE_AUDIT.json',dict(cases=result,altered_evidence=controls,exchange=pair))
    print(len(controls),pair)
if __name__=='__main__':
    sys.path.insert(0,str(HERE.parents[1]/'install/candidate-site'))
    run()
