"""Audit the localized pixel probe from independently reconstructed evaluated source."""

import argparse
from collections import defaultdict
from fractions import Fraction as F
import importlib.util
import itertools
import json
from pathlib import Path

import numpy as np

BATCH = 'M4-NEAREST-FOCUS-LOCALIZED-PROBES-001'
PLAN = 'b7af401719a3f6ef2c865e0f1d1c4f121df81ce3194a5ecbf19515bc784bb674'
PREDECESSOR = 'M4-NEAREST-FOCUS-PARTIAL-SOURCE-001'
PRIOR_SHA = 'c9f690fdbb480dc41acc394f00876d785f9b7d3d7083dce55de73b6c96885bdc'
BASELINE = '8353ea93754c6c9b38816bcb8ee625a27a2de665'
RUNTIME = '6c2bcf21d68770f320ce9703cf8c2dcb8c2cef6b619392e940ef50c4ffc02e87'
WHEEL = 'ac5063ae00a7f499f258bfc18ff2d91d5bafe28c740067876df3c9d454756d86'
POSITIVE = ('p33', 'p34', 'CENTER_STRIP')
NEGATIVE = ('p37', 'OPAQUE')
CHANNEL = ('p33', 'p34', 'p37', 'CENTER_STRIP', 'OPAQUE')
PRIMARY = (*CHANNEL, 'VISIBLE', 'SEALED')
ORDER = ('p33', 'p33_WARM', 'p33_NO_IMAGE', *PRIMARY[1:])
CAL_COUNT = dict(zip(CHANNEL, (30,869,3,784,0), strict=True))
AREA = dict(zip(CHANNEL, map(F, ('1/128','1/16','1/2048','1/16','1/16')), strict=True))
RINGS = dict(zip(CHANNEL,(16,19,17,19,19), strict=True))
SOURCE = {
    'p33': ('holdout_inputs/p33.json', '3cb27e25533c114ae926ab78a3db861524893a7f87890ee2ed3221b02be09963'),
    'p34': ('holdout_inputs/p34.json', '50227e37a5e254c58c175c140d306627fe58395dc9c99da3a49ecedbba4a9961'),
    'p37': ('holdout_inputs/p37.json', '3b79d7980477cb2e21d3fb15c80ac5c86343c0f995e38dd096d8edaf3799fdfe'),
    'CENTER_STRIP': ('single_ray_controls/visible_narrow_strip/INPUT.json', '267c47f9497e863c7b0c6ab9dfeb80cc70fc835219d8581d0d19429391ed2e09'),
    'OPAQUE': ('single_ray_controls/visible_screen/INPUT.json', 'c9e82d5692f05f161edbc19d3fc86872db0c6b7f12a84d94609ca79bf71b87f0'),
}
OLD_COMPARISONS={'EXACT_PIXEL_PROBES.json':'0b61cdc45ace44d4da02ff2b71eac123f6d7f73cbce6e75d0896c395bb7bcce1',
                 'SAME_COUNT_LOCALIZED_GRID.json':'0d5c0fdb4fc66864fff4aceae74eba9b67b8a9c73ea850175f640fb7a994fded'}
RASTERS = 13
TOL = 2e-12
PRODUCER_FOLDER = 'localized_probes_product_controls/owned_call_replay'


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def bind(root):
    global prior, old, section, rect, thin, pixel, pin, read, require, original_selector
    previous = root.parent / PREDECESSOR
    file = previous/'postflight/frozen_sources/verification/m4_nearest_focus_partial_source_001/grade.py'
    prior = load_module(file, 'sealed_partial_source_grade')
    prior.bind_prior(previous)
    rect, old, thin, section = prior.rect, prior.old, prior.thin, prior.prior
    pin, read, require = prior.pin, prior.read, prior.require
    require(pin(file)['sha256']==PRIOR_SHA, 'previous_immutable_frame_checker_changed')
    pixel = load_module(Path(__file__).with_name('pixel_oracle.py'), 'localized_independent_pixel_oracle')
    prior.BATCH,prior.A_COMMIT,prior.A_RUNTIME,prior.A_WHEEL = BATCH,BASELINE,RUNTIME,WHEEL
    prior.ORDER,prior.NEGATIVE,prior.CORE = ORDER,NEGATIVE,()
    prior.live_truth,prior.describe_geometry = live_source,describe_geometry
    prior.grade_case_entry = grade_case_entry
    prior.actual_partial_geometry = lambda *args: None
    original_selector = prior.channel_probe
    prior.channel_probe = base_selection


def archived(root):
    previous = root.parent / PREDECESSOR / 'review/admin'
    original = {}
    for label,(relative,sha) in SOURCE.items():
        item = pin(previous/relative)
        require(item['sha256']==sha,'preceding_committed_geometric_input_changed/'+label)
        original[label] = {'pin':item,'original':read(item['path'])}
    return original


