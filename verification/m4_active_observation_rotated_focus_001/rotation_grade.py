"""Score the B/C real rotation pair without modifying the signed recovery grader."""

import argparse
from hashlib import sha256
from importlib.util import module_from_spec,spec_from_file_location
import json
from pathlib import Path


HERE=Path(__file__).resolve()
SHARED_SHA='9c6afe4e246f4cef492910d60ba8adcb8265c40aa26a881126cfa5f8f02743ad'
SOURCE=HERE.with_name('grade.py')
if sha256(SOURCE.read_bytes()).hexdigest()!=SHARED_SHA:
    raise ValueError('independently_frozen_two_arm_original_recovery_grader_changed')
spec=spec_from_file_location('sealed_recovery_grader_for_shared_rotation',SOURCE)
g=module_from_spec(spec)
spec.loader.exec_module(g)


def rotation_fixture(root):
    p=root/'preflight/rotation/fixture'
    fixture=g.pin(p/'ASSET_BINDING.json')
    mark=g.read(fixture['path'])
    g.require(mark['passed'] and mark['save_count']==mark['source_authoring_saves']==1 and mark['rasters']==0
              and mark['reopened_source_exact'],'derived_rotated_blend_not_single_unchanged_reopen_artifact')
    for k in ('asset','stock','requests','scopes','proof','authoring'):
        g.evidence_pin(mark[k])
    sc=g.read(mark['stock']['path'])['scenarios']
    requests=g.read(mark['requests']['path'])['arguments']
    g.require(set(sc)==set(requests)==set(g.ROTATION),'fixed_rotated_and_closed_scope_roster_wrong')
    return fixture,mark,sc,requests


def closed_box(mesh):
    ray=g.ray
    from itertools import product
    vertices=[tuple(map(ray.Q,p)) for p in mesh['vertices']]
    bounds=[(min(v),max(v)) for v in zip(*vertices,strict=True)]
    manifold=ray.closed_manifold(mesh)
    g.require(manifold is not None and set(vertices)==set(product(*bounds)) and len(vertices)==8,
              'axis_aligned_closed_original_visible_control_surface_not_complete_or_closed')
    sides={}
    for row in mesh['faces']:
        corners=[vertices[i] for i in row]
        memberships=[(i,j) for i,v in enumerate(bounds) for j,z in enumerate(v) if all(p[i]==z for p in corners)]
        key,=memberships
        sides.setdefault(key,[]).append(set(corners))
    g.require(len(sides)==6,'exact_current_closure_missing_an_original_positive_area_side')
    for (axis,_),pieces in sides.items():
        a,b=pieces
        shared=a&b
        g.require(len(a|b)==4 and len(shared)==2 and all(len({d[i] for d in shared})==2 for i in range(3) if i!=axis),
                  'closed_rotation_control_contains_same_face_twice_or_a_missing_diagonal_side')
    return bounds,manifold


