"""039 recovery: pure independent receipt gate and fixed serial schedule.

No scientific entry point, workers or subprocesses. Caller owns immutable raw
receipts and executes only next_slot after separate root authorization.
"""
from __future__ import annotations
import argparse,copy,json
from fractions import Fraction as Q
from pathlib import Path

CONTRACT='bc1cc22dadd56912c97ae39f6621f7ca0e98e49d'
CAP_BYTES=512*1024*1024
ARMS=('A','S1','S2')
FORMAL_ORDERS=(('A','S1','S2'),('S1','S2','A'),('S2','A','S1'))
TRACE_STATUS=('pass','fail','unavailable')
CONTROL_STATUS=('pass','fail','not_run')
SCHEMA='m6-039-recovery-slot-v1'

def slot(workload,phase,group,arm):
    return dict(slot_id=f'{workload}/{phase}/{group}/{arm}',workload=workload,phase=phase,group=group,arm=arm)

def plan():
    return dict(schema='m6-039-recovery-plan-v1',contract=CONTRACT,
        initial_screen=[slot('D48','screen',1,a)for a in ARMS],
        conditional_supplement=[slot('D48','supplement',1,a)for a in ('S2','S1','A')],
        formal_groups=[[slot('D48','formal',i+1,a)for a in order]for i,order in enumerate(FORMAL_ORDERS)],
        short_control=[slot('Assembly','short',1,a)for a in ARMS],
        thresholds=dict(screen_pass=[1,5],supplement_lower_inclusive=[3,20],supplement_upper_exclusive=[1,5],
            supplement_mean_minimum=[1,5],formal_S2_A_median_minimum=[1,5],formal_S2_A_faster_groups=3,
            formal_S2_S1_median_strictly_positive=True,maximum_S2_minus_A_simultaneous_working_set_bytes=CAP_BYTES),
        receipt_required_fields=['slot_id','workload','phase','group','arm','T_ns','valid',
            'group_peak_working_set_bytes','group_peak_private_bytes','trace_status',
            'async_physical_distinct_overlap_ns','control_status'],
        trace_status=list(TRACE_STATUS),control_status=list(CONTROL_STATUS),
        valid_semantics='already checked exact outputs/native rows/full work/call count/source binding/original budgets/result deadline/complete timely parent and worker cleanup',
        trace_pass_semantics='actual asynchronous OS scheduling evidence; complete source/PID/nativeTID/task association, comparable clock and no lost events; only S2 additionally requires positive distinct-physical-core overlap',
        short_control_policy='only after effective D48 screening pass and attempted formal stage; allowed after performance/evidence failure, never after safety/contractual failure',
        formal_policy='all three groups finish for valid slots regardless of interim speed; no scientific-value early stop; missing scheduling evidence stops the scene without replacement',
        asset_scope='D48 recovery plus predeclared short Assembly; no qualified second heavy asset is fabricated',
        scientific_calls=0)

