"""Freeze eight scope controls and verify their optics independently of the tested product's proposed view."""
from pathlib import Path
from hashlib import sha256
from copy import deepcopy
import numpy as np,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
PREVIOUS=ROOT.parent/'M4-ACTIVE-OBSERVATION-CROSS-PLANE-001'
QUAL=PREVIOUS/'review/admin/qualified'
sys.path.insert(0,str(PREVIOUS/'review/admin'))
from density_boundary import panel
from verify_holdout import prior,patch_review,raster
SPECS={
 'v01':('u01w','separate',729,(-.25,.75,-.75)),
 'v02':('u01w','blocker',729,(-.25,.75,-.75)),
 'v03':('u02w','target',843,(-1.0,-1.25,.25)),
 'v04':('q03w','separate',800,(.5,-.25,4.0)),
 'v05':('u03w','blocker',729,(-.25,.75,-.75)),
 'v06':('q08w','separate',900,(.5,-.25,4.0)),
 'v07':('u02w','hidden',843,(-1.0,-1.25,.25)),
 'v08':('u01w','separate',2,(-.25,.75,-.75))}
def create():
    folder=HERE/'holdout_inputs';folder.mkdir(parents=True,exist_ok=False)
    hints={};index={};past_truth=prior.read(QUAL/'TRUTH.json')
    for key,(parent,mode,faces,offset) in SPECS.items():
        case=prior.source(parent,QUAL);case['id']=key;capture=case['capture']
        mesh=panel(faces);mesh['name']='Display '+str(faces+102);mesh['object_id']='aux_current_geometry_881'
        mesh['vertices']=[[v+shift for v,shift in zip(point,offset,strict=True)] for point in mesh['vertices']]
        if mode in ('separate','hidden'):
            prior.add_object(capture,mesh,mode!='hidden')
            # Assign a fresh native instance identifier even when imported scene IDs are sparse.
            ids=capture['host_identity']['object_instances'];used={v for k,v in ids.items() if k!=mesh['object_id']}
            instance=next(str(i) for i in range(1,len(ids)+8) if str(i) not in used)
            ids[mesh['object_id']]=instance;capture['display_snapshot']['objects'][-1]['instance_id']=instance
        else:
            producer=prior.read(QUAL/'holdout_runs/B'/parent/'PRODUCER.json')
            if mode=='target':
                owner=producer['facts']['focus']['object']['object_index']
            else:
                owner=producer['focus_occluder_edge']['frame_points'][0]['owner_object_index']
            host=capture['meshes'][owner];vstart=len(host['vertices'])
            host['vertices'].extend(mesh['vertices']);host['faces'].extend([[v+vstart for v in face] for face in mesh['faces']])
        prior.rebind(case)
        ids=capture['host_identity']['object_instances'];assert len(ids)==len(set(ids.values()))
        assert all(ids[r['host_id']]==r['instance_id'] for r in capture['display_snapshot']['objects'])
        raw=prior.g.canonical(case);(folder/(key+'.json')).write_bytes(raw);index[key]=dict(case=key,sha256=sha256(raw).hexdigest())
        hints[key]=past_truth[parent]
    prior.write(folder/'INDEX.json',index);prior.write(HERE/'TRUTH.json',hints)
    print(len(index),sha256((folder/'INDEX.json').read_bytes()).hexdigest(),flush=True)
def check():
    out={};hints=prior.read(HERE/'TRUTH.json');a=prior.read(QUAL/'B_REVIEW.json')
    for k,(parent,mode,faces,offset) in SPECS.items():
        data=prior.source(k,HERE);cap=data['capture'];original=prior.source(parent,QUAL)['capture']
        parentprod=prior.read(QUAL/'holdout_runs/B'/parent/'PRODUCER.json');pose=parentprod['frames'][0]['pose']
        own,src,depth,_=raster(cap,pose);prev_o,prev_s,prev_z,_=raster(original,pose)
        wanted=parentprod['facts']['focus']['object']['object_index'];msk=(own==wanted)&(src==0)
        assert np.array_equal(msk,(prev_o==wanted)&(prev_s==0)) and np.array_equal(depth[msk],prev_z[msk])
        selected=int(msk.sum());assert selected==a[parent]['optic']['selected']
        dest=HERE/'holdout_runs/A'/k;prod,tx,rx=[prior.read(dest/p) for p in ('PRODUCER.json','REQUEST.json','RESPONSE.json')]
        check=patch_review.score(data,hints[k],prod,tx,rx)
        assert check['witness']['source_pair']==a[parent]['witness']['source_pair'] and check['witness']['distance_m']==a[parent]['witness']['distance_m']
        stage=(prod.get('focus_occluder_edge') or {}).get('cross_plane',{})
        out[k]=dict(previous=parent,role=mode,added_triangles=faces,reprojected_source_pixels=selected,
                    equal_target_mask_depth=True,whole_frame_equal=all(np.array_equal(left,right) for left,right in [(own,prev_o),(src,prev_s),(depth,prev_z)]),
                    independently_closed=hints[k]['closed'],candidate_stage=stage.get('state'),input_faces=stage.get('input_faces'),
                    actual_status=check['status'],actual_pixels=check['optic']['selected'],rx_sha256=sha256((dest/'RESPONSE.json').read_bytes()).hexdigest())
    prior.write(HERE/'OPTICAL_BASELINE.json',out);print([(k,v['reprojected_source_pixels'],v['actual_pixels'],v['candidate_stage']) for k,v in out.items()],flush=True)
if __name__=='__main__':
    if sys.argv[1]=='freeze':create()
    elif sys.argv[1]=='check':check()
    else:prior.run(HERE,sys.argv[1],Path(sys.argv[2]))