def current_rectangles(capture, case, label):
    oid,target = old.named(capture,case['target'])
    sid,shell = old.named(capture,case['housing'])
    corners = old.source_triangle(target,0)
    axis,sign = prior.normal_axis(corners)
    sections, wall_rows = section.recover_channel(shell,corners)
    require(sign==1 and len(sections)==RINGS[label] and len(wall_rows)==8*(len(sections)-1),
            'wrong_original_wall_layers/'+label)
    p,q,r,_ = sections[0]['corners_world_m']
    u,v = old.vsub(q,p),old.vsub(r,q)
    require(old.vdot(u,v)==0 and any(u) and any(v),'first_original_rim_not_rectangle/'+label)
    rings = []
    for station in sections:
        ids = {old.rational_point(shell['vertices'][i]):i for i in station['vertex_indices']}
        rings.append({'depth':station['depth'],**rect.local_rectangle(
            u,v,station['corners_world_m'],[ids[x] for x in station['corners_world_m']])})
    slab_faces = defaultdict(list)
    for row in wall_rows:
        face = set(shell['faces'][row])
        cuts = [i for i,ring in enumerate(rings) if face & set(ring['native_corners'])]
        require(len(cuts)==2 and cuts[1]==cuts[0]+1,'wall_face_connects_different_original_layers')
        j,k = cuts
        panels = [i for i in range(4) if face <= {
            layer['native_corners'][corner] for layer in rings[j:k+1] for corner in (i,(i+1)%4)}]
        require(len(panels)==1,'original_wall_face_bridges_different_sides')
        slab_faces[j,panels[0]].append(row)
    require(set(slab_faces)==set(itertools.product(range(len(rings)-1),range(4)))
            and all(len(rows)==2 for rows in slab_faces.values()),'original_slabs_are_missing_faces')
    for (k,i),rows in slab_faces.items():
        a,b = (old.source_triangle(shell,row) for row in rows)
        corners_side = {old.rational_point(shell['vertices'][ring['native_corners'][j]])
                        for ring in rings[k:k+2] for j in (i,(i+1)%4)}
        plane = prior.vector_triangle(a)
        require(set(a)|set(b)==corners_side and any(plane) and old.vdot(plane,prior.vector_triangle(b))>0
                and all(old.vdot(old.vsub(c,a[0]),plane)==0 for c in corners_side),
                'actual_wall_sides_are_not_original_paired_rectangular_planes')
        projection = prior.fan.dominant(plane)
        pa,pb = (prior.fan.oriented_projection(t,projection) for t in (a,b))
        require(not prior.fan.shares_positive_area(pa,pb),'positive_overlap_in_actual_wall_triangles')
    source = prior.source_window(corners,(u,v),rings,axis,sign)
    require(source['feasible_source_area_fraction']==AREA[label]
            and all(source['individual_positive_width'])
            and any(lo>=hi for lo,hi in source['full_target_slopes']),
            'previous_wide_window_or_actual_narrow_source_fraction_changed/'+label)
    return {'oid':oid,'wall_index':sid,'source_corners':corners,'sections':sections,'wall_source_rows':wall_rows,
            'axes':(u,v),'rings':rings,'paired_wall_rows':slab_faces,'source_window':source}


def live_source(capture,native,truth,archives):
    require(capture['source']=='blender' and capture['coordinate_frame']=='world' and capture['unit']=='m'
            and capture['host_identity']['capture_scope']=='complete_scene_meshes' and native['scale_length']==1,
            'actual_native_did_not_capture_current_complete_world')
    current = {o['name']:o for o in native['objects']}
    display = thin.side_map(capture)
    require(set(current)=={m['name'] for m in capture['meshes']},'different_live_mesh_set')
    for name,row in current.items():
        _,mesh = old.named(capture,name)
        g = row['evaluated']
        require(g['vertices_world']==mesh['vertices'] and g['triangles']==mesh['faces']
                and row['visible']==display[mesh['object_id']], 'reopened_mesh_or_display_changed/'+name)
    cases = {}
    for label in PRIMARY:
        case=truth['cases'][label]
        target,reference=(old.named(capture,case[key])[1] for key in ('target','reference'))
        winner,=case['expected_source_triangle_indices']
        axis,sign=prior.normal_axis(old.source_triangle(target,winner))
        gap=prior.exact_gap(target,reference,winner)
        require(winner==0 and gap==F(1,16)==F(case['distance_exact_m'])**2,'actual_task_nearest_source_changed/'+label)
        item={'normal_axis':axis,'normal_sign':sign,'gap_squared_m2':str(gap)}
        if label in CHANNEL:
            data=archives[label]['original']
            shift=old.rational_point(case['translation_m'])
            original=data['capture']
            saved=thin.side_map(original)
            names={'Piece':case['target'],'Reference':case['reference'],'Shell':case['housing']}
            if label in ('CENTER_STRIP','OPAQUE'):
                names['Screen']=case.get('screen') or next(
                    name for name in current if name.startswith('Screen') and case['target'].split(' ',1)[1] in name)
            for before,after in names.items():
                _,o=old.named(original,before)
                new_id,m=old.named(capture,after)
                row=current[after]
                local=[[thin.float32(x) for x in p] for p in o['vertices']]
                world=[[float(x+d) for x,d in zip(old.rational_point(p),shift,strict=True)] for p in local]
                mat=np.eye(4)
                mat[:3,3]=shift
                require(o['faces']==m['faces'] and row['evaluated']['vertices_local_m']==local
                        and m['vertices']==world and row['matrix_world']==mat.tolist()
                        and display[m['object_id']]==saved[o['object_id']],
                        'archived_evaluated_order_transform_or_display_changed/'+label+'/'+before)
                if before=='Screen':
                    require(display[m['object_id']],'actual_screen_not_in_display')
                    item['screen_index']=new_id
            item.update(current_rectangles(capture,case,label),archived_source=archives[label]['pin'])
        else:
            item['actual_control_panels']=sorted(old.prove_panel_bound(capture,n,p) and n for n,p in case['panels'].items())
        cases[label]=item
    return cases


