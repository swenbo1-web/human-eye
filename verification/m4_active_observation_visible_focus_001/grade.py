"""Audit attached same-frame locators against independent original optical source pixels."""

import argparse
from base64 import b64decode
from hashlib import sha256
from importlib.util import module_from_spec,spec_from_file_location
import json
from pathlib import Path

import numpy as np


BATCH='M4-ACTIVE-OBSERVATION-VISIBLE-FOCUS-001'
PRIOR='M4-ACTIVE-OBSERVATION-BOUNDED-SCANLINES-001'
PLAN='ad9845bdbb04dfa84463fb443327e9ef6403530d38170f365ad593e792cdb400'
ADMIT='651aaea3485984238a23d3a5d2c0766b241f35190ae1cab983cb6a782938ac8b'
ANCESTOR='426dde8d3314de7b7867d927dc9e2c5c45b541ca96d2960c7f2faabd276d1f67'
BASE=('723d71cbd6d7bf3a2fd941268a1dc27eca103805','fd51835863f9d03eae3aa4639f38efc26e2fb3addd71c1495d167119a5f3a672')
FORMAL=('RAIL_NATURAL','h13','h13_EXPLICIT','h13_WARM','h13_NO_IMAGE','h14')
POSITIVES=('h13','r02','v01')
NEGATIVES=('h14','r04','v02')


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def load(path,name):
    spec=spec_from_file_location(name,path)
    module=module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def bind(root):
    global ancestor,loc,base,view,flow,read,pin,rot
    p=root.parent/PRIOR/'postflight/frozen_sources/verification/m4_active_observation_bounded_scanlines_001/grade.py'
    require(digest(p)==ANCESTOR,'known_source_optics_and_closed_host_grade_changed')
    ancestor=load(p,'frozen_original_full_geometry_and_depth')
    ancestor.bind(root.parent/PRIOR)
    loc=load(Path(__file__).with_name('locator_oracle.py'),'independent_aligned_source_locator_mask_and_four_neighbours')
    base,view,flow,read,pin,rot=ancestor.base,ancestor.view,ancestor.flow,ancestor.read,ancestor.pin,ancestor.older


def scripts():
    return {'audit_script':pin(__file__),'source_mask_oracle':pin(loc.__file__)}


def verify(mark):
    require(pin(mark['path'])==mark,'actual_current_original_file_bytes_changed/'+Path(mark['path']).name)
    return Path(mark['path'])


def admission(root):
    receipts={k:pin(root/'preflight'/v) for k,v in {'plan':'ADMIN_PLAN.md','admission':'ADMIN_ADMISSION.json'}.items()}
    require(root.name==BATCH and (receipts['plan']['sha256'],receipts['admission']['sha256'])==(PLAN,ADMIT)
            and (digest(root/'review/PLAN.md'),digest(root/'review/ADMISSION.json'))==(PLAN,ADMIT),
            'wrong_current_frozen_camera_locator_task_and_earlier_independent_source_disclosure')
    a=read(receipts['admission']['path'])
    require(a['plan_sha256']==PLAN and (a['base']['commit'],a['base']['source_sha256'])==BASE
            and a['existing_contrast_constants']=={'minimum_euclidean_RGB_contrast':24,'minimum_contrasting_target_pixels':4}
            and set(a['archived_inputs'])==set(a['base_metrics'])==set(POSITIVES+NEGATIVES)
            and a['new_blind_rotations']==0 and a['proposed_products']==1 and a['cold_same_host_arms']==2,
            'disclosed_current_frozen_required_locatorthreshold_corpus_or_blind_scope_changed')
    return receipts,a


def installed(root,arm):
    p=(root.parent/PRIOR if arm=='D' else root)/'preflight/INSTALL_CUSTODY.json'
    mark=pin(p)
    row=read(p)
    require(row['passed'] and (arm!='D' or (row['candidate_commit'],row['source_sha256'])==BASE),
            'wrong_original_or_single_candidate_runtime_in_selected_production_execution')
    return mark,row


def unpack(rx):
    result=rx['result']
    blocks=result['content']
    require(type(blocks) is list and blocks and blocks[0]['type']=='text'
            and all(x['type']=='image' and x.get('mimeType')=='image/png' for x in blocks[1:]),
            'actual_MCP_must_send_one_JSON_text_first_then_declared_original_and_locator_PNG')
    doc=json.loads(blocks[0]['text'])
    png={i:b64decode(v['data'],validate=True) for i,v in enumerate(blocks[1:],1)}
    require(len(png)<=2,'new_auxiliary_locator_corpus_result_has_unbounded_image_native_content_blocks')
    return doc,png


def core_optics(folder,cap,producer,body,images):
    for name in ('focus','task_focus'):
        if name in body['facts']:
            require(body['facts'][name]==producer['facts'][name],
                    'public_original_focus_geometry_changed_in_serializing_auxiliary_locator')
    near=base.nearest(cap,producer,body)
    return base.frames(folder,producer,body,[images[1]],cap,near)


def same_origin(a,b):
    source=('nearest','actual_source_pixel_counts','status','reason','first_valid_frame')
    if any(a[k]!=b[k] for k in source):
        return False
    left,right=a['constructed_frames'],b['constructed_frames']
    return len(left)==len(right) and all(
        x['same_actual_camera_matrices']==y['same_actual_camera_matrices'] and x['PNG']['sha256']==y['PNG']['sha256']
        and base.raster_arrays_equal(x,y) for x,y in zip(left,right,strict=True))