def _ratio(x):return dict(numerator=x.numerator,denominator=x.denominator,value=float(x))
def _gain(a,b):return 1-Q(b['T_ns'],a['T_ns'])
def _median(xs):return sorted(xs)[len(xs)//2]
def _integer(x,minimum=0):return type(x)is int and x>=minimum

def _slot_error(value,expected):
    if type(value)is not dict:return 'hard','receipt_not_object'
    for key,want in expected.items():
        if value.get(key)!=want or type(value.get(key))is not type(want):return 'hard','unexpected_or_replacement_slot:'+key
    if type(value.get('valid'))is not bool:return 'hard','valid_not_boolean'
    if not value['valid']:return 'hard','semantic_budget_deadline_or_cleanup_invalid'
    if not _integer(value.get('T_ns'),1):return 'hard','T_ns_not_positive_integer'
    for key in ('group_peak_working_set_bytes','group_peak_private_bytes'):
        if not _integer(value.get(key),0):return 'hard',key+'_invalid'
    if value.get('control_status')not in CONTROL_STATUS:return 'hard','control_status_invalid'
    if value['control_status']!='pass':return 'hard','fault_controls_not_passed'
    if value.get('trace_status')is None:return 'evidence','scheduling_trace_missing'
    if value.get('trace_status')not in TRACE_STATUS:return 'hard','trace_status_invalid'
    if value['trace_status']!='pass':return 'evidence','scheduling_trace_'+value['trace_status']
    if value.get('async_physical_distinct_overlap_ns')is None:return 'evidence','physical_overlap_evidence_missing'
    if not _integer(value.get('async_physical_distinct_overlap_ns'),0):return 'hard','physical_overlap_not_nonnegative_integer'
    if expected['arm']=='S2'and value['async_physical_distinct_overlap_ns']<=0:return 'evidence','no_proven_distinct_physical_core_overlap'
    return None

def _group_result(values):
    by={x['arm']:x for x in values};a,s1,s2=(by[x]for x in ARMS)
    memory=s2['group_peak_working_set_bytes']-a['group_peak_working_set_bytes']
    return dict(arms={k:copy.deepcopy(v)for k,v in by.items()},gain_S2_A=_ratio(_gain(a,s2)),
        gain_S2_S1=_ratio(_gain(s1,s2)),S2_minus_A_peak_working_set_bytes=memory,
        memory_pass=memory<=CAP_BYTES,all_slots_valid=True,
        timing_scope='T_ns through all owned resource cleanup; no phase or worker maxima are summed')

class _Stop(Exception):
    def __init__(self,result):self.result=result

def decide(receipts,*,prerequisites):
    """Recompute gates and next required slot from an append-only raw prefix.

    `prerequisites` requires frozen_inputs, controls_passed, trace_qualified=True
    and second_asset_status='no_eligible_second_asset' or 'eligible_not_run'.
    These supplied booleans refer to independently preserved receipts; this
    function does not turn their declarations into evidence of the facts.
    """
    result=dict(schema='m6-039-recovery-decision-v1',contract=CONTRACT,status='pending',next_slot=None,
        stop_kind=None,screening=dict(status='not_started',groups=[]),formal=dict(status='not_started',groups=[]),
        short_control=dict(status='not_started'),failures=[],unrun=[],observed_slot_ids=[],consumed_receipts=0,
        scientific_calls=0,scope='independent pure receipt analysis; this schedule does not launch or authorize scientific calls')
    if type(receipts)is not list or type(prerequisites)is not dict:
        result.update(status='invalid_input',stop_kind='hard');return result
    result['prerequisites']=copy.deepcopy(prerequisites)
    for name in ('frozen_inputs','controls_passed','trace_qualified'):
        if prerequisites.get(name)is not True:
            result.update(status='not_admitted',stop_kind='prerequisite');result['failures'].append(name+'_not_passed')
    if prerequisites.get('second_asset_status')not in ('no_eligible_second_asset','eligible_not_run'):
        result.update(status='not_admitted',stop_kind='prerequisite');result['failures'].append('second_asset_status_not_frozen')
    if result['status']=='not_admitted':
        if receipts:result['failures'].append('scientific_receipts_exist_without_prerequisites')
        return result
    cursor=0
    def finish(status,*,kind=None,next_slot=None):
        result.update(status=status,stop_kind=kind,next_slot=next_slot,consumed_receipts=cursor)
        if next_slot is None and cursor<len(receipts):
            result.update(status='invalid_extra_or_replacement_receipts',stop_kind='hard')
            result['failures'].append(dict(reason='receipts_after_contractual_stop_or_completed_schedule',indices=list(range(cursor,len(receipts)))))
        raise _Stop(result)
    def group(workload,phase,number,order):
        nonlocal cursor
        values=[]
        for arm in order:
            expected=slot(workload,phase,number,arm)
            if cursor==len(receipts):finish('pending',next_slot=expected)
            value=receipts[cursor];index=cursor;cursor+=1
            if type(value)is dict:result['observed_slot_ids'].append(value.get('slot_id'))
            error=_slot_error(value,expected)
            if error:
                kind,reason=error;result['failures'].append(dict(receipt_index=index,slot=expected,kind=kind,reason=reason))
                result['unrun'].append(dict(workload=workload,phase=phase,group=number,
                    slots=[slot(workload,phase,number,a)['slot_id']for a in order[len(values)+1:]],reason=reason))
                if kind=='hard':finish('contractual_stop',kind='hard')
                return dict(status='evidence_stop',failed_slot=expected,completed_arms=[x['arm']for x in values],reason=reason)
            values.append(value)
        summary=_group_result(values)
        if not summary['memory_pass']:
            result['failures'].append(dict(kind='hard',reason='S2_group_peak_working_set_increase_exceeds_512MiB',workload=workload,phase=phase,group=number))
            finish('contractual_stop',kind='hard')
        summary['status']='pass';return summary
    try:
        first=group('D48','screen',1,ARMS);result['screening']['groups'].append(first)
        if first['status']!='pass':
            result['unrun'].append(dict(workload='D48',phase='formal',reason='effective_screen_not_passed'))
            result['unrun'].append(dict(workload='Assembly',phase='short',reason='effective_D48_screen_not_passed'))
            result['screening']['status']='evidence_failed';finish('D48_screen_failed',kind='evidence')
        g1=Q(first['gain_S2_A']['numerator'],first['gain_S2_A']['denominator'])
        if g1>=Q(1,5):result['screening'].update(status='pass',path='direct',effective_gain=_ratio(g1))
        elif Q(3,20)<=g1<Q(1,5):
            result['screening'].update(status='supplement_required',path='one_supplement_only')
            second=group('D48','supplement',1,('S2','S1','A'));result['screening']['groups'].append(second)
            if second['status']!='pass':
                result['unrun'].append(dict(workload='Assembly',phase='short',reason='effective_D48_screen_not_passed'))
                result['screening']['status']='evidence_failed';finish('D48_screen_failed',kind='evidence')
            g2=Q(second['gain_S2_A']['numerator'],second['gain_S2_A']['denominator']);mean=(g1+g2)/2
            result['screening'].update(supplement_gain=_ratio(g2),arithmetic_mean_gain=_ratio(mean))
            if not(g1>0 and g2>0 and mean>=Q(1,5)):
                result['unrun'].append(dict(workload='Assembly',phase='short',reason='effective_D48_screen_not_passed'))
                result['screening']['status']='performance_failed';finish('D48_screen_failed',kind='performance')
            result['screening'].update(status='pass',effective_gain=_ratio(mean))
        else:
            result['unrun'].append(dict(workload='Assembly',phase='short',reason='effective_D48_screen_not_passed'))
            result['screening'].update(status='performance_failed',effective_gain=_ratio(g1));finish('D48_screen_failed',kind='performance')
        result['formal']['status']='running';evidence_failed=False
        for i,order in enumerate(FORMAL_ORDERS,1):
            current=group('D48','formal',i,order);result['formal']['groups'].append(current)
            if current['status']!='pass':
                result['unrun'].append(dict(workload='D48',phase='formal',groups=list(range(i+1,4)),reason='definitive_scheduling_evidence_failure_no_replacement'))
                result['formal'].update(status='evidence_failed',unrun_formal_groups=list(range(i+1,4)))
                evidence_failed=True;break
        if not evidence_failed:
            gs=[Q(g['gain_S2_A']['numerator'],g['gain_S2_A']['denominator'])for g in result['formal']['groups']]
            ss=[Q(g['gain_S2_S1']['numerator'],g['gain_S2_S1']['denominator'])for g in result['formal']['groups']]
            checks=dict(three_groups_completed=len(gs)==3,S2_faster_than_A_all_three=all(x>0 for x in gs),
                S2_A_median_at_least_20pct=_median(gs)>=Q(1,5),S2_S1_median_strictly_positive=_median(ss)>0)
            result['formal'].update(status='pass'if all(checks.values())else'performance_failed',checks=checks,
                S2_A_gains=[_ratio(x)for x in gs],S2_A_median=_ratio(_median(gs)),S2_S1_gains=[_ratio(x)for x in ss],S2_S1_median=_ratio(_median(ss)),
                interim_speed_values_never_stop_groups=True)
        # Short control is authorized by effective screening, after attempted
        # formal stage; a safety/contractual failure exits before this point.
        short=group('Assembly','short',1,ARMS);result['short_control']=short
        if short['status']!='pass':
            finish('completed_D48_with_short_control_evidence_failure',kind='evidence')
        result['short_control'].update(performance_gating=False,excluded_from_heavy_denominator=True)
        if result['formal']['status']=='pass':
            finish('D48_exploratory_pass_only',kind=None)
        finish('D48_formal_not_passed',kind='evidence'if evidence_failed else'performance')
    except _Stop as stop:
        return stop.result

def main(argv=None):
    p=argparse.ArgumentParser();p.add_argument('--receipts',type=Path);p.add_argument('--prerequisites',type=Path);p.add_argument('--output',type=Path);p.add_argument('--plan',action='store_true')
    args=p.parse_args(argv)
    if args.plan:value=plan()
    else:
        if args.receipts is None or args.prerequisites is None:p.error('receipt analysis requires --receipts and --prerequisites')
        receipts=json.loads(args.receipts.read_bytes());pre=json.loads(args.prerequisites.read_bytes())
        value=decide(receipts,prerequisites=pre)
    if args.output:
        with args.output.open('x',encoding='utf8',newline='\n')as f:json.dump(value,f,indent=2,allow_nan=False);f.write('\n')
    else:print(json.dumps(value,indent=2,allow_nan=False))
if __name__=='__main__':main()