def authored_geometry(root):
    fixture,mark,sc,req=rotation_fixture(root)
    _,admit=g.parse_plan(root)
    log=g.read(mark['proof']['path'])
    g.require(log['passed'] and not log['archived_poses_used_as_runtime_request_input'],
              'new_native_derived_reopen_injected_scoring_camera')
    captured={label:g.read(g.evidence_pin(row['raw'])) for label,row in sc.items()}
    outputs={}
    for label,current in captured.items():
        source,args,old=g.old_origin(root,admit,label)
        g.require(log['source_cases'][label]==old and req[label]==args,
                  'native_rotation_uses_different_task_than_earlier_original_public_exact_TX')
        g.prior.verify_capture(current,label,sc)
        role=log['roles'][label]
        display0=g.old.dense.thin.side_map(source)
        display1=g.old.dense.thin.side_map(current)
        rows={}
        for name,p in role['objects'].items():
            i,j=p['archived_index'],p['stock_index']
            m,n=source['meshes'][i],current['meshes'][j]
            delta=max(abs(a-b) for x,y in zip(m['vertices'],n['vertices'],strict=True) for a,b in zip(x,y,strict=True))
            g.require(m['name']==name==n['name']==p['current_name'] and
                      m['object_id']==p['old_object_id'] and n['object_id']==p['object_id'] and
                      m['faces']==n['faces'] and len(n['faces'])==p['source_triangle_rows']
                      and display0[m['object_id']]==display1[n['object_id']]==p['visible_get']
                      and delta==p['maximum_coordinate_delta_m'] and delta<=3e-7,
                      'actual_rotated_native_point_or_original_source_order_not_authorized_float32_projection')
            rows[name]={'archived_order':i,'actual_stock_order':j,'max_absolute_coordinate_error_m':delta}
        g.require(len(rows)==len(source['meshes'])==len(current['meshes']) and
                  {r['archived_order'] for r in rows.values()}==set(range(len(rows))) and
                  {r['actual_stock_order'] for r in rows.values()}==set(range(len(rows))) and
                  role['source_triangle_index']==0,'ambiguous_conversion_or_source_ordinal_remapping')
        outputs[label]={'actual_projection_per_current_source_object':rows,'archived_original':old,
                        'actual_reopened_stock':sc[label]['raw']}
    opened,closed=(captured[k] for k in g.ROTATION)
    difference=set(x['name'] for x in closed['meshes'])-set(x['name'] for x in opened['meshes'])
    added,=difference
    previous={m['name']:m for m in opened['meshes']}
    later={m['name']:m for m in closed['meshes']}
    def physical(m):
        return {k:v for k,v in m.items() if k!='mark_label'}
    g.require(set(previous)==set(later)-{added} and all(physical(previous[n])==physical(later[n]) for n in previous)
              and g.old.dense.thin.side_map(closed)[later[added]['object_id']],
              'native_open_closed_axes_do_not_share_every_original_displayed_source_mesh_before_closure')
    bounds,manifold=closed_box(later[added])
    i=log['roles']['r04']['objects'][log['roles']['r04']['target']]['stock_index']
    selected=g.ray.triangle(closed['meshes'][i],0)
    g.require(all(lo<p<hi for v in selected for p,(lo,hi) in zip(v,bounds,strict=True)),
              'extra_actual_native_closed_polyhedron_does_not_strictly_enclose_all_three_target_vertices')
    outputs['r04']['fully_closed_current_added_body']={'name':added,'actual_box_incidence':manifold,
                        'target_triangle_current_stock_index':i,'source_row':0,
                        'all_current_target_triangle_corners_strictly_inside_real_closed_volume':True}
    return {'current_fixture':fixture,'sole_unmodified_current_projection_proof':mark['proof'],'native_geometric_pair':outputs}


def rotation_close(folder,replay,installed,mark,stock,ready,closed):
    spawned=g.read(folder/'probed/SPAWN.json')
    term=g.read(folder/'probed/CLOSED.json')
    host=g.read(folder/'HOST_EXIT.json')
    cfg=g.read(g.evidence_pin(spawned['normal_production_config']))
    install=Path(installed['installation']['path']).resolve()
    g.require(spawned['pid']==term['pid'] and term['closed_from_public_eof']
              and term['process_exit']==term['trailing_bytes']==host['returncode']==0
              and (folder/'probed/TRAILING_STDOUT.bin').stat().st_size==0
              and host['read_only_close']==closed and closed['raw_host_geometry_unchanged']
              and spawned['installed_production_source']==g.pin(install/'human_eye_plugin/production_server.py')
              and Path(cfg['project_root']).resolve()==install and cfg['blender']['host']=='127.0.0.1'
              and cfg['blender']['port']==ready['port'] and ready['initial_scope']=='r02',
              'actual_installed_ordinary_startup_or_readonly_local_owned_scope_EOF_changed')
    moves=closed['controls'] if replay else closed['scope_controls']
    g.require([(x['operation'],x['before'],x['after']) for x in moves]==[('switch','r02','r04'),('finish','r04','r02')],
              'two_actual_native_scopes_not_exactly_open_closed_then_restore')
    if replay:
        g.require(closed['read_only_replay'] and closed['closure_requested'] and closed['scenario']=='r02'
                  and ready['asset']==mark['asset'],'synthetic_readonly_replay_pretends_actual_owned_Blender')
        terminal=term['closed_ns']
    else:
        actual=g.pin(folder/'input.blend')
        registered=g.read(folder/'BLENDER_SPAWN.json')
        g.require(registered['pid']==host['pid']==ready['pid']==closed['pid']
                  and closed['failure'] is None and closed['restored_scope']=='r02'
                  and actual==ready['asset']==closed['asset_before']==closed['asset_after']
                  and actual['sha256']==mark['asset']['sha256'],
                  'authentic_cold_native_rotated_fixture_deviated_or_process_failed_to_close')
        for tag in ('initial','final'):
            g.prior.verify_capture(g.read(g.evidence_pin(closed[tag])),'r02',stock)
        for i,row in enumerate(moves,1):
            g.require(g.read(folder/'control'/f'{i:03d}_RX.json')==row,'native_scope_move_not_exact_original_control_packet')
            g.evidence_pin(row['request'])
            for key in ('before','after'):
                g.prior.verify_capture(g.read(g.evidence_pin(row[key+'_capture'])),row[key],stock)
        terminal=closed['close_ns']
    return {'actual_process_close':g.pin(folder/'probed/CLOSED.json'),'owned_HOST_EXIT':g.pin(folder/'HOST_EXIT.json'),
            'host_lifecycle':g.pin(folder/'HOST_CLOSED.json'),'closed_timestamp':terminal}


