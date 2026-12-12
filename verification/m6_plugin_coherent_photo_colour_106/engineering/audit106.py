"""Read production receipts, all real PNGs, the effective trial and sampler, and process closure."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
from ordinary106 import read, ENG, pin, ensure, put
import audit105

# The same file, stdio and four-view validation as 105, but under the new root.
audit105.ENG=ENG


def receipt(slot):
    reg=read(slot/'RESULT.json')
    result=audit105.receipt(slot)
    result['phase_ns']={'host_until_ready':reg['host_ready_ns'],
                        'client_until_ready':reg.get('client_ready_ns'),
                        'owner_close':reg['owned_close']['elapsed_ns'],
                        'transport_sum':sum(x['transport_ns'] for x in result['calls'].values()),
                        'native_sum':sum(x.get('native_ns') or 0 for x in result['calls'].values()),
                        'render_job_sum':sum(x['wall_ns'] for x in result['allowlist']['renderer_inputs'])}
    result['listener_observed_ns']=reg['owned_close']['released_port']['observed_ns']
    result['crosscheck']={k:reg.get(k) for k in ('native_unchanged','ordinary_verified','actual_config',
                'original_receipts_match','all_memory','physical_input','source_unchanged')}
    single={'new':'005b9cfd6eabf0d44603b4af0d80ef69969420975c3f32188b5e88c50d2d29c3',
            'additional':'8d735abfa5459985cabff4fd2208452f1374d2c90c8020d674d690f34fec62dc'}
    witness=single.get(reg['setup']['branch'])
    if witness:
        physical=reg['physical_input']
        ensure(pin(physical['path'])==physical and physical['sha256']==witness,'Unsealed managed input')
    if result['state'] in ('production_registration_refused','driver_failure'):
        return result
    service=read(slot/'production/IDENTITY.json')['_meta']['human_eye']
    package=read(reg['product']['path'])
    identity=package['product']['identity']
    ensure(service['production_mode'] and service['source_sha256']==identity['source_sha256']
           and read(slot/'ARMED.json')['expected_identity']['source_sha256']==identity['source_sha256'],
           'Frozen runtime not observed')
    result['source_sha256']=service['source_sha256']
    result['arm']=pin(slot/'ARMED.json')
    if not (slot/'FORECAST.json').is_file():
        return result
    cur=read(slot/'FORECAST.json')['value']
    detailed=cur.get('footprint') or {}
    terms=detailed.get('proposed') or []
    result.update(proposed_uses=sum(len(p['native_faces']) for p in terms),
                  coverage=detailed.get('coverage_complete'),
                  costs={k:detailed[k] for k in ('dense_scan','candidate_cell_face_tests','linear_sampling',
                                                  'visible_whole_footprints','reasons','coherent_support',
                                                  'estimated_changes','estimates_not_applied','unknown_texels')
                         if k in detailed})
    if terms and reg['setup']['variant']!='complete':
        addresses={tuple(p['texel_top_left']) for p in terms}
        changes=Counter(tuple(p['delta_rgb']) for p in terms)
        ensure(len(terms)==len(addresses)==detailed['proposed_texels'] and
               all(len(key)==3 and all(type(c)==int and -255<=c<=255 for c in key) and any(key)
                   for key in changes),'Incorrect or unsigned proposal')
        result['proposed_steps']=[dict(delta_rgb=list(k),count=n) for k,n in sorted(changes.items())]
        by_xy={tuple(v['texel_top_left']):v for v in terms}
        steps={}
        hops=[0,0,0]
        for xy,row in by_xy.items():
            hop=row['hops']
            component=row['component']
            ensure(hop in (0,1,2) and row['native_faces'],'Unobserved reach')
            ensure(steps.setdefault(component,row['delta_rgb'])==row['delta_rgb'],'Mixed step in one component')
            hops[hop]+=1
            if not hop:
                ensure(row['from_top_left'] is None,'Seed linked to another cell')
                continue
            origin=tuple(row['from_top_left'])
            prev=by_xy[origin]
            ensure(sum(abs(p-q) for p,q in zip(origin,xy))==1 and prev['component']==component
                   and prev['hops']==hop-1,'Not a four-connected in-scope path')
        support=detailed['coherent_support']
        ensure(sum(hops)<=support['eligible_envelope']
               and hops[0]<=support['verified_seed_charts']<=support['seed_footprints'],'Unsupported proposal')
        result['path_counts']=hops
        result['unreached_or_ambiguous_in_envelope']=support['eligible_envelope']-sum(hops)
        result['withheld_by_reason']=dict(Counter(row['reason'] for row in detailed['retained']))
        model=cur['photo_estimate']
        # The old schema's estimated_changes counts the tested envelope.
        # Keep its literal value separate from deliverable colour estimates.
        result['raw_estimated_changes']=result.pop('available')
        result['extent']={k:model[k] for k in ('unique_centres','unavailable_centres','consistent_centres','tested_envelope')}
        result['extent'].update(fully_eligible=support['eligible_envelope'],proposed=len(terms),
                                ineligible_in_envelope=model['tested_envelope']-support['eligible_envelope'])
        branch=reg['setup']['branch']
        if branch in ('artec','lee','holdout') and reg['setup']['variant']=='photo':
            previous=next(row['forecast'] for row in read(ENG/'A_REPLAY.json')['records']
                          if row['case'].startswith('b_'+branch+'_'))
            ensure(pin(previous['path'])==previous,'A source changed')
            old=read(previous['path'])['value']['photo_estimate']
            result['same_first_signal']=old['correction_sha256']==model['correction_sha256']
            ensure(result['same_first_signal'],'Initial signal changed')
        measured=cur['surround_reference']
        half=measured.get('uniform_half')
        if half:
            # Recompute both real original-light renderings without inferring the
            # first result from the chosen amount or any private damage map.
            staged={**cur,'surround_reference':{**measured,'restriction':half}}
            first=audit105.measured(staged,slot,initial=True)
            result['first_pass']=first
            ensure(support['uniform_half_applied'] and
                   any(v['worsened_channels'] for v in first['views'].values()),'Half without an observed regression')
            original=[]
            for row in terms:
                full=row['full_delta_rgb']
                item=support['components'][row['component']]
                ensure(full==item['step_rgb'] and
                       row['delta_rgb']==[int(n/2) for n in full]==item['effective_step_rgb'],
                       'Applied dose not reduced toward zero')
                original.append({**{k:v for k,v in row.items() if k!='full_delta_rgb'},'delta_rgb':full})
            if slot.parent.name in ('b_artec_002','b_lee_002','b_holdout_002') and branch!='new':
                evidence=ENG/slot.parent.name.replace('_002','_001')/slot.name/'FORECAST.json'
                first_attempt=read(evidence)['value']
                ensure(original==first_attempt['footprint']['proposed'] and
                       half['initial_views']==first_attempt['surround_reference']['views'],'First attempt not reproduced')
                result['same_first_attempt']=pin(evidence)
        else:
            ensure(not support.get('uniform_half_applied') and not any('full_delta_rgb' in row for row in terms),
                   'Undisclosed dose reduction')
        if reg['eligible']:
            ensure(all(not v['worsened_channels'] and v['closer_only']>0 and not v['previously_equal_now_different']
                       for v in result['proof']['views'].values()),'Unsafe eligibility')
    elif reg['setup']['variant']!='complete' and result.get('estimate'):
        result['raw_estimated_changes']=result.pop('available')
        result['extent']={k:result['estimate'].get(k) for k in
                          ('unique_centres','unavailable_centres','consistent_centres','tested_envelope')}
        result['extent']['proposed']=len(terms)
    if result['state'] in ('trial_saved_verified','trial_reverted'):
        before,active=[json.loads(read(slot/(stage+'.json'))['response']['result']['result'].split('094_NATIVE=')[1])
                       for stage in ('NATIVE_BEFORE','ACTUAL_ACTIVE')]
        target=before['subject']
        ensure(before.keys()==active.keys() and before['meshes'].keys()==active['meshes'].keys()
               and all(v==active[k] for k,v in before.items() if k!='meshes'),'Scene or non-subject changed')
        others=[k for k in before['meshes'] if k!=target]
        ensure(all(before['meshes'][k]==active['meshes'][k] for k in others),'Shared edit propagated to another user')
        old,new=before['meshes'][target],active['meshes'][target]
        fields=sorted(k for k in old if old[k]!=new[k])
        ensure(old.keys()==new.keys() and 'materials' in fields and
               set(fields)<={'material_indices','materials'},'Another geometry or shader layer changed')
        result['live_evidence']=dict(other_users_unchanged=others,subject=target,subject_changed_keys=fields,
                                     captured=pin(slot/'ACTUAL_ACTIVE.json'))
    if result['state']=='trial_saved_verified':
        for role,path in result['delivery'].items():
            ensure(Path(path).is_file() and Path(path).is_relative_to(slot/'delivery'),
                   'A direct link is outside the delivery')
        result['cold']=read(slot/'SAVE.json')['value']['verification']
    if result['state'] in ('external_interpolation_refused','expired_material_declined'):
        choice='EXTERNAL_TRIAL_REFUSED' if result['state']=='external_interpolation_refused' else 'EXPIRED_MATERIAL'
        original=read(slot/'FORECAST.json')['value']['next_requests']['try_colour']
        menu=original.get('arguments',original)
        record=read(slot/(choice+'.json'))
        ensure(reg['tested_policy']=='material_and_improvement' and record['request']['protection']==reg['tested_policy']
               and record['request']['assessment_ref']==menu['assessment_ref']
               and record['request']['op']=='preview_skin_colour' and record['is_error']
               and not record['value'].get('host_mutation_started'),'Unexpected live policy or stale action')
        result['tested_policy']=reg['tested_policy']
        result['assessment_reason']=result['reason']
        result['reason']=record['value']['error']
        if choice=='EXPIRED_MATERIAL':
            second=read(slot/'FORECAST_REPEAT.json')['value']
            ensure(second['reason']==cur['reason'] and second['surround_reference']['cache_hit']
                   and second['surround_reference']['views']==cur['surround_reference']['views']
                   and second['footprint']['proposed']==terms and not second.get('writes')
                   and second['assessment_ref']!=cur['assessment_ref'],'Stale ticket and current ticket mixed')
            result['repeat_cache_hit']=True
    return result


def summary(files):
    rows=[receipt(path.parent) for path in sorted(files)]
    image_receipts=[worker for r in rows for worker in r['allowlist']['renderer_inputs']]
    return dict(rows=rows,source_baseline=pin(ENG/'A_REPLAY.json'),
                count=len(rows),requests=sum(len(r['calls']) for r in rows),
                logical_tx=sum(r.get('request_bytes',0) for r in rows),
                logical_rx=sum(r.get('response_bytes',0) for r in rows),
                concurrent_sum_ns=sum(r['wall_ns'] for r in rows),
                full_frames=sum(len(worker['full_frames']) for worker in image_receipts),
                rendered_by=len(image_receipts))


if __name__=='__main__':
    parser=ArgumentParser()
    parser.add_argument('--output',type=Path,default=ENG/'ORDINARY_106.json')
    args=parser.parse_args()
    ensure(args.output.parent.resolve()==ENG and args.output.suffix=='.json','Not in this run')
    slots=sorted([*ENG.glob('*/*/ARMED.json'),*ENG.glob('full_reference/*/*/ARMED.json')])
    ensure(slots and all(p.with_name('RESULT.json').is_file() for p in slots),'A slot is unfinished')
    report=summary(slots)
    control=ENG/'b_visibility_001/foreground/FORECAST.json'
    if control.is_file():
        base=ENG/'b_artec_002/texture/FORECAST.json'
        before,after=[read(f)['value']['footprint'] for f in (base,control)]
        prior,observed=[{tuple(z['texel_top_left']):z for z in pack['proposed']} for pack in (before,after)]
        lost=[prior[k] for k in sorted(prior.keys()-observed.keys())]
        blocked=[v for v in after['retained'] if v['reason']=='foreground_inside_texel_footprint']
        report['additional_visibility']={
            'unoccluded':pin(base),'foreground':pin(control),'removed':lost,'blocked':blocked,
            'all_removed_in_new_edge':bool(lost) and all(v['hops']>0 for v in lost),
            'all_removed_are_blocked':{tuple(v['texel_top_left']) for v in lost}.issubset(
                                    {tuple(v['texel_top_left']) for v in blocked}),
            'remaining_identical':all(prior.get(k)==row for k,row in observed.items()),
            'original_unchanged':read(control.with_name('RESULT.json')).get('native_unchanged')}
    groups={}
    for r in report['rows']:
        key=('independent_atlas' if r['setting']=='complete' else
             'initial' if r['product'].startswith('6cd2c4b4') else
             'known' if r['generation'] in ('b_artec_002','b_lee_002','b_holdout_002') else
             'new' if r['generation']=='b_new_001' else
             'controls')
        groups.setdefault(key,[]).append(r)
    report['totals']={key:dict(slots=len(rows),requests=sum(len(r['calls']) for r in rows),
                       terminal=dict(Counter(r['state'] for r in rows)),sum_ns=sum(r['wall_ns'] for r in rows),
                       native_sum_ns=sum(r['phase_ns']['native_sum'] for r in rows),
                       sampled_peak_per_slot_bytes=max(r.get('peak_sampled_group_bytes',0) for r in rows))
                     for key,rows in groups.items()}
    for row in report['rows']:
        print(row['relative'],row['state'],row.get('proposed'),len(row['calls']))
    print({k:v for k,v in report.items() if k!='rows'})
    print(put(args.output,report))