def describe_geometry(cases):
    for label in CHANNEL:
        q=cases[label]
        report=prior.geometry_report(q)
        for k in ('source_corners','axes','rings','paired_wall_rows','source_window','sections','wall_source_rows'):
            del q[k]
        q['actual_geometry']=report
    return cases


def base_selection(arm,label,work,stages,second):
    if second is None:
        return original_selector('A',label,work,stages,second)
    p=stages['focus_view_direction_selection']
    local=p.get('rectangular_channel',{}).get('localized_probe')
    if local and local.get('selected_candidate'):
        choice=max(p['votes'],key=p['votes'].__getitem__)
        # The previous verifier certifies the unchanged uniform phase. The new
        # selected physical pose is checked separately against the raw probe trace.
        older={**p,'chosen_candidate':choice}
        previous=original_selector('A',label,work,{**stages,'focus_view_direction_selection':older},
                                  {'target_to_eye_unit':p['directions_world'][choice]})
        previous['uniform_chosen_candidate']=choice
        previous['chosen_candidate']=p['chosen_candidate']
        previous['reason']=p['reason']
        require(np.allclose(p['directions_world'][p['chosen_candidate']],second['target_to_eye_unit'],
                            rtol=0,atol=TOL),'localized_physical_focus_unit_turned_differently')
        return previous
    return original_selector('A',label,work,stages,second)


def grade_case_entry(arm,label,scope,tx,rx,producer,capture,rtt,truth,proof,previous,raster_events):
    require(label==ORDER[len(previous)] and type(rtt) is int and rtt>=0,'current_case_order_or_phase_clock')
    prefix=prior.slit.case_prefix(label)
    source=proof[prefix]
    body=prior.audit_call(arm,label,scope,tx,rx,producer,capture,rtt,truth['cases'][prefix],source)
    require(body['actual_rasters']==raster_events<=2,'actual_physical_draw_count')
    if label.endswith('_WARM'):
        earlier=previous[prefix]
        require(all(body[key]==earlier[key] for key in ('delivered','constructed_frames','nearest')),
                'warm_read_replaced_same_source_pose_or_png')
    body['localized_verification']=probe_audit(arm,label,producer,capture,source,body)
    return body


def audit_native_proposals(rectangle, source, capture, label):
    paths=[entry for entry in rectangle['paths'] if entry['object_index']==source['wall_index']]
    require(len(paths)==1,'no_unique_actual_task_wall_path/'+label)
    path,=paths
    part=path['partial_source']
    require(path['state']=='partial_slope_window' and part['state']=='positive_area_support'
            and F(part['feasible_source_area_fraction_exact'])==AREA[label]
            and path['wall_source_triangle_indices']==source['wall_source_rows']
            and path['wall_faces_checked']==8*(RINGS[label]-1)
            and path['layers_checked']==len(path['stations'])==RINGS[label]
            and path['target_layer_pairs_checked']==3*RINGS[label],
            'uniform_or_local_candidates_lack_current_actual_positive_source_geometry/'+label)
    wall=capture['meshes'][source['wall_index']]
    origin=old.rational_point(path['origin_world_m'])
    basis=list(map(old.rational_point,path['basis_world_exact']))
    require(all(any(v) for v in basis) and all(old.vdot(a,b)==0 for a,b in itertools.combinations(basis,2)),
            'reported_rectangular_basis_not_orthogonal')
    dual=[tuple(c/old.vdot(v,v) for c in v) for v in basis]
    for reported,layer in zip(path['stations'],source['sections'],strict=True):
        ids=reported['source_vertex_indices']
        require(len(ids)==4 and set(ids)==set(layer['vertex_indices']),'wrong_current_mouth_vertex_provenance')
        coords=[tuple(old.vdot(old.vsub(old.rational_point(wall['vertices'][i]),origin),v) for v in dual) for i in ids]
        z,={c[2] for c in coords}
        u,v=zip(*(p[:2] for p in coords),strict=True)
        require(tuple(map(F,reported['uv_bounds_exact']))==(min(u),max(u),min(v),max(v))
                and F(reported['depth_exact'])==z,'reported_lateral_constraint_does_not_match_real_current_mouth')
    reported=rectangle['partial_source']
    parts=[r['partial_source'] for r in rectangle['paths'] if 'partial_source' in r]
    require(all(reported[k]==sum(p[k] for p in parts) for k in ('constraints_checked','polygon_vertex_visits'))
            and 0<reported['constraints_checked']<=2048 and 0<=reported['polygon_vertex_visits']<=8192
            and 3<=part['polygon_vertices_peak']<=64,'retained_source_subarea_work_invalid')
    return path


def match_pixels(frame,rows):
    with np.load(frame['NPZ']['path'],allow_pickle=False) as f:
        offsets=f['face_patch_offsets']
        for reported in rows:
            y,x=(reported[k] for k in ('row','column'))
            oid,rid=(reported[k] for k in ('owner_object_index','owner_source_triangle_index'))
            if oid is None:
                require(int(f['owners'][y,x])<0 and int(f['triangle_ids'][y,x])<0,
                        'probe_empty_sample_has_actual_delivered_owner')
            else:
                require(int(f['owners'][y,x])==oid and int(f['triangle_ids'][y,x])==offsets[oid]+rid
                        and np.isclose(f['depth'][y,x],reported['depth_m'],rtol=0,atol=5e-10),
                        'localized_projected_sample_different_from_actual_frame_source_or_depth')


