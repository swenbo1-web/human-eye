"""Check the frozen public calls, pixel ownership and signed depth; audit proposed cross-plane rays against all actual displayed triangles."""
from fractions import Fraction as F
from pathlib import Path
from hashlib import sha256
import json, sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
QUAL=HERE/'qualified'
sys.path.insert(0,str(ROOT.parent/'M4-NEAREST-FOCUS-CONNECTED-OCCLUDER-PATCH-001'/'review/admin'))
import patch_review
from patch_inputs import prior
from edge_certificate import frame_sources
from patch_certificate import sample_pose
from scope_optics import raster
def sub(a,b):return tuple(v-w for v,w in zip(a,b,strict=True))
def dot(a,b):return sum(v*w for v,w in zip(a,b,strict=True))
def cross(a,b):return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
def ray_review(cap,anchor,ray):
    display={r['host_id']:r['visible_get'] for r in cap['display_snapshot']['objects']}
    n=0;parallel=0;touches=0;front=[]
    for oi,m in enumerate(cap['meshes']):
        if not display[m['object_id']]:continue
        coords=[tuple(map(F,p)) for p in m['vertices']]
        for i,face in enumerate(m['faces']):
            n+=1;a,b,c=(coords[j] for j in face);e1=sub(b,a);e2=sub(c,a);orig=sub(anchor,a)
            h=cross(ray,e2);det=dot(e1,h)
            if det==0:
                parallel+=1;continue
            q=cross(orig,e1);u,v,t=dot(orig,h)/det,dot(ray,q)/det,dot(e2,q)/det
            if u>=0 and v>=0 and u+v<=1 and t>=0:
                if t==0:touches+=1
                else:front.append((oi,i))
    return dict(tested=n,parallel=parallel,anchor_contacts=touches,strictly_forward_intersections=front)

def observed(cap,prod):
    whole=prod.get('focus_occluder_edge')
    if not whole:return None
    stage=whole.get('cross_plane'); count=0;records={}
    for key,branch in [('initial',whole),('patch',whole.get('patch_fallback',{})),('continuation',whole.get('continuation',{})),('angular',stage or {})]:
        checks={}
        for name,rec in branch.get('candidates',{}).items():
            if rec['samples']:
                checks[name]=sample_pose(cap,prod['facts']['focus'],rec)
                count+=checks[name]['probes']
        records[key]=checks
    assert count==whole['edge_local_samples'] and count+whole['previous_local_samples']<=64
    result=dict(local_used=count+whole['previous_local_samples'],verified_candidate_probes=count,angular=None)
    if not stage:return result
    seeds=frame_sources(cap,prod,whole)
    for e in stage['evidence']['first_frame']:
        s=whole['frame_points'][e['frame_point_index']]
        assert s['state']=='verified_foreground' and (s['owner_object_index'],s['owner_source_triangle_index'])==(e['object_index'],e['source_triangle_index'])
    for lead in stage['evidence']['later_probe']:
        before=next(v for k,v in [('whole',whole),('patch_fallback',whole.get('patch_fallback',{}))] if k==lead['preceding_stage'])
        arr=before['candidates'][lead['preceding_candidate']]['samples']
        a,b=lead['sample_range'];assert b-a==8 and all((s['owner_object_index'],s['owner_source_triangle_index'])==(lead['object_index'],lead['source_triangle_index']) for s in arr[a:b]) and len(arr[a:b])==8
    selected=stage.get('selected_candidate');audit=None
    if selected:
        r=stage['candidates'][selected];assert r['hits']>=16 and records['angular'][selected]['hits']==r['hits']
        pose=r['pose'];assert pose['target_to_eye_unit']==prod['frames'][0]['pose']['target_to_eye_unit']
        anchor=tuple(map(F,stage['anchor_world_exact']))
        audit=ray_review(cap,anchor,tuple(map(F,pose['target_to_eye_unit'])))
        assert not audit['strictly_forward_intersections'] and audit['anchor_contacts']>0
    result['angular']=dict(state=stage['state'],first_frame=len(stage['evidence']['first_frame']),later=len(stage['evidence']['later_probe']),
                           source_faces=stage.get('input_faces'),scanned=stage['faces_scanned'],cell_checks=stage['cell_checks'],open_cells=stage['final_cells'],
                           added_probes=stage['edge_local_samples'],candidates=records['angular'],chosen=selected,chosen_ray=audit)
    return result

def run(arm):
    from collections import Counter
    truth=prior.read(QUAL/'TRUTH.json');idx=prior.read(QUAL/'holdout_inputs/INDEX.json')
    baseline=prior.read(HERE/'BASELINE_RECEIPTS.json'); out={}
    for label,identity in idx.items():
        srcfile=QUAL/'holdout_inputs'/(label+'.json')
        assert sha256(srcfile.read_bytes()).hexdigest()==identity['sha256']
        case=prior.source(label,QUAL);d=QUAL/'holdout_runs'/arm/label
        if arm=='A':
            assert all(sha256((d/p).read_bytes()).hexdigest()==h for p,h in baseline[label].items())
        prod,tx,rx=[prior.read(d/p) for p in ('PRODUCER.json','REQUEST.json','RESPONSE.json')]
        r=patch_review.score(case,truth[label],prod,tx,rx)
        r['probe_check']=observed(case['capture'],prod)
        r['rx_sha256']=sha256((d/'RESPONSE.json').read_bytes()).hexdigest()
        out[label]=r
    assert len(out)==63
    target=QUAL/(arm+'_REVIEW.json');prior.write(target,out)
    patch_review.HERE=QUAL; patch_review.PAIRS=['q%02d'%i for i in range(1,9)]+['u01','u02','u03'];patch_review.paired(arm)
    print(arm,Counter(v['status'] for v in out.values()),[(k,v.get('optic',{}).get('selected')) for k,v in out.items() if k.startswith(('q','u'))],flush=True)
if __name__=='__main__':run(sys.argv[1])
