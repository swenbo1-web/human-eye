"""Recompute proposal exclusions from full input meshes and reject forged evidence."""
from copy import deepcopy
from fractions import Fraction as F
from itertools import product
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from scope_inputs import prior
from finite_evidence import public_evidence
from history_finite import connection

def vec(a):
    return tuple(map(F,a))

def dot(a,b):
    return sum(x*y for x,y in zip(a,b,strict=True))

def verify(cap,prod):
    scope=prod.get('focus_proposal_geometry')
    if scope is None:return None
    f=prod['facts']['focus'];region=f['region_ref'];ref=f['reference']
    so=scope['binding'];bind=prod['binding']
    assert scope['schema']=='directed-focus-forward-proposal-geometry-v1'
    assert so['region_id']==region['region_id'] and so['ordered_geometry_sha256']==region['ordered_geometry_sha256']
    assert so['scene_revision']==cap['revision'] and so['document_epoch']==cap['host_identity']['document_epoch']
    assert so['capture_state']==cap['capture_state'] and all(so[k]==bind[k] for k in ('capture_state','document_epoch','display_identity','scene_revision'))
    assert scope['source_triangle_indices']==region['source_triangle_indices']==[f['primary_source_triangle_index']]
    target=f['object']['object_index'];reference=ref['object_index']
    assert (scope['target_object_index'],scope['reference_object_index'])==(target,reference)
    assert scope['face_limit']==4096 and scope['roundoff_guard_bits']==40
    meshes=cap['meshes'];m=meshes[target];verts=[vec(m['vertices'][i]) for i in m['faces'][f['primary_source_triangle_index']]]
    direction=vec(scope['normal_world_exact']);assert direction==vec(f['front_normal_world'])
    p=[a-b for a,b in zip(verts[1],verts[0])];q=[a-b for a,b in zip(verts[2],verts[0])]
    exact=(p[1]*q[2]-p[2]*q[1],p[2]*q[0]-p[0]*q[2],p[0]*q[1]-p[1]*q[0])
    assert dot(exact,direction)>0
    centroid=vec(scope['nominal_anchor_world_m_exact'])
    assert np.allclose(list(map(float,centroid)),np.array(verts,dtype=float).mean(0),rtol=1e-15,atol=1e-15)
    lower=min(dot(direction,v) for v in [*verts,centroid]);assert lower==F(scope['target_lower_projection_exact'])
    plane=dot(exact,verts[0]);view=prod['stages']['focus_view_direction_selection']
    assert all(dot(exact,vec(d))>0 for d in view['directions_world'].values())
    visible={o['host_id']:o['visible_get'] for o in cap['display_snapshot']['objects']}
    states={};omitted=[];minimum=None
    assert len(meshes)==len(scope['objects'])
    shown=eligible=0
    for i,(check,mesh) in enumerate(zip(scope['objects'],meshes,strict=True)):
        state=check['state'];states[state]=states.get(state,0)+1
        n=len(mesh['faces']);assert (check['object_index'],check['face_count'])==(i,n)
        if not visible[mesh['object_id']]:assert state=='hidden';continue
        shown+=n
        if i in (target,reference):assert state==('task_target' if i==target else 'task_reference')
        else:
            assert state in ('retained','strictly_behind','uncertain')
            if state!='uncertain':
                xyz=np.array(mesh['vertices']);low,high=vec(xyz.min(0).tolist()),vec(xyz.max(0).tolist())
                # Independent enumeration of all eight box corners, keeping geometry that touches the support plane.
                corners=list(product(*zip(low,high,strict=True)))
                upper=max(dot(direction,v) for v in corners)
                guard=max([F(1),*map(abs,low),*map(abs,high),*(abs(x) for v in [*verts,centroid] for x in v)])*sum(map(abs,direction))/2**40
                assert (F(check['upper_projection_exact']),F(check['roundoff_guard_exact']))==(upper,guard)
                assert (state=='strictly_behind')==(upper+guard<lower)
                if state=='strictly_behind':
                    exact_gap=plane-max(dot(exact,v) for v in corners)
                    assert exact_gap>0
                    minimum=exact_gap if minimum is None else min(minimum,exact_gap)
                    omitted.append(i)
        if state!='strictly_behind':eligible+=n
    assert (shown,eligible)==(scope['displayed_face_count'],scope['proposal_face_count']) and shown==view['displayed_face_count']
    assert (scope['state']=='filtered')==bool(omitted)
    assert (prod['work']['focus_proposal_scope_input_faces'],prod['work']['focus_proposal_scope_eligible_faces'])==(shown,eligible)
    return dict(state=scope['state'],all_displayed=shown,eligible=eligible,omitted_indices=omitted,
                counts=states,min_unnormalized_true_plane_gap=str(minimum) if minimum is not None else None,
                evaluated_directions=len(view['directions_world']),scope_ms=scope['elapsed_ns']/1e6)

