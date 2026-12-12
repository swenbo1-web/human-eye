"""Retrospective choice from full-step photo violations. The choice reads no candidate ranking or clean atlas."""
from hashlib import sha256
from pathlib import Path
import json
import sys
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'m6_coherent_photo_colour_106_review'))
from effects import KEYS, ROOT, source, checked, rgb, sha, score_texture, truth, read
from rays import data, project


def public_decision(key):
    receipt,stages=source(key)
    fp=receipt['footprint']
    group,=fp['coherent_support']['components']
    files=receipt['surround_reference']['originals_delivery']['files']
    criteria=stages[0][-1]
    count=np.zeros(3,dtype=np.int64)
    for role in ('front','oblique'):
        # Read each full forecast that generated the original two-view rejection.
        f=ROOT/'fixture'/('F_'+key+'_001')/'OUTPUT'
        prior=rgb(checked(next(s for s in files if s['role']==role+'_registered_reference')))
        first=rgb(f/('off_'+role+'.png'))
        last=rgb(f/('on_'+role+'.png'))
        hashes=criteria[role]['rgb_sha256']
        assert [sha(i) for i in (first,last,prior)]==[hashes[s] for s in ('source','candidate','registered_reference')]
        count+=(np.abs(last.astype('i2')-prior)>np.abs(first.astype('i2')-prior)).sum((0,1))
    assert count.any()
    full=np.asarray(group['step_rgb'],int)
    half=np.trunc(full/2).astype(int)
    assert half.tolist()==group['effective_step_rgb']
    only=np.flatnonzero(count)
    active=bool(len(only)==1 and half[only[0]] and np.count_nonzero(half)>1)
    choice=half.copy()
    signal=None
    if active:
        choice[only]=0
        signal=project(data(key),choice)
        assert not any(signal[k] for k in ('below_quarter','sign_conflicts','edge_failures','outside_gamut'))
    return dict(full_step=full.tolist(),full_worse_channels=count.tolist(),reference_half=half.tolist(),
                suppress_one_channel=active,choice=choice.tolist(),new_signal_check=signal)


def audit(key,decision):
    _,stages=source(key)
    full,half=[rgb(q[2]) for q in stages]
    current,original=truth(key)
    at=np.any(current!=half,axis=2)
    choice=np.array(decision['choice'])
    assert np.array_equal(np.any(current!=full,axis=2),at)
    assert np.all(full[at].astype('i2')-current[at]==decision['full_step'])
    assert np.all(half[at].astype('i2')-current[at]==decision['reference_half'])
    scoring=half.copy()
    scoring[at]=current[at].astype('i2')+choice
    assert np.all(scoring[at].astype('i2')-current[at]==choice)
    final=score_texture(current,scoring,original)
    a,g=final['atlas'],final['neighbours']
    final['passes_texture_totals']=bool(10*a['after_l1']<=9*a['before_l1'] and g['after']<=g['before']
                                        and not a['normal_changed'] and not a['worse_channels'])
    if key=='artec':
        # Already validated by the 106 cold read. No additional Blender render.
        assert sha(scoring)==read(HERE.parent/'m6_coherent_photo_colour_106_review/COLD.json')['correction_rgb_sha256']
        final.update(reused_106=True,zero_worse_original_light=True)
        return final
    trace=read(HERE/(key.upper()+'_CHANNEL.json'))
    assert trace['temporary_directory_removed'] and trace['inputs_unchanged'] and trace['process_exited']
    assert all(trace['sha256'][name]==sha256(path.read_bytes()).hexdigest() for name,tag,path,v in stages)
    shots=trace['results']
    for ix,(name,tag,path,v) in enumerate(stages):
        probe=shots[trace['controls'][2-ix]]
        for role in ('front','oblique'):
            assert probe['by_view'][role]['hash']==v[role]['rgb_sha256']['candidate']
            assert shots['000']['by_view'][role]['hash']==v[role]['rgb_sha256']['source']
    code=''.join('1' if i else '0' for i in choice)
    receipt=shots[code]
    assert receipt['step']==choice.tolist()
    hits=[m for m,p in shots.items() if p['two_views_pass']]
    final.update(reused_106=False,selected_mask=code,views=receipt['by_view'],
                 zero_worse_original_light=receipt['two_views_pass'],tested_nonzero=len(shots)-1,
                 all_passing_photo_masks=hits,wall_seconds=trace['wall_s'],removed_bytes=trace['temp_bytes'],
                 removed_files=trace['temp_files'],frames=len(trace['native']['frames']))
    return final


if __name__=='__main__':
    choices={k:public_decision(k) for k in KEYS}
    report={'retrospective_not_blind':True,'choices':choices,'scores':{k:audit(k,d) for k,d in choices.items()}}
    for k,t in report['scores'].items():
        print(k,choices[k]['choice'],t['zero_worse_original_light'],t['atlas'],t['neighbours'])
    (HERE/'POLICY.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8',newline='\n')
