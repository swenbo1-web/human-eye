"""Read production receipts, all real PNGs, the effective trial and sampler, and process closure."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
from hashlib import sha256
from ordinary107 import read, ENG, ROOT, pin, ensure, put
from replay107 import A
B='377e361f6f53bdee4d2bacd7945c8c2c16d6537c'
import audit105

# The same file, stdio and four-view validation as 105, but under the new root.
audit105.ENG=ENG
read_exact=audit105.pixels
RETAINED_DUPLICATES={}


def after_cleanup_pixels(row):
    """Look up a byte-identical duplicate within the same ordinary delivery only."""
    path=Path(row['path'])
    if path.exists():
        return read_exact(row)
    ensure(path.is_relative_to(ENG) and '.local_refine_views' in path.parts
           and not path.name.endswith('_full.png'),'Missing a required original')
    d=next(p.parent for p in path.parents if p.name=='.local_refine_views')
    ensure(d.name=='delivery','Unrecognized temporary view root')
    for image in d.rglob('*.png'):
        if image.stat().st_size==row['bytes'] and pin(image)['sha256']==row['sha256']:
            RETAINED_DUPLICATES[str(path)]=pin(image)
            return read_exact({**row,'path':str(image)})
    raise ValueError('A retained byte-identical image is missing: '+str(path))


def fingerprint(value):
    return sha256(json.dumps(value,sort_keys=True,separators=(',',':'),default=str).encode('utf8')).hexdigest()


def channel_count(slot,evidence,views,binding,proposals,is_a):
    gallery=read(slot/'GALLERY.json')['value']
    armed=read(slot/'ARMED.json')['local_refine']
    pick=read(slot/'FORECAST.json')['request']
    registration=armed['skin_appearance']['reference']['registration']
    samples,=[read(p)['frames'] for p in slot.rglob('RENDER_RESULT.json')
              if read(p)['pid']==evidence['renderer']['pid']]
    counts={}
    for direction,outcome in evidence['views'].items():
        view=views[direction]
        counts[direction]=[sum(row['error_change'][k]>0 for row in outcome['regressions']) for k in range(3)]
        if not is_a:
            ensure(view['regression_counts_rgb']==counts[direction] and
                   view['regression_pixels']==len(outcome['regressions']),'Incomplete RGB counts')
            for part,elem in view['png_sha256'].items():
                image=evidence['images'][direction+'_'+part]
                source=samples['front' if direction=='front' else 'target_angle']
                camera=source['source']['camera']
                ensure(elem==image['sha256'] and fingerprint(camera)==view['camera_sha256'] and
                       camera=={**armed['skin_appearance']['photos'][direction]['camera'],'crop':None}
                       ==source['candidate']['camera'],'Not the same image or camera')
            ensure(view['input_sha256']==gallery['photos'][direction]['sha256'],'Source photo mismatch')
    if not is_a:
        payload=[pick['session_id'],armed['input_sha256'],gallery['image_binding'],[pick['picture_ref'],pick['box']],
                 registration['sha256'],proposals,views]
        ensure(binding==fingerprint(payload),'Not bound to these photographs and the session')
    return counts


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
            'fresh':'72fabe45aff11524ba4a997d61cc4bed899790cd58987b158de048a571db8610',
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
    ensure(result['product'] in (A,B),'Unexpected product')
    is_a=result['product']==A
    result['source_sha256']=service['source_sha256']
    result['runner']=reg['setup']['driver']
    ensure(pin(result['runner']['path'])==result['runner'],'Missing ordinary driver')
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
        measured=cur['surround_reference']
        result['retest_refusal']=measured.get('retest_refusal')
        if measured.get('status')!='measured':
            ensure(not reg['eligible'] and reg.get('native_unchanged'),'Approved incomplete forecast')
            result['incomplete']=measured.get('reason')
            return result
        half=measured.get('uniform_half')
        counts=channel_count(slot,result['proof'],measured['views'],measured.get('response_binding'),terms,is_a)
        result['final_counts_rgb']=counts
        original=terms
        first_counts=counts
        if half:
            # Recompute both real original-light renderings without inferring the
            # first result from the chosen amount or any private damage map.
            staged={**cur,'surround_reference':{**measured,'restriction':half}}
            first=audit105.measured(staged,slot,initial=True)
            result['first_pass']=first
            ensure(support['uniform_half_applied'] and
                   any(v['worsened_channels'] for v in first['views'].values()),'Half without an observed regression')
            original=[]
            kept=half.get('kept_channel')
            result['kept_channel']=kept
            for row in terms:
                full=row['full_delta_rgb']
                item=support['components'][row['component']]
                actual=[0 if 'RGB'[k]==kept else int(n/2) for k,n in enumerate(full)]
                ensure(full==item['step_rgb'] and
                       row['delta_rgb']==actual==item['effective_step_rgb'],
                       'Applied dose not reduced toward zero')
                original.append({**{k:v for k,v in row.items() if k!='full_delta_rgb'},'delta_rgb':full})
            first_counts=channel_count(slot,first,half['initial_views'],half.get('initial_binding'),original,is_a)
            if not is_a:
                union=[c for c in range(3) if any(z[c] for z in first_counts.values())]
                initial=support['components'][0]['step_rgb']
                expected=None
                if len(union)==1 and len(support['components'])==1:
                    i=union[0]
                    if abs(initial[i])>=2 and any(abs(v)>=2 and k!=i for k,v in enumerate(initial)):
                        expected='RGB'[i]
                ensure(kept==expected,'Held-channel evidence mismatch')
                if kept:
                    check=half['direction_check']
                    ensure(check['points']==len(terms) and check['seeds']==hops[0] and
                           check['maximum_edge_ratio']<=1 and min(check['minimum_projection_ratio'])>=.25,
                           'Missing or weak sign/direction check')
                    result['direction_check']=check
        else:
            ensure(not support.get('uniform_half_applied') and not any('full_delta_rgb' in row for row in terms),
                   'Undisclosed dose reduction')
        result['first_counts_rgb']=first_counts
        result['first_rgb_hashes']={key:value['rgb_sha256'] for key,value in
                                    (half['initial_views'] if half else measured['views']).items()}
        result['last_rgb_hashes']={key:value['rgb_sha256'] for key,value in measured['views'].items()}
        result['first_step_sha256']=fingerprint(original)
        if branch in ('artec','lee','holdout','new'):
            base=read(ENG/'A_REPLAY.json')['records'][branch]
            initial=[{**{k:v for k,v in row.items() if k!='full_delta_rgb'},'delta_rgb':row['full_delta_rgb']}
                     for row in base['proposed']]
            result['same_first_signal']=base['estimate']==model['correction_sha256']
            result['same_initial_rgb']=all(base['steps']['first'][direction]['rgb_sha256']==v['rgb_sha256']
                 for direction,v in (half['initial_views'] if half else measured['views']).items())
            ensure(original==initial and result['same_initial_rgb'] and result['same_first_signal'],
                   'First step diverged from A')
        if reg['eligible']:
            ensure(all(not v['worsened_channels'] and v['closer_only']>0 and not v['previously_equal_now_different']
                       for v in result['proof']['views'].values()),'Unsafe eligibility')
    elif reg['setup']['variant']!='complete' and result.get('estimate'):
        result['raw_estimated_changes']=result.pop('available')
        result['extent']={k:result['estimate'].get(k) for k in
                          ('unique_centres','unavailable_centres','consistent_centres','tested_envelope')}
        result['extent']['proposed']=len(terms)
    if result['state'] in ('trial_saved_verified','trial_reverted'):
        draft=read(slot/'DRAFT_ORIGINALS.json')
        roles=[('front_before','front_source'),('front_preview','front_candidate'),
               ('target_angle_before','oblique_source'),('target_angle_preview','oblique_candidate')]
        images=result['proof']['images']
        ensure([r['role'] for r in draft['value']['images']]==[a for a,b in roles] and
               [r['sha256'] for r in draft['images']]==[images[b]['sha256'] for a,b in roles],
               'Four received original bytes differ from forecast')
        result['four_received_sha256']={r['role']:r['sha256'] for r in draft['value']['images']}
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
        result['delivery_pins']={role:pin(path) for role,path in result['delivery'].items()}
        ensure(result['delivery_pins']['editable_blend']==reg['delivery'],'Changed file after normal re-read')
        result['cold']=read(slot/'SAVE.json')['value']['verification']
    if reg['setup']['action']=='cached' and result['state']=='trial_reverted':
        second=read(slot/'FORECAST_REPEAT.json')['value']
        donor=read(reg['donor']['path'])
        own=read(slot/'PREVIEW.json')
        ensure(second['reason']==cur['reason'] and second['surround_reference']['cache_hit'] and
               all(second['surround_reference'][k]==cur['surround_reference'][k]
                   for k in ('views','uniform_half','response_binding')) and
               second['footprint']['proposed']==terms and not second.get('writes') and
               second['assessment_ref']!=cur['assessment_ref'] and
               own['request']['assessment_ref']==second['assessment_ref'] and
               donor['request']['session_id']!=own['request']['session_id'],'Unverified cached intervention')
        native=read(slot/'NATIVE_BEFORE.json')['response']
        for k,prior,check in (('EXPIRED_MATERIAL',cur['assessment_ref'],'NATIVE_FINAL'),
                              ('FOREIGN_TICKET',donor['request']['assessment_ref'],'NATIVE_AFTER_FOREIGN')):
            attempt=read(slot/(k+'.json'))
            ensure(attempt['request']['protection']=='material_and_improvement' and
                   attempt['request']['assessment_ref']==prior and attempt['is_error'] and
                   'expired' in attempt['value']['error'] and not attempt['value'].get('host_mutation_started') and
                   native==read(slot/(check+'.json'))['response'],'Unexpected ticket acceptance')
        result.update(repeat_cache_hit=True,trial_still_consumed=reg['trial_still_consumed'],
                      fresh_ticket=own['request']['assessment_ref'],expired=cur['assessment_ref'],
                      foreign=donor['request']['assessment_ref'])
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
    parser.add_argument('--allow-cleaned-duplicates',action='store_true')
    parser.add_argument('--output',type=Path,default=ENG/'ORDINARY_107.json')
    args=parser.parse_args()
    if args.allow_cleaned_duplicates:
        audit105.pixels=after_cleanup_pixels
    ensure(args.output.parent.resolve()==ENG and args.output.suffix=='.json','Not in this run')
    slots=sorted([*ENG.glob('*/*/ARMED.json'),*ENG.glob('full_reference/*/*/ARMED.json')])
    ensure(slots and all(p.with_name('RESULT.json').is_file() for p in slots),'A slot is unfinished')
    report=summary(slots)
    report['preparations']=pin(ENG/'PREPARATION_NOTE.json')
    report['retained_duplicates']=RETAINED_DUPLICATES
    report['locks']=[pin(ROOT/k) for k in ('START.json','B_LOCK.json')]
    ensure([row['sha256'] for row in report['locks']]==[
        'c26378622fb13bd0e010ef8aee28ab16d9a8849a1d604e8929eff4c3b16bbe9c',
        '8e8b12d01de5bada68147ef48495126691e9af45e007d0c3969c0537bfe61831'],
        'Locked launch record changed')
    control=ENG/'b_visibility_001/foreground/FORECAST.json'
    if control.is_file():
        base=ENG/'b_artec_001/texture/FORECAST.json'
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
    new_pair=[row for row in report['rows'] if row['generation'] in ('a_fresh_001','b_fresh_001')]
    if len(new_pair)==2:
        a,b=new_pair
        ensure(a['crosscheck']['physical_input']==b['crosscheck']['physical_input'],'Distinct fresh material')
        if 'first_step_sha256' in a and 'first_step_sha256' in b:
            ensure(a['first_step_sha256']==b['first_step_sha256'] and
                   a['first_rgb_hashes']==b['first_rgb_hashes'] and
                   a['first_counts_rgb']==b['first_counts_rgb'],'Fresh steps differ')
            report['same_fresh_source']=a['crosscheck']['physical_input']
            report['fresh_same_four_png']=a.get('four_received_sha256')==b.get('four_received_sha256') if (
                 'four_received_sha256' in a and 'four_received_sha256' in b) else None
    report['production_rpc_elapsed_ns']=sum(r['phase_ns']['transport_sum'] for r in report['rows'])
    report['render_job_sum_ns']=sum(r['phase_ns']['render_job_sum'] for r in report['rows'])
    report['ordinary_requests_per_slot_max']=max(len(r['calls']) for r in report['rows'])
    report['full_clock_span_rough_ns']=(
        max(r['listener_observed_ns'] for r in report['rows'])-
        min(r['listener_observed_ns']-r['wall_ns'] for r in report['rows']))
    groups={}
    for r in report['rows']:
        key=('known' if r['generation'] in ('b_artec_001','b_lee_001','b_holdout_001','b_new_001') else
             'fresh_A' if r['generation']=='a_fresh_001' else
             'fresh_B' if r['generation']=='b_fresh_001' else 'controls')
        groups.setdefault(key,[]).append(r)
    report['totals']={key:dict(slots=len(rows),requests=sum(len(r['calls']) for r in rows),
                       terminal=dict(Counter(r['state'] for r in rows)),sum_ns=sum(r['wall_ns'] for r in rows),
                       native_sum_ns=sum(r['phase_ns']['native_sum'] for r in rows),
                       sampled_peak_per_slot_bytes=max(r.get('peak_sampled_group_bytes',0) for r in rows))
                     for key,rows in groups.items()}
    for row in report['rows']:
        print(row['relative'],row['state'],row.get('proposed'),len(row['calls']))
    print({k:v for k,v in report.items() if k not in ('rows','additional_visibility','retained_duplicates')})
    print(put(args.output,report))