def observed_probe_pose(label,candidate,row,capture,source,uniform_votes):
    pose=row['pose']
    old.verify_pose({'view_name':candidate,'pose':pose})
    shape=pixel.support(source['source_corners'],source['sections'],pose)
    require(abs(pixel.area(shape))>0,'localized_camera_has_no_positive_actual_patch_support/'+label)
    published=[tuple(map(F,c)) for c in row['projected_support_xy_px_exact']]
    # Projection of both independently reconstructed convex supports may round
    # at the binary64 view boundary. Every sample must still be strictly inside
    # the independently recovered exact support and hit real current geometry.
    a,b=abs(pixel.area(shape)),abs(pixel.area(published))
    overlap=abs(pixel.area(pixel.intersection(published,pixel.boundary(shape))))
    require(a>0 and b>0 and float(max(a,b)-overlap)<=max(1e-7,float(a)*2e-9),
            'published_local_support_is_not_same_camera_original_face_and_all_mouths/'+label)
    displayed=thin.side_map(capture)
    original=pixel.triangles(capture,pose,displayed)
    target=(source['oid'],0)
    uniform=pixel.uniform_positions(pose)
    uniform_hits=sum(hit is not None and hit[1:3]==target
                     for hit,_ in (pixel.nearest(pixel.pixel_center(*k),original) for k in uniform))
    require(len(set(uniform))==64 and uniform_hits==uniform_votes==0,'uniform_grid_was_not_genuinely_zero/'+label)
    samples=row['samples']
    pairs=[(k['row'],k['column']) for k in samples]
    width,height=pose['size_px']
    require(len(pairs)==len(set(pairs)) and not (set(pairs)&set(uniform))
            and all(type(y) is int and type(x) is int and 0<=y<height and 0<=x<width for y,x in pairs)
            and all(pixel.inside(pixel.pixel_center(*pair),shape,strict=True) for pair in pairs),
            'localized_budget_includes_unbound_duplicate_or_old_uniform_pixel/'+label)
    ties=0
    for r,k in zip(samples,pairs,strict=True):
        first,equal=pixel.nearest(pixel.pixel_center(*k),original)
        indices=(r['owner_object_index'],r['owner_source_triangle_index'])
        if first is None:
            require(indices in ((None,None),(-1,-1)) and r['depth_m'] is None and not r['target_hit'],
                    'unowned_pixel_claimed_real_current_nearest')
        else:
            tied_target={(h[1],h[2])==target for h in equal}
            ties+=len(equal)>1
            admissible={(h[1],h[2]) for h in equal}
            require(indices in admissible and len(tied_target)==1
                    and abs(float(first[0])-r['depth_m'])<=5e-10 and r['target_hit']==(indices==target),
                    'failed_exact_localized_nearest_source_and_depth/'+label+str(k))
    hits=sum(k['target_hit'] for k in samples)
    excluded=set(uniform)
    lo=[max(0,min(p[i] for p in shape).__floor__()-1) for i in (0,1)]
    hi=[min(size-1,max(p[i] for p in shape).__ceil__()+1) for i,size in enumerate((width,height))]
    expected=sum((y,x) not in excluded and pixel.inside(pixel.pixel_center(y,x),shape,strict=True)
                 for y in range(lo[1],hi[1]+1) for x in range(lo[0],hi[0]+1))
    require(row['eligible_pixel_centres']==expected>=len(samples) and row['hits']==hits,
            'candidate_eligible_lattice_or_actual_hit_accounting_invalid/'+label+'/'+candidate)
    return {'samples_checked':len(samples),'hits':hits,'uniform_grid_hits':uniform_hits,
            'independent_eligible_centres':expected,
            'display_projected_triangles':len(original),'equal_source_depth_samples':ties,
            'certified_same_camera_original_source_area_px2':str(a/2),
            'owners':pixel.summarize_owners(samples),'sample_rows':samples}


