"""108: inspect neutral forecasts and compare the structural writer boundary to sealed 107."""
from argparse import ArgumentParser
from pathlib import Path
from collections import Counter
from hashlib import sha256
import json
from ordinary108 import ROOT,ENG,read,pin,ensure,put
import audit105,audit107
from audit107 import channel_count, fingerprint
audit105.ENG=ENG


def stable(x):
    """Replace instance-specific IDs and file paths only; leave dimensions, pixels and actions."""
    if isinstance(x,list):
        return [stable(v) for v in x]
    if not isinstance(x,dict):
        return x
    skip={'pid','snapshot_sha256','session_id','assessment_ref','response_binding','initial_binding',
          'picture_ref','surround_image_binding','path','markdown_link','registered_front','registered_oblique',
          'photo_direction_research'}
    return {k:stable(v) for k,v in x.items() if k not in skip and not k.endswith('_ns')}


def controls(record,gallery):
    req=record['request']
    response=record['value']
    available=response.get('next_requests') or {}
    witness=response.get('assessment_ref')
    verify=gallery['photos']['front']
    ensure(req['picture_ref']==verify['picture_ref'] and req['box']==response['selection']['box']
           and response['selection']['photo_sha256']==verify['sha256'],'Selection is not the supplied front')
    for name,action in available.items():
        ensure(name in ('try_colour','check_strict') and witness and action['op']=='preview_skin_colour'
               and action['assessment_ref']==witness and action['session_id']==req['session_id']
               and action['reference_id']==req['reference_id'] and
               action['protection']==('exact_photo' if name=='check_strict' else 'material_and_improvement'),
               'Unexpected preexisting trial binding')
    ensure(bool(witness)==bool(available) and response['trial_unused'] and response['read_only']
           and not response['writes'],'Original permission was improperly consumed')
    return dict(menu_names=sorted(available),assessment_offered=bool(witness))


def check_measurement(slot,report,body,is_a=False):
    terms=body['footprint']['proposed']
    forecast=body['surround_reference']
    half=forecast.get('uniform_half')
    final=channel_count(slot,report['proof'],forecast['views'],forecast.get('response_binding'),terms,is_a)
    first=final
    if half:
        prior=[{**{k:v for k,v in t.items() if k!='full_delta_rgb'},'delta_rgb':t['full_delta_rgb']} for t in terms]
        old=audit105.measured({**body,'surround_reference':{**forecast,'restriction':half}},slot,initial=True)
        first=channel_count(slot,old,half['initial_views'],half.get('initial_binding'),prior,is_a)
        report['first_pass']=old
    report.update(first_counts_rgb=first,final_counts_rgb=final,kept_channel=half.get('kept_channel') if half else None,
                  proposal_hash=fingerprint(terms),original_step_count=2 if half else 1)
    ensure(len(report['allowlist']['renderer_inputs'])==report['original_step_count'],'Unexpected third rendering')
    if report['eligibility']:
        ensure(not any(sum(z) for z in final.values()) and
               all(view['closer_only'] for view in report['proof']['views'].values()),
               'Original permission does not meet the original channel gate')


def compare_prior(slot,report,cur):
    base=read(ENG/'A_REPLAY.json')
    branch=read(slot/'RESULT.json')['setup']['branch']
    compare_name='b_visibility_001/foreground' if branch=='additional' else report['relative']
    prev=base['cases'].get(branch) or base['controls'].get(compare_name)
    if not prev:
        ensure(branch=='unseen','Missing prior receipt')
        return
    f=prev['forecast']
    ensure(pin(f['path'])==f,'Stale A')
    a=read(f['path'])
    old=a['value']
    same=stable(old)==stable(cur['value'])
    changed=sorted(k for k in set(stable(old))|set(stable(cur['value'])) if
                   stable(old.get(k))!=stable(cur['value'].get(k)))
    report['prior_control']=dict(source=f,same_selection=stable(a['request'])==stable(cur['request']),
      same_parent_semantics=same,changed_sections=changed,
      same_proposed=old['footprint']['proposed']==cur['value']['footprint']['proposed'],
      same_response_images=a['images']==cur['images'],same_credit=bool(old.get('assessment_ref'))==
      bool(cur['value'].get('assessment_ref')),old_forecast=prev['forecast_clock'],
      delta_ns=report['calls']['FORECAST']['transport_ns']-prev['forecast_clock']['transport_ns'])
    # Differences are reported, never patched into live records.
    ensure(report['prior_control']['same_selection'],'Different request or reference')


