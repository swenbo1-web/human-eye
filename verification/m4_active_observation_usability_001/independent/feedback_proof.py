"""Read back each adaptive probe address and depth in its actual evaluated camera. Classify residual open cases."""
from pathlib import Path
from fractions import Fraction
from collections import Counter
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from chain_inputs import prior
from patch_certificate import sample_pose
from edge_certificate import frame_sources
def audit(data,p):
    whole=p.get('focus_occluder_edge')
    if not whole:return None
    cap=data['capture'];facts=p['facts']['focus']
    seeds=frame_sources(cap,p,whole)
    stages={'whole':whole,'patch_fallback':whole.get('patch_fallback',{}),'continuation':whole.get('continuation',{})}
    counts={};sum_probes=0
    for tag,stage in stages.items():
        candidates={}
        for name,c in stage.get('candidates',{}).items():
            if c['samples']:
                stats=sample_pose(cap,facts,c);sum_probes+=stats['probes'];candidates[name]=stats
        counts[tag]=dict(state=stage.get('state'),candidates=candidates)
    assert sum_probes==whole['edge_local_samples'] and sum_probes+whole['previous_local_samples']<=64
    tried=[]
    for a in stages['continuation'].get('attempts',[]):
        old=stages[a['preceding_stage']]['candidates'][a['preceding_candidate']]
        lo,hi=a['sample_range'];before=old['samples'][lo:hi]
        assert len(before)==len(a['samples'])==8 and not old['hits']
        for v,w in zip(before,a['samples'],strict=True):
            assert all(v[k]==w[k] for k in ('row','column','owner_object_index','owner_source_triangle_index','depth_m','target_hit'))
            assert not v['target_hit'] and Fraction(v['depth_m'])<Fraction(w['target_depth_m_exact'])
            assert (a['object_index'],a['source_triangle_index'])==(v['owner_object_index'],v['owner_source_triangle_index'])
        tried.append(dict(name=cap['meshes'][a['object_index']]['name'],row=a['source_triangle_index'],state=a['state'],samples=hi-lo))
    choice=whole.get('selected_candidate');chosen=None
    if choice:
        for st in counts.values():
            if choice in st['candidates']:chosen=st['candidates'][choice]
        assert chosen and chosen['hits']>=16
    return dict(initial_foreground=[(cap['meshes'][i]['name'],j,n) for (i,j),n in Counter(seeds.values()).items() if i is not None],
             stages=counts,attempts=tried,additional_points=sum_probes+whole['previous_local_samples'],
             selected=choice,selected_verified=chosen,root_states=[c['state'] for c in whole['components']],
             patch_component_states=[c['state'] for c in stages['patch_fallback'].get('components',[])])
def main():
    idx=prior.read(HERE/'holdout_inputs/INDEX.json')
    results={}
    for arm in 'AB':
        results[arm]={}
        for k in idx:
            if k[:1] not in ('q','p'):continue
            data=prior.source(k,HERE);prod=prior.read(HERE/'holdout_runs'/arm/k/'PRODUCER.json')
            results[arm][k]=audit(data,prod)
        print(arm,sum(bool(x) for x in results[arm].values()),flush=True)
    prior.write(HERE/'FEEDBACK_PROOF.json',results)
if __name__=='__main__':main()
