"""Independently verify that first-frame foreground, physical support edge, proposed view, and final source form a causal chain."""
from collections import defaultdict
from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from edge_inputs import prior
from scope_optics import raster

def vec(x):return tuple(F(v) for v in x)
def sub(a,b):return tuple(x-y for x,y in zip(a,b))
def dot(a,b):return sum((x*y for x,y in zip(a,b)),F(0))
def cross(a,b):return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])

def face_component(faces,seed):
    adj=defaultdict(set)
    for i,tri in enumerate(faces):
        for a,b in zip(tri,tri[1:]+tri[:1]):
            adj[tuple(sorted((a,b)))].add(i)
    todo=[seed];seen=set(todo)
    while todo:
        i=todo.pop();tri=faces[i]
        for a,b in zip(tri,tri[1:]+tri[:1]):
            new=adj[tuple(sorted((a,b)))]-seen
            todo.extend(new);seen|=new
    return seen,adj

def frame_sources(cap,prod,stats):
    fr=prod['constructed_frames'][0]
    assert fr['view_name']=='SCENE' and all(fr[k]==v for k,v in stats['first_frame'].items())
    assert set(stats['first_frame'])=={'frame_identity','image_ref','arrays_sha256','host_binding_sha256','display_identity','source_revision'}
    assert sha256(Path(fr['arrays_path']).read_bytes()).hexdigest()==fr['arrays_sha256']
    facts=prod['facts']['focus'];assert stats['source_ref']==facts['region_ref']
    row=facts['primary_source_triangle_index'];oi=facts['object']['object_index']
    m=cap['meshes'][oi]
    isolated=dict(meshes=[dict(m,faces=[m['faces'][row]])],
                  display_snapshot=dict(objects=[dict(host_id=m['object_id'],visible_get=True)]))
    full=raster(cap,fr['pose']);single=raster(isolated,fr['pose'])
    fo,ff,fd=full[:3];so,_,sd=single[:3]
    pts=stats['frame_points'];assert len(pts)<=16 and len({(p['row'],p['column']) for p in pts})==len(pts)
    verified={}
    with np.load(fr['arrays_path'],allow_pickle=False) as buffers:
        for ix,p in enumerate(pts):
            y,x=p['row'],p['column'];assert 0<=x<fo.shape[1] and 0<=y<fo.shape[0]
            assert so[y,x]==0 and abs(float(F(p['target_depth_m_exact']))-sd[y,x])<1e-9
            if 'owner_object_index' not in p:
                assert fo[y,x]<0 and p['state']=='no_verified_foreground'
                continue
            o,s=p['owner_object_index'],p['owner_source_triangle_index']
            assert buffers['owners'][y,x]==fo[y,x]==o and buffers['triangle_ids'][y,x]-buffers['face_patch_offsets'][o]==ff[y,x]==s
            assert buffers['depth'][y,x]==p['depth_m'] and abs(fd[y,x]-p['depth_m'])<1e-9
            expected=F(p['target_depth_m_exact']);actual=F(p['depth_m'])
            guard=max(F(1),expected,actual)/2**36
            wanted=('selected_source' if (o,s)==(oi,row) else
                    'verified_foreground' if expected-actual>guard else 'no_verified_foreground')
            assert p['state']==wanted
            if wanted=='verified_foreground':
                assert fd[y,x]<sd[y,x]-1e-12
                verified[ix]=(o,s)
    return verified

def candidate_geometry(cap,facts,stats,path,rec,component):
    mesh=cap['meshes'][path['object_index']]
    rows=mesh['faces'];xyz=mesh['vertices']
    edge=rec['edge_vertex_indices'];origin=vec(xyz[edge[0]])
    assert len(edge)==2 and edge[0]<edge[1]
    onrow=rec['edge_source_triangle_index'];assert onrow in component and set(edge)<=set(rows[onrow])
    n=vec(facts['front_normal_world']);o=vec(rec['outward_world_exact'])
    axis=cross(sub(vec(xyz[edge[1]]),origin),n)
    assert any(o) and o in (axis,tuple(-x for x in axis)) and dot(n,o)==0
    ids=sorted({i for j in component for i in rows[j]})
    pr=[vec(xyz[i]) for i in ids];signed=[dot(o,sub(p,origin)) for p in pr]
    assert max(signed)==0 and min(signed)<0
    des=cap['meshes'][facts['object']['object_index']]
    pts=[vec(des['vertices'][i]) for i in des['faces'][facts['primary_source_triangle_index']]]
    height=min(dot(n,p) for p in pr)-max(dot(n,p) for p in pts)
    assert height==F(path['axial_clearance_exact'])>F(path['axial_guard_exact'])>=0
    plane=dot(o,origin);lo,hi=min(dot(o,p) for p in pts),max(dot(o,p) for p in pts)
    assert plane-lo==F(rec['required_lateral_exact']) and hi-lo==F(rec['target_lateral_width_exact'])
    scale=max([F(1)]+[abs(x) for point in pr+pts for x in point])
    lateral_guard=scale*sum(map(abs,o))/2**40
    assert F(path['axial_guard_exact'])==scale*sum(map(abs,n))/2**40
    assert lateral_guard==F(rec['lateral_guard_exact'])
    # Move far enough along the exterior half-plane normal before the near surface of the blocker.
    lateral=plane-lo+(hi-lo)+lateral_guard
    expected_ray=tuple(n[i]+lateral*dot(n,n)*o[i]/(height*dot(o,o)) for i in range(3))
    assert expected_ray==vec(rec['proposed_ray_world_exact'])
    d=vec(rec['pose']['target_to_eye_unit']);v=vec(rec['proposed_ray_world_exact'])
    dv=np.array(list(map(float,d)));vv=np.array(list(map(float,v)))
    assert np.linalg.norm(dv-vv/np.linalg.norm(vv))<3e-12
    forward=dot(n,d);assert forward>0
    # Independent half-plane intersection. For every vertex of the target check where its ray reaches the nearest
    # cross-section of the linked blocker. A valid camera places that crossing outside its supporting boundary.
    tmin=min(dot(n,p) for p in pr)
    clear=[dot(o,p)+(tmin-dot(n,p))/forward*dot(o,d)-plane for p in pts]
    assert min(clear)>0
    return dict(physical_support=True,edge=edge,source=onrow,component_faces=len(component),
                minimum_external_projection=str(min(clear)),direction=dv.tolist())

