"""Check each independent input, actual installed public response, source, PNG, depth, and finite evidence budgets."""
from pathlib import Path
from hashlib import sha256
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from edge_inputs import prior,SETS,PREV
from edge_optics import add_geometry
from scope_review import examine
from scope_certificates import verify

def score_one(data,truth,product,public,blocks,*,audit_old_probes=True):
    out=examine(data,product,public,blocks,use_rays=False)
    work=product['work']
    out['work']={k:v for k,v in work.items() if ('probe' in k or 'edge' in k or k in ('surface_pair_count','raster_attempts','raster_completed')) and not isinstance(v,(dict,list))}
    out['geometry']=add_geometry(data,truth,product)
    out['proposal_scope']=verify(data['capture'],product) if product.get('focus_proposal_geometry') is not None and not work.get('result_cache_hit') else None
    st=product.get('stages',{}).get('focus_view_direction_selection') or {}
    if audit_old_probes and st:
        from scope_review import audit_rays
        # New policies can consume the same pool in another branch. Only charge the rectangular-channel rows here.
        old=(st.get('rectangular_channel') or {}).get('localized_probe') or {}
        localized=work.get('focus_localized_probe_samples',0);old_n=old.get('samples_checked',0)
        assert 0<=old_n<=localized<=64,(data['id'],old_n,localized)
        old_work=dict(work,focus_localized_probe_samples=old_n)
        old_uniform=64*len(st.get('votes',{}))
        if not any('occluder' in k or 'edge_view' in k for k in st):
            assert old_uniform==work.get('focus_view_probe_samples',0)
        out['verified_existing_probes']=audit_rays(st,dict(old_work,focus_view_probe_samples=old_uniform),data['capture'],out['target'],product['facts']['focus']['primary_source_triangle_index'])
    return out

def score(arm):
    base=HERE/'holdout_runs'/arm;truth=prior.read(HERE/'TRUTH.json')
    result={}
    for k in prior.read(HERE/'holdout_inputs/INDEX.json'):
        d=prior.source(k,HERE);p=base/k;tx,rx=prior.read(p/'REQUEST.json'),prior.read(p/'RESPONSE.json')
        assert tx['params']=={'name':'human_eye_scene_observe','arguments':d['arguments']} and tx['id']==rx['id']
        assert not rx['result'].get('isError'),(k,rx['result'].get('content'))
        blocks=rx['result']['content'];import json
        public=json.loads(blocks[0]['text']);prod=prior.read(p/'PRODUCER.json')
        if any(v in blocks[0]['text'] for v in ('"vertices_world"','"localized_probe"','"excluded_spans"')):
            raise AssertionError((k,'debug geometry leaked to the public result'))
        row=score_one(d,truth[k],prod,public,blocks)
        row.update(bytes=len(blocks[0]['text'].encode('utf8')),clock=prior.read(p/'CLOCK.json'),rx_sha=sha256((p/'RESPONSE.json').read_bytes()).hexdigest())
        print(k,row['status'],row.get('optic',{}).get('selected'),row['geometry'].get('egress',{}).get('exit_planes'),flush=True)
        result[k]=row
    assert len(result)==30
    prior.write(HERE/(arm+'_REVIEW.json'),result)
if __name__=='__main__':score(sys.argv[1])
