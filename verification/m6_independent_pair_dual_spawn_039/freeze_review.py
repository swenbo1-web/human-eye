"""039 source-only final provenance and one bounded second-family recheck."""
import importlib.util
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('_039_review_frozen_tasks',HERE/'freeze_tasks.py')
f=importlib.util.module_from_spec(spec);sys.modules[spec.name]=f;spec.loader.exec_module(f)


def run():
    sources={p.name:f.artifact(p)for p in sorted(HERE.glob('freeze*.py'))}
    screen_plan=f.read(f.OLD/'archive/SCREEN_PLAN.json')
    rechecked={name:f.artifact(f.checked(ref))for name,ref in screen_plan['scenes'].items()}
    screen=f.read(f.OLD/'archive/SCREEN.json')
    assert len(rechecked)==5
    assert not screen['scenes']['assembly28']['all_native_triangles']
    assert max(r['retained_candidates']for r in screen['scenes']['dense_panel14']['focals'])==3
    original=f.read(f.OLD/'slots/Assembly/recovery_01/A/cold/RUN.json')
    spawned=f.read(f.OLD/'slots/Assembly/recovery_01/S1/cold/RUN.json')
    ready=next(e for e in spawned['worker']['events']if e['event']=='ready')
    durations=[r['compute_wall_ns']for r in original['work']]
    assert len(durations)==10
    second=f.save(f.RAW/'SECOND_ASSET_AUDIT.json',{
        'status':'no_eligible_second_asset','decision_unchanged':True,'before_any_full_workload_S2':True,
        'gate':f.artifact(f.RAW/'SECOND_ASSET.json'),
        'bounded_existing_archive_recheck':rechecked,'screen':f.artifact(f.OLD/'archive/SCREEN.json'),
        'Assembly_original_A':f.artifact(f.OLD/'slots/Assembly/recovery_01/A/cold/RUN.json'),
        'Assembly_original_S1':f.artifact(f.OLD/'slots/Assembly/recovery_01/S1/cold/RUN.json'),
        'Assembly_actual_calls':10,'Assembly_A_full_window_ns':original['assembled_business_ns'],
        'Assembly_A_kernel_sum_ns':sum(durations),'Assembly_A_longest_kernel_ns':max(durations),
        'Assembly_optimistic_2kernel_lower_ns':max(sum(durations)/2,max(durations)),
        'Assembly_20percent_target_ns':.8*original['assembled_business_ns'],
        'Assembly_observed_S1_spawn_to_ready_ns':ready['spawn_to_ready_ns'],
        'Assembly_observed_S1_import_ns':ready['handshake']['import_ns'],
        'limit':'historical cost evidence and contract fix this as short negative control, not a hard lower bound for every future implementation; no new timing or replacement',
        'display_precision_correction':'SECOND_ASSET.json prose quoted kernel sum240420200ns; raw authoritative sum is240419600ns, 600ns lower; decision/mapping/tasks unchanged',
        'new_global_requests_or_solver_or_worker_runs':0,'source':sources['freeze_review.py']})
    provenance={}
    for name in('D48','Assembly'):
        b=f.load_bundle(name);cap=f.read(f.checked(b['archive_sources']['capture']))
        a=f.read(f.checked(b['archive_sources']['original_A']))
        provenance[name]={'bundle':f.artifact(f.RAW/(name+'.json')),
            'full_original_directory':cap['coverage'],'focal_id':cap['focal_id'],
            'original_retained_capture_object_order':[m['object_id']for m in cap['capture']['meshes']],
            'actual_original_call_order':[{'ordinal':t['ordinal'],'task_id':t['task_id'],'left_id':t['left_id'],
                'right_id':t['right_id'],'original_cache_key':t['historical_original_cache_key']}for t in b['tasks']],
            'retained_hits_exclusions_unknown_not_converted_to_tasks':True,
            'original_public':a['public'],'original_source_generation':cap['capture']['capture_state'],
            'frozen_merge_order':b['merge_order'],'S2':b['S2'],
            'native_row_observation_limit':'D48 winner and all10Assembly canonical rows have independent source proof; other D48 native rows were not published in038 and remain numerically unclaimed unless separately observed without adding options/work',
            'complete_result_commitment':'all actual038 A retained-payload hashes equal actual038 S1 result hashes; kernel points/direction/work are fixed by each commitment',
            'cache_policy_039':'no product cache read/write; every task is an independently pre-authorized original actual compute call; no product-order equivalence claimed'}
    merge=f.save(f.RAW/'MERGE_PROVENANCE.json',{'status':'pass','cases':provenance,
        'actual_merge_source':sources['freeze_merge.py'],'Blender':0,'kernel_calls':0})
    return f.save(f.RAW/'FREEZE_REVIEW.json',{'schema':'m6-039-freeze-review-v1','status':'pass',
        'initial_input_index':f.artifact(f.RAW/'INPUTS.json'),'second_asset':second,'merge_provenance':merge,
        'sources':sources,'raw_partial_attempt_preserved':f.artifact(f.RAW/'attempt_001/FAILURE.json'),
        'fixed_task_mapping_or_geometry_changes_since_ready':0,
        'performance_or_candidate_timings_or_Blender':0})


if __name__=='__main__':print(json.dumps(run(),ensure_ascii=False))
