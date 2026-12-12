"""Build a compact cross-index only after both estimate locks and all external scores exist."""
from pathlib import Path
import json
import argparse
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent/"fixture"))
from context108 import ROOT, VIEW, exact, read, pin

def check(name, binding, truth_free):
    estimate=read(exact(binding["estimate"]))
    summary=read(exact(binding["forecast"]))["value"]
    detail=read(exact(binding["detail"]))
    rays=read(ROOT/"intake"/f"RAYS_{name}.json")
    assert truth_free["source"]==binding["detail"]==rays["physical"]
    assert truth_free["four_integer_maps_equal"]
    valid=summary["photo_direction_research"]["eligible"]
    qualified=all(x["rank"]==x["columns"] for x in detail["inverse"]["sampling"].values()) and (
        detail["inverse"]["sampling"]["joint"]["condition"]<=10)
    path,=(ROOT/'fixture').glob(f"D_{name}_*/DIAGNOSTIC.json")
    evidence=read(path)
    assert evidence["assessment"]==binding["estimate"] and not evidence["delivery"]
    assert valid==estimate["eligible"]==qualified==evidence["eligible"]
    original=evidence['verified_prior']
    if original:
        assert name!='unseen' and all(x['matching_rgb_and_support'] for x in original['regraded'].values())
    else:
        assert name=='unseen'
    diag=evidence['isolated_readback']
    table=evidence["table"]
    summary_stats={}
    for k,u in table.items():
        variant=evidence["variants"][k]
        summary_stats[k]=dict(u,
            proposed_l1=variant['atlas']['total_applied_l1'],
            crossed=variant['atlas']['crossed_target_channels'],
            excesses=variant['atlas']['worsened_previously_exact_channels'],
            left=variant['atlas']['remaining_nonzero'],damaged=variant['atlas']['damaged'],
            boundary={key:{field:row[field] for field in ('before','after','increased','max_l1_growth')}
                      for key,row in variant["gradient"]["partition"].items()})
    verdict=dict(read_only=True,writes_this_cycle=0,trial_credit_consumed=False,estimate_meets_research_gate=False)
    photos={}
    if valid:
        v=table["final"]
        grade=v['after']<min(table[k]['after'] for k in ('center','ordinary')) and v['gradient_after']<=v['gradient_before'] and not v['normal_changed']
        assert grade==evidence['research_relative_success']
        assert diag["coverage_pass"] and not evidence["trial_or_authorization_granted"]
        amounts=estimate["offline_limits"]
        assert amounts==truth_free["evidence_checks"]
        prior_dose=amounts["uniform_original_brush"] and not any(amounts["failures"].values())
        proc=read(exact(diag['worker']))
        assert proc['exit_code']==0 and proc['reaped'] and not proc['terminated']
        archive=read(exact(diag['record']))
        assert archive['geometry_keys_and_other_users_unchanged'] and archive['on_off_on_verified']
        for view in VIEW:
            p=diag['pictures'][view]
            m=p["computed"]
            assert len(m["all_failures"])==m["mixed"]+m["farther_only"]
            assert sum(m["regression_counts_rgb"])==m['worse_channels']
            photos[view]=dict({k:x for k,x in m.items() if k!='all_failures'},regressions=len(m['all_failures']),
                              regions=p['regression_locations'],distances=p['distance_outside_guard_range'])
        verdict.update(estimate_meets_research_gate=grade,atlas_threshold=evidence['passes_texture_only'],
                       prior_dose_permitted=prior_dose,offline_limits=amounts,
                       diagnostic_comparison=evidence['passes_image_only'],strict_box_unchanged=diag['original_strict_unchanged'],
                       full_frame_pass=diag['both_views_improve_every_channel_non_regressing'],
                       outside_changed=diag['front_outside_changed'],cold_s=proc['wall_s'],cost=proc['peaks'])
    else:
        assert diag is None and not table['final']['actually_changed']
        verdict.update(ordinary_path_retained=True,prior_saved=original['regraded']['ordinary']['old_ordinary_delivery'])
    return dict(ordinary_reason=summary["reason"],qualifies=valid,photo=photos,variants=summary_stats,
                metrics=estimate['diagnosis']['sampling'],source=pin(path),verdict=verdict,
                solver_ns=detail['solve_ns'],sampling_ns=detail['sampling_ns'],estimate_ns=estimate['diagnosis']['elapsed_ns'],
                score_s=evidence["grade_s"])

def run(create):
    aggregate=read(ROOT/'engineering/ORDINARY_108.json')
    complete=[r for r in aggregate['rows'] if r['state']=='assessment_returned']
    for r in complete:
        assert r['credit']==dict(initial=True,after=True,writes=0) and not r['readback_summary']['write_authority']
        old=r.get('prior_control')
        if old:
            assert not old["changed_sections"] and all(old[k] for k in ("same_selection","same_parent_semantics","same_proposed","same_response_images","same_credit"))
    sets=[read(ROOT/f"{label}_LOCK.json") for label in ("B","TEST")]
    assert sets[0]["frozen_unix_ns"]<sets[1]["frozen_unix_ns"]
    independent=read(ROOT/"intake/INDEPENDENT_INVERSE.json")
    cases={k:check(k,v,independent[k]) for group in sets for k,v in group['outputs'].items()}
    new=[k for k,v in cases.items() if v["qualifies"]]
    good=[k for k in new if cases[k]["verdict"]["estimate_meets_research_gate"]]
    output=dict(active_observations=len(complete),prior_verified=sum(bool(x.get('prior_control')) for x in complete),
                issued_estimate_permits=0,saved=0,qualifies=new,better_than_both_with_protection=good,
                high_sampling_gate_passed=bool(set(good)==set(new) and 'unseen' in good and len(good)>1),
                sources=[pin(ROOT/p) for p in ('B_LOCK.json','TEST_LOCK.json','engineering/ORDINARY_108.json',
                                               'intake/INDEPENDENT_INVERSE.json')],cases=cases)
    destination=ROOT/'intake'/'RESULTS.json'
    if create:
        with destination.open("x") as f:
            json.dump(output,f,indent=2,allow_nan=False)
    assert read(destination)==output
    print(new,good,pin(destination))

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--create',action='store_true')
    run(cli.parse_args().create)