def optical_locator(folder,arm,body,images,producer,optical):
    attached=body.get('focus_locator')
    private=producer.get('focus_locator')
    w=optical['nearest']
    base_frame=optical['delivered']
    actual,=[f for f in producer['frames'] if f['frame_identity']==base_frame['frame_identity']]
    mask,original=loc.mask_and_rgb(base_frame['NPZ']['path'],w['target_index'],w['source_rows'][0])
    require(np.array_equal(loc.opened_rgb(images[1]),original),'wire_original_PNG_differed_from_exact_NPZ_original_pixels')
    contrast=loc.boundary(mask,original)
    must=arm=='E' and optical['status']=='complete' and int(mask.sum())>=16 and contrast['contrasting_target_boundary_pixels']<4
    require((attached is not None)==(private is not None)==must and sorted(images)==([1,2] if must else [1]),
            'actual_qualification_or_auxiliary_image_inappropriately_triggered_or_missing_in_same_standard_call')
    if not must:
        return {'actual_original':base_frame['PNG'],'independent_original_rgb':contrast,'present':False,
                'work_and_cache':locator_work(producer,None,contrast)}
    expected={'schema':'active-observation-focus-locator-v1','scope':'one_visible_current_evaluated_source_triangle',
              'source_frame_identity':actual['frame_identity'],'source_image_ref':actual['image_ref'],
              'source_image_sha256':actual['image_sha256'],'source_arrays_sha256':actual['arrays_sha256'],
              'source_owner_mapping_identity':actual['owner_mapping_identity'],'source_host_binding_sha256':actual['host_binding_sha256'],
              'object_index':w['target_index'],'source_triangle_index':w['source_rows'][0],
              'visible_source_pixels':int(mask.sum()),'contrasting_boundary_pixels':contrast['contrasting_target_boundary_pixels'],
              'mask_sha256':sha256(np.ascontiguousarray(mask).tobytes()).hexdigest()}
    check_locator_binding(attached,expected)
    require({k:v for k,v in attached.items() if k not in ('original_image_path','original_content_block_index','native_content_block_index','image_path')}
            =={k:v for k,v in private.items() if k not in ('_source_array_signature','image_path')}
            and Path(private['image_path'])==Path(attached['image_path']),
            'public_auxiliary_manifest_not_the_same_current_private_verified_source_mask')
    source={k:expected[k] for k in ('source_frame_identity','source_image_ref','source_image_sha256','source_arrays_sha256',
                                  'source_owner_mapping_identity','source_host_binding_sha256','object_index','source_triangle_index')}
    document=[expected['schema'],source,expected['mask_sha256'],attached['image_sha256'],
              expected['visible_source_pixels'],expected['contrasting_boundary_pixels']]
    require(attached['locator_identity']==sha256(json.dumps(document,sort_keys=True,ensure_ascii=False,
                      separators=(',',':'),allow_nan=False).encode('utf8')).hexdigest(),
            'auxiliary_identity_is_not_bound_to_exact_original_current_mask_pixel_and_byte_evidence')
    require(Path(attached['original_image_path'])==Path(body['frames'][0]['image_path'])
            and (attached['original_content_block_index'],attached['native_content_block_index'])==(1,2)
            and 'locator' in attached['label'].lower() and 'triangle' in attached['label'].lower()
            and attached['locator_identity'] not in (actual['frame_identity'],actual['image_ref']),
            'cannot_open_original_and_auxiliary_correctly_from_the_same_explicit_tool_response')
    loc_file=pin(attached['image_path'])
    require(Path(loc_file['path']).is_relative_to(folder) and Path(loc_file['path']).parent==Path(base_frame['PNG']['path']).parent
            and Path(loc_file['path']).stem==Path(base_frame['PNG']['path']).stem+'-focus-locator'
            and loc_file['sha256']==attached['image_sha256']==sha256(images[2]).hexdigest()
            and loc_file['bytes']==attached['PNG_bytes']==len(images[2])
            and Path(loc_file['path']).read_bytes()==images[2] and loc_file['sha256']!=base_frame['PNG']['sha256'],
            'same_request_auxiliary_response_not_byte_equal_to_own_committed_openable_png_path')
    aux=loc.opened_rgb(images[2])
    by_mask=aux[mask]
    old_red=original[mask,0]
    coloration=np.full(by_mask.shape,255,dtype=np.uint8)
    coloration[:,0]=np.where(old_red<128,255,0)
    coloration[:,1]=np.where(old_red<128,0,255)
    changed=loc.deltas(original,aux,mask)
    final=loc.boundary(mask,aux)
    require(np.array_equal(by_mask,coloration) and changed['target_support_exactly_equals_changed']
            and changed['target_four_connected_components']==changed['marked_four_connected_components']
            and changed['modified_non_target_pixels']==0 and final['contrasting_target_boundary_pixels']>=4,
            'marked_pixels_not_all_and_only_actual_selected_owned_visible_support_or_RBG_boundary_remains_unreadable')
    return {'present':True,'actual_original':base_frame['PNG'],'public_locator':attached,'actual_locator_png':loc_file,
            'independent_original_rgb':contrast,'locator_rgb_on_original_mask':final,'independent_alignment':changed,
            'same_frame_source_binding':expected,'work_and_cache':locator_work(producer,attached,contrast)}


def check_locator_binding(candidate,expected):
    require(all(candidate[k]==v for k,v in expected.items()),
            'same_PNG_SHA_did_not_bind_actual_distinct_frame_generation_owner_map_depth_and_source_triangle')


