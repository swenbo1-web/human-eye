"""Check enumerable camera priority without reading future samples or complete images."""


def replay(arm,feedback,local,eligible,front,geometry,spread):
    names=[n for n in local['uniform_poses'] if n in feedback['candidates']]
    if set(names)!=set(feedback['candidates']):
        raise ValueError('eligible_native_camera_list_changed')
    if any(len(eligible[n])!=local['candidates'][n]['eligible_pixel_centres'] or len(eligible[n])<16 for n in names):
        raise ValueError('reported_active_camera_does_not_have_actual_eligible_lattice')
    state={name:{'remaining':set(eligible[name]),'original':spread(eligible[name],64),
                 'visited':set(),'hits':0,'excluded':0,'sampler_available':True,'sample_count':0}
           for name in names}
    report=[]
    total=0
    selected=None

    def snapshot():
        allowance=64-total
        rows=[]
        for name in names:
            item=state[name]
            pending=len(item['remaining'])
            can_sample=(item['sampler_available'] and pending>0 and allowance>0
                        and item['hits']+min(pending,allowance)>=16)
            rows.append({'candidate':name,'pending_centres':pending,'hits':item['hits'],
                         'excluded_centres':item['excluded'],'sampler_available':item['sampler_available'],
                         'feasible':can_sample,'enumerable':can_sample and item['excluded']>0 and pending<=allowance})
        return rows

    def attempt(name,stage,reason):
        nonlocal total, selected
        before=snapshot()
        readiness=next(r for r in before if r['candidate']==name)
        if not readiness['feasible'] or selected is not None:
            return False
        item=state[name]
        a=item['sample_count']
        maximum=min(8,64-total,len(item['remaining']))
        if item['excluded']:
            expected=spread(item['remaining'],maximum)
            semantic='feedback'
        else:
            expected=[rc for rc in item['original'] if rc not in item['visited']][:maximum]
            semantic='scout' if stage=='scout' else 'ordinary_remainder'
        if not expected:
            return False
        if len(report)>=len(feedback['batches']):
            raise ValueError('scheduler_stopped_with_actual_viable_current_view')
        batch=feedback['batches'][len(report)]
        b=a+len(expected)
        record=local['candidates'][name]
        rows=record['samples'][a:b]
        if (batch['candidate']!=name or batch['phase']!=semantic or batch['reserved_samples']!=0
                or batch['sample_range']!=[a,b] or batch['available_before']!=readiness['pending_centres']
                or front.addresses(rows)!=expected):
            raise ValueError('actual_camera_schedule_or_frozen_same_view_address_order_differs')
        expected_trace={'reason':reason,'remaining_samples':64-total,'candidates':before}
        if (arm=='B' and batch.get('allocation')!=expected_trace) or (arm=='A' and 'allocation' in batch):
            raise ValueError('allocation_reason_feasibility_or_remaining_state_not_borne_out_at_dispatch')
        item['remaining'].difference_update(expected)
        item['visited'].update(expected)
        item['sample_count']=b
        already_excluded=set()
        low,high=batch['source_range']
        for row in feedback['candidates'][name]['sources'][low:high]:
            already_excluded.update(geometry.parse_spans(row.get('excluded_spans',[]),record['pose']))
        if not already_excluded<=item['remaining']:
            raise ValueError('new_allocation_state_counts_an_exclusion_outside_its_own_unused_view')
        item['remaining'].difference_update(already_excluded)
        item['excluded']+=len(already_excluded)
        unavailable=[r.get('status')=='unverified' for r in rows]
        if any(unavailable):
            if not all(unavailable) or already_excluded:
                raise ValueError('unknown_sampler_failure_claimed_actual_depth_or_exclusion')
            item['sampler_available']=False
        hits=sum(r.get('target_hit',False) for r in rows)
        item['hits']+=hits
        total+=len(expected)
        if (item['hits']!=batch['candidate_hits'] or hits!=batch['hits_in_batch']
                or len(item['remaining'])!=batch['available_after_update'] or total!=batch['total_samples']):
            raise ValueError('allocation_reads_wrong_camera_total_or_future_observations')
        report.append({'selected_camera':name,'dispatch_phase':stage,'actual_first_depth_samples':len(expected),
                       'true_hits_this_camera':hits,'allocation':expected_trace})
        if item['hits']>=16:
            selected=name
        return True

    for name in names:
        n=2 if len(names)==1 else 1
        reason='single_view' if len(names)==1 else 'scout_order'
        for _ in range(n):
            if not attempt(name,'scout',reason) or selected is not None:
                break
        if selected is not None:
            break
    while selected is None:
        rows=snapshot()
        baseline_order=sorted(rows,key=lambda r:(-r['hits'],-r['excluded_centres'],names.index(r['candidate'])))
        enumerable=[q for q in baseline_order if q['enumerable']] if arm=='B' and len(names)>1 else []
        preferred=enumerable+[q for q in baseline_order if q not in enumerable]
        if not any(attempt(q['candidate'],'ranked','single_view' if len(names)==1 else
                           'enumerable_view' if q in enumerable else 'baseline_rank') for q in preferred):
            break
    if (len(report)!=len(feedback['batches']) or selected!=local['selected_candidate']
            or total!=local['samples_checked'] or total>64):
        raise ValueError('public_selected_camera_or_shared_budget_differs_from_actual_chronology')
    return {'nominal_eligible_camera_order':names,'actual_decisions':report,
            'selected_camera':selected,'all_distinct_candidate_pixel_samples':total,
            'same_angle_total_hits':{n:v['hits'] for n,v in state.items()},
            'final_remaining':snapshot()}
