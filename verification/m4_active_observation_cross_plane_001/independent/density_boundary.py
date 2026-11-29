"""Measure the public two-view result when only the tessellation of one optically irrelevant panel changes."""
from pathlib import Path
from hashlib import sha256
from fractions import Fraction as F
from copy import deepcopy
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from verify_holdout import prior,patch_review,observed,raster
import numpy as np
WHERE=HERE/'density_boundary'
def panel(n):
    m=n//2
    # The same rightmost endpoint and the same dyadic rectangular surface are used in all cases.
    step=1 << ((m-1).bit_length())
    xx=[2.25+i/(2*step) for i in range(m)]+[2.75]
    verts=[[x,y,-1.5] for x in xx for y in (.75,1.)]
    faces=[]
    for j in range(m):
        k=j*2;faces.extend([[k,k+2,k+1],[k+2,k+3,k+1]])
    if n%2:
        a,b,c=faces[0];mid=len(verts);verts.append([(x+y)*.5 for x,y in zip(verts[a],verts[b],strict=True)])
        faces[0]=[a,mid,c];faces.append([mid,b,c])
    area=F(0)
    for face in faces:
        p,q,r=([F(c) for c in verts[j]] for j in face)
        twice=(q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0])
        assert twice>0 and p[2]==q[2]==r[2]==F(-3,2);area+=twice/2
    assert area==F(1,8) and len(faces)==n
    return dict(name='Ancillary plate',object_id='extra_evaluated_117',faces=faces,vertices=verts)
def create():
    src=prior.source('q02w',HERE/'qualified');t=prior.read(HERE/'qualified/TRUTH.json')['q02w'];truth={};index={}
    directory=WHERE/'holdout_inputs';directory.mkdir(parents=True,exist_ok=False)
    for name,n,show in [('coarse',2,True),('boundary512',355,True),('boundary513',356,True),('dense',1024,True),('hidden_dense',1024,False)]:
        case=deepcopy(src);case['id']=name;cap=case['capture'];prior.add_object(cap,panel(n),show);prior.rebind(case)
        records=cap['display_snapshot']['objects'];ids=cap['host_identity']['object_instances']
        assert len(ids)==len(set(ids.values())) and all(row['instance_id']==ids[row['host_id']] for row in records)
        raw=prior.g.canonical(case);(directory/(name+'.json')).write_bytes(raw);index[name]=dict(case=name,sha256=sha256(raw).hexdigest());truth[name]=t
    prior.write(directory/'INDEX.json',index);prior.write(WHERE/'TRUTH.json',truth)
def score():
    truth=prior.read(WHERE/'TRUTH.json')
    ctrl=prior.read(HERE/'qualified/holdout_runs/B/q02w/PRODUCER.json')['frames'][0]['pose']
    base=prior.source('q02w',HERE/'qualified')
    base_own,base_faces,base_depth,_=raster(base['capture'],ctrl)
    out={}
    for name in truth:
        d=prior.source(name,WHERE);dest=WHERE/'holdout_runs/B'/name;args=[prior.read(dest/item) for item in ('PRODUCER.json','REQUEST.json','RESPONSE.json')]
        current=patch_review.score(d,truth[name],*args)
        cap=d['capture'];owner,local,depth,_=raster(cap,ctrl)
        target=current['target'];target_id=next(i for i,m in enumerate(cap['meshes']) if m['name']==target)
        mask=(owner==target_id)&(local==0)
        assert np.array_equal(mask,(base_own==target_id)&(base_faces==0)) and mask.sum()==4095
        assert np.array_equal(depth[mask],base_depth[mask])
        wh=args[0]['focus_occluder_edge'];s=wh.get('cross_plane',{})
        out[name]=dict(remaining_open_control_pixels=int(mask.sum()),reference_depth_equal=True,all_frame_owner_source_depth_equal=all(np.array_equal(x,y) for x,y in ((base_own,owner),(base_faces,local),(base_depth,depth))),
                       selected=current['optic']['selected'],status=current['status'],actual_rasters=current['rendered'],reason=current['reason'],
                       displayed_face_count=s.get('input_faces'),stage=s.get('state'),candidate_probes=s.get('edge_local_samples'),scanned=s.get('faces_scanned'),
                       mask_sha=sha256(np.packbits(mask).tobytes()).hexdigest(),distance=current['witness']['distance_m'])
    prior.write(WHERE/'RESULT.json',out);print([(k,v['displayed_face_count'],v['selected'],v['stage'],v['all_frame_owner_source_depth_equal']) for k,v in out.items()],flush=True)
if __name__=='__main__':
    if sys.argv[1]=='freeze':create()
    elif sys.argv[1]=='score':score()
    else:prior.run(WHERE,'B',HERE.parents[1]/'install/candidate-site')
