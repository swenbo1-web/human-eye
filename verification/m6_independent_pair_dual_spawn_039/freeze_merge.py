"""039 common deterministic merge of actual returned facts, with frozen QA.

This module performs the actual exact ordering. freeze_tasks.merge_results is
only a strict comparison/template helper and is not the timed merge path.
"""
import importlib.util
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('_039_merge_frozen_tasks',HERE/'freeze_tasks.py')
frozen=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=frozen
spec.loader.exec_module(frozen)


def merge_results(bundle,rows):
    """Accept actual facts once per frozen invocation; validate and sort them."""
    if isinstance(rows,list):
        assert len(rows)==len({r['task_id']for r in rows}), 'duplicate_call_instance'
        rows={r['task_id']:r['result']for r in rows}
    assert set(rows)==set(bundle['merge_order']), 'missing_or_extra_call_instance'
    tasks={t['task_id']:t for t in bundle['tasks']}
    groups={};facts={};ordered=[]
    for task_id in bundle['merge_order']:
        task,result=tasks[task_id],rows[task_id]
        frozen.validate_result(task,result)
        value=frozen.square(result['_exact_distance_sq'])
        groups.setdefault(value,[]).append(task['right_id'])
        facts[task['right_id']]=(task,result)
        ordered.append({'task_id':task_id,'right_id':task['right_id'],
                        'result_sha256':frozen.sha(frozen.encode(result))})
    exact_groups=[sorted(groups[value])for value in sorted(groups)]
    nearest=exact_groups[0]
    winner_result=facts[nearest[0]][1]
    coverage={'targets_excluding_focal':len(ordered)+len(bundle['merge_expected']['excluded_rows']),
              'distance_valid':len(ordered),'strictly_excluded':len(bundle['merge_expected']['excluded_rows']),
              'unresolved':0}
    evidence=[]
    for oid in nearest:
        task,result=facts[oid]
        evidence.append({'object_id':oid,'name':task['right_name'],
            **{key:result.get(key)for key in ('point_a_world','point_b_world','direction_a_to_b',
                                             'witness_status','direction_status')}})
    expected=bundle['merge_expected']
    assert exact_groups==expected['ordered_object_id_groups']
    assert nearest==expected['nearest_ids'] and coverage==expected['coverage']
    assert str(min(groups))==expected['distance_sq']
    assert winner_result['distance_m']==expected['distance_m']
    return {'status':'complete','frozen_bundle_name':bundle['name'],'invocation_count':len(ordered),
        'merge_order':[r['task_id']for r in ordered],'ordered_result_commitments':ordered,
        'ordered_object_id_groups':exact_groups,'nearest_ids':nearest,
        'distance_sq':str(min(groups)),'distance_m':winner_result['distance_m'],
        'best_known_evidence':evidence,'coverage':coverage,'unresolved':[],
        'source_sha256':bundle['source_sha256'],'offline_independent_pre_authorization':True,
        'product_cache_writes':0}