def locator_work(picture,locator,contrast=None):
    names=('array_reads','array_decodes','array_stat_checks','buffer_reuses','PNG_encodes','PNG_bytes','images_published')
    work={k:picture['work'].get('focus_locator_'+k,0) for k in names}
    stage=picture['stages'].get('focus_locator')
    if stage:
        require(contrast and stage['minimum_surface_pixels']==16 and stage['minimum_boundary_pixels']==4
                and stage['minimum_rgb_boundary_contrast']==24
                and stage['visible_source_pixels']==contrast['visible_source_pixels']
                and stage['contrasting_boundary_pixels']==contrast['contrasting_target_boundary_pixels']
                and 0<=stage['closed_ns']-stage['started_ns']==stage['elapsed_ns'],
                'locator_stage_metrics_do_not_measure_actual_same_original_verified_mask')
    if picture['work']['result_cache_hit'] or (locator is None and not stage):
        require(not any(work.values()),'unneeded_or_cached_locator_reread_redecoded_or_reencoded_current_raster')
    elif locator is None:
        require(stage['state']=='original_boundary_contrast_sufficient' and contrast['contrasting_target_boundary_pixels']>=4
                and work['buffer_reuses']==1 and not any(v for k,v in work.items() if k!='buffer_reuses'),
                'original_already_readable_should_only_reuse_original_validated_array_for_existing_contrast_check')
    else:
        require(stage and stage['state']=='published' and work['array_reads']==work['array_decodes']==0 and work['buffer_reuses']==1
                and work['array_stat_checks']==work['PNG_encodes']==work['images_published']==1 and work['PNG_bytes']==locator['PNG_bytes']
                and 0<=stage['encode_ns']+stage['publish_ns']<=stage['elapsed_ns'],
                'locator_took_extra_original_array_render_or_did_not_meter_once_on_current_verified_buffer')
    return {'meters':work,'stage':stage,'existing_current_result_cache':picture['work']['result_cache_hit']}


def original_input(root,a,label,*,ordinary=False):
    previous=root.parent/PRIOR
    if label in ('h13','h14') and ordinary:
        prefix=previous/'review/admin/ordinary'/label
        path=prefix/'task'
        c,=read(prefix/'CAPTURE.json')['scenarios'].values()
        close=read(prefix/'PROCESS_CLOSE.json')
        require(close['returncode']==0 and close['input_eof'] and close['output_eof'],
                'actual_prior_default_options_omitted_MCP_did_not_normally_close')
    elif label in ('t08_multi_source','q03w_self'):
        suite,case=('historical_107','t08') if label=='t08_multi_source' else ('independent_63','q03w')
        prefix=previous/'preflight/history'/suite/case/'D'
        tx,rx=(json.loads((prefix/f'{k}.bin').read_bytes().splitlines()[1]) for k in ('TX','RX'))
        c=read(prefix/'CAPTURE.json')
        w=read(prefix/'WORK.json')
        require(w['closed']==['stdio_eof'] and len(w['producer'])==1 and read(prefix/'PROCESS.json')['exit']==0,
                'prior_original_same_owner_multirow_or_self_occlusion_actual_process_not_done')
        b,im=unpack(rx)
        p=w['producer'][0]
        return c,tx['params']['arguments'],core_optics(prefix,c,p,b,im),p,{'TX':pin(prefix/'TX.bin'),'RX':pin(prefix/'RX.bin')}
    elif label=='v01_clear':
        formal=previous/'slots/D'
        index,=[x for x in read(formal/'WIRE_INDEX.json') if x['label']=='v01']
        verified,=[x for x in read(formal/'private_returns/PROFILE_CLOSE.json')['events'] if x['request_id']==index['id']]
        require(digest(verified['private_file'])==verified['private_sha256']==a['positive_reopened_v01']['producer_sha256'],
                'signed_earlier_true_native_legible_original_producer_not_reusable')
        prefix=previous/'preflight/production_replay_qualification/D'
        e,=[r for r in read(prefix/'WIRE_INDEX.json') if r['label']=='v01']
        frame=read(prefix/'private_returns/PROFILE_CLOSE.json')
        prop,=[x for x in frame['events'] if x['request_id']==e['id']]
        p=Path(prop['private_file'])
        require(digest(p)==prop['private_sha256'] and read(prefix/'RESULT.json')['passed'],
                'old_software_equivalent_legible_capture_not_actual_original_verified_producer')
        p=read(p)
        stock=read(previous/'preflight/fixture/STOCK_CAPTURE_INDEX.json')['scenarios']['v01']['raw']
        c=read(verify(stock))
        tx,rx=(read(verify(e[k])) for k in ('tx','rx'))
        b,im=unpack(rx)
        return c,tx['params']['arguments'],core_optics(prefix,c,p,b,im),p,{'TX':e['tx'],'RX':e['rx']}
    else:
        family='gap_D' if label.startswith('v') else 'prior_native_replay_D'
        prefix=previous/'preflight/replays'/family
        path=prefix/label
        c=read(prefix/'CAPTURE.json')['scenarios'][label]
        require(read(prefix/'RESULT.json')['closed_process_exit']==0
                and all(digest(path/key)==hash_ for key,hash_ in a['archived_inputs'][label].items()),
                'previous_exact_actual_software_baseline_packet_digest_or_normal_close_changed')
    tx,rx=(read(path/f'{key}.bin') for key in ('TX','RX'))
    require(tx['id']==rx['id'] and tx['params']['name']=='human_eye_scene_observe','previous_actual_task_original_wire_id')
    args=tx['params']['arguments']
    if ordinary:
        require(set(args)=={'query','task_instruction'} and args['query']=={'mode':'active_observation'},
                'prior_user_natural_did_not_omit_image_and_detail_default_options')
    p=read(path/'PRODUCER.json')
    b,im=unpack(rx)
    return c,args,core_optics(prefix,c,p,b,im),p,{key:pin(path/f'{key}.bin') for key in ('TX','RX')}


def baseline_attribution(optical):
    near=optical['nearest']
    f=optical['delivered']
    mask,rgb=loc.mask_and_rgb(f['NPZ']['path'],near['target_index'],near['source_rows'][0])
    stat=loc.boundary(mask,rgb)
    return {'visible_source_pixels':stat['visible_source_pixels'],'target_boundary_edges':stat['target_boundary_edges'],
            'RGB_changed_edges':stat['RGB_changed_edges'],
            'target_pixels_with_RGB_contrast_at_least_24':stat['contrasting_target_boundary_pixels'],
            'raw_png':f['PNG']['sha256'],'source_npz_sha':f['NPZ']['sha256'],'frame_identity':f['frame_identity']}