def negatives():
    base=HERE.parents[1]/'preflight/installed_regression/e14/B'
    cap=prior.read(base/'CAPTURE.json');prod,=prior.read(base/'WORK.json')['producer']
    assert verify(cap,prod)['eligible']==218
    _,rx=connection(base);blocks=rx['result']['content'];import json
    body=json.loads(blocks[0]['text']);assert public_evidence(body,blocks[1],cap)['anchor']
    receipts=[]
    def refuse(name,fn):
        try:fn()
        except (AssertionError,ValueError,KeyError) as e:
            receipts.append(dict(name=name,exception=type(e).__name__))
        else:raise AssertionError('accepted '+name)
    sc=prod['focus_proposal_geometry'];drop=next(i for i,v in enumerate(sc['objects']) if v['state']=='strictly_behind')
    keep=next(i for i,v in enumerate(sc['objects']) if v['state']=='retained')
    for name,route,value in [
       ('drop the target',['objects',sc['target_object_index'],'state'],'strictly_behind'),
       ('drop a forward object',['objects',keep,'state'],'strictly_behind'),
       ('falsify an upper bound',['objects',drop,'upper_projection_exact'],'-1e9'),
       ('weaken the rounding guard',['objects',drop,'roundoff_guard_exact'],'0'),
       ('shift the oriented plane',['target_lower_projection_exact'],'12'),
       ('declare all geometry retained',['proposal_face_count'],sc['displayed_face_count']),
       ('wrong source selection',['source_triangle_indices'],[27]),
       ('different capture',['binding','capture_state','epoch'],382),
       ('wrong source revision',['binding','ordered_geometry_sha256'],'0'*64),
       ('wrong display',['binding','display_identity'],'0'*64),
       ('wrong reference object',['reference_object_index'],drop),
       ('reorder two object rows',['objects',keep,'object_index'],drop)
    ]:
        test=deepcopy(prod);child=test['focus_proposal_geometry']
        for step in route[:-1]:child=child[step]
        child[route[-1]]=value
        refuse(name,lambda:verify(cap,test))
    test=deepcopy(prod);test['stages']['focus_view_direction_selection']['directions_world']['NORMAL']=[-v for v in test['facts']['focus']['front_normal_world']]
    refuse('direction into discarded half-space',lambda:verify(cap,test))
    changed=deepcopy(cap);v=changed['meshes'][drop]['vertices'][0]
    changed['meshes'][drop]['vertices'][0]=[a+16*b for a,b in zip(v,prod['facts']['focus']['front_normal_world'])]
    refuse('same name and stale exclusion after moving one vertex',lambda:verify(changed,prod))
    for name,edit in [('wrong frame',lambda b:b['frames'][0].update(frame_identity='other')),
                      ('other source face',lambda b:b['facts']['focus']['sample']['sampled_pixel'].update(source_triangle_index=7)),
                      ('altered PNG digest',lambda b:b['frames'][0].update(image_sha256='0'*64))]:
        b=deepcopy(body);edit(b);refuse(name,lambda:public_evidence(b,blocks[1],cap))
    prior.write(HERE/'NEGATIVE.json',receipts);print(len(receipts),flush=True)
if __name__=='__main__':negatives()
