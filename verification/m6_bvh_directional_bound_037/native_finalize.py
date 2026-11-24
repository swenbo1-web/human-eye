"""Seal exact reopened native inputs and unchanged-scene/edit checks for 037."""
from __future__ import annotations
from fractions import Fraction
import json
from pathlib import Path

import native


def edit_check(before,after,name,denominator):
    a={row['name']:row for row in before['objects']};b={row['name']:row for row in after['objects']}
    assert list(a)==list(b) and name in a
    for obj in a:
        for kind in ('native','evaluated'):
            assert {key:value for key,value in a[obj][kind].items() if key!='vertices_world_m'}=={
                key:value for key,value in b[obj][kind].items() if key!='vertices_world_m'}
        if obj==name:
            for r in range(4):
                for c in range(4):
                    delta=Fraction(b[obj]['matrix_world'][r][c])-Fraction(a[obj]['matrix_world'][r][c])
                    assert delta==(Fraction(1,denominator) if (r,c)==(2,3) else 0)
        else:
            assert a[obj]['matrix_world']==b[obj]['matrix_world']
            assert a[obj]['evaluated']['vertices_world_m']==b[obj]['evaluated']['vertices_world_m']
    old={row['name']:row for row in before['scene']['objects']};new={row['name']:row for row in after['scene']['objects']}
    assert old.keys()==new.keys()
    for obj in old:
        x=dict(old[obj]);y=dict(new[obj])
        if obj==name:x.pop('matrix_world');y.pop('matrix_world')
        assert x==y
    assert {key:value for key,value in before['scene'].items() if key!='objects'}=={
        key:value for key,value in after['scene'].items() if key!='objects'}
    return {'status':'pass','only_world_matrix_change':[2,3],'world_delta_exact':str(Fraction(1,denominator)),
        'edited_name':name,'all_local_geometry_topology_and_native_rows_unchanged':True,
        'other_meshes_unchanged':len(a)-1,'all_other_scene_objects_settings_unchanged':True}


def main():
    plan=json.loads((native.RAW/'PLAN.json').read_bytes())
    receipts={}
    for name,op in plan['operations'].items():
        path=native.RAW/op['directory']/'LAUNCH_RECEIPT.json'
        receipt=json.loads(path.read_bytes());assert receipt['status']=='pass' and receipt['exit_code']==0
        for ref in receipt['outputs'].values():native.checked(ref)
        receipts[name]={'ref':native.artifact(path),'receipt':receipt}
    for ref in plan['sources'].values():native.checked(ref)
    cases={};data={}
    for case,operation,blend_operation in (
        ('assembly_rotated','assembly_rotated_read','assembly_rotate'),
        ('assembly_edited','assembly_edited_read','assembly_edit'),
        ('D48','d48_base_read',None),('D48_edited','d48_edited_read','d48_edit')):
        result=receipts[operation]['receipt'];snapshot=result['outputs']['snapshot']
        doc=json.loads(Path(snapshot['path']).read_bytes());data[case]=doc
        assert doc['source']['frame']==1 and doc['source']['subframe']==0 and doc['source']['scale_length']==1
        if blend_operation:
            assert result['fresh_reopen']['independent_process'] and result['fresh_reopen']['exact_full_native_scene_match']
            blend=receipts[blend_operation]['receipt']['outputs']['saved_blend']
        else:blend=plan['sources']['D48']
        cases[case]={'snapshot':snapshot,'arrays_npz':result['outputs']['npz'],'blend':blend,
            'readback_receipt':receipts[operation]['ref'],'writer_receipt':receipts[blend_operation]['ref'] if blend_operation else None,
            'objects':len(doc['objects']),'triangle_counts':{row['name']:len(row['evaluated']['triangles']) for row in doc['objects']}}
    assert cases['assembly_rotated']['objects']==cases['assembly_edited']['objects']==24
    assert cases['assembly_rotated']['triangle_counts']['Obj_014']==128
    assert cases['assembly_rotated']['triangle_counts']['Obj_003']==28
    assert cases['D48']['objects']==cases['D48_edited']['objects']==48
    selection=json.loads((native.RAW/'D48_EDIT_SELECTION.json').read_bytes())
    edits={'assembly':edit_check(data['assembly_rotated'],data['assembly_edited'],'Obj_014',4096),
           'D48':edit_check(data['D48'],data['D48_edited'],selection['selected']['name'],1024)}
    inputs={'schema':'037-frozen-native-inputs-v1','status':'pass','cases':cases,
        'plan':native.artifact(native.RAW/'PLAN.json'),'D48_edit_selection':native.artifact(native.RAW/'D48_EDIT_SELECTION.json'),
        'edits':edits,'post_scheduling':native.artifact(native.RAW/'POST_WINDOW.json'),
        'scene_world_coordinates':'native binary64 arrays and original triangle rows, exactly bound to actual saved/fresh-reopened blend',
        'source':native.artifact(__file__)}
    inputs_ref=native.write(native.RAW/'INPUTS.json',inputs)
    counts={name:{'pid':row['receipt']['pid'],'wall_ns':row['receipt']['wall_ns'],
        'parent_CPU_ns':row['receipt']['parent_CPU_ns']} for name,row in receipts.items()}
    result={'status':'pass','cycle_id':'M6-037-BVH-DIRECTIONAL-BOUND','inputs':inputs_ref,
        'launches':{name:row['ref'] for name,row in receipts.items()},'costs':counts,'Blender_processes':7,
        'sum_reported_launch_QA_wall_ns':sum(row['wall_ns'] for row in counts.values()),
        'wall_scope':'launch through readback/NPZ/exit scheduling verification; preceding source-hash and scheduling checks are separate QA, not product performance',
        'native_Blender_CPU':'not captured; parent_CPU is separate and is not claimed as Blender CPU',
        'all_exit_zero_and_owned_processes_reaped':True,'product_requests':0,'performance_trials':0,
        'shared_GUI_touched':False,'callbacks_added':False,'original_assets_unchanged':True,
        'source':native.artifact(__file__)}
    print(json.dumps(native.write(native.RAW/'RESULT.json',result)))


if __name__=='__main__':main()
