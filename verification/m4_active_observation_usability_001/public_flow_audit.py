"""Read-only original CLI, discovery, image and passive producer custody checks."""

from base64 import b64decode
from hashlib import sha256
import ast
import json
from pathlib import Path

import numpy as np
from PIL import Image


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def strict_args_digest(args):
    data=json.dumps(args,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
    return sha256(data).hexdigest()


def stock_tcp(root,closed, pin, read, *, replay=False):
    events=[]
    known=set()
    resources={}
    last=0
    for i,e in enumerate(closed['events'],1):
        folder=root/'host_wire'/f'{i:03d}'
        tx,rx=(pin(folder/f'{n}.bin') for n in ('TX','RX'))
        require(tx==e['tx'] and rx==e['rx'],'original_stock_TCP_request_reply_bytes_changed')
        if replay:
            require(e['replay'] is True and closed['read_only_replay'],'calibration_socket_misrepresented_as_native_host')
        else:
            require(read(folder/'RECEIPT.json')==e
                    and last<=e['started_ns']<=e['template_checked_ns']<=e['stock_host_done_ns']<=e['sent_ns']<=e['guard_finished_ns']
                    and e['product_host_provenance']=='unmodified_installed_read_template',
                    'original_stock_TCP_request_reply_count_clock_or_scope_mismatch')
        calls=read(tx['path'])
        require(calls['type']=='execute_code' and set(calls['params'])=={'code'},'unexpected_stock_call_envelope')
        assignments=[r for r in ast.parse(calls['params']['code']).body if isinstance(r,ast.Assign)
                     and len(r.targets)==1 and isinstance(r.targets[0],ast.Name) and r.targets[0].id=='_request']
        require(len(assignments)==1 and isinstance(assignments[0].value,ast.Call)
                and len(assignments[0].value.args)==1,'stock_tcp_does_not_contain_exact_one_frozen_read_envelope')
        request=json.loads(ast.literal_eval(assignments[0].value.args[0]))
        envelope=read(rx['path'])
        stdout=envelope['result']['result']
        prefix='HUMAN_EYE_BLENDER_MCP:'
        require(envelope['status']=='success' and envelope['result']['executed'] and stdout.startswith(prefix) and stdout.endswith('\n'),
                'underlying_original_peer_did_not_return_actual_stock_json')
        result=json.loads(stdout[len(prefix):])
        require(result['id']==request['id'] and request['command']==e['command'] and request['id'] not in known
                and (replay or result['id']==e['command_id'] and result.get('error')==e['stock_error']),
                'actual_live_peer_id_or_genuine_error_drift')
        known.add(request['id'])
        outcome=result.get('result')
        current=decode_capture(outcome,resources)
        events.append({'event':e,'arguments':request['params'],'actual_stock_capture':current})
        if not replay:
            last=e['guard_finished_ns']
    if not replay:
        require(closed['counts']['read']==len(events) and closed['counts']['rejected']==sum(x['event']['stock_error'] is not None for x in events),
                'closed_live_peer_does_not_own_all_original_TCP_pairs')
    return events


def decode_capture(payload,resources):
    if not isinstance(payload,dict):
        return None
    if payload.get('schema')=='human-eye-scene-delta-v1':
        for obj in payload['resources']:
            resources[obj['id'],obj['revision']]=obj
        inside=payload['capture']
        meshes=[]
        for row in inside['meshes']:
            ref=row['_scene_resource']
            require(ref['id'] in payload['live_resources'], 'delta_cannot_use_excluded_or_dead_current_source_mesh_resource')
            rig=resources[ref['id'],ref['revision']]
            transform,scale=ref['matrix'],ref['scale']
            vertices=[[(sum(matrix[i]*p[i] for i in range(3))+matrix[3])*scale for matrix in transform[:3]]
                      for p in rig['vertices_local']]
            meshes.append({**{k:v for k,v in row.items() if k!='_scene_resource'},
                           'vertices':vertices,'faces':rig['faces'],'edges':rig['edges']})
        return {**inside,'meshes':meshes}
    if 'meshes' in payload and 'capture_state' in payload:
        return payload
    if isinstance(payload.get('capture'),dict):
        return decode_capture(payload['capture'],resources)
    return None


def public_transactions(root,index,pin,read,source):
    wires={}
    last=0
    for i,e in enumerate(index,1):
        folder=root/'wire'/f'{i:03d}'
        tx,rx=(pin(folder/f'{n}.bin') for n in ('TX','RX'))
        require(read(folder/'RECEIPT.json')==e and tx==e['tx'] and rx==e['rx'] and e['id']==i
                and e['label'] not in wires and last<=e['started_ns']<=e['closed_ns'],
                'actual_public_cli_transport_or_call_order_changed')
        t,r=read(tx['path']),read(rx['path'])
        blocks=r.get('result',{}).get('content',[])
        text=[v['text'] for v in blocks if v.get('type')=='text']
        images=[b64decode(v['data'],validate=True) for v in blocks if v.get('type')=='image']
        body=json.loads(text[0]) if len(text)==1 else None
        require(t['jsonrpc']==r['jsonrpc']=='2.0' and t['id']==r['id']==i and t['method']==e['method']
                and e['image_blocks']==len(images) and e['rejected']==('error' in r or r.get('result',{}).get('isError') is True),
                'recorded_public_cli_transaction_failed_own_id_method_or_response_length')
        if e['method']=='initialize':
            meta=r['result']['_meta']['human_eye']
            require(meta['source_sha256']==source and meta['source_kind']=='installed_distribution'
                    and meta['production_mode'],'actual_live_public_entry_not_from_frozen_installed_variant')
        if e['method']=='tools/call':
            require(t['params']['name']=='human_eye_scene_observe','live_interface_claim_borrows_different_public_tool')
        wires[e['label']]={'receipt':e,'tx':t,'rx':r,'body':body,'images':images}
        last=e['closed_ns']
    return wires


def verify_profile(root,wires,pin,read,installation):
    profile=root/'private_returns/PROFILE_CLOSE.json'
    r=read(profile)
    names={'LiveSpatialService._observe_active_observation','LiveSpatialService._observe_source_region',
           'LiveSpatialService._observe_directory'}
    site=Path(installation['installation']['path']).resolve(strict=True)
    source=pin(site/'human_eye_plugin/live_service.py')
    manifest=[v['sha256'] for v in installation['source_manifest'] if v['path']=='human_eye_plugin/live_service.py']
    require(r['phase']=='passive_sys_setprofile_installed_producer_returns' and not r['failures']
            and manifest==[source['sha256']], 'private_profile_did_not_observe_only_official_installed_returns')
    events={item['receipt']['id']:item for item in wires.values()}
    observed={}
    for e in r['events']:
        i=e['request_id']
        w=events[i]
        out=pin(e['private_file'])
        require(i not in observed and Path(out['path']).is_relative_to(root/'private_returns'/f'{i:03d}')
                and w['receipt']['run']=='probed' and e['qualname'] in names and e['source_sha256']==source['sha256']
                and Path(e['source']).resolve(strict=True)==Path(source['path']) and out['sha256']==e['private_sha256']
                and w['receipt']['started_ns']<=e['rpc_started_ns']<=e['started_ns']<=e['closed_ns']<=w['receipt']['closed_ns']
                and e['canonical_arguments_sha256']==strict_args_digest(w['tx']['params']['arguments']),
                'private_runtime_original_return_cannot_bind_current_public_request_or_same_installed_bytes')
        observed[i]={'file':out,'producer':read(out['path']),'source_entry':e}
    require(r['elapsed_writes_ns']==sum(e['closed_ns']-e['started_ns'] for e in r['events']),
            'elapsed_private_metering_is_missing_element_or_counted_twice')
    return {'raw_receipt':pin(profile),'observed':observed,'measured_writes_ns':r['elapsed_writes_ns']}


def public_frame(tool,folder,cap,pin,target=None,source=None):
    body,images=(tool[n] for n in ('body','images'))
    frames=body['frames']
    require(len(frames)==len(images),'public_original_frame_path_inventory_and_native_content_differ')
    outcomes=[]
    for row,content in zip(frames,images,strict=True):
        png,arrays=(pin(row[k]) for k in ('image_path','arrays_path'))
        require(Path(png['path']).is_relative_to(folder) and Path(arrays['path']).is_relative_to(folder)
                and png['sha256']==row['image_sha256']==sha256(content).hexdigest()
                and arrays['sha256']==row['arrays_sha256'] and Path(png['path']).read_bytes()==content,
                'native_image_block_not_byte_exact_original_readable_same_host_png')
        with Image.open(png['path']) as decoded,np.load(arrays['path'],allow_pickle=False) as a:
            require(np.array_equal(np.asarray(decoded),a['color']) and np.array_equal(np.isfinite(a['depth']),a['owners']>=0),
                    'actual_original_png_pixels_or_linear_depth_buffers_do_not_bind_public_return')
            hit=None
            if target is not None:
                offsets=np.r_[0,np.cumsum([len(m['faces']) for m in cap['meshes']])]
                require(np.array_equal(offsets,a['face_patch_offsets']),'actual_public_frame_uses_substituted_scene_owners_or_offsets')
                mask=(a['owners']==target)&(a['triangle_ids']==offsets[target]+source)
                sample=body['facts']['focus']['sample']
                hit=int(mask.sum())
                point=sample.get('sampled_pixel')
                require(sample['frame_identity']==row['frame_identity'] and sample['image_ref']==row['image_ref']
                        and sample.get('primary_surface_pixels',sample['selected_surface_pixels'])==hit and (not hit if point is None else
                       point['source_triangle_index']==source and bool(mask[point['row'],point['column']])),
                        'public_ordinary_mode_sample_anchor_or_selected_source_count_conflicts_with_original_array')
        outcomes.append({'png':png,'npz':arrays,'frame_identity':row['frame_identity'],'image_ref':row['image_ref'],
                         'same_frame_primary_pixels':hit})
    return outcomes


def close_processes(folder,install,ready,closed,pin,read,*,replay=False):
    limits=[]
    for name in ('ordinary','probed'):
        d=folder/name
        spawn,stop=(read(d/n) for n in ('SPAWN.json','CLOSED.json'))
        cfg=read(spawn['normal_production_config']['path'])
        require(spawn['pid']==stop['pid'] and spawn['started_ns']<=stop['close_started_ns']<=stop['closed_ns']
                and stop['closed_from_public_eof'] and stop['process_exit']==stop['trailing_bytes']==0
                and (d/'TRAILING_STDOUT.bin').stat().st_size==0 and spawn['profile']==(name=='probed')
                and (not any(key in cfg for key in ('region_task_evidence','source_region_measurement')))
                and cfg['blender']['host']=='127.0.0.1' and cfg['blender']['port']==ready['port']
                and Path(cfg['project_root']).resolve(strict=True)==Path(install['installation']['path']).resolve(strict=True),
                'actual_installed_only_read_only_CLI_config_closed_no_restore_or_wrong_peer')
        require(spawn['normal_production_config']==pin(spawn['normal_production_config']['path'])
                and spawn['installed_production_source']==pin(Path(install['installation']['path'])/'human_eye_plugin/production_server.py'),
                'actual_process_used_wrong_installed_production_entry_or_config_bytes')
        limits.append({'run':name,'spawn':pin(d/'SPAWN.json'),'closure':pin(d/'CLOSED.json'),'wall_ns':stop['closed_ns']-spawn['started_ns']})
    terminal=read(folder/'HOST_EXIT.json')
    if replay:
        require(terminal['read_only_close']==closed and terminal['returncode']==0 and closed['read_only_replay']
                and closed['closure_requested'] and closed['scenario']=='EASY' and ready['initial_scope']=='EASY',
                'actual_localhost_readonly_replay_did_not_close_or_overclaimed_native_scope')
        return {'public_processes':limits,'readonly_stock_data_socket_closed':pin(folder/'HOST_EXIT.json')}
    spawn=read(folder/'BLENDER_SPAWN.json')
    require(terminal['read_only_close']==closed and terminal['returncode']==0
            and ready['pid']==closed['pid']==terminal['pid']==spawn['pid']
            and closed['failure'] is None and closed['raw_host_geometry_unchanged'] and closed['restored_scope']==ready['initial_scope']=='EASY'
            and closed['asset_before']==closed['asset_after']==ready['asset']==pin(folder/'input.blend')
            and closed['initial']==ready['initial_capture']==pin(folder/'initial_capture.json')
            and closed['final']==pin(closed['final']['path']),'actual_owned_blender_immutable_asset_shutdown_or_current_scope_not_preserved')
    return {'public_processes':limits,'owned_blender_exit':pin(folder/'HOST_EXIT.json'),'actual_stock_host_ready':pin(folder/'HOST_READY.json'),
            'actual_stock_host_closed':pin(folder/'HOST_CLOSED.json')}


def discovery_map(folder,wires,scopes,pin,read):
    stamp=folder/'DISCOVERY_BINDINGS.json'
    source=read(stamp)
    output={}
    for row in source:
        case=row['scenario']
        lab=case+'_DIRECTORY'
        w=wires[lab]
        actual=w['body']
        request=w['tx']['params']['arguments']
        stock=scopes[case]['meshes']
        require(case not in output and w['receipt']['id']==row['rpc_id'] and w['receipt']['scope']==case
                and request['query']=={'mode':'directory'} and request['include_image'] is False
                and actual['result_kind']=='scene_directory' and actual['status']=='complete' and not w['images']
                and row['source_binding']==actual['binding'] and row['response_sha256']==w['receipt']['rx']['sha256']
                and row['directory_sha256']==actual['directory_sha256'],
                'runtime_discovery_not_actual_published_stock_directory_followed_by_legitimate_binding')
        ids={}
        for role in ('target','reference'):
            v=row[role]
            item=[m for m in stock if m['object_id']==v['object_id']]
            require(v in actual['objects'] and len(item)==1 and v['name']==item[0]['name'],
                    'selected_runtime_object_not_found_in_actual_live_directory_or_bound_stock_object')
            ids[role]={'id':v['object_id']}
        output[case]={'wire_id':row['rpc_id'],'raw':w['receipt']['rx'],**ids}
    require(set(output)==set(scopes),'discovery_scopes_missing_or_nested_look_reused_another_scene')
    return {'original_bindings':pin(stamp),'scopes':output}


def ordinary_modes(folder,wires,stock,roles,source,truth,pin,nearest,nearest_capture):
    labels=('EASY_DEFAULT','EASY_AUTO','EASY_SOURCE','EASY_NORMAL','EASY_TASK_REF','EASY_NEAREST','EASY_INVALID','EASY_RECOVERY')
    expected=('default_overview','auto','current_source_index','world_normal','task_region_with_reference','nearest_surface','invalid','recovery')
    out={}
    oid=source['winning_current_object_index']
    case=truth['cases']['EASY']
    for label,mode in zip(labels,expected,strict=True):
        tool=wires[label]
        request=tool['tx']['params']['arguments']
        body=tool['body']
        require(tool['receipt']['run']=='ordinary' and tool['receipt']['scope']=='EASY','ordinary_public_case_was_instrumented_or_due_to_other_scene')
        q=request['query']
        require(q['mode']=='active_observation','actual_ordinary_public_call_has_wrong_mode')
        if mode=='default_overview':
            require(q=={'mode':'active_observation'} and body['result_kind']=='active_observation'
                    and not tool['images'],'true_default_overview_had_injected_target_or_other_call')
            out[label]={'mode':mode,'status':body['status'],'delivered_images':0}
            continue
        if mode=='invalid':
            require('name' in q['objects'][0] and q['objects'][0]['name'] not in {m['name'] for m in stock['meshes']}
                    and not tool['images'] and (tool['receipt']['rejected'] or tool['receipt']['body_unknown']),
                    'actually_unknown_object_produced_a_valid_observation')
            out[label]={'mode':mode,'rejected_or_safe_unknown':True,'reply':tool['receipt']['rx']}
            continue
        require(q['objects']==[roles['target']] and roles['wire_id']<tool['receipt']['id'] and not tool['receipt']['rejected'],
                'ordinary_directional_call_not_bound_to_previous_genuine_discovery')
        focus=body['facts']['focus']
        region=focus['region_ref']
        rows=region['source_triangle_indices']
        require(len(rows)==1,'ordinary_single_current_region_returned_ambiguous_source')
        row=focus.get('primary_source_triangle_index',rows[0])
        require(type(row) is int and 0<=row<len(stock['meshes'][oid]['faces'])
                and region['host_id']==roles['target']['id'] and row in region['source_triangle_indices']
                and region['capture_generation']=={k:body['binding']['capture_state'][k] for k in ('epoch','instance_id','revision')},
                'actual_ordinary_public_mode_returned_unbound_face_or_old_generation')
        query=q['focus']
        if mode=='auto':
            require(query=='auto','automatic_capture_focuser_did_not_use_actual_auto_mode')
        elif mode in ('current_source_index','recovery'):
            require(query=={'source_triangle_index':row},'explicit_actual_source_index_did_not_retain_its_origin')
        elif mode=='world_normal':
            require(query=={'normal_world':[0,0,1]} and focus['front_normal_world'][2]>0,'world_normal_direction_not_bound_to_actual_current_primary_plane')
        elif mode.startswith('task_region') or mode=='nearest_surface':
            want={'reference':roles['reference']}
            if mode=='nearest_surface': want['relation']='nearest_surface'
            require(query=={'task_region':want} and focus['reference']['host_id']==roles['reference']['id'],
                    'task_selection_reference_discovery_or_plain_and_nearest_relations_not_actually_distinct')
        if mode=='recovery':
            require(not tool['images'] and not body['frames'] and body['status']=='predicted','invalid_object_recovery_or_no_image_changed')
        else:
            require(len(tool['images'])==1 and focus['sample'] is not None,'ordinary_actual_focus_was_not_visually_delivered')
        evidence=public_frame(tool,folder,stock,pin,oid,row)
        measured=nearest(nearest_capture,{'facts':{'focus':focus}},body,source) if mode=='nearest_surface' else None
        out[label]={'mode':mode,'status':body['status'],'source_triangle_index':row,'bound_task_region':region,
                    'delivered':evidence,'actual_pair':measured,'new_raster_attempts':body['image_delivery']['new_raster_attempts']}
    return out


def original_image_paths(folder,wires,pin,read,closed_clock):
    f=folder/'IMAGE_REOPEN.json'
    cases=read(f)
    rows=[]
    by_id={w['receipt']['id']:w for w in wires.values()}
    for r in cases:
        tool=by_id[r['public_rpc_id']]
        matched=[s for s in tool['body']['frames'] if s['frame_identity']==r['frame_identity']]
        actual=pin(r['png']['path'])
        require(len(matched)==len(tool['images'])==1 and actual==r['png']
                and Path(actual['path']).is_relative_to(folder) and matched[0]['image_ref']==r['image_ref']
                and matched[0]['image_sha256']==actual['sha256']==r['native_mcp_content_sha256']
                and Path(actual['path']).read_bytes()==tool['images'][0]
                and r['method']=='direct_same_host_file_from_public_full_image_path'
                and r['reopened_ns']>=tool['receipt']['closed_ns'] and r['closed_slot_reopened_ns']>=closed_clock,
                'actual_public_images_did_not_survive_no_rerequest_same_host_readback_after_owned_close')
        rows.append(r)
    require(len(rows)==6,'actual_closed_slot_native_image_readback_denominator_changed')
    return {'original_readback':pin(f),'direct_official_image_paths_after_close':rows}