def readonly(slot):
    source=read(slot/'RESULT.json')
    result=audit105.receipt(slot)
    session=read(slot/'ARMED.json')
    result['source_pins']=pin(slot/'ARMED.json')
    result['operator_script']=source['setup']['driver']
    result['version']=read(source['product']['path'])['product']['identity']['source_sha256']
    result['startup']={k:source.get(k) for k in ('host_ready_ns','client_ready_ns','wall_ns')}
    result['closure_ns']=source['owned_close']['elapsed_ns']
    if result['state']=='driver_failure':
        return result
    service=read(slot/'production/IDENTITY.json')['_meta']['human_eye']
    ensure(result['version']==service['source_sha256']==session['expected_identity']['source_sha256']
          and session['request_budget_s']==110.0 and service['production_mode'],'Ownership mismatch')
    ensure(not list((slot/'delivery').glob('*.blend')) and source.get('native_unchanged'),
           'No live mutation or delivery allowed')
    ensure(set(result['calls'])<={'GALLERY','FORECAST','GALLERY_AFTER_READ'},'Unexpected operation')
    if result['state']!='assessment_returned':
        return result
    cur=read(slot/'FORECAST.json')
    body=cur['value']
    gallery=read(slot/'GALLERY.json')['value']
    final=read(slot/'GALLERY_AFTER_READ.json')['value']
    ensure(gallery['image_binding']==final['image_binding'] and
          gallery['scope']['trial_unused'] and final['scope']['trial_unused'] and
          gallery['photos']==final['photos'] and
          read(slot/'NATIVE_BEFORE.json')['response']==read(slot/'NATIVE_FINAL.json')['response'],
          'Final gallery no longer represents the same untouched asset')
    result['original_actions']=controls(cur,gallery)
    result['credit']=dict(initial=True,after=True,writes=0)
    result['request_sha256']=fingerprint(stable(cur['request']))
    result['readback_summary']=body.get('photo_direction_research')
    research=result['readback_summary']
    if research:
        ensure(research['status'] in ('estimated_read_only','insufficient_sampling','unknown')
               and not research['write_authority'] and not research['trial_consumed']
               and 'next_requests' not in research and 'assessment_ref' not in research,
               'Unexpected authority in read-only diagnostic')
        evidence=research.get('detail')
        if evidence:
            path=Path(evidence['path'])
            ensure(path.name=='direction-audit.json' and path.resolve().is_relative_to(slot/'delivery')
                and pin(path)==source['research_evidence'] and pin(path)['sha256']==evidence['sha256'],
                'Local detail not bound')
    if body.get('surround_reference',{}).get('status')=='measured':
        check_measurement(slot,result,body)
        compare_prior(slot,result,cur)
    return result


def aggregate(rows):
    workers=[w for r in rows for w in r['allowlist']['renderer_inputs']]
    return dict(slots=len(rows),statuses=dict(Counter(r['state'] for r in rows)),
             research_statuses=dict(Counter((r.get('readback_summary') or {}).get('status','missing') for r in rows)),
             renderers=len(workers),full_frames=sum(len(w['full_frames']) for w in workers),
             renderer_wall_ns=sum(w['wall_ns'] for w in workers),
             original_calls=sum(len(r['calls']) for r in rows),
             logical_tx=sum(r.get('request_bytes',0) for r in rows),logical_rx=sum(r.get('response_bytes',0) for r in rows),
             sum_wall_ns=sum(r['wall_ns'] for r in rows),
             sampled_peak_bytes=max((r.get('peak_sampled_group_bytes',0) for r in rows),default=0),
             business_ns=sum(c['transport_ns'] for r in rows for c in r['calls'].values()),
             native_ns=sum(c.get('native_ns') or 0 for r in rows for c in r['calls'].values()))


if __name__=='__main__':
    cli=ArgumentParser()
    cli.add_argument('--output',type=Path,default=ENG/'ORDINARY_108.json')
    cli.add_argument('--allow-cleaned-duplicates',action='store_true')
    args=cli.parse_args()
    ensure(args.output.parent.resolve()==ENG and args.output.suffix=='.json','Unauthorized output root')
    if args.allow_cleaned_duplicates:
        audit107.ENG=ENG
        audit105.pixels=audit107.after_cleanup_pixels
    folders=[p.parent for p in sorted(ENG.glob('*/*/ARMED.json'))]
    unfinished=[p for p in folders if not (p/'RESULT.json').is_file()]
    lost=[ENG/name for name in ('INTERRUPTION_108.json','INTERRUPTION_VISIBILITY_108.json')]
    recovery=[read(q) for q in lost]
    ensure(unfinished==[Path(x['location']) for x in recovery] and all(x['peer_check']['currently_gone'] for x in recovery)
           and all(pin(f['path'])==f for x in recovery for f in x['all_files']),'Unreviewed incomplete run')
    partial_renders=[r for x in recovery for r in x['render_runs']]
    rows=[readonly(p) for p in folders if p not in unfinished]
    summary=dict(rows=rows,totals=aggregate(rows),historical=pin(ENG/'A_REPLAY.json'),
                 retained_duplicates=audit107.RETAINED_DUPLICATES)
    counts=summary['totals']
    summary['unfinished']=[pin(q) for q in lost]
    summary['all_attempts']=dict(
      starts=len(folders),incomplete=len(unfinished),ordinary_closes=len(rows),
      attempts=counts['original_calls']+sum(x['calls_sent'] for x in recovery),
      replies=counts['original_calls']+sum(x['calls_received'] for x in recovery),
      render_attempts=counts['renderers']+len(partial_renders),
      render_results=counts['renderers']+sum(r['result_present'] for r in partial_renders),
      full_frames=counts['full_frames']+sum(len(r['full_frames']) for r in partial_renders),
      business_time_known_ns=counts['business_ns']+sum(x['gallery_transport_ns'] for x in recovery),
      wire_tx_bytes=sum((p/'production/TX.jsonl').stat().st_size for p in folders),
      wire_rx_bytes=sum((p/'production/RX.jsonl').stat().st_size for p in folders),
      complete_wall_ns=counts['sum_wall_ns'],interrupted_wall_ns=None,
      interrupted_file_span_ns=sum(x['lower_bound_wall_ns'] for x in recovery))
    grouped={}
    for r in rows:
        gen=r['generation']
        group='fresh' if gen.startswith('b_unseen') else 'control' if gen.startswith(('b_visibility','b_shared')) else 'known'
        grouped.setdefault(group,[]).append(r)
        print(gen,r['state'],(r.get('readback_summary') or {}).get('status'),
              (r.get('prior_control') or {}).get('changed_sections'))
    summary['by_scope']={k:aggregate(group) for k,group in grouped.items()}
    print(summary['totals'])
    print(put(args.output,summary))