def same_object_other_rows(cap,producer,optical,*,self_cover):
    target=optical['nearest']['target_index']
    idx=optical['nearest']['source_rows'][0]
    raster=optical['delivered']
    actual=raster['same_actual_camera_matrices']
    with np.load(raster['NPZ']['path'],allow_pickle=False) as n:
        offset=int(n['face_patch_offsets'][target])
        owners=n['owners']
        rows=n['triangle_ids']-offset
        same=(owners==target)&(rows!=idx)
        others=sorted(int(k) for k in np.unique(rows[same]))
        require(others,'same_owner_with_other_original_source_rows_directed_control_not_materialized')
        evidence={'actual_same_owner_other_original_rows':others,'other_same_owner_visible_pixels':int(same.sum())}
        if not self_cover:
            return evidence
        pixel=view.pixel
        projected=pixel.triangles(cap,actual,rot.old.dense.thin.side_map(cap))
        target_row,=[f for f in projected if f[:2]==(target,idx)]
        p0,l0=target_row[-4:-2],target_row[-2:]
        both=[]
        for y,x in np.argwhere(same):
            point=pixel.pixel_center(int(y),int(x))
            if not (p0[0]<=point[0]<=p0[1] and l0[0]<=point[1]<=l0[1]):
                continue
            need,_=pixel.nearest(point,[target_row])
            if need is None:
                continue
            owner=target,int(rows[y,x])
            f,_=pixel.nearest(point,projected)
            if f is not None and f[1:3]==owner and f[0]<need[0]:
                require(abs(float(f[0])-float(n['depth'][y,x]))<=1e-10,
                        'occluded_same_owner_row_first_depth_differs_from_actual_current_registered_raw_float64_pixels')
                both.append({'row':int(y),'column':int(x),'front_unselected_source_row':owner[1],
                             'target_actual_behind_depth_m_exact':str(need[0]),'actual_earlier_world_depth_m_exact':str(f[0])})
                if len(both)==4:
                    break
        if not both and self_cover:
            return {**evidence,'strict_self_hidden_selected_fragment_at_declared_emitted_pose':[]}
        return {**evidence,'strict_self_hidden_selected_fragment_at_declared_emitted_pose':both}


def original_work(p):
    return {k:v for k,v in p['work'].items() if not k.startswith('focus_locator_')}


def caller(folder,body,images,producer,cap,arm,expected):
    optics=base.frames(folder,producer,body,[images[1]],cap,base.nearest(cap,producer,body,expected))
    return {**optics,'locator':optical_locator(folder,arm,body,images,producer,optics),'existing_work':original_work(producer)}


def same_original_png_different_frames(left,right):
    f,g=(x['delivered'] for x in (left,right))
    require(f['PNG']['sha256']==g['PNG']['sha256'] and f['frame_identity']!=g['frame_identity']
            and f['NPZ']['sha256']!=g['NPZ']['sha256'] and f['same_actual_camera_matrices']!=g['same_actual_camera_matrices']
            and left['actual_source_pixel_counts'][-1]>=16 and right['actual_source_pixel_counts']==[0,0]
            and not right['locator']['present'],
            'equal_RGB_PNG_hashes_did_not_preserve_distinct_original_raster_source_visibility_shapes')
    replay_blocked=None
    if left['locator']['present']:
        expected=left['locator']['same_frame_source_binding']
        stale={**left['locator']['public_locator'],'source_frame_identity':g['frame_identity'],
               'source_image_ref':g['image_ref'],'source_arrays_sha256':g['NPZ']['sha256']}
        replay_blocked=reject(lambda:check_locator_binding(stale,expected))
    return {'old_original_PNG_sha256':f['PNG']['sha256'],'different_frame_identity':[f['frame_identity'],g['frame_identity']],
            'different_actual_NPZ':[f['NPZ']['sha256'],g['NPZ']['sha256']],'same_RGB_misattribution_rejected':replay_blocked,
            'original_current_source_pixels_each':[left['actual_source_pixel_counts'][-1],right['actual_source_pixel_counts'][-1]]}


def reject(check):
    try:
        check()
    except ValueError as error:
        return str(error)
    raise ValueError('adversarial_different_owner_or_current_source_binding_accepted')


def fixture(root):
    files,a=admission(root)
    bound=pin(root/'preflight/fixture/ASSET_BINDING.json')
    mark=read(bound['path'])
    require(mark['passed'] and mark['save_count']==mark['source_authoring_saves']==mark['rasters']==0
            and mark['reopened_source_exact'] and (mark['plan']['sha256'],mark['admission']['sha256'])==(PLAN,ADMIT),
            'new_or_mutated_fixture_not_admitted')
    for k in ('asset','ordinary_rail_asset','stock','requests','scopes','proof','authoring','prior_formal_source','reuse'):
        verify(mark[k])
    reuse=read(mark['reuse']['path'])
    old=read(verify(reuse['prior_binding']))
    require(reuse['passed'] and reuse['new_authoring_processes']==reuse['new_authoring_saves']==reuse['new_assets']==0
            and all(mark[key]==old[key] for key in ('asset','ordinary_rail_asset','stock','scopes','proof')),
            'fixture_was_not_same_prior_actual_owned_native_document')
    stock=read(mark['stock']['path'])['scenarios']
    requests=read(mark['requests']['path'])
    require(set(stock)=={'RAIL','h13','h14'} and requests['arguments']['h13']==requests['arguments']['h14']
            and set(requests['arguments'])=={'RAIL_NATURAL','h13','h14'},
            'same_public_instruction_open_closed_or_ordinary_control_changed')
    for name,m in stock.items():
        base.verify_capture(read(verify(m['raw'])),name,stock)
    for name in ('h13','h14'):
        signed=requests['actual_previous_ordinary'][name]
        tx=read(verify(signed['TX.bin']))
        verify(signed['RX.bin'])
        require(tx['params']['arguments']==requests['arguments'][name] and set(requests['arguments'][name])=={'query','task_instruction'}
                and requests['arguments'][name]['query']=={'mode':'active_observation'},
                'production_wire_did_not_preserve_earlier_ordinary_default_without_hidden_selection_or_pose')
    return {**files,'asset_binding':bound,'source_class_proof':mark['proof'],'same_prior_authoring':mark['reuse']},mark,stock,requests


