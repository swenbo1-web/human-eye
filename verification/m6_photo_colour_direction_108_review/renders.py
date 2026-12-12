"""Compare unmodified current and historical RGBs to the archived read-only rerenders."""
from observe import R, HERE, read, pin, rgb
import json
import numpy as np


def verify(slot,cases,locks):
    d=read(slot)
    key=d['case']
    assert not d['delivery'] and not d['trial_or_authorization_granted']
    assert d['score_lock']==locks['score_sha256'] or d['score_lock']['sha256']==locks['score_sha256']
    assert slot.stat().st_mtime_ns>(locks['TEST_LOCK'] if key=='unseen' else locks['B_LOCK'])
    if key not in cases:
        assert not d['eligible'] and not d['isolated_readback']
        return dict(status='sampling_insufficient')
    study=cases[key]
    for name,row in study.items():
        other=d['table']['first' if name=='first_step' else name]
        for metric,k in [('before_l1','before'),('after_l1','after'),('edge_before','gradient_before'),
                         ('edge_after','gradient_after'),('opposite','opposite_sign_channels'),
                         ('worse_channels','grew'),('correct','exact'),('edge_worse','increase_count'),
                         ('worst_edge_increase','increase_peak'),('normal_changed','normal_changed')]:
            assert row[metric]==other[k],(key,name,metric,row[metric],other[k])
    rec=d['isolated_readback']
    assert rec and rec['role']=='offline_observation_no_save_no_trial'
    assert rec['coverage_pass']
    measured=read(pin(rec['record']))
    assert measured['on_off_on_verified'] and measured['geometry_keys_and_other_users_unchanged']
    assert measured['new_rgb_top_sha256']==d['variants']['final']['atlas']['tested_hash']
    assert measured['old_rgb_top_sha256']==d['variants']['final']['atlas']['current_hash']
    box=d['box']
    result=dict(status='estimate_only', beats_both=bool(d['research_relative_success']),views={})
    for role,p in rec['pictures'].items():
        shots=d['registration'][role]
        orig=rgb(pin(shots['current'])).astype('i2')
        ref=rgb(pin(shots['historical'])).astype('i2')
        v={}
        diff=abs(orig-ref)
        for mode,entry in p['photo'].items():
            off,on=(rgb(pin(entry['originals'][state])).astype('i2') for state in ['off','on'])
            assert off.shape==on.shape==orig.shape==ref.shape==(1440,1440,3)
            changed=np.any(off!=on,axis=2)
            if role=='front':
                changed[box['y1']:box['y2'],box['x1']:box['x2']]=False
                v[mode+'_outside']=int(changed.sum())
                assert v[mode+'_outside']==entry['readback']['outside']['changed']
            if mode!='original':continue
            assert np.array_equal(orig,off)
            after=abs(on-ref)
            worse=after>diff
            bad=worse.any(2)
            stats=dict(before_l1=int(diff.sum()),after_l1=int(after.sum()),worse_channels=int(worse.sum()),
                       regression_counts_rgb=worse.sum((0,1)).tolist(),prior_exact_now_off=int((bad&~diff.any(2)).sum()),
                       max_error_growth_dn=int((after-diff).max(initial=0)),closer_only=int(((after<diff).any(2)&~bad).sum()))
            for k,n in stats.items():
                assert n==entry['readback']['whole'][k],(key,role,k,n)
            v.update(stats,worse_pixels=int(bad.sum()))
        result['views'][role]=v
    return result


if __name__=='__main__':
    locks=read(HERE/'LOCKS.json')
    cases=read(HERE/'COLOUR.json')['cases']
    audits={}
    for f in sorted((R/'fixture').glob('*/DIAGNOSTIC.json')):
        case=read(f)['case']
        assert case not in audits,case
        audits[case]=verify(f,cases,locks)
        print(case,audits[case]['status'],[x['worse_pixels'] for x in audits[case].get('views',{}).values()])
    assert set(audits)=={'artec','new','fresh','lee','holdout','unseen'}
    (HERE/'RENDERS.json').write_text(json.dumps(audits,indent=2)+'\n',encoding='utf8',newline='\n')