def probe_audit(arm,label,producer,capture,source,body):
    stages=producer['stages']
    selection=stages.get('focus_view_direction_selection',{})
    rectangle=selection.get('rectangular_channel',{})
    local=rectangle.get('localized_probe')
    if label not in CHANNEL:
        require(local is None,'localized_attempt_outside_cold_partial_source/'+label)
        return None
    path=audit_native_proposals(rectangle,source,capture,label)
    votes=selection['votes']
    directions=dict((k,v) for k,v in votes.items() if k in rectangle['candidates'])
    require(len(directions)==3 and rectangle['probe_views']==3 and rectangle['probe_samples']==192
            and not any(votes.values()),'old_uniform_candidates_do_not_all_have_zero_votes/'+label)
    evidence={'native_wall_rows':len(source['wall_source_rows']),'native_sections':RINGS[label],
              'positive_source_area_fraction':path['partial_source']['feasible_source_area_fraction_exact'],
              'uniform_camera_votes':votes,'uniform_grid_views':len(votes),'uniform_grid_samples':64*len(votes)}
    if arm=='A':
        require(local is None and selection['chosen_candidate']=='NORMAL' and body['first_valid_frame'] is None
                and not any(k.startswith('focus_localized_probe') for k in producer['work']),
                'old_baseline_localized_or_overlooked_zero_vote_contract')
        return evidence
    require(local is not None and local['sample_limit']==64 and local['minimum_hits']==16
            and set(local['candidates'])==set(local['uniform_poses'])==set(directions)
            and local['uniform_votes']==directions,
            'new_localized_sampling_contract_changed/'+label)
    actual={}
    camera_pixels=set()
    for name,row in local['candidates'].items():
        require(np.allclose(row['pose']['target_to_eye_unit'],selection['directions_world'][name],rtol=0,atol=TOL)
                and rectangle['candidates'][name]['object_index']==source['wall_index']
                and rectangle['candidates'][name]['proposal_scope']=='partial_source'
                and local['uniform_poses'][name]==row['pose'],
                'sample_pose_or_actual_native_geometry_scope_crossed/'+label+'/'+name)
        actual[name]=observed_probe_pose(label,name,row,capture,source,directions[name])
        signature=old.fingerprint({k:row['pose'][k] for k in ('view_matrix','projection_matrix','size_px')})
        for sample in row['samples']:
            cursor=signature,sample['row'],sample['column']
            require(cursor not in camera_pixels,'duplicate_physical_camera_pixel_budget/'+label)
            camera_pixels.add(cursor)
    total=sum(x['samples_checked'] for x in actual.values())
    work=producer['work']
    require(total==local['samples_checked']==work['focus_localized_probe_samples'] and 0<=total<=64
            and work['focus_localized_probe_hits']==sum(q['hits'] for q in actual.values())
            and work['focus_total_probe_samples']==evidence['uniform_grid_samples']+total,
            'aggregate_camera_pixel_limit_exceeded_or_wrong_separate_uniform_count/'+label)
    chosen=local.get('selected_candidate')
    eligible=[name for name,c in actual.items() if c['hits']>=16]
    if label in POSITIVE:
        require(chosen in eligible and eligible==[chosen] and selection['chosen_candidate']==chosen
                and selection['reason']=='rectangular_channel_localized_probe_ahead'
                and body['first_valid_frame']==2 and body['delivered']['view']=='FOCUS'
                and body['actual_channel_ray']['actual_sections_crossed']==RINGS[label],
                'same_candidate_or_actual_focal_frame_did_not_supply_required_true_source_evidence/'+label)
        candidate=local['candidates'][chosen]
        frame=producer['constructed_frames'][1]['pose']
        require({k:v for k,v in candidate['pose'].items() if k!='name'}
                =={k:v for k,v in frame.items() if k!='name'},'tested_pixels_and_actual_delivered_camera_are_different')
        match_pixels(body['delivered'],actual[chosen]['sample_rows'])
        if label=='CENTER_STRIP':
            require(any(any(k.split('/')[0]==str(source['screen_index']) for k in r['owners'])
                        for r in actual.values()),'center_strip_control_did_not_sample_actual_foreground_blocker')
    else:
        require(not eligible and chosen is None and selection['chosen_candidate']=='NORMAL'
                and body['first_valid_frame'] is None and body['status']=='unknown',
                'subthreshold_or_opaque_control_published_false_witness/'+label)
        if label=='OPAQUE':
            require(all(row['hits']==0 for row in actual.values()) and
                    any(any(k.split('/')[0]==str(source['screen_index']) for k in row['owners'])
                        for row in actual.values()),'visible_opaque_blocker_not_independently_sampled')
        else:
            require(all(c['independent_eligible_centres']<16 for c in actual.values()),
                    'subthreshold_control_did_not_exercise_true_lattice_count')
    return {**evidence,'localized_stage_state':local['state'],'localized_samples':total,
            'confirmed_distinct_pixels_by_camera':actual,'selected_candidate':chosen}


def load_inputs(root):
    folder=root/'preflight/fixture'
    fixture={key:pin(folder/name) for key,name in (
             ('blend','main.blend'),('truth','TRUTH.json'),('requests','REQUESTS.json'),
             ('source','CURRENT_SOURCE.json'),('asset_binding','ASSET_BINDING.json'))}
    truth,corpus,native=(read(fixture[key]['path']) for key in ('truth','requests','source'))
    require(root.name==BATCH and pin(root/'preflight/ADMIN_PLAN.md')['sha256']==PLAN
            and truth['asset_sha256']==fixture['blend']['sha256'] and tuple(row['label'] for row in corpus)==ORDER,
            'wrong_fixed_plan_fixture_or_call_sequence')
    return fixture,truth,corpus,native,archived(root)