def reopened(folder,wires,scored,end):
    report=read(folder/'IMAGE_REOPEN.json')
    labels=tuple((label,n) for label,w in wires.items() for n in w['exact_images'])
    require(labels==tuple((r['label'],r['content_block_index']) for r in report),
            'same_wire_text_openable_paths_did_not_cover_every_and_only_the_ordered_returned_native_PNGs')
    for r in report:
        label,n=r['label'],r['content_block_index']
        served=wires[label]
        exp=scored[label]['locator']
        raw=served['exact_images'][n]
        mark=exp['actual_original'] if n==1 else exp['actual_locator_png']
        require(r['public_rpc_id']==served['receipt']['id'] and r['mimeType']=='image/png' and r['png']==mark
                and Path(r['public_path'])==Path(mark['path']) and verify(mark).read_bytes()==raw
                and r['native_mcp_content_sha256']==mark['sha256']==sha256(raw).hexdigest()
                and end<=r['closed_slot_reopened_ns'] and r['reopened_ns']<=r['closed_slot_reopened_ns']
                and r['method']=='direct_local_file_from_public_metadata_no_new_tool',
                'original_or_auxiliary_output_not_the_actual_stated_local_path_opened_again_after_process_close')
        delivered=scored[label]['delivered']
        if n==1:
            require(r['kind']=='original' and (r['frame_identity'],r['image_ref'])==(delivered['frame_identity'],delivered['image_ref'])
                    and r['target_pixels']==delivered['winning_source_pixels'],
                    'raw_closed_original_png_deassociated_from_current_single_source_frame')
        else:
            require(r['kind']=='locator' and r['locator_binding']==exp['public_locator']
                    and (r['source_frame_identity'],r['source_image_ref'])==(delivered['frame_identity'],delivered['image_ref']),
                    'raw_closed_auxiliary_png_deassociated_from_current_single_source_frame')
    return report


