"""Prove that the retained source triangles have the exact oriented boundary declared by each simplified patch."""
from collections import defaultdict,Counter
from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path
import json,sys
import numpy as np
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
DENSE=ROOT.parent/'M4-ACTIVE-OBSERVATION-DENSE-SCOPE-001'/'review/admin'
sys.path.insert(0,str(DENSE))
from dense_checks import checked_probes,read,sha,raster,prior,patch_review,PREVIOUS as CROSS

def signed_area(polygon):
    return sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(polygon,polygon[1:]+polygon[:1],strict=True))/2
def changes_at_endpoints(chain,vertices,count):
    for a,b in zip(vertices,vertices[1:]+vertices[:1],strict=True):
        dx,dy=b[0]-a[0],b[1]-a[1]
        if not dx and not dy:continue
        if dx:
            slope=dy/dx;line=(0,slope,a[1]-slope*a[0]);a0,b0=a[0],b[0]
        else:
            line=(1,a[0]);a0,b0=a[1],b[1]
        # Constant interval winding changes only at endpoints. Oriented interval signs cancel also for split seams.
        chain[line][a0]+=count;chain[line][b0]-=count
def components(mesh):
    # Independent undirected edge incidence and stack walk on original world vertices.
    vertices=list(map(tuple,mesh['vertices']))
    edge_rows=defaultdict(list)
    row_edges=[]
    for i,face in enumerate(mesh['faces']):
        pts=[vertices[j] for j in face];edges=set()
        for a,b in zip(pts,pts[1:]+pts[:1]):
            if a!=b:edges.add(tuple(sorted((a,b))))
        row_edges.append(edges)
        for e in edges:edge_rows[e].append(i)
    answer={};pending=set(range(len(row_edges)));seen=set()
    while pending:
        seed=pending.pop();stack=[seed];cc={seed}
        while stack:
            for e in row_edges[stack.pop()]-seen:
                seen.add(e)
                nxt=set(edge_rows[e])&pending
                cc.update(nxt);pending.difference_update(nxt);stack.extend(nxt)
        for i in cc:answer[i]=cc
    return answer

def retained_faces(mesh,row):
    retain=set(range(len(mesh['faces'])))
    if row['aabb_plane_index'] is not None:return set()
    for low,high,_ in row['rejected_runs']:
        retain.difference_update(range(low,high))
    assert len(retain)==row['retained_faces']
    return retain

def contour_proof(cap,producer):
    check=checked_probes(cap,producer)
    st=(producer.get('focus_occluder_edge') or {}).get('cross_plane') or {}
    t=st.get('tessellation')
    if t is None:return check
    patches=[];all_rows=set();retired_count=0
    bounds={r['object_index']:r for r in st['geometry_scope']['objects']}
    original=t.get('original_contour_scope')
    if original:
        assert original['faces_indexed']<=original['index_face_limit']==8192
        assert original['edge_visits']==3*original['faces_indexed']
        assert original['exact_rows_reserved']<=t['source_face_limit']==2048
        ccs={}
        for record in original['objects']:
            owner=record['object_index'];mesh=cap['meshes'][owner]
            cc=components(mesh);ccs[owner]=cc
            assert len(mesh['faces'])==record['faces_indexed'] and len(set(map(id,cc.values())))==record['original_component_count']
        for selected in original['selected_components']:
            owner=selected['object_index'];selected_rows=set(selected['source_triangle_indices'])
            cc=ccs[owner][next(iter(selected_rows))];in_chart=cc&retained_faces(cap['meshes'][owner],bounds[owner])
            assert len(in_chart)==selected['retained_faces'] and len(cc)==selected['original_component_faces']
            assert (cc if selected['mode']=='original_component' else in_chart)==selected_rows
        assert sum(r['faces_indexed'] for r in original['objects'])==original['faces_indexed']
    for patch in t['patches']:
        owner=patch['object_index'];mesh=cap['meshes'][owner];axis=patch['projection_drop_axis']
        normal=list(map(F,patch['plane_world_exact']));rhs=F(patch['plane_offset_exact']);assert normal[axis]==1
        def xy(pt):
            xyz=tuple(map(F,pt));assert sum(a*b for a,b in zip(xyz,normal,strict=True))==rhs
            return tuple(v for idx,v in enumerate(xyz) if idx!=axis)
        verts={};chain=defaultdict(Counter);area=F(0);outline_area=F(0)
        retired=set(patch.get('retired_source_triangle_indices',patch['source_triangle_indices']))
        assert retired==set(patch['source_triangle_indices'])&retained_faces(mesh,bounds[owner])
        retired_count+=len(retired)
        for row in patch['source_triangle_indices']:
            assert (owner,row) not in all_rows and 0<=row<len(mesh['faces'])
            all_rows.add((owner,row))
            indices=mesh['faces'][row]
            for i in indices:
                if i not in verts:verts[i]=xy(mesh['vertices'][i])
            tri=[verts[i] for i in indices];a=signed_area(tri)
            assert a
            if a<0:tri.reverse()
            changes_at_endpoints(chain,tri,1);area+=abs(a)
        for loop in patch['contour_loops']:
            points=[xy(v) for v in loop['corners_world_exact']];a=signed_area(points)
            sign=1 if loop['role']=='outer' else -1
            if a*sign<0:points.reverse()
            changes_at_endpoints(chain,points,-1);outline_area+=abs(a)*sign
        assert area==F(patch['covered_projected_area_exact'])==outline_area
        assert all(not any(events.values()) for events in chain.values())
        patches.append(dict(object_index=owner,source_count=len(patch['source_triangle_indices']),exact_area=str(area),zero_oriented_boundary_difference=True,contours=[(v['role'],len(v['corners_world_exact'])) for v in patch['contour_loops']],auxiliary_triangles=patch['analytic_triangle_count']))
    assert sum(p['source_count'] for p in patches)==t['covered_source_faces']==len(all_rows)
    assert sum(p['auxiliary_triangles'] for p in patches)==t['analytic_faces']
    assert retired_count==t.get('retired_source_faces',len(all_rows))
    assert t['angular_faces_before']-retired_count+t['analytic_faces']==t['angular_faces_after']
    check['tessellation']=dict(state=t['state'],patches=patches,inputs=t['angular_faces_before'],after=t['angular_faces_after'],source_rows_tested=t['source_faces_checked'],source_limit=t['source_face_limit'],retired=retired_count,indexed_faces=(original or {}).get('faces_indexed'),refusals=t['refusals'],cell_checks=st['cell_checks'])
    return check