def calibrate(root):
    fixture,truth,_,native,retained=load_inputs(root)
    folder=root/'preflight/localized_calibration'
    capture=read(folder/'CAPTURE.json')
    proof=live_source(capture,native,truth,retained)
    evidence=read(folder/'RESULT.json')
    require(evidence['passed'] and evidence['Blender']==evidence['models']==0
            and evidence['runtime_sources']==RUNTIME and evidence['actual_calibration_rasters']==5
            and evidence['capture']==pin(folder/'CAPTURE.json'),'current_independent_guide_not_actual_installed_or_not_same_capture')
    records={}
    from PIL import Image
    display=thin.side_map(capture)
    preceding=root.parent/PREDECESSOR/'review/admin'
    historical_comparisons={key:pin(preceding/key) for key in OLD_COMPARISONS}
    require(all(historical_comparisons[k]['sha256']==sha for k,sha in OLD_COMPARISONS.items()),
            'old_actual_pixel_and_uniform_arrays_reference_changed')
    former_names={'p33':'calibration/p33','p34':'calibration/p34','p37':'calibration/p37',
                  'CENTER_STRIP':'single_ray_controls/visible_narrow_strip','OPAQUE':'single_ray_controls/visible_screen'}
    offsets=list(itertools.accumulate((len(m['faces']) for m in capture['meshes']),initial=0))
    for label,count in CAL_COUNT.items():
        item=pin(folder/label/'FRAME.json')
        raw=read(item['path'])
        frame=raw['frame']
        anchor=raw['sample'].get('sampled_pixel')
        historical=pin(preceding/former_names[label]/'FRAME.json')
        original=read(historical['path'])
        original=original.get('frame',original)
        png,npz=(pin(frame[name]) for name in ('image_path','arrays_path'))
        require(item==evidence['cases'][label]['frame_record'] and png['sha256']==frame['image_sha256']==original['image_sha256']
                and npz['sha256']==frame['arrays_sha256']
                and raw['work']['raster_attempts']==raw['work']['raster_completed']==1,
                'new_guide_image_or_calibrated_original_changed/'+label)
        direction,view,projection=old.verify_pose(frame)
        orig=proof[label]
        oid=orig['oid']
        with np.load(npz['path'],allow_pickle=False) as f, Image.open(png['path']) as image:
            mask=(f['owners']==oid)&(f['triangle_ids']==offsets[oid])&np.isfinite(f['depth'])&(f['depth']>0)
            require(np.array_equal(np.asarray(image),f['color']) and len(np.nonzero(mask)[0])==count
                    ==raw['confirmed_source_pixels'] and f['face_patch_offsets'].tolist()==offsets,
                    'actual_threshold_guide_pixels_not_genuine_current_source_mask/'+label)
            projected=pixel.triangles(capture,frame['pose'],display)
            uniform=pixel.uniform_positions(frame['pose'])
            votes=[pixel.nearest(pixel.pixel_center(*p),projected)[0] for p in uniform]
            for i,(y,x) in enumerate(uniform):
                require((votes[i] is not None and votes[i][1:3]==(oid,0))==bool(mask[y,x]),
                        'independent_current_uniform_label_not_equal_to_raster_owned_source')
            require(all(v is None or v[1:3]!=(oid,0) for v in votes),'calibrated_reference_uniform_grid_was_not_zero')
            verified={'NPZ':npz,'winning_source_pixels':count}
            ray=None
            if count:
                y,x=(anchor[n] for n in ('row','column'))
                require(mask[y,x] and anchor['source_triangle_index']==0,'guide_source_not_actual_anchor')
                ys,xs=np.nonzero(mask)
                old.check_point_cloud(old.pixel_points(ys,xs,f['depth'],view,projection),orig['source_corners'])
                point=old.pixel_points(np.asarray([y]),np.asarray([x]),f['depth'],view,projection)[0]
                ray=prior.ray_unblocked(old.rational_point(point),old.rational_point(direction),orig['sections'],capture,oid,0)
            else:
                require(anchor is None,'zero_pixel_opaque_calibration_claimed_anchor')
            if label in ('CENTER_STRIP','OPAQUE'):
                shadow=[tuple(map(F,p)) for p in capture['meshes'][orig['screen_index']]['vertices']]
                screen_outline=pixel.boundary(pixel.project(shadow,frame['pose']))
                shape=pixel.support(orig['source_corners'],orig['sections'],frame['pose'])
                # This is the midpoint of the independent channel patch's
                # projected bounding boxes, not a producer image annotation.
                middle=tuple((min(p[i] for p in shape)+max(p[i] for p in shape))/2 for i in range(2))
                pair=(int(middle[1]),int(middle[0]))
                front,_=pixel.nearest(pixel.pixel_center(*pair),projected)
                require(pixel.inside(middle,screen_outline,strict=True) and front[1]==orig['screen_index'],
                        'central_or_opaque_calibration_screen_not_actual_first_depth')
                if label=='OPAQUE':
                    require(all(pixel.inside(p,screen_outline) for p in shape),'actual_opaque_screen_leaves_projected_channel_area')
        records[label]={'raw':item,'historical_raw':historical,'initial_png':png,'arrays':npz,
                        'pixels':count,'uniform_actual_source_hits':0,'actual_ray':ray,
                        'same_frame_evidence':prior.pixel_tiers(frame,verified,capture,oid)}
    return {'passed':True,'formal_Blender':0,'models':0,'already_generated_guide_rasters':5,
            'same_scene_capture':pin(folder/'CAPTURE.json'),'guide':pin(folder/'RESULT.json'),
            'preceding_independent_exact_pixel_and_64_centre_controls':historical_comparisons,
            'cases':records,'geometry':describe_geometry(proof),'fixture':fixture,'audit_script':pin(__file__),
            'oracle':pin(pixel.__file__),'prior_grader':pin(prior.__file__)}


def compare(a,b):
    require(a['tool_directory_sha256']==b['tool_directory_sha256'],'public_tool_catalog_changed')
    output={}
    for label in PRIMARY:
        l,r=(arm['cases'][label] for arm in (a,b))
        require(l['nearest']==r['nearest'],'current_nearest_or_points_changed/'+label)
        paired=2 if label in (*NEGATIVE,'SEALED') else 1
        for x,y in zip(l['constructed_frames'][:paired],r['constructed_frames'][:paired],strict=True):
            require(x['target_to_eye_unit']==y['target_to_eye_unit'] and x['PNG']['sha256']==y['PNG']['sha256'],
                    'older_pose_or_original_first_png_changed/'+label)
            with np.load(x['NPZ']['path'],allow_pickle=False) as u,np.load(y['NPZ']['path'],allow_pickle=False) as v:
                require(all(u[k].tobytes()==v[k].tobytes() for k in ('color','depth','owners','triangle_ids','face_patch_offsets')),
                        'older_pose_constructed_npz_bytes_changed/'+label)
        if label in CHANNEL:
            require(l['localized_verification']['uniform_camera_votes']==r['localized_verification']['uniform_camera_votes'],
                    'uniform_routing_or_real_voting_work_changed/'+label)
        output[label]={'unchanged_paired_earlier_pose_png_and_arrays':paired,
                       'A_first_valid_frame':l['first_valid_frame'],'B_first_valid_frame':r['first_valid_frame']}
    return output