def native(root,arm,f,*,replay):
    checks,mark,stock,requests=f
    folder=(root/'preflight/production_replay_qualification_verified' if replay else root/'slots')/arm
    mark_install,site=installed(root,arm)
    final,reg,idx,ready,closed=(read(folder/key) for key in
        ('RESULT.json','REGISTERED.json','WIRE_INDEX.json','HOST_READY.json','HOST_CLOSED.json'))
    phase=None if replay else pin(root/'preflight'/('FROZEN_BASELINE.json' if arm=='D' else 'FROZEN_CANDIDATE.json'))
    require(final['passed'] and not final['failures'] and final['blender_started'] is not replay
            and final['replay_only'] is replay and final['model']==reg['models']==0
            and tuple(final['actual_business_labels'])==tuple(reg['public_business'])==FORMAL
            and final['actual_business_calls']==6 and final['public_wire_calls']==len(idx)==8
            and reg['arm']==arm and reg['fixture']==checks['asset_binding'] and reg['installation']==mark_install
            and reg['stage']==('qualify' if replay else 'run') and reg['freeze']==phase
            and final['immutable_original_fixture']==mark['asset'] and final['immutable_ordinary_asset']==mark['ordinary_rail_asset'],
            'closed_original_execution_has_unadmitted_install_fixture_public_denominator_or_native_scope')
    close=base.native_close(folder,replay,site,mark,stock,ready,closed)
    tcp=flow.stock_tcp(folder,closed,pin,read,replay=replay)
    require(tuple(x['event']['scenario'] for x in tcp)==('RAIL','h13','h13','h13','h13','h14')
            and all(x['event']['command']=='capture' for x in tcp),'more_than_six_full_read_only_stock_geometry_transactions')
    for x in tcp:
        base.verify_capture(x['actual_stock_capture'],x['event']['scenario'],stock)
    wires=flow.public_transactions(folder,idx,pin,read,site['source_sha256'])
    trace=flow.verify_profile(folder,wires,pin,read,site)
    require(tuple(k for k,w in wires.items() if w['tx']['method']=='tools/call')==FORMAL,'ordinary_public_order_changed')
    exact_wires={}
    scores={}
    workload=read(folder/'ITINERARY_WORK.json')
    for label in FORMAL:
        w=wires[label]
        rec=w['receipt']
        body,images=unpack(read(verify(rec['rx'])))
        require(w['body']==body and list(images.values())==w['images'] and rec['image_blocks']==len(images)
                and not rec['rejected'],'raw_actual_public_MCP_attachment_count_or_original_body_changed')
        exact_wires[label]={**w,'exact_images':images}
        private=trace['observed'][rec['id']]
        prod=private['producer']
        actual=rot.old.matched_capture(tcp,w,replay)
        scope='RAIL' if label.startswith('RAIL') else 'h14' if label=='h14' else 'h13'
        base.verify_capture(actual,scope,stock)
        ax=w['tx']['params']['arguments']
        if label=='h13_EXPLICIT':
            q=ax['query']
            i,j=base.source_role(actual,body['facts']['focus'])
            ids=requests['explicit_h13_current_roles']
            require(ax=={'query':{'mode':'active_observation','objects':[{'id':ids['target']['host_id']}],
                    'focus':{'task_region':{'reference':{'id':ids['reference']['host_id']},'relation':'nearest_surface'}}}},
                    'explicit_current_task_control_supplied_more_than_the_two_original_current_object_roles')
            rot.old.known_selector(q['objects'][0],actual,i)
            rot.old.known_selector(q['focus']['task_region']['reference'],actual,j)
        else:
            ordinary=requests['arguments']['RAIL_NATURAL' if scope=='RAIL' else scope]
            require(ax==({**ordinary,'include_image':False} if label=='h13_NO_IMAGE' else ordinary),
                    'natural_actual_tool_supplied_signed_source_camera_or_selection_hint')
            i,j=base.native_roles(w,actual,scope,mark)
        require(workload[label]['private_producer']==private['file']
                and workload[label]['raster_completed']==prod['work']['raster_completed']
                and workload[label]['capture_calls']==prod['work']['capture_calls']==1
                and workload[label]['locator']==prod.get('focus_locator'),'postflight_work_receipt_not_same_actual_returned_producer')
        if label=='h13_NO_IMAGE':
            require(body['status']=='predicted' and not images and not body['frames'] and not prod['frames']
                    and 'focus_locator' not in prod and 'focus_locator' not in body
                    and prod['work']['raster_completed']==0 and body['facts']['focus']['sample'] is None,
                    'explicit_no_image_still_claimed_actual_image_frame_or_locator_work')
            row={'status':'predicted','actual_rasters':0,'nearest':base.nearest(actual,prod,body,(i,j)),
                 'locator':{'present':False,'work_and_cache':locator_work(prod,None)},'existing_work':original_work(prod)}
        elif label=='h13_WARM':
            earlier=scores['h13']
            require(body['status']=='complete' and prod['work']['raster_completed']==0 and prod['work']['frame_reuses']==1
                    and prod['work']['result_cache_hit'] and images==exact_wires['h13']['exact_images']
                    and body['facts']['focus']['sample']==wires['h13']['body']['facts']['focus']['sample']
                    and base.nearest(actual,prod,body,(i,j))==earlier['nearest'],
                    'repeat_exact_same_task_lost_closed_original_RGB_source_geometry_or_raster_reuse')
            row={**earlier,'actual_rasters':0,'existing_work':original_work(prod),
                 'locator':optical_locator(folder,arm,body,images,prod,earlier)}
            require(row['locator'].get('public_locator')==earlier['locator'].get('public_locator'),
                    'warm_reused_original_got_new_or_stale_locator_identity')
        else:
            row=caller(folder,body,images,prod,actual,arm,(i,j))
            require(row['actual_rasters']==(1 if scope=='RAIL' else 2)
                    and bool(row['first_valid_frame'])==(scope!='h14')
                    and (scope!='h14' or row['actual_source_pixel_counts']==[0,0])
                    and (scope!='RAIL' or (row['first_valid_frame']==1 and row['nearest']['distance_m']==.5))
                    and (scope=='RAIL' or row['nearest']['source_rows']==[0,0]),
                    'true_optical_native_control_first_or_second_valid_owned_point_or_closed_zero_wrong')
        scores[label]={**row,'actual_public_TX':rec['tx'],'actual_public_RX':rec['rx'],'raw_current_producer':private['file'],
                       'actual_public_wall_ns':rec['closed_ns']-rec['started_ns']}
    front=scores['h13']
    directed=scores['h13_EXPLICIT']
    require(front['nearest']==directed['nearest'] and base.raster_arrays_equal(front['delivered'],directed['delivered'])
            and front['delivered']['PNG']['sha256']==directed['delivered']['PNG']['sha256']
            and front['locator'].get('same_frame_source_binding')==directed['locator'].get('same_frame_source_binding'),
            'ordinary_task_roles_and_actual_explicit_current_geometry_do_not_resolve_same_nearest_pixels')
    audit=pin(folder/'probed/audit.jsonl')
    draws=sum(json.loads(line)['event']=='active_observation_render_attempt' for line in verify(audit).read_bytes().splitlines())
    reopens=reopened(folder,exact_wires,scores,close['closed_timestamp'])
    require(draws==sum(x['actual_rasters'] for x in scores.values())==7
            and final['originals_reopened']==5 and final['locators_reopened']==(3 if arm=='E' else 0)
            and final['file_reopens']==len(reopens)==final['originals_reopened']+final['locators_reopened'],
            'physical_two_frame_limit_or_attached_original_locator_postclose_reopens_not_proven')
    separation=same_original_png_different_frames(front,scores['h14'])
    return {'passed':True,'arm':arm,'formal_Blender':int(not replay),'models':0,'actual_rasters':draws,
            'business_calls':6,'public_stdio':len(idx),'stock_TCP':len(tcp),'closed_original_path_reads':5,
            'closed_locator_path_reads':final['locators_reopened'],'actual_elapsed_ns':final['complete_slot_ns'],
            'exact_install':mark_install,'frozen_phase':phase,'fixture':checks,'pilot_grade_avoids_image_generation':True,
            'cases':scores,'same_original_bytes_distinct_depth_owner_and_frame':separation,
            'raw_raster_audit':audit,'private_host_trace':trace['raw_receipt'],'post_close_byte_for_byte_original_and_locator':reopens,
            'last_actual_process':close,'closed_original_result':pin(folder/'RESULT.json'),**scripts()}


