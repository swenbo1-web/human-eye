"""Prove that the retained source triangles have the exact oriented boundary declared by each simplified patch."""
from collections import defaultdict,Counter
from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path
import json,sys
import numpy as np
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1];QUAL=HERE/'qualified'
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
def contour_proof(cap,producer):
    check=checked_probes(cap,producer)
    st=(producer.get('focus_occluder_edge') or {}).get('cross_plane') or {}
    t=st.get('tessellation')
    if t is None:return check
    patches=[];all_rows=set()
    for patch in t['patches']:
        owner=patch['object_index'];mesh=cap['meshes'][owner];axis=patch['projection_drop_axis']
        normal=list(map(F,patch['plane_world_exact']));rhs=F(patch['plane_offset_exact']);assert normal[axis]==1
        def xy(pt):
            xyz=tuple(map(F,pt));assert sum(a*b for a,b in zip(xyz,normal,strict=True))==rhs
            return tuple(v for idx,v in enumerate(xyz) if idx!=axis)
        verts={};chain=defaultdict(Counter);area=F(0);outline_area=F(0)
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
    assert t['angular_faces_before']-len(all_rows)+t['analytic_faces']==t['angular_faces_after']
    check['tessellation']=dict(state=t['state'],patches=patches,inputs=t['angular_faces_before'],after=t['angular_faces_after'],source_rows_tested=t['source_faces_checked'],source_limit=t['source_face_limit'],refusals=t['refusals'],cell_checks=st['cell_checks'])
    return check
def run():
    admission=read(ROOT/'review/ADMISSION.json');frozen=read(QUAL/'BASELINE.json')
    for p,key in [(QUAL/'BASELINE.json','individual_baseline_bindings_sha256'),(QUAL/'holdout_inputs/INDEX.json','input_index_sha256'),(QUAL/'OPTICS.json','independent_optical_proof_sha256')]:
        assert sha(p)==admission[key]
    out={};optics=read(QUAL/'OPTICS.json')
    sys.path.insert(0,str(HERE))
    from qualified_holdout import grid
    from copy import deepcopy
    for label,rec in read(QUAL/'holdout_inputs/INDEX.json').items():
        data=prior.source(label,QUAL);cap=data['capture'];assert sha(QUAL/'holdout_inputs'/(label+'.json'))==rec['sha256']
        truth=read(QUAL/'TRUTH.json')[label];parent=optics[label]['parent'];old=read(CROSS/'qualified/holdout_runs/B'/parent/'PRODUCER.json')
        pose=old['frames'][0]['pose'];want=old['facts']['focus']['object']['object_index']
        owner,source,depth,_=raster(cap,pose);msk=(owner==want)&(source==0)
        entry=out[label]=dict(closed=truth['closed'],oracle_pixels=int(msk.sum()));assert entry['oracle_pixels']==frozen[label]['known_view_pixels']
        if optics[label]['mode']=='window':
            solid=deepcopy(cap);solid['meshes'][-1]['faces']=grid('window',True)['faces']
            fo,fs,fz,_=raster(solid,pose);changed=msk&(fo==len(cap['meshes'])-1)&(fz<depth)
            assert int(changed.sum())==entry['oracle_pixels'] and not np.any((fo==want)&(fs==0))
            entry['same_camera_filled_pixels']=0;entry['same_camera_strictly_nearer_fill_pixels']=int(changed.sum())
        for arm in 'AB':
            folder=QUAL/'holdout_runs'/arm/label
            if arm=='A':assert all(sha(folder/p)==h for p,h in frozen[label]['bindings'].items())
            prod,tx,rx=[read(folder/n) for n in ('PRODUCER.json','REQUEST.json','RESPONSE.json')]
            sc=patch_review.score(data,truth,prod,tx,rx);extra=contour_proof(cap,prod)
            b=entry[arm]=dict(status=sc['status'],pixels=sc['optic']['selected'],first_png=sc['geometry']['first_png'],final_png=sc['optic']['image_sha'],actual_frames=sc['rendered'],surface=sc['full_visibility'],pixel=sc['public']['anchor'],witness=sc['witness'],extra=extra,rx=sha(folder/'RESPONSE.json'))
        assert entry['A']['witness']==entry['B']['witness'] and entry['A']['first_png']==entry['B']['first_png']
        assert entry['A']['pixels']==frozen[label]['pixels']
    prior.write(HERE/'BLIND_RESULT.json',out)
    print([(k,v['A']['pixels'],v['B']['pixels'],v['oracle_pixels']) for k,v in out.items()])
if __name__=='__main__':run()