def offline(root,arm_order):
    fixture,truth,corpus,native,retained=load_inputs(root)
    basedir=root/'preflight'/PRODUCER_FOLDER
    answers={}
    for arm in arm_order:
        d=basedir/arm
        capture=read(d/'CAPTURE.json')
        binding=pin(d/'CAPTURE.json')
        require(binding['sha256']==pin(root/'preflight/localized_calibration/CAPTURE.json')['sha256'],
                'qualification_did_not_use_exact_same_current_native_geometry')
        proof=live_source(capture,native,truth,retained)
        receipt,close=(read(d/x) for x in ('RESULT.json','CHILD_CLOSE.json'))
        require(receipt['closed_process_exit']==receipt['formal_Blender']==receipt['model_calls']==0
                and close['passed'] and close['source_host_closed'] and receipt['source_host_closed']
                and close['host_reads']==receipt['host_reads']==len(ORDER)
                and tuple(q['label'] for q in close['events'])==ORDER
                and all(all(receipt['cases'][q['label']][k]==v for k,v in q.items()) for q in close['events'])
                and receipt['public_envelopes']==len(ORDER)+2 and receipt['capture_sha256']==binding['sha256']
                and set(receipt['cases'])==set(ORDER),'software_replay_not_actual_closed_public_path')
        start=d/'STARTUP'
        headers={n:pin(start/n) for n in ('initialize_TX.bin','initialize_RX.bin','tools_list_TX.bin','tools_list_RX.bin')}
        initial=read(start/'initialize_RX.bin')
        catalog=read(start/'tools_list_RX.bin')
        for method,name,reply in [('initialize','initialize',initial),('tools/list','tools_list',catalog)]:
            tx=read(start/(name+'_TX.bin'))
            require(tx['method']==method and tx['id']==reply['id'],'offline_actual_public_header_order')
        identity=initial['result']['_meta']['human_eye']
        require(arm=='B' or identity['source_kind']=='installed_distribution' and identity['source_sha256']==RUNTIME,
                'software_A_not_actual_fixed_installed_A')
        tools=catalog['result']['tools']
        require([row['name'] for row in tools].count('human_eye_scene_observe')==1,'no_actual_ordinary_public_observation')
        cases={}
        originals={}
        for row in corpus:
            label=row['label']
            q=d/label
            p=receipt['cases'][label]
            tx,rx,producer=(read(q/n) for n in ('TX.bin','RX.bin','PRODUCER.json'))
            require(tx['params']['arguments']==row['arguments'],'offline_exact_public_parameters_differ')
            cases[label]=grade_case_entry(arm,label,d,tx,rx,producer,capture,p['elapsed_ns'],truth,proof,cases,p['actual_rasters'])
            originals[label]={n:pin(q/n) for n in ('TX.bin','RX.bin','PRODUCER.json')}
            views=[x['view'] for x in cases[label]['constructed_frames']] if p['actual_rasters'] else []
            require([x['view'] for x in p['raster_events']]==views
                    and originals[label]['TX.bin']['bytes']==p['request_bytes'] and originals[label]['RX.bin']['bytes']==p['response_bytes'],
                    'software_physical_raster_or_closed_public_wire_inventory')
        require(sum(x['actual_rasters'] for x in cases.values())==RASTERS,'offline_raster_denominator_changed')
        answers[arm]={'closed_software_receipt':pin(d/'RESULT.json'),'reopened_capture':binding,
                      'raw_case_evidence':originals,'formal_case_results':cases,
                      'actual_public_header':headers,'tool_directory_sha256':old.fingerprint(tools),
                      'actual_software_runtime':identity}
    if arm_order=='AB':
        compare({**answers['A'],'cases':answers['A']['formal_case_results']},
                {**answers['B'],'cases':answers['B']['formal_case_results']})
    return {'passed':True,'scope':'actual public stdio and original software-render evidence, no native Blender process',
            'arms':answers,'offline_actual_rasters':RASTERS*len(arm_order),'formal_Blender':0,'models':0,
            'audit_script':pin(__file__),'oracle':pin(pixel.__file__),'fixture':fixture}


def qualification(root,freeze,arms):
    key='OFFLINE_FULL_CASE_QUALIFICATION_'+arms+'.json'
    item=pin(root/'preflight'/key)
    result=read(item['path'])
    require(item==freeze['software_qualification'] and item in freeze['inputs']
            and result['passed'] and result['audit_script']==pin(__file__) and result['oracle']==pin(pixel.__file__)
            and result['offline_actual_rasters']==RASTERS*len(arms)
            and result['formal_Blender']==result['models']==0 and set(result['arms'])==set(arms),
            'formal_registration_does_not_bind_real_closed_common_software_case_rubric')
    return result