def proof(cap,prod):
    stats=prod.get('focus_occluder_edge')
    if not stats:return None
    assert stats['schema']=='directed-focus-occluder-edge-v1'
    assert (stats['frame_point_limit'],stats['view_limit'],stats['mesh_face_limit'],stats['component_face_limit'],stats['support_check_limit'])==(16,4,4096,256,24576)
    facts=prod['facts']['focus'];work=prod['work']
    seeds=frame_sources(cap,prod,stats)
    comps=stats['components'];checked={}
    for i,path in enumerate(comps):
        if 'seed_source_triangle_index' not in path:
            assert path['state']=='mesh_face_limit'
            continue
        o,si=path['object_index'],path['seed_source_triangle_index']
        assert seeds[path['frame_point_index']]==(o,si)
        if 'source_triangle_indices' in path:
            cc,adj=face_component(cap['meshes'][o]['faces'],si)
            assert set(path['source_triangle_indices'])==cc and len(path['source_triangle_indices'])==len(cc)
            checked[i]=cc
    results={};total=0
    for name,c in stats['candidates'].items():
        i=c['component_index'];path=comps[i];assert c['pose']['name']==name
        item=candidate_geometry(cap,facts,stats,path,c,checked[i])
        owner,row,depth,_=raster(cap,c['pose']);oi=facts['object']['object_index'];si=facts['primary_source_triangle_index']
        hits=0;coords=set()
        for p in c['samples']:
            r,x=p['row'],p['column'];assert (r,x) not in coords;coords.add((r,x))
            o,s=int(owner[r,x]),int(row[r,x])
            assert p['owner_object_index']==(o if o>=0 else None) and p['owner_source_triangle_index']==(s if s>=0 else None)
            assert bool(o==oi and s==si)==p['target_hit']
            assert (p['depth_m'] is None if o<0 else abs(depth[r,x]-p['depth_m'])<1e-9)
            hits+=int(p['target_hit'])
        assert hits==c['hits']
        total+=len(coords);item.update(hits=hits,probes=len(coords),full_scene_source_pixels=int(((owner==oi)&(row==si)).sum()))
        results[name]=item
    chosen=stats.get('selected_candidate')
    if chosen:
        assert prod['stages']['focus_view_direction_selection']['chosen_candidate']==chosen
        assert stats['state']=='matched' and results[chosen]['hits']>=16
        assert np.allclose(prod['frames'][0]['pose']['target_to_eye_unit'],stats['candidates'][chosen]['pose']['target_to_eye_unit'],rtol=1e-13,atol=1e-13)
    assert total==stats['edge_local_samples']==work['focus_occluder_edge_probe_samples']
    old_n=stats['previous_local_samples']
    prev=prod['stages']['focus_view_direction_selection'].get('rectangular_channel') or {}
    assert old_n==(prev.get('localized_probe') or {}).get('samples_checked',0)
    assert old_n+total<=64 and len(results)<=4 and len(seeds)<=16 and stats['support_checks']<=stats['support_check_limit']
    if work.get('focus_total_probe_samples') is not None:
        assert work['focus_total_probe_samples']==work['focus_view_probe_samples']+old_n+total
    return dict(verified_frame_samples=len(seeds),first_sampled_addresses=len(stats['frame_points']),
                source_components=[dict(name=cap['meshes'][p['object_index']]['name'],state=p['state'],
                        seed=p.get('seed_source_triangle_index'),rows=p.get('source_triangle_indices',[])) for p in comps],
                candidates=results,selected=chosen,state=stats['state'],extra_probes=total,previous_extra_probes=old_n,
                max_total_extra=old_n+total,elapsed_ms=stats['elapsed_ns']/1e6)