def archives(root):
    source,auth=admission(root)
    folder=root/'preflight/replays/archived_E'
    install,site=installed(root,'E')
    manifest=read(folder/'CAPTURE.json')['scenarios']
    requests=read(folder/'REQUESTS.json')
    result=read(folder/'RESULT.json')
    opened=read(folder/'STARTUP/initialize_RX.bin')['result']['_meta']['human_eye']
    child=read(folder/'CHILD_CLOSE.json')
    required=set(POSITIVES+NEGATIVES+('t08_multi_source','q03w_self','v01_clear'))
    require(result['passed'] and result['closed_process_exit']==0 and result['source_host_closed'] and child['passed']
            and result['public_envelopes']==len(required)+2 and result['host_reads']==len(required)
            and child['host_reads']==len(required) and child['source_host_closed']
            and result['formal_Blender']==result['model_calls']==0 and opened['source_kind']=='installed_distribution'
            and result['capture_sha256']==digest(folder/'CAPTURE.json') and result['request_sha256']==digest(folder/'REQUESTS.json')
            and opened['source_sha256']==site['source_sha256']
            and required==set(manifest)=={x['label'] for x in requests}==set(result['cases'])
            and len(requests)==len(required),'canonical_E_actual_installed_scoped_startup/EOFClose_or_exact_9_disclosed_cases')
    seen={}
    directed={}
    for i,m in enumerate(requests,3):
        case=m['label']
        p=folder/case
        prev_cap,prev_args,old,p_before,original=original_input(root,auth,case,ordinary=case in ('h13','h14'))
        cap=manifest[m['asset']]
        tx,rx=(read(p/f'{k}.bin') for k in ('TX','RX'))
        require(tx['id']==rx['id']==i and tx['method']=='tools/call' and tx['params']['name']=='human_eye_scene_observe'
                and tx['params']['arguments']==m['arguments']==prev_args and cap==prev_cap,
                'actual_candidate_geometry_or_ordinary_original_query_not_genuine_exact_replay/'+case)
        prod=read(p/'PRODUCER.json')
        body,images=unpack(rx)
        measure=core_optics(folder,cap,prod,body,images)
        aux=optical_locator(folder,'E',body,images,prod,measure)
        ledger=result['cases'][case]
        readback_residual=None
        before_work,after_work=original_work(p_before),original_work(prod)
        exact=same_origin(old,measure)
        if not exact and case=='v01_clear':
            readback_residual=clear_control_process_difference(old,measure,before_work,after_work)
            exact=True
        require(exact and measure['actual_rasters']==ledger['actual_rasters']<=2 and ledger['host_reads']==1
                and (readback_residual is not None or before_work==after_work),
                'new_locator_modified_original_actual_pose/nearest/PNG/NPZ/frames_or_existing_service_work/'+case)
        if case in POSITIVES+NEGATIVES:
            prior_metrics=baseline_attribution(old)
            expected=auth['base_metrics'][case]
            require(prior_metrics==expected and aux['present']==(case in POSITIVES)
                    and (case not in NEGATIVES or (measure['status']=='unknown' and measure['actual_source_pixel_counts']==[0,0])),
                    'actual_closed_case_claimed_new_visible_geometry_or_signed_prior_true_source_pixels_changed/'+case)
        if case=='t08_multi_source':
            require(aux['present'],'same_owner_multi_source_directed_case_requires_actual_locator')
            matched=same_object_other_rows(cap,prod,measure,self_cover=False)
            other=matched['actual_same_owner_other_original_rows'][0]
            spoof={**aux['public_locator'],'source_triangle_index':other}
            directed[case]={**matched,'same_owner_different_source_row_rejected':other,
                            'actual_validator_error':reject(lambda:check_locator_binding(spoof,aux['same_frame_source_binding']))}
        elif case=='q03w_self':
            first={**measure,'delivered':measure['constructed_frames'][0]}
            matched=same_object_other_rows(cap,prod,first,self_cover=True)
            require(not aux['present'] and matched['strict_self_hidden_selected_fragment_at_declared_emitted_pose']
                    and first['delivered']['winning_source_pixels']==0,'actual_unselected_same_owner_self_occlusion_not_located_in_original_SCENE')
            directed[case]=matched
        elif case=='v01_clear':
            require(not aux['present'] and aux['independent_original_rgb']['contrasting_target_boundary_pixels']>=4 and measure['status']=='complete',
                    'original_already_legible_native_geometry_should_still_return_only_original')
        seen[case]={**measure,'locator':aux,'previous_original':baseline_attribution(old),'original_D_raw':original,
                    'original_readback_float64_residual':readback_residual,
                    'actual_E_TX':pin(p/'TX.bin'),'actual_E_RX':pin(p/'RX.bin'),'actual_E_producer':pin(p/'PRODUCER.json')}
    return {'passed':True,'archived_disclosed_cases':len(required),'qualified_required_locator_cases':list(POSITIVES),
            'honest_closed_cases':list(NEGATIVES),'formal_Blender':0,'models':0,'new_blind_cases':0,
            'genuine_archived_original_pixels_unchanged':True,
            'artifact_original_D':pin(root/'preflight/BASE_CUSTODY.json'),'actual_installed_E_STDIO':pin(folder/'RESULT.json'),
            'actual_installed_E_process_closed':pin(folder/'CHILD_CLOSE.json'),'exact_candidate_install':install,
            'source_cases':seen,'directed_same_owner_and_self':directed,
            'same_PNG_different_frame_negative':same_original_png_different_frames(seen['h13'],seen['h14']),
            'label_specific_already_legible_control_scene_runtime_precision':seen['v01_clear']['original_readback_float64_residual'],
            'admission':source,**scripts()}


