"""Apply the frozen grader to original native ordinal order without rewriting evidence."""

import argparse
from copy import deepcopy
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path


BASELINE = '37a5fef232b8f1b0d0ea3ca0ce01e8bd8c38104058e97ed8f50a486df1bc7730'
FAILED_A = '0e9f1610a8460227c3c5f6a8a14e93d65226578c7fd344678fcf3fddb2aaf5a7'
FROZEN_GRADE = 'b7be5200e182989ef77b6c254996f891b3d92eacd466990809566c179737f944'
HOST = '395a8982905cd2220a754369b5e15e5d9cb4f4ff8d56b3ec7ef0449765ff1cc3'

source = Path(__file__).with_name('grade.py')
if sha256(source.read_bytes()).hexdigest() != FROZEN_GRADE:
    raise ValueError('frozen_grade_source_changed')
spec = spec_from_file_location('frozen_task_geometry_score',source)
score = module_from_spec(spec)
spec.loader.exec_module(score)


def object_id(name):
    identity = json.dumps(['',name],sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode('utf8')
    return 'blender:'+sha256(identity).hexdigest()


def unique_names(items):
    by_name = {r['name']:r for r in items}
    score.require(len(items)==len(by_name) and all(type(name) is str and bool(name) for name in by_name),
                  'native_ordinal_object_names_not_unique')
    return by_name


def authored_view(capture, reopened, offline, label):
    actual = capture['meshes']
    authored = unique_names(reopened['objects'])
    software = unique_names(offline['meshes'])
    actual_names = unique_names(actual)
    score.require(set(authored)==set(software)==set(actual_names), 'native_ordinal_missing_or_extra_object/'+label)
    ids = [row['object_id'] for row in actual]
    score.require(ids==sorted({object_id(name) for name in actual_names})
                  and all(row['object_id']==object_id(row['name']) for row in actual),
                  'native_ordinal_not_actual_stock_sorted_local_identity/'+label)
    listed = capture['display_snapshot']['objects']
    score.require({row['host_id'] for row in listed}==set(ids) and len(listed)==len(ids)
                  and set(capture['host_identity']['object_instances'])==set(ids),
                  'native_ordinal_display_or_instance_inventory_does_not_contain_same_current_ids/'+label)
    display=score.thin.side_map(capture)
    earlier=score.thin.side_map(offline)
    projected=[]
    for row in actual:
        name=row['name']
        native,original=authored[name],software[name]
        evaluated=native['evaluated']
        score.require(evaluated['vertices_world']==row['vertices']==original['vertices']
                      and evaluated['triangles']==row['faces']==original['faces']
                      and display[row['object_id']]==native['visible']==earlier[original['object_id']],
                      'native_ordinal_same_name_changed_ordered_geometry_source_or_display/'+label+'/'+name)
        projected.append(native)
    indices=[{'object_index':i,'object_name':m['name'],'object_id':m['object_id'],
              'source_faces':len(m['faces'])} for i,m in enumerate(actual)]
    return {**reopened,'objects':projected},indices


def bound_inputs(root):
    before=root/'preflight'
    baseline=score.pin(before/'FROZEN_BASELINE.json')
    old_result=score.pin(before/'A_BASELINE_AUDIT.json')
    actual=score.read(old_result['path'])
    score.require(baseline['sha256']==BASELINE and old_result['sha256']==FAILED_A
                  and actual=={'passed':False,'phase':'A',
                              'error':'ValueError: frozen_reopened_scene_meshes_or_original_order_changed/e14'},
                  'frozen_native_a_order_failure_or_attribution_changed')
    gate=score.read(baseline['path'])
    software=score.pin(before/score.CAL/'CAPTURE.json')
    qualified=score.read(gate['candidate_qualification']['path'])
    score.require(qualified['passed'] and all(r['captured_fixture_scope']['sha256']==software['sha256']
                                               for r in qualified['arms'].values()),
                  'frozen_current_software_ancestry_not_exact_both_arms')
    hosts={}
    for arm,key in (('A','baseline_installation'),('B','candidate_installation')):
        receipt=gate[key]
        score.require(receipt==score.pin(receipt['path']),'actual_installed_host_receipt_drift/'+arm)
        record=score.read(receipt['path'])
        relative='human_eye_plugin/blender_host.py'
        entries=[r for r in record['source_manifest'] if r['path']==relative]
        module=score.pin(Path(record['installation']['path'])/relative)
        score.require(len(entries)==1 and entries[0]['sha256']==module['sha256']==HOST,
                      'native_sort_identity_source_must_match_installed_host_both_arms/'+arm)
        hosts[arm]=module
    return baseline,old_result,software,hosts


def recover(root,phase,output):
    score.bind(root)
    baseline,rejected,software,host=bound_inputs(root)
    before=root/'preflight'
    qualification_file=before/'NATIVE_ORDINAL_QUALIFICATION.json'
    adapter=score.pin(__file__)
    ancestry=score.read(software['path'])['scenarios']
    _,truth,_,native,archive=score.inputs(root)
    raw_a=root/'slots/A'
    verified={}
    sealed_a={}
    for label in score.PRIMARY:
        a_file=score.pin(raw_a/'scenarios'/label/'before.json')
        after=score.pin(raw_a/'scenarios'/label/'after.json')
        unmodified=score.read(a_file['path'])
        end=score.read(after['path'])
        _,rows=authored_view(unmodified,native['scenarios'][label],ancestry[label],label)
        score.require(authored_view(end,native['scenarios'][label],ancestry[label],label)[1]==rows,
                      'true_stock_native_object_order_changed_inside_one_scope/'+label)
        sealed_a[label]={'original_before':a_file,'original_after':after,'actual_ordered_sources':rows}
        if phase=='AB':
            native_b=score.read(root/'slots/B/scenarios'/label/'before.json')
            score.require(authored_view(native_b,native['scenarios'][label],ancestry[label],label)[1]==rows,
                          'B_actual_sorted_object_id_order_or_source_cannot_compare_original_arrays/'+label)

    original_live=score.live_source
    original_ancestry=score.published_source_rows

    def ancestor_proof(capture,label,case,actual_archive,display):
        authored=ancestry[label]
        result=original_ancestry(authored,label,case,actual_archive,score.thin.side_map(authored))
        names=unique_names(capture['meshes'])
        actual_pos={name:i for i,name in enumerate(names)}
        for row in result['independent_current_source_changes']:
            name=authored['meshes'][row['object_index']]['name']
            row['object_index']=actual_pos[name]
        return result

    def native_proof(capture,reopened,truth,archive,label):
        matched,rows=authored_view(capture,reopened,ancestry[label],label)
        verified[label]=rows
        return original_live(capture,matched,truth,archive,label)

    if phase=='AB':
        q=score.pin(qualification_file)
        proof=score.read(q['path'])
        gate=score.read(before/'FROZEN_CANDIDATE.json')
        score.require(proof['passed'] and proof['adapter']==adapter and proof['original_baseline']==baseline
                      and proof['original_rejected_a']==rejected and proof['reopened_offline_capture']==software
                      and proof['installed_host']==host and proof['verified_actual_a_captures']==sealed_a
                      and all(r in gate['inputs'] for r in (q,adapter,rejected,software))
                      and gate['baseline_audit']==proof['derived_a_grade'],
                      'actual_b_freeze_must_bind_original_failure_pinned_derivation_and_capture_gate')

    score.published_source_rows=ancestor_proof
    score.older.live_source=native_proof
    try:
        result=score.formal(root,phase)
        score.require(verified=={k:v['actual_ordered_sources'] for k,v in sealed_a.items()},
                      'frozen_case_frame_rubric_did_not_consume_every_actual_native_ordered_scope')
    finally:
        score.published_source_rows=original_ancestry
        score.older.live_source=original_live

    result['native_order_projection']={'adapter':adapter,'original_baseline':baseline,'original_rejected_a':rejected,
        'installed_host':host,'reopened_offline_capture':software,'actual_ordered_source_ids':verified}
    if phase=='AB':
        result['native_order_projection']['prequalified_binding']=q
    if phase=='A':
        tests=reject_false_associations(root,ancestry,native)
        # Prospectively exercise the original native cross-arm comparison on
        # one exact live arm. B retains its independent software qualification.
        with_same_native_arm=score.compare(result,result)
        score.require(len(with_same_native_arm)==len(score.PRIMARY),'prospective_same_stable_ordinal_B_case_comparison_incomplete')
    publication=score.emit(output,result)
    if phase=='A':
        preflight={'passed':True,'adapter':adapter,'original_baseline':baseline,'original_rejected_a':rejected,
                   'reopened_offline_capture':software,'installed_host':host,'verified_actual_a_captures':sealed_a,
                   'derived_a_grade':publication,'negative_controls':tests,
                   'prospective_same_a_native_order_comparison_cases':len(with_same_native_arm),
                   'frozen_closed_software_b_qualification':score.read(baseline['path'])['candidate_qualification'],
                   'native_new_slots':0,'new_models':0,'new_rasters':0}
        print(json.dumps(score.emit(qualification_file,preflight)))
    print(json.dumps(publication))


def reject_false_associations(root,ancestry,native):
    label='e14'
    current=score.read(root/'slots/A/scenarios/e14/before.json')
    authored=native['scenarios'][label]
    expected=ancestry[label]
    verdict={}
    for key,reason in (
        ('duplicate_name','names_not_unique'),('missing','missing_or_extra_object'),
        ('duplicate_id','not_actual_stock_sorted_local_identity'),('wrong_id','not_actual_stock_sorted_local_identity'),
        ('unsorted','not_actual_stock_sorted_local_identity'),('faces','changed_ordered_geometry_source_or_display'),
        ('display','changed_ordered_geometry_source_or_display'),
    ):
        changed=deepcopy(current)
        meshes=changed['meshes']
        if key=='duplicate_name': meshes[0]['name']=meshes[1]['name']
        elif key=='missing': meshes.pop()
        elif key=='duplicate_id': meshes[0]['object_id']=meshes[1]['object_id']
        elif key=='wrong_id': meshes[0]['object_id']='blender:'+'0'*64
        elif key=='unsorted': meshes[0],meshes[1]=meshes[1],meshes[0]
        elif key=='faces': meshes[0]['faces'][0]=list(reversed(meshes[0]['faces'][0]))
        elif key=='display':
            row=next(r for r in changed['display_snapshot']['objects'] if r['host_id']==meshes[0]['object_id'])
            row['visible_get']=not row['visible_get']
        verdict[key]=score.must_reject(lambda:authored_view(changed,authored,expected,label),reason)
    return verdict


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    parser.add_argument('phase',choices=('A','AB'))
    parser.add_argument('output',type=Path)
    options=parser.parse_args()
    recover(options.root,options.phase,options.output)


if __name__=='__main__':
    main()
