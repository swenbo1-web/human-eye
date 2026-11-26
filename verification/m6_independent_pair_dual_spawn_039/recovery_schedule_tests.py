"""Pure deterministic synthetic tests for039 receipt scheduling; no workloads."""
from __future__ import annotations
import argparse,copy,hashlib,importlib.util,json,sys,traceback
from pathlib import Path
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('_039_recovery_schedule',HERE/'recovery_schedule.py');m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m)
PRE=dict(frozen_inputs=True,controls_passed=True,trace_qualified=True,second_asset_status='no_eligible_second_asset')
def ref(p):
    p=Path(p).resolve();b=p.read_bytes();return dict(path=str(p),bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
def receipt(slot,**changes):
    value=dict(slot, T_ns={'A':1000000,'S1':900000,'S2':700000}[slot['arm']],valid=True,
        group_peak_working_set_bytes=1000000,group_peak_private_bytes=800000,trace_status='pass',
        async_physical_distinct_overlap_ns=1000 if slot['arm']=='S2'else 0,control_status='pass')
    value.update(changes);return value
def simulate(policy=None,stop=None):
    receipts=[]
    for _ in range(30):
        d=m.decide(receipts,prerequisites=PRE)
        if d['next_slot']is None:return receipts,d
        s=d['next_slot'];change={}if policy is None else policy(s,receipts)
        receipts.append(receipt(s,**change))
        if stop and stop(receipts):return receipts,m.decide(receipts,prerequisites=PRE)
    raise AssertionError('schedule did not terminate')
def run(output):
    output.mkdir(parents=True,exist_ok=False)
    for name in ('recovery_schedule.py','recovery_schedule_tests.py'):
        with (output/name).open('xb')as f:f.write((HERE/name).read_bytes())
    tests=[]
    def check(name,condition,**data):
        assert condition,name;tests.append(dict(name=name,status='pass',**data))
    empty=m.decide([],prerequisites=PRE);check('initial_exact_next_A',empty['next_slot']==m.slot('D48','screen',1,'A'))
    for key in ('frozen_inputs','controls_passed','trace_qualified'):
        bad=dict(PRE,**{key:False});d=m.decide([],prerequisites=bad);check('prerequisite_'+key,d['status']=='not_admitted'and d['next_slot']is None)
    allpass,d=simulate();check('full_exact_15slot_order',len(allpass)==15 and d['status']=='D48_exploratory_pass_only'
        and [x['arm']for x in allpass[3:12]]==['A','S1','S2','S1','S2','A','S2','A','S1']
        and all(x['workload']=='Assembly'for x in allpass[-3:]))
    check('formal_separated_from_screen',d['formal']['S2_A_median']['numerator']==3 and d['formal']['S2_A_median']['denominator']==10)
    # Exact20% admits directly; exact15% admits only one reverse supplement.
    a,d=simulate(lambda s,r:{'T_ns':800000}if s['phase']=='screen'and s['arm']=='S2'else{})
    check('screen_exact_20pct_direct',len(a)==15 and d['screening']['path']=='direct')
    a,d=simulate(lambda s,r:{'T_ns':850000}if s['phase']=='screen'and s['arm']=='S2'else({'T_ns':750000}if s['phase']=='supplement'and s['arm']=='S2'else{}))
    check('screen_exact_15pct_and_mean_exact20',len(a)==18 and d['screening']['status']=='pass'
        and [x['arm']for x in a[3:6]]==['S2','S1','A']and d['screening']['arithmetic_mean_gain']['value']==.2)
    a,d=simulate(lambda s,r:{'T_ns':850001}if s['phase']=='screen'and s['arm']=='S2'else{})
    check('below15_no_supplement_no_assembly',len(a)==3 and d['status']=='D48_screen_failed')
    a,d=simulate(lambda s,r:{'T_ns':850000}if s['phase']=='screen'and s['arm']=='S2'else({'T_ns':750001}if s['phase']=='supplement'and s['arm']=='S2'else{}))
    check('supplement_mean_below20_stops',len(a)==6 and d['screening']['status']=='performance_failed')
    a,d=simulate(lambda s,r:{'T_ns':850000}if s['phase']=='screen'and s['arm']=='S2'else({'T_ns':1000000}if s['phase']=='supplement'and s['arm']=='S2'else{}))
    check('supplement_zero_gain_fails',len(a)==6 and d['screening']['status']=='performance_failed')
    # Valid slow interim values never stop or reorder the three formal groups.
    a,d=simulate(lambda s,r:{'T_ns':1050000}if s['phase']=='formal'and s['group']==1 and s['arm']=='S2'else{})
    check('slow_first_formal_still_finishes_three_groups_and_short',len(a)==15 and d['formal']['status']=='performance_failed'
        and len(d['formal']['groups'])==3 and d['short_control']['status']=='pass')
    a,d=simulate(lambda s,r:{'T_ns':900000 if s['group']==1 else 600000}if s['phase']=='formal'and s['arm']=='S2'else{})
    check('sub20_formal_value_not_itself_failure',len(a)==15 and d['formal']['status']=='pass')
    a,d=simulate(lambda s,r:{'T_ns':700000}if s['phase']=='formal'and s['arm']=='S1'else{})
    check('formal_S2_S1_median_zero_fails',len(a)==15 and d['formal']['status']=='performance_failed')
    # Screening values cannot leak into the formal median.
    a,d=simulate(lambda s,r:{'T_ns':850000}if s['phase']=='formal'and s['arm']=='S2'else{})
    check('formal15_fails_even_screen30',len(a)==15 and d['formal']['S2_A_median']['value']==.15 and d['formal']['status']=='performance_failed')
    # Hard contractual safety stop: no more D48 and no Assembly.
    prefix=allpass[:4];bad=copy.deepcopy(prefix);bad[-1]['valid']=False;d=m.decide(bad,prerequisites=PRE)
    check('invalid_formal_slot_hardstop_no_short',d['status']=='contractual_stop'and d['next_slot']is None)
    for field,value in [('T_ns',True),('T_ns',1.),('control_status','not_run'),('group_peak_working_set_bytes',-1)]:
        bad=copy.deepcopy(allpass[:1]);bad[0][field]=value;d=m.decide(bad,prerequisites=PRE)
        check('strict_schema_'+field+'_'+str(value),d['stop_kind']=='hard'and d['next_slot']is None)
    # Trace absence/evidence failure is definitive; no replacement. Screen
    # failure forbids short; formal failure permits predeclared short only.
    bad=copy.deepcopy(allpass[:3]);bad[-1]['trace_status']='unavailable';d=m.decide(bad,prerequisites=PRE)
    check('screen_trace_missing_stops_no_short',d['status']=='D48_screen_failed'and d['next_slot']is None)
    bad=copy.deepcopy(allpass[:4]);bad[-1].pop('trace_status');d=m.decide(bad,prerequisites=PRE)
    check('formal_missing_trace_goes_only_to_short',d['formal']['status']=='evidence_failed'and d['next_slot']==m.slot('Assembly','short',1,'A'))
    bad=copy.deepcopy(allpass[:6]);bad[-1]['async_physical_distinct_overlap_ns']=0;d=m.decide(bad,prerequisites=PRE)
    check('formal_zero_physical_overlap_no_replacement',d['formal']['status']=='evidence_failed'and d['next_slot']==m.slot('Assembly','short',1,'A'))
    # Cap is exactly512MiB, on same-group simultaneous working set only.
    a,d=simulate(lambda s,r:{'group_peak_working_set_bytes':1000000+m.CAP_BYTES}if s['arm']=='S2'else{})
    check('exact_512MiB_increase_passes',len(a)==15 and d['status']=='D48_exploratory_pass_only')
    a,d=simulate(lambda s,r:{'group_peak_working_set_bytes':1000001+m.CAP_BYTES}if s['arm']=='S2'else{})
    check('512MiB_plus1_hardstop',len(a)==3 and d['status']=='contractual_stop')
    a,d=simulate(lambda s,r:{'group_peak_private_bytes':10**15})
    check('private_memory_reported_not_wrongly_512gated',len(a)==15 and d['status']=='D48_exploratory_pass_only')
    bad=copy.deepcopy(allpass[:2]);bad[1]=copy.deepcopy(bad[0]);d=m.decide(bad,prerequisites=PRE)
    check('duplicate_or_replacement_refused',d['status']=='contractual_stop')
    bad=copy.deepcopy(allpass[:2]);bad[0],bad[1]=bad[1],bad[0];d=m.decide(bad,prerequisites=PRE)
    check('out_of_order_refused',d['stop_kind']=='hard'and d['next_slot']is None
        and any(isinstance(f,dict)and f.get('reason','').startswith('unexpected_or_replacement_slot')for f in d['failures']))
    d=m.decide([*allpass,copy.deepcopy(allpass[-1])],prerequisites=PRE)
    check('extra_after_completion_not_substitution',d['status']=='invalid_extra_or_replacement_receipts')
    # Source schedule must never call apps or construct any execution primitive.
    import ast
    tree=ast.parse((HERE/'recovery_schedule.py').read_bytes());imports={x.name.split('.')[0]for n in ast.walk(tree)if isinstance(n,ast.Import)for x in n.names}
    check('no_application_execution_imports',not imports.intersection({'subprocess','multiprocessing','socket','os','threading'}))
    result=dict(schema='m6-039-recovery-schedule-synthetic-tests-v1',status='pass',tests=tests,test_count=len(tests),
        schedule=ref(HERE/'recovery_schedule.py'),source=ref(__file__),scientific_calls=0,workers=0,Blender_started=0,
        original_contract=m.CONTRACT,plan=m.plan(),allpass_example_receipts=allpass,allpass_decision=m.decide(allpass,prerequisites=PRE))
    p=output/'RESULT.json'
    with p.open('x',encoding='utf8',newline='\n')as f:json.dump(result,f,indent=2,allow_nan=False);f.write('\n')
    print(json.dumps(ref(p)))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,default=Path('D:/HumanEye/runs/M6-039-INDEPENDENT-PAIR-DUAL-SPAWN/recovery/schedule_tests/attempt_003'));args=p.parse_args()
    try:run(args.output)
    except BaseException as exc:
        if args.output.exists()and not(args.output/'FAILURE.json').exists():
            with (args.output/'FAILURE.json').open('x',encoding='utf8')as f:json.dump(dict(status='fail',type=type(exc).__name__,error=str(exc),traceback=traceback.format_exc(),scientific_calls=0),f,indent=2)
        raise