def clear_control_process_difference(before,after,old_work,new_work):
    old_first,old_final=before['constructed_frames']
    new_first,new_final=after['constructed_frames']
    require(before['nearest']==after['nearest'] and before['actual_source_pixel_counts']==after['actual_source_pixel_counts']
            and before['actual_source_pixel_counts']==[0,904] and before['status']==after['status']=='complete'
            and before['reason']==after['reason'] and before['first_valid_frame']==after['first_valid_frame']==2
            and all(x['PNG']['sha256']==y['PNG']['sha256'] and x['same_actual_camera_matrices']==y['same_actual_camera_matrices']
                    for x,y in ((old_first,new_first),(old_final,new_final)))
            and base.raster_arrays_equal(old_final,new_final),
            'prior_already_legible_control_first_and_final_native_selected_pose_geometry_and_source_shifted')
    with np.load(old_first['NPZ']['path'],allow_pickle=False) as x,np.load(new_first['NPZ']['path'],allow_pickle=False) as y:
        exact=('color','owners','triangle_ids','face_patch_offsets','display_object_mask')
        require(all(x[k].dtype==y[k].dtype and x[k].shape==y[k].shape and x[k].tobytes()==y[k].tobytes() for k in exact),
                'greatest_first_frame_depth_error_not_the_only_native_stock_archive_readback_precision_residual')
        a,b=x['depth'],y['depth']
        finite=np.isfinite(a)
        require(a.shape==b.shape and np.array_equal(finite,np.isfinite(b))
                and a[~finite].tobytes()==b[~finite].tobytes(),'first_frame_scene_readback_depth_finite_support_changed')
        differences=b[finite]-a[finite]
        maximum=float(np.max(np.abs(differences),initial=0))
        points=int(np.count_nonzero(differences))
    compressed=('NPZ_bytes','temporary_encoded_archive_bytes')
    require(maximum<=1e-15 and {k:v for k,v in old_work.items() if k not in compressed}==
                {k:v for k,v in new_work.items() if k not in compressed},
            'separate_original_disclosed_legible_control_has_more_than_sub_femtometre_initial_array_drift')
    return {'original_D_and_current_E_first_NPZ':[old_first['NPZ'],new_first['NPZ']],
            'max_absolute_initial_float64_depth_delta_m':maximum,'actual_finite_changed_depth_pixels':points,
            'original_color_owner_and_source_arrays_exact':True,'selected_delivered_final_arrays_bitwise_exact':True,
            'initial_scene_archive_compression_bytes':{k:[old_work[k],new_work[k]] for k in compressed}}


def paired(arms):
    require(set(arms)=={'D','E'},'two_closed_actual_arms_required')
    old,new=(arms[x]['cases'] for x in ('D','E'))
    for label in FORMAL:
        before,after=old[label],new[label]
        require(before['existing_work']==after['existing_work'] and before['status']==after['status']
                and before['actual_rasters']==after['actual_rasters'] and before['nearest']==after['nearest']
                and (label=='h13_NO_IMAGE' or same_origin(before,after)),
                'D_E_same_host_original_query_geometry_raw_original_or_acquisition_cost_changed/'+label)
    return {'original_activity_and_current_query_unchanged':True,
            'qualified_native_new_locators':[k for k,v in new.items() if v['locator']['present']],
            'ordinary_original_RAIL_pixels':new['RAIL_NATURAL']['actual_source_pixel_counts'],
            'same_natural_and_explicit_nearest_m':new['h13']['nearest']['distance_m'],
            'actual_closed_different_geometry_pixels':new['h14']['actual_source_pixel_counts'],
            'actual_paired_source_pngs_byte_unchanged':True,
            'actual_wall_ns':{k:v['actual_elapsed_ns'] for k,v in arms.items()},
            'actual_public_transaction_count':sum(v['public_stdio'] for v in arms.values()),
            'actual_original_rasters':sum(v['actual_rasters'] for v in arms.values()),
            'raster_budget_per_case':2,'formal_Blender':sum(v['formal_Blender'] for v in arms.values()),'models':0}


def qualification(root):
    f=fixture(root)
    arms={k:native(root,k,f,replay=True) for k in ('D','E')}
    return {'passed':True,'arms':arms,**paired(arms),'fixture':f[0],**scripts()}


def phase(root,arm,f):
    ack=pin(root/'preflight'/('FROZEN_BASELINE.json' if arm=='D' else 'FROZEN_CANDIDATE.json'))
    v=read(ack['path'])
    require(v['batch']==BATCH and v['stage']==('baseline' if arm=='D' else 'candidate')
            and v['asset_binding']==f[0]['asset_binding'] and v['baseline_installation']==installed(root,'D')[0]
            and v['candidate_installation']==installed(root,'E')[0] and all(x in v['inputs'] for x in scripts().values()),
            'formal_execution_not_admitted_with_same_immutable_grade_asset_installed_source_and_disclosed_request')
    for artifact in v['inputs']:
        verify(artifact)
    return ack,v


def formal(root,arm):
    f=fixture(root)
    a,_=phase(root,'D',f)
    depart=root/'slots'
    if arm=='D':
        return {**native(root,'D',f,replay=False),'closed_native_D_file_inventory':rot.old.past.closed_inventory(depart/'D')}
    b,admitted=phase(root,'E',f)
    audited=pin(root/'preflight/NATIVE_D_AUDIT.json')
    d=read(audited['path'])
    require(admitted['baseline_freeze']==a and admitted['baseline_audit']==audited and audited in admitted['inputs']
            and d['passed'] and d['arm']=='D' and d['models']==0 and d['formal_Blender']==1
            and d['frozen_phase']==a and d['fixture']==f[0]
            and all(d[k]==v for k,v in scripts().items())
            and d['closed_native_D_file_inventory']==rot.old.past.closed_inventory(depart/'D'),
            'exact_original_closed_native_D_audit_no_longer_byte_equal_or_frozen_against_candidate')
    rows={'D':d,'E':native(root,'E',f,replay=False)}
    return {'passed':True,'arms':rows,**paired(rows),'fixture':f[0],'admitted_candidate':b,
            'archived_installed_E_audit':pin(root/'preflight/ARCHIVED_AUDIT.json'),
            'both_software_closed_qualification':pin(root/'preflight/QUALIFICATION_D_E.json'),
            'prior_native_D_signed_complete_file_inventory_reused':audited,**scripts()}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    parser.add_argument('phase',choices=('archives','qualify','D','DE'))
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    root=args.root
    bind(root)
    if args.phase=='qualify':
        document=qualification(root)
    elif args.phase=='archives':
        document=archives(root)
    else:
        document=formal(root,args.phase)
    rot.old.save(args.output,document)
    print(json.dumps({'passed':True,'phase':args.phase,'artifact':pin(args.output)},ensure_ascii=False,allow_nan=False))


if __name__=='__main__':
    main()