def verify_offline_controls(root,cfg,runtime):
    for key in ('software_qualification','regression','deadline_control'):
        item=cfg[key]
        require(pin(item['path'])==item,'candidate_control_changed/'+key)
    sw=qualification(root,cfg,'AB')
    deadline=read(cfg['deadline_control']['path'])
    require(deadline['passed'] and deadline['identity']==runtime
            and deadline['zero_blender'] and deadline['zero_models'] and deadline['real_process_exit']==0
            and deadline['expiry']['budget_stage']=='focus_before_localized_probes'
            and deadline['capture_generation_increased']
            and deadline['frames_by_id']=={'expires_after_scene':['SCENE'],'recovered':['FOCUS'],
                 'same_request':[],'next_generation':['SCENE','FOCUS'],'next_generation_warm':[]},
            'candidate_localized_deadline_recovery_and_new_epoch_raw_contract_conflict')
    regression=read(cfg['regression']['path'])
    expected={'r17':(1174,2),'r20':(1066,2),'h13':(33775,2),'v71':(25399,2),'VISIBLE':(25279,1)}
    require(regression['passed'] and regression['runtime_source_sha256']==runtime
            and regression['zero_Blender'] and regression['zero_models'] and regression['raster_count']==9
            and set(regression['cases'])==set(expected),'candidate_installed_prior_exact_replay_or_denominator_conflict')
    for label,(pixels,rasters) in expected.items():
        row=regression['cases'][label]
        require(row['pixels']==pixels and row['actual_rasters']==rasters and row['worker_exit']==0
                and row['same_pose_images_arrays_and_nearest'],'candidate_changed_previous_positive_pose_or_source/'+label)
    return {'deadline':cfg['deadline_control'],'previous_accepted_views':cfg['regression'],
            'common_qualification':cfg['software_qualification'],'offline_current_rasters':sw['offline_actual_rasters']}


def run(root,phase):
    fixture,truth,corpus,native,retained=load_inputs(root)
    baseline_pin=pin(root/'preflight/FROZEN_BASELINE.json')
    freeze=read(baseline_pin['path'])
    limits={'actual_rasters_per_request':2,'minimum_target_pixels':16,'formal_Blender':2,'model_calls':0}
    require(freeze['fixture']==fixture and freeze['limits']==limits and freeze['batch']==BATCH
            and all(x in freeze['inputs'] for x in (pin(__file__),pin(pixel.__file__))),
            'closed_current_fixture_limits_or_independent_grader_not_frozen')
    calibration=pin(root/'preflight/GRADER_CALIBRATION_FINAL.json')
    require(calibration in freeze['inputs'] and read(calibration['path'])['passed'],
            'closed_current_route_without_frozen_actual_source_and_five_guide_receipts')
    qualification(root,freeze,'A')
    if phase=='A':
        result=prior.arm_audit(root,'A',fixture,truth,corpus,native,retained)
        result['baseline_blockers_observed']={label:[f['winning_source_pixels'] for f in result['cases'][label]['constructed_frames']]
                                              for label in CHANNEL}
    else:
        cfg=read(root/'preflight/FROZEN_CANDIDATE.json')
        require(cfg['baseline_freeze']==baseline_pin and cfg['fixture']==fixture and cfg['limits']==limits,
                'candidate_does_not_continue_exact_frozen_A_work')
        item=cfg['baseline_audit']
        a=read(item['path'])
        require(pin(item['path'])==item and a['passed'] and a['arm']=='A'
                and a['audit_script']==pin(__file__) and a['oracle']==pin(pixel.__file__) and a['fixture']==fixture
                and all(a[k]==pin(a[k]['path']) for k in ('wire','closed','output')),
                'original_formal_A_score_or_original_packet_custody_changed')
        b=prior.arm_audit(root,'B',fixture,truth,corpus,native,retained)
        result={'passed':True,'arms':{'A':a,'B':b},'cross_arm':compare(a,b),
                'formal_Blender':2,'model_calls':0,'offline_controls':verify_offline_controls(root,cfg,b['runtime_source_sha256']),
                'candidate_main_two':sum(b['cases'][label]['first_valid_frame']==2 for label in ('p33','p34')),
                'candidate_center_strip':b['cases']['CENTER_STRIP']['first_valid_frame']==2}
    result.update(fixture=fixture,audit_script=pin(__file__),oracle=pin(pixel.__file__),prior_grader=pin(prior.__file__),
                  frozen_guide=calibration,expected_rasters_per_arm=RASTERS)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=lambda v:Path(v).resolve(strict=True))
    parser.add_argument('phase',choices=('A','AB','calibrate','offline-A','offline-AB'))
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    bind(args.root)
    try:
        if args.phase=='calibrate':
            result=calibrate(args.root)
        elif args.phase.startswith('offline-'):
            result=offline(args.root,args.phase.removeprefix('offline-'))
        else:
            result=run(args.root,args.phase)
    except (KeyError,IndexError,TypeError,ValueError,OSError,StopIteration,NameError) as exc:
        result={'passed':False,'phase':args.phase,'error':f'{type(exc).__name__}: {exc}'}
    with args.output.open('x',encoding='utf-8',newline='\n') as f:
        json.dump(result,f,allow_nan=False,ensure_ascii=False,sort_keys=True,indent=2)
        f.write('\n')
    print(json.dumps(pin(args.output)))
    if not result['passed']:
        print(result['error'])
        raise SystemExit(1)


if __name__=='__main__':
    main()
