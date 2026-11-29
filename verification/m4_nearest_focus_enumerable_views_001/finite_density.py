"""Post-hoc localization of a missed observation with off-screen archived geometry."""
from copy import deepcopy
from fractions import Fraction as F
from hashlib import sha256
import json
from pathlib import Path
import sys
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from enumerable_inputs import prior, DENSE, DENSE_SHA
from finite_evidence import public_evidence

def signed_pixel_separation(pose,cap):
    # The orthographic screen map is affine. An axis gap for all vertices also separates every triangle.
    view=[[F(float(k)) for k in row] for row in pose['view_matrix']]
    proj=[[F(float(k)) for k in row] for row in pose['projection_matrix']]
    T=[[sum(proj[i][k]*view[k][j] for k in range(4)) for j in range(4)] for i in range(4)]
    assert T[3]==[0,0,0,1]
    def bounds(mesh):
        points=[list(map(F,v))+[F(1)] for v in mesh['vertices']]
        return [(min(q),max(q)) for i in range(2) for q in [[sum(a*b for a,b in zip(t,T[i])) for t in points]]]
    target=cap['meshes'][0]
    tri=bounds(dict(vertices=[target['vertices'][i] for i in target['faces'][0]]))
    gaps=[]
    for m in cap['meshes'][-20:]:
        spans=bounds(m)
        gap=max(max(u-hi,lo-v)*F(size-1,2) for ((u,v),(lo,hi),size) in zip(tri,spans,pose['size_px']))
        assert gap>1
        gaps.append(float(gap))
    return gaps

def details(body,product):
    st=product['stages']['focus_view_direction_selection']
    return dict(status=body['status'],selected_pixels=body['facts']['focus']['sample']['selected_surface_pixels'],
                source=body['facts']['focus']['primary_source_triangle_index'],displayed_faces=st['displayed_face_count'],
                chosen=st['chosen_candidate'],geometry_state=st['aperture']['state'],scanned=st['aperture']['scanned_faces'],
                checked_local=product['work'].get('focus_localized_probe_samples',0),rasters=product['work']['raster_completed'])

def result_record(folder,cap):
    tx=prior.read(folder/'REQUEST.json');r=prior.read(folder/'RESPONSE.json')
    assert tx['id']==r['id'] and not r['result'].get('isError')
    b,i=r['result']['content'];b=json.loads(b['text'])
    p=prior.read(folder/'PRODUCER.json')
    return dict(details(b,p),task_pixel=public_evidence(b,i,cap)['anchor'])

def run():
    basic=prior.source('e13',HERE);dense=prior.source('e14',HERE)
    c0,c1=[d['capture'] for d in (basic,dense)]
    assert c1['meshes'][:-20]==c0['meshes'] and dense['arguments']==basic['arguments'] and sha256(DENSE.read_bytes()).hexdigest()==DENSE_SHA
    poses=prior.proposed_poses('q62')
    projected=[min(signed_pixel_separation(p,c1)) for p in poses]
    mc=prior.read(HERE/'CALIBRATED.json')
    assert mc['e13']==mc['e14']
    normal={arm:{k:result_record(HERE/'holdout_runs'/arm/k,d['capture']) for k,d in [('e13',basic),('e14',dense)]} for arm in 'AB'}
    # Diagnostic controls retain all 20 objects and original vertices, changing exactly one off-target face between 4096 and 4097.
    flags={v['host_id']:v['visible_get'] for v in c0['display_snapshot']['objects']}
    start=sum(len(m['faces']) for m in c0['meshes'] if flags[m['object_id']])
    groups=c1['meshes'][-20:]
    total=sum(len(m['faces']) for m in groups);quota=4096-start
    limits=[max(1,min(len(m['faces']),quota*len(m['faces'])//total)) for m in groups]
    while sum(limits)<quota:
        for j,m in enumerate(groups):
            if limits[j]<len(m['faces']):
                limits[j]+=1
                if sum(limits)==quota:break
    assert sum(limits)==quota
    extra=next(j for j,v in enumerate(limits) if len(groups[j]['faces'])>v)
    root=HERE/'density_boundary';root.mkdir(exist_ok=False)
    site=Path(sys.argv[1]).resolve(strict=True);sys.path.insert(0,str(site))
    from human_eye_plugin import observation_focus as installed
    assert Path(installed.__file__).resolve().is_relative_to(site) and installed._FOCUS_APERTURE_FACE_LIMIT==4096
    runner=prior.run.__globals__['prior'].prev.harness(HERE).runner
    ds=[];records={}
    for count in (4096,4097):
        d=deepcopy(dense)
        for j,m in enumerate(d['capture']['meshes'][-20:]):
            m['faces']=m['faces'][:limits[j]+int(count==4097 and j==extra)]
        prior.rebind(d);ds.append(d)
        where=root/str(count);where.mkdir()
        (where/'SOURCE.json').write_bytes(prior.g.canonical(d))
        runner.service_run(d,where)
        records[str(count)]=result_record(where,d['capture'])
        assert records[str(count)]['displayed_faces']==count
    changed=[]
    for i,(x,y) in enumerate(zip(ds[0]['capture']['meshes'],ds[1]['capture']['meshes'])):
        assert x['vertices']==y['vertices'] and x['object_id']==y['object_id']
        if x['faces']!=y['faces']:
            assert x['faces']==y['faces'][:-1]
            changed.append(dict(object=x['name'],additional_source_triangle=len(x['faces']),vertices=y['faces'][-1]))
    assert len(changed)==1
    assert records['4096']['geometry_state']!='geometry_limit' and records['4097']['geometry_state']=='geometry_limit' and records['4097']['scanned']==0
    out=dict(source_asset_sha256=DENSE_SHA,triangle_counts=[start,start+total],source_objects_preserved=20,
             calibrated=mc['e13'],separation_pixels_lower_bound_by_view=projected,scheduled_trials=normal,
             post_hoc_threshold_diagnostic=records,single_changed_face=changed,diagnostic_is_formal=False)
    prior.write(HERE/'DENSITY_DIAGNOSIS.json',out)
    print(start,total,projected,records,flush=True)
if __name__=='__main__':run()