def accept_rotation(root):
    old=g.pin(root/'postflight/RECOVERY_FORMAL_AUDIT.json')
    require=g.read(old['path'])
    g.require(require['passed'] and require['formal_Blender']==2 and require['models']==0,
              'second_phase_cannot_displace_or_skip_the_two_frozen_first_formal_arm_artifacts')
    return {'formal_recovery_preceded_rotation':old,'actual_native_derived_source':authored_geometry(root),
            'reused_independent_recovery_grader':g.pin(SOURCE),'rotation_audit_script':g.pin(HERE)}


def pair_results(arms):
    out=g.paired_results(arms,'B','C',g.ROTATION)
    g.require(out['r04']['public_final_disposition']=='unknown'
              and out['r04']['B_or_C_candidate_real_source_pixels']==[0,0],
              'new_original_fully_enclosed_native_derivative_false_verified_surface')
    return out


def qualify(root):
    fixture=authored_geometry(root)
    path=root/'preflight/rotation/production_replay_qualification'
    arms={a:g.replay_optics(root,'rotation',a,path/a,replay=True) for a in 'BC'}
    return {'passed':True,'phase':'rotation','arms':arms,**g.totals(arms),'same_native_scope_pair':pair_results(arms),
            'native_same_world_source':fixture,'audit_script':g.pin(HERE),'shared_optical_grader':g.pin(SOURCE)}


def formal(root,selected):
    promoted=accept_rotation(root)
    first,_=g.phase_gate(root,'rotation','B')
    directory=root/'rotation/slots'
    if selected=='rotation-B':
        return {**g.replay_optics(root,'rotation','B',directory/'B',replay=False),
                'original_frozen_B':first,'current_phase_custody':promoted,
                'actual_input_and_closed_BGR_bytes':g.old.past.closed_inventory(directory/'B')}
    last,approved=g.phase_gate(root,'rotation','C')
    mark=g.pin(root/'preflight/ROTATION_NATIVE_B_AUDIT.json')
    b=g.read(mark['path'])
    g.require(approved['baseline_freeze']==first and approved['baseline_audit']==mark and mark in approved['inputs']
              and g.pin(HERE) in approved['inputs']
              and b['passed'] and b['arm']=='B' and b['formal_Blender']==1 and b['models']==0
              and b['original_frozen_B']==first and b['current_phase_custody']==promoted
              and b['actual_input_and_closed_BGR_bytes']==g.old.past.closed_inventory(directory/'B'),
              'actual_original_rotated_B_was_not_closed_or_immutable_at_candidate_permission')
    c=g.replay_optics(root,'rotation','C',directory/'C',replay=False)
    arms={'B':b,'C':c}
    return {'passed':True,'phase':'rotation','arms':arms,**g.totals(arms),'same_native_scope_pair':pair_results(arms),
            'current_phase_custody':promoted,'frozen_C':last,'actual_prior_B_audit':mark,
            'audit_script':g.pin(HERE),'archived_frozen_rotation_corpus_grade':g.pin(root/'preflight/ROTATION_ARCHIVED_AB_AUDIT.json')}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    parser.add_argument('phase',choices=('rotation-qualify','rotation-B','rotation-BC'))
    parser.add_argument('output',type=lambda p:Path(p).resolve())
    job=parser.parse_args()
    g.require(job.output.is_relative_to(job.root) and not job.output.is_relative_to(job.root/'review/admin'),
              'artifact_path_escapes_current_authorized_evidence')
    g.bind(job.root)
    g.rotation_fixture=rotation_fixture
    g.rotation_close=rotation_close
    result=qualify(job.root) if job.phase=='rotation-qualify' else formal(job.root,job.phase)
    print(json.dumps(g.old.save(job.output,result),ensure_ascii=False),flush=True)
