"""Genuine original absolute-deadline callbacks in038 serial nearest controls."""
from __future__ import annotations
import argparse,importlib.util,json,sys,threading,time,traceback
from pathlib import Path
from types import SimpleNamespace
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('_038_deadline_helpers',HERE/'admission_controls.py')
h=importlib.util.module_from_spec(spec);sys.modules[spec.name]=h;spec.loader.exec_module(h)
RAW=h.RAW/'deadlines/attempt_001'
def main(output):
    output.mkdir(parents=True,exist_ok=False);bootstrap,proof,identity,p=h.load()
    config=dict(schema_version='1.0',enabled=True,observe_on_prompt=False,project_root=str(h.BASE/'site-packages'),
        state_file=str(output/'STATE.json'),audit_file=str(output/'AUDIT.jsonl'),request_budget_s=.08)
    h.save(output/'CONFIG.json',config);service=p['service'].LiveSpatialService(output/'CONFIG.json',host=SimpleNamespace())
    packet=h.packet(identity);rows=[]
    for target,expected_prefix,expected_cache in (
        ('before_surface_nearest_pair',[],0),('surface_proximity_admission',['P'],0),
        ('surface_proximity_triangle_prepare',['P'],0),('surface_proximity_rank_candidate',['P','Q'],2)):
        stages=[];barriers=[];cache=p['cache'].SpatialSceneCache()
        def check(stage):
            stages.append(stage)
            if stage==target:
                entry=dict(stage=stage,original_remaining_before=service._remaining_request_budget(),monotonic_before=time.monotonic())
                while service._remaining_request_budget()>0:
                    threading.Event().wait(min(.05,service._remaining_request_budget()+.02))
                entry.update(original_remaining_after=service._remaining_request_budget(),monotonic_after=time.monotonic())
                barriers.append(entry)
            service._check_request_budget(stage)
        with service._request_budget()as budget:
            absolute=budget['deadline'];value=h.nearest(p,identity,packet,cache,check);assert budget['deadline']==absolute
        assert len(barriers)==1 and barriers[0]['original_remaining_after']<=0
        assert value['error']['type']=='RequestBudgetError'and value['error']['diagnostic']['budget_stage']==target
        assert h.admitted(value)==expected_prefix and len(cache._measurements)==expected_cache
        row=dict(status='pass',target=target,absolute_deadline=absolute,deadline_renewed=False,clock_patched=False,
            barriers=barriers,stages=stages,execution=value,expected_original_pair_entry_prefix=expected_prefix,
            original_committed_cache_entries=expected_cache,worker_processes=0,
            scope='unchanged original callback raises after its actual absolute deadline; wait barrier only, no replacement error or product patch')
        rows.append(dict(stage=target,receipt=h.save(output/(target+'.json'),row)))
    bootstrap.verify_imported_runtime(proof)
    result=dict(schema='m6-038-genuine-original-deadline-supplement-v1',status='pass',cases=rows,case_count=len(rows),
        source=h.ref(__file__),helper=h.ref(HERE/'admission_controls.py'),source_sha256=identity['source_sha256'],source_count=143,
        clock=dict(implementation=time.get_clock_info('monotonic').implementation,monotonic=time.get_clock_info('monotonic').monotonic,
            adjustable=time.get_clock_info('monotonic').adjustable),
        original_source=h.ref(p['service'].__file__),clock_patch=False,deadline_renewal=False,worker_processes=0,Blender_started=0,
        real_workload_runs=0,timing_claims=False,IPC_receive_acceptance_scope='root separate physical-worker controls, not simulated here')
    print(json.dumps(h.save(output/'RESULT.json',result)))
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,default=RAW);args=parser.parse_args()
    try:main(args.output)
    except BaseException as exc:
        if args.output.exists()and not (args.output/'FAILURE.json').exists():h.save(args.output/'FAILURE.json',dict(type=type(exc).__name__,error=str(exc),traceback=traceback.format_exc(),source=h.ref(__file__)))
        raise
