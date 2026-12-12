"""Independent audit of M6-105 production stdio and engineering checks. No scene or network access."""
import json
from pathlib import Path
from base64 import b64decode
from hashlib import sha256
from functools import lru_cache
from PIL import Image
import numpy as np

ROOT = Path('D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-REFERENCE-105')
A = '709826eadde712f6d6e927b5d9ac8aee2675c096'
B1='adde384e6b47374d2abc8607d14dae06bacc00ad'
B='47467a3e5fae2702d3c175e4c47f76ad36527012'
OLD = ROOT.parent/'M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104'
strict = 'original_light_pixels_changed_outside_box'


def read(p):
    return json.loads(Path(p).read_bytes())


def checked(info):
    p = Path(info['path'])
    assert p.stat().st_size == info['bytes'] and sha256(p.read_bytes()).hexdigest() == info['sha256']
    return p


def state(d, key):
    rec = read(d/(key+'.json'))
    assert rec['origin']=='actual_unmodified_addon_TCP_queue'
    return rec['response']['result']['result']


def wire(d, tx='TX', rx='RX', app=False):
    calls = {}
    for line in (d/(tx+'.jsonl')).open('rb'):
        obj = json.loads(line)
        assert obj.get('method') != 'turn/start'
        if obj.get('method') == ('mcpServer/tool/call' if app else 'tools/call'):
            p = obj['params']
            assert p['tool' if app else 'name']=='human_eye_local_refine' and obj['id'] not in calls
            calls[obj['id']] = p['arguments']
        if obj.get('method') == 'thread/start':
            assert obj['params']['sandbox']=='read-only'
    for line in (d/(rx+'.jsonl')).open('rb'):
        obj = json.loads(line)
        i = obj.get('id')
        if i not in calls:
            continue
        result = obj['result']
        blocks = result['content']
        raw = blocks[0]['text']
        png = [b64decode(b['data'],validate=True) for b in blocks[1:]]
        sig = [(sha256(p).hexdigest(),len(p)) for p in png]
        value=json.loads(raw)
        if sig:
            assert [item['sha256'] for item in value['images']]==[digest for digest,_ in sig]
        if value.get("user_delivery"):
            assert raw.index('"user_delivery"') < 2000
        if value.get("protection_choice"):
            assert all(raw.index('"'+k+'"') < 10000 for k in ("protection_choice", "retained_uncertainty", "registered_originals"))
        yield i,calls.pop(i),value,result.get('isError',False),sig,len(raw.encode()),len(line)
    assert not calls


@lru_cache(None)
def recalc(paths, box):
    # Read each full-size rendered frame. Work on changed pixels only.
    out = {}
    for index, view in enumerate(('front','oblique')):
        src, dst, ref = [np.asarray(Image.open(p).convert('RGB')) for p in paths[index*3:index*3+3]]
        assert src.shape == dst.shape == ref.shape == (1440,1440,3)
        y,x = np.nonzero(np.any(src!=dst,axis=2))
        old = np.abs(src[y,x].astype(int)-ref[y,x])
        new = np.abs(dst[y,x].astype(int)-ref[y,x])
        inc, dec = (new>old).any(1), (new<old).any(1)
        row = dict(changed_pixels=len(y),remaining_off_reference=int(np.count_nonzero(np.any(dst!=ref,axis=2))),closer_only=int((dec&~inc).sum()),
                   farther_only=int((inc&~dec).sum()),mixed_channels=int((inc&dec).sum()),
                   previously_equal_now_different=int((old.max(1)==0).sum()))
        out[view+'_audit']=dict(
            source_abs_sum=int(np.abs(src.astype(np.int16)-ref).sum()),
            proposal_abs_sum=int(np.abs(dst.astype(np.int16)-ref).sum()),
            worsened_pixels=int(inc.sum()),worsened_channels=int((new>old).sum()),
            first_bad=[dict(x=int(x[t]),y=int(y[t]),source=src[y[t],x[t]].tolist(),
                            proposal=dst[y[t],x[t]].tolist(),history=ref[y[t],x[t]].tolist())
                       for t in np.flatnonzero(inc)[:5]])
        if index==0:
            a,b,c,d = box
            outside = (x<a)|(x>=c)|(y<b)|(y>=d)
            out['outside'] = int(outside.sum())
            out['closer_outside'] = int((outside&dec&~inc).sum())
        out[view] = row
    return out


def measure(q,v):
    assert q['compare_surround_reference'] and v['read_only'] and v['writes']==0 and v['trial_unused']
    u = v['surround_reference']
    assert u['status']=='measured' and u['renders_completed']==(4 if v.get('photo_estimate') else 6)
    assert u['material']['live_material_writes']==u['material']['verified_outside_selection_texel_writes_in_candidate']==0
    box = tuple(q['box'][i] for i in ('x1','y1','x2','y2'))
    files = u['originals_delivery']['files']
    assert [x['role'] for x in files]==[k+'_'+j for k in ('front','oblique') for j in ('source','candidate','registered_reference')]
    key = tuple(x['sha256'] for x in files)
    paths = tuple(checked(x) for x in files)
    image_paths.setdefault(key,paths)
    counts = recalc(image_paths[key],box)
    for k in ('front','oblique'):
        whole = u['views'][k]['regions']['whole']
        assert counts[k].items() <= whole.items()
    assert counts['outside']==u['views']['front']['regions']['outside_box']['changed_pixels']
    if q.get('preserve_outside_photo_pixels'):
        assert v['strict_photo_constraint'] and v['reason']==strict and not v.get('assessment_ref')
    else:
        opt = v['protection_choice']
        assert not v['colour_edit_authorized'] and opt['selected'] is None and not opt['trial_started']
        c = opt['conditions']
        assert not c['exact_photo']['met'] and counts['outside']>0
        assert c['material_and_improvement']['met']==all(not (counts[k]['mixed_channels'] or counts[k]['farther_only']) for k in ('front','oblique'))
    return dict(box=box,texels=len(v['footprint']['proposed']),**counts)


def no_trial(v):
    assert v['status']=='colour_preview_refused' and v['reason']==strict and v['strict_photo_constraint']
    assert v['trial_unused'] and not v['temporary_live_colour_write'] and v['writes']==v['persistent_scene_writes']==0


def accepted(forecast,preview,view,review):
    assert preview['status']=='previewed' and preview['protection']=='material_and_improvement'
    assert preview.get('estimated_adjustments',preview.get('actually_restored'))==forecast['footprint']['proposed'] and preview['geometry_and_corner_normals_preserved']
    assert preview['preview_ref']==review['preview_ref']==view['preview_ref'] and review['status']=='reviewed'
    assert view['rendered_fit']==preview['rendered_fit'] and not view['retention_blocked']
    files = forecast['surround_reference']['originals_delivery']['files']
    assert [i['sha256'] for i in view['images']]==[files[i]['sha256'] for i in (0,1,3,4)]
    for key, frame in view['rendered_fit']['views'].items():
        assert frame['candidate_rgb_sha256']==forecast['surround_reference']['views'][key]['rgb_sha256']['candidate']


def verified(save,verify):
    assert save['verification']['verified'] and verify['verified'] and not verify['save_reapplied']
    assert verify['operation_id']==save['operation_id'] and verify['saved_file_unchanged']
    assert sha256(Path(save['path']).read_bytes()).hexdigest()==save['saved_sha256']



def photos(d,g,a,view):
    config=read(d/('ARMED_APP.json' if (d/'ARMED_APP.json').is_file() else 'ARMED.json'))['local_refine']
    assert Path(config['output_root'])==d/'delivery'
    src=config['skin_appearance']['photos']
    gallery=g['originals_delivery']['files']
    assert g['read_only'] and g['writes']==0 and not a['geometry_edit_authorized']
    assert a['registered_originals']==g['registered_originals']
    projected=a['surround_reference']['originals_delivery']['files']
    roles=['front','oblique']
    for pair,rec in zip(roles,gallery[:2],strict=True):
        source=src[pair]['file']
        p=Path(source['path'])
        assert sha256(p.read_bytes()).hexdigest()==source['sha256']==g['photos'][pair]['sha256']==rec['sha256']
        assert rec['role']==pair and g['registered_originals']['links']['registered_'+pair]==rec['path']
        assert p.stat().st_ino!=Path(projected[0]['path']).stat().st_ino
    if a.get('photo_estimate'):
        assert len(gallery)==4
        for i,role in enumerate(roles):
            ref=config['skin_appearance']['reference']['photos'][role]['file']
            assert gallery[i+2]['role']=='history_'+role
            assert ref['sha256']==gallery[i+2]['sha256']==projected[i*3+2]['sha256']
    draft=[]
    if view:
        draft=view['originals_delivery']['files']
        assert g['registered_originals']==view['registered_originals']
        assert [x['role'] for x in draft]==['front_before','front_preview','target_angle_before','target_angle_preview']
        assert [x['sha256'] for x in draft]==[projected[i]['sha256'] for i in (0,1,3,4)]
    dirs=set()
    for group in (gallery,projected,draft):
        if not group:
            continue
        folder,={Path(file['path']).parent for file in group}
        assert folder.is_relative_to(d/'delivery') and folder not in dirs
        dirs.add(folder)
        for file in group:
            p=Path(file['path'])
            checked(file)
            st=p.stat()
            assert st.st_nlink==1 and (st.st_dev,st.st_ino) not in identities
            identities.add((st.st_dev,st.st_ino))
    for j,k in enumerate(roles):
        s=Path(src[k]['file']['path'])
        p=Path(projected[3*j]['path'])
        assert not s.samefile(Path(gallery[j]['path']))
        assert Image.open(s).convert('RGB').tobytes()==Image.open(p).convert('RGB').tobytes()==Image.open(gallery[j]['path']).convert('RGB').tobytes()
    return dict(png_files=sum(map(len,(gallery,projected,draft))),separate_folders=len(dirs),
                registration_equal_rgb_to_render=True,retained=a['retained_uncertainty'])


def delivery(save,verify,g,view):
    verified(save,verify)
    v=verify['verification']
    p=v['process']
    r=read(v['readback_record'])
    assert r['texel_interpolation']==g['texel_interpolation']=='Linear'
    assert r==v['readback'] and p['pid']==r['pid']!=save['saved_host_pid']
    assert not p['forced'] and p['exit_code']==0 and all(r['checks'].values())
    assert Path(r['path'])==Path(save['path']) and r['texture_hash_by_switch']['0']!=r['texture_hash_by_switch']['1']
    files=view['originals_delivery']['files']
    expected=dict(**g['registered_originals']['links'],repaired_front=files[1]['path'],repaired_oblique=files[3]['path'])
    for item in [save,verify]:
        u=item['user_delivery']
        assert u['status']=='complete' and Path(u['links']['editable_blend'])==Path(save['path'])
        assert {k:v for k,v in u['links'].items() if k!='editable_blend'}==expected
    return dict(original_links=save['user_delivery']['links'],verified_pid=p['pid'],cold_ns=p['duration_ns'],saved_sha=save['saved_sha256'],photos_and_blend_bound=True)



def filters(scene):
    return [node['filter'] for m in scene['meshes']['Registered surface']['materials'] for node in m['texture_nodes']]


def scene(d,k):
    return json.loads(state(d,k).split('=',1)[1])


def proposal(v):
    return {tuple(x['texel_top_left']):set(x['native_faces']) for x in v['footprint']['proposed']}


def pinned(rec):
    p=Path(rec['path'])
    assert sha256(p.read_bytes()).hexdigest()==rec['sha256']
    return p


def owner_scan(uv,xy,radius):
    # Closed square against UV triangles by the separating axis theorem.
    # Cull by the global texture window, then test x, y and all three edge normals.
    xmin=uv.min(1)
    xmax=uv.max(1)
    centres=xy+.5
    ids=np.where(((xmax>=centres.min(0)-radius)&(xmin<=centres.max(0)+radius)).all(1))[0]
    polys=uv[ids]
    edges=np.roll(polys,-1,axis=1)-polys
    normals=np.stack((edges[:,:,1],-edges[:,:,0]),axis=2)
    projections=normals@polys.swapaxes(1,2)
    bounds=radius*np.abs(normals).sum(2)
    hits={}
    for ij,centre in zip(xy,centres):
        candidates=((xmin[ids]<=centre+radius)&(xmax[ids]>=centre-radius)).all(1)
        x=normals@centre
        overlap=((projections.max(2)>=x-bounds)&(projections.min(2)<=x+bounds)).all(1)
        hits[tuple(map(int,ij))]=set(map(int,ids[overlap&candidates]))
    assert all(hits.values())
    return hits



def runtime_inputs(d, result, armed, mode):
    """Check observed opens, not a claim about all reads by uninstrumented subprocesses."""
    reads={Path(json.loads(line)['path']) for line in checked(result['gui_observer']).open('rb')}
    outside={p for p in reads if not p.is_relative_to(d)}
    assert all(any(p.is_relative_to(ROOT/root) for root in ('product_A','product_B','product_B2')) for p in outside)
    cfg=armed['skin_appearance']
    copies=read(d/'INDEPENDENT_INPUTS.json')
    for item in copies:
        src=checked(item['source'])
        dst=checked(item['private_copy'])
        assert not src.samefile(dst) and item['source']['sha256']==item['private_copy']['sha256']
        assert dst.parent==d/'registered'
    files=set((d/'registered').iterdir())
    assert len(files)==len(copies)
    ret=dict(observed_open_paths=len(reads),registered=len(files),opened_registered=len(files&reads),
             outside_session_only_product=len(outside))
    if mode in ('complete','none'):
        return ret
    ref=cfg['reference']
    assert 'texture' not in ref
    assert not any('/vault/' in str(i).replace('\\','/').lower() for i in [armed])
    native=[p for p in files if p.suffix=='.npz']
    assert len(native)==2
    fields={'points','faces','uv','normals','world','materials','lighting','texel_interpolation'}
    for p in native:
        with np.load(p,allow_pickle=False) as data:
            assert set(data.files)==fields
    assert len([p for p in files if p.suffix=='.png'])==(3 if mode=='missing_view' else 4)
    reg=read(pinned(ref['registration']))
    assert reg['kind']=='same_surface_photo_pair_v1'
    assert (reg['input_sha256']==armed['input_sha256'])==(mode!='wrong_actor')
    if mode!='missing_view':
        for role,view in reg['views'].items():
            cur=cfg['photos'][role]
            hist=ref['photos'][role]
            assert (cur['file']['sha256']==view['current_sha256'])==(mode!='wrong_actor')
            assert (reg['current_native_sha256']==cfg['current_native']['sha256'])==(mode!='wrong_actor')
            assert reg['historical_native_sha256']==ref['native']['sha256']
            assert (hist['file']['sha256']==view['history_sha256'])==(mode!='wrong_photo' or role!='front')
            assert (hist['camera']==view['camera'])==(mode!='wrong_camera' or role!='oblique')
    assert ref['trusted_for_restoration']==(mode!='untrusted')
    assert ref['restoration_requested']==(mode!='no_permission')
    return ret


def renders(d, a):
    results=[]
    final=a['surround_reference']['render_process']['pid']
    for record in d.rglob('RENDER_RESULT.json'):
        row=read(record)
        worker=read(record.with_name('RENDER_PROCESS.json'))
        assert row['pid']==worker['pid'] and worker['exit_code']==0 and worker['reaped'] and not worker['timed_out']
        count=0
        rgb={}
        for key,view in row['frames'].items():
            label='front' if key=='front' else 'oblique'
            frames={('source' if record.parent.name=='before' else 'candidate'):view} if 'source_image' in view else view
            rgb[label]={}
            for role,item in frames.items():
                p=checked(item['source_image'])
                with Image.open(p) as img:
                    assert img.size==(1440,1440)
                    digest=sha256(img.convert('RGB').tobytes()).hexdigest()
                rgb[label][role]=digest
                if role!='candidate' or final==row['pid'] or len(frames)==1:
                    assert a['surround_reference']['views'][label]['rgb_sha256'][role]==digest
                count+=1
        results.append(dict(pid=row['pid'],ns=worker['background_wall_ns'],frames=count,rgb_sha256=rgb,
                            role='final_compare' if final==row['pid'] else 'earlier_compare' if count>=4 else record.parent.name))
    assert sum(v['pid']==final for v in results)==1
    return results


def support(d, cfg, v, photo):
    f=v['footprint']
    samples=proposal(v)
    held={tuple(i['texel_top_left']):i for i in f['retained']}
    assert len(samples)==len(f['proposed']) and len(held)==len(f['retained']) and not held.keys()&samples.keys()
    assert f['uv_guard_normalized']==2**-20
    permit=set(cfg['writable_polygons'])
    with np.load(pinned(cfg['current_native'])) as n:
        assert n['texel_interpolation'].item()=='Linear'
        t=n['uv'].reshape(-1,3,2).astype(float)
        assert np.unique(n['materials']).tolist()==[0]
    scale=4096 if len(t)==300000 else 1024
    cells=np.array(sorted(samples.keys()|held.keys()))
    hits=owner_scan((t*[1,-1]+[0,1])*scale,cells,1+scale*2**-20)
    assert all(owners==hits[cell] and owners<=permit for cell,owners in samples.items())
    assert all(i['face'] in hits[cell]-permit for cell,i in held.items() if i['reason']=='shared_with_unpermitted_face')
    assert all(i['face'] in hits[cell] and i['blocker'][1]=='Foreground card'
               for cell,i in held.items() if i['reason']=='foreground_inside_texel_footprint')
    if photo:
        assert len(cells)==v['photo_estimate']['consistent_centres']
    scan=f['linear_sampling']
    assert scan['filter']=='Linear' and scan['half_width_texels']==1
    for view in f['visible_whole_footprints'].values():
        w=view['work']
        for name,cap in [('box_rows',30000000),('exact_pairs',12000),('clip_units',200000)]:
            assert w[name]<=w[name+'_cap']==cap
    released={c for c,i in held.items() if i['reason']=='photo_regression_support'}
    return dict(candidate_pairs=f['candidate_cell_face_tests'],ray_hits=scan['ray_hits'],
                independent_uv_face_pairs=sum(map(len,hits.values())),initial=len(cells),after_native=len(samples)+len(released),
                proposal=len(samples),retained=v['retained_uncertainty'])


def denied(v):
    assert not v.get('geometry_edit_authorized') and not v.get('colour_edit_authorized')
    assert not v.get('assessment_ref') and not v.get('writes') and not v.get('next_requests')
    return v['reason']



def ordinary(w):
    d=checked(w['source']).parent
    assert d==ROOT/'engineering'/w['relative']
    slot=w['relative'].rsplit('/',1)[0]
    r=read(d/'RESULT.json')
    mode='Linear'
    photo=w['setting']!='complete'
    prod=read(checked(r['product']))['product']['commit']
    assert prod==w['product'] and prod in (A,B,B1) and r['wall_ns']==w['wall_ns'] and r['source_unchanged']
    arm=read(d/'ARMED.json')['local_refine']
    cfg=arm['skin_appearance']
    inputs=runtime_inputs(d,r,arm,w['setting'])
    before=scene(d,'NATIVE_BEFORE')
    assert filters(before)==['Linear']
    close=read(d/'production/CLOSED.json')
    assert not close['forced'] and close==w['closed'] and not w['listener']['any_listener']
    out=dict(product=prod,wall_ns=r['wall_ns'],stages={},setting=w['setting'],inputs=inputs,exit_code=close['exit_code'])
    if not w['calls']:
        assert close['exit_code']==2 and not list(wire(d/'production'))
        assert state(d,'NATIVE_BEFORE')==state(d,'UNREGISTERED_AFTER')
        detail=(d/'production/STDERR.txt').read_text().strip()
        assert detail==w['reason'] and detail.endswith('registration_invalid')
        out['reason']=detail
        return slot,out
    assert close['exit_code']==0
    checked(w['tx'])
    checked(w['rx'])
    events=read(d/'FILE_EVENTS.json')
    costs={}
    vs={}
    qs={}
    sizes={json.loads(t).get('id'):len(t) for t in (d/'production/TX.jsonl').open('rb')}
    for key,raw in zip(w['calls'],wire(d/'production'),strict=True):
        i,q,v,err,png,txt,rx=raw
        rec=read(d/(key+'.json'))
        c=read(d/'production'/f'{i:03}_CLOCK.json')
        assert qs.get(key) is None and rec['request']==q and rec['rpc_id']==i
        assert sizes[i]==c['tx_bytes'] and c['rx_bytes']==rx and events[key]['transport']==c
        assert not c['client_response_deliberately_discarded']
        assert rec['value']==v and rec['is_error']==err
        stat=w['calls'][key]
        ns=c['received_ns']-c['start_ns']
        assert (ns,sizes[i],rx)==(stat['transport_ns'],stat['tx'],stat['rx'])
        costs[key]=[ns,sizes[i],rx,txt,sum(x[1] for x in png)]
        qs[key],vs[key]=q,v

    memory={}
    for path in d.glob('*MEMORY.json'):
        rec=read(path)
        observed=max(s['total_working_set_bytes'] for s in rec['samples'])
        assert observed==rec['sampled_group_peak_bytes'] and not rec['failure']
        memory[path.stem]=observed

    assert memory['WINDOW_MEMORY']==w['peak_sampled_group_bytes']
    out.update(sample_peak_bytes=memory,stages=costs)
    if prod==A:
        assert list(vs)==['GALLERY','BOX_ONLY','EXPLICIT_REFERENCE']
        assert before==scene(d,'AFTER_BASELINE')
        out['reason']=[denied(vs[k]) for k in ('BOX_ONLY','EXPLICIT_REFERENCE')]
        assert out['reason']==['trusted_reference_not_selected_or_available']*2
        return slot,out
    g=vs['GALLERY']
    if 'NATIVE_STOPPED' in [p.stem for p in d.glob('NATIVE*.json')]:
        assert before==scene(d,'NATIVE_STOPPED')
    if 'FORECAST' not in vs:
        out['reason']=denied(g)
        assert out['reason']==w['reason'] and not g['registered_originals']['links']
        return slot,out
    assert before==scene(d,'NATIVE_AFTER_FORECAST')
    assert g['texel_interpolation']=='Linear'
    a=vs['FORECAST']
    assert a['trial_unused'] and a['read_only'] and not a['writes']
    out.update(reason=a['reason'],classification=a['classification'],estimate=a.get('photo_estimate'))
    if photo:
        assert len(g['images'])==4 and g['reference']['kind']=='registered_photo_pair'
        assert qs['FORECAST']['picture_ref']==g['photos']['front']['picture_ref']
        assert qs['FORECAST']['reference_id']==g['reference']['id']==cfg['reference']['id']
    if (a.get('surround_reference') or {}).get('status')!='measured':
        assert denied(a)==w['reason']
        if slot=='b_light_001':
            assert a['different_fields']==['lighting']
        if slot in ['b_healthy_001','b_contradiction_001','b_single_001']:
            assert a['photo_estimate']['consistent_centres']==0
        return slot,out
    out.update(measurement=measure(qs['FORECAST'],a),support=support(d,cfg,a,photo),rendering=renders(d,a))
    out.update(photos(d,g,a,vs.get('DRAFT_ORIGINALS')))
    permit=set(cfg['writable_polygons'])
    if photo:
        assert a['classification']=='base_colour_estimate' and a['photo_estimate']['method']=='paired_3x3_minimum_agreement'
        assert a['photo_estimate']['minimum_signed_rgb8']==8 and a['photo_estimate']['samples_per_channel']==18
        assert out['measurement']['box'] in ((930,500,1080,660),(965,570,1065,645))
        if not a.get('assessment_ref'):
            assert denied(a)=='one_or_more_reference_channels_would_worsen' and 'PREVIEW' not in vs
            assert not a['protection_choice']['conditions']['material_and_improvement']['met']
    else:
        prior=OLD/'engineering'/('b_lee_001' if 'lee' in slot else 'b_save_001')/'texture/FORECAST.json'
        orig=read(prior)['value']
        assert proposal(a)==proposal(orig) and len(proposal(a))==197
        assert a['surround_reference']['views']==orig['surround_reference']['views']
        out['same_as_104']=True
    if 'strict' in slot:
        service_tools=[json.loads(t)['result']['tools'] for t in (d/'production/RX.jsonl').open('rb') if b'"tools":' in t and 'tools' in json.loads(t).get('result',{})]
        tool,=[s for row in service_tools for s in row if s['name']=='human_eye_local_refine']
        assert 'commit' in tool['inputSchema']['properties']['op']['enum'] and arm['reopen']
        out['commit_offered']=True
        assert qs['STRICT_DECISION']==a['next_requests']['check_strict']
        no_trial(vs['STRICT_DECISION'])
        assert before==scene(d,'NATIVE_STOPPED') and vs['GALLERY_AFTER_STRICT']['scope']['trial_unused']
        out['stop']=vs['STRICT_DECISION']['reason']
    if 'stale' in slot:
        assert scene(d,'EXTERNAL_ACTUAL')==scene(d,'EXTERNAL_HELD')
        assert filters(scene(d,'EXTERNAL_ACTUAL'))==['Closest']
        assert qs['EXTERNAL_TRIAL_REFUSED']==a['next_requests']['check_strict']
        out['stale_protection_requested']=qs['EXTERNAL_TRIAL_REFUSED']['protection']
        assert qs['EXTERNAL_READ_REFUSED']==qs['FORECAST']
        assert vs['EXTERNAL_TRIAL_REFUSED']['status']=='error' and not vs['EXTERNAL_READ_REFUSED'].get('assessment_ref')
        assert before==scene(d,'NATIVE_RESTORED') and vs['RESTORED_GALLERY']['scope']['trial_unused']
        out['stale']=[vs['EXTERNAL_TRIAL_REFUSED']['error'],vs['EXTERNAL_READ_REFUSED']['reason']]
    if 'PREVIEW' not in vs:
        assert not list((d/'delivery').glob('*.blend'))
        return slot,out
    assert qs['PREVIEW']==a['next_requests']['try_colour']
    v=vs['PREVIEW']
    accepted(a,v,vs['DRAFT_ORIGINALS'],vs['REVIEW'])
    active=scene(d,'ACTUAL_ACTIVE')
    assert filters(active)==[mode]*3
    if 'EDITED_DRAFT_NOT_SAVED' in vs:
        assert filters(scene(d,'ACTIVE_EDITED'))==['Linear','Linear','Closest']
        assert scene(d,'ACTIVE_EDITED')==scene(d,'ACTIVE_EDIT_HELD') and scene(d,'ACTIVE_FILTER_RESTORED')==active
        assert vs['EDITED_DRAFT_NOT_SAVED']['status']=='error'
        out['edited_draft_refusal']=vs['EDITED_DRAFT_NOT_SAVED']['error']
    if 'REVERT' in vs:
        assert vs['REVERT']['exact_baseline_restored'] and before==scene(d,'AFTER_ACTUAL_REVERT')
        out['exact_revert']=True
    else:
        out.update(delivery(vs['SAVE'],vs['VERIFY'],g,vs['DRAFT_ORIGINALS']))
        assert qs['SAVE']==qs['SAVE_RETRY'] and vs['SAVE_RETRY']['verification']['verification_cache_hit']
        assert vs['SAVE']['saved_sha256']==vs['SAVE_RETRY']['saved_sha256']
        assert not any(events['SAVE_RETRY']['disk_delta'][k] for k in ('created','removed','changed'))
        out['blend_bytes']=Path(vs['SAVE']['path']).stat().st_size
    a0,a1=[k['meshes']['Registered surface'] for k in (before,active)]
    idx0,idx1=[k.pop('material_indices') for k in (a0,a1)]
    mat0,mat1=[k.pop('materials') for k in (a0,a1)]
    assert before==active and mat0==mat1[:-1]
    changed=[i for i,(x,y) in enumerate(zip(idx0,idx1,strict=True)) if x!=y]
    assert set(v['skin_polygons'])==set(changed)==set().union(*proposal(a).values()) and set(changed)<=permit
    out['permitted_material_faces']=changed
    out['other_meshes_unchanged']=sorted(set(active['meshes'])-{'Registered surface'})
    return slot,out




def output_locks():
    release=read(ROOT/'vault/RELEASE_AUTHORIZED.json')
    b=read(checked(release['lock']))
    test=read(ROOT/'TEST_LOCK.json')
    moments=[read(checked(release['prior']))['unix_ns'],b['frozen_unix_ns'],release['unix_ns'],test['frozen_unix_ns']]
    assert moments==sorted(set(moments)) and b['product']==test['product']==B
    entries=[v for x in b['outputs'].values() for v in x.values()]+[test['outputs']['holdout']]
    for v in entries:
        fc=ROOT/v['forecast']
        assert sha256(fc.read_bytes()).hexdigest()==v['sha256']
        a=read(fc)['value']
        assert sorted(proposal(a))==sorted(map(tuple,v['proposed']))
        assert a['reason']==v['reason'] and a['photo_estimate']['consistent_centres']==v['initial']
        assert v['views']=={k:s['rgb_sha256'] for k,s in a['surround_reference']['views'].items()}
    return dict(recorded_unix_ns=moments,locked_forecasts=len(entries))


def foreground():
    def value(k):
        return read(ROOT/'engineering'/k/'FORECAST.json')['value']
    first=value('b_artec_002/texture')
    plate=value('b_foreground_001/foreground')
    extra=value('b_visibility_extra_001/foreground')
    assert proposal(first)==proposal(plate)
    assert first['photo_estimate']['correction_sha256']==extra['photo_estimate']['correction_sha256']
    blocked={tuple(x['texel_top_left']) for x in extra['footprint']['retained'] if x['reason']=='foreground_inside_texel_footprint'}
    assert len(blocked)==5 and proposal(first).keys()-blocked==proposal(extra).keys()
    assert len(proposal(first))-len(proposal(extra))==4
    # Project the archived foreground vertices independently onto the front triangle.
    card=read(checked(read(ROOT/'fixture/INDEPENDENT.json')['extra_controls']['extra']['measured']))
    arm=read(ROOT/'engineering/b_visibility_extra_001/foreground/ARMED.json')['local_refine']
    assert arm['input_sha256']==card['source']['sha256'] and card['other']=='Foreground card'
    cfg=arm['skin_appearance']
    with np.load(pinned(cfg['current_native'])) as data:
        assert np.array_equal(data['world'],np.eye(4))
        assert np.array_equal(np.array(cfg['photos']['front']['camera']['world_camera'])[:3,:3],np.eye(3))
        xyz=data['points'][data['faces'][73271]].astype(float)
        uv=(data['uv'].reshape(-1,3,2)[73271]*[1,-1]+[0,1])*4096
    tri=np.array(card['other_triangles'])
    p=tri.reshape(-1,3)
    bary=np.linalg.solve(np.vstack([xyz[:,:2].T,np.ones(3)]),np.vstack([p[:,:2].T,np.ones(len(p))])).T
    assert bary.min()>0
    z=p[:,2]-bary@xyz[:,2]
    assert min(z)>0
    top=(bary@uv).reshape(-1,3,2)
    def overlap(cell,rad):
        x,y=cell
        center=np.array([x+.5,y+.5])
        edges=top-np.roll(top,1,axis=1)
        axes=np.concatenate((np.tile(np.eye(2),(len(top),1,1)),edges[:,:,::-1]*[1,-1]),axis=1)
        values=axes@(top-center).swapaxes(1,2)
        limit=rad*np.abs(axes).sum(2)
        return int(((values.max(2)>-limit)&(values.min(2)<limit)).all(1).sum())
    cells=set(proposal(first))|{tuple(v['texel_top_left']) for v in first['footprint']['retained']}
    both={c for c in cells if overlap(c,1)}
    nearest={c for c in cells if overlap(c,.5)}
    assert both==blocked and nearest=={(2300,1383)} and (2299,1383) in blocked-nearest
    return dict(blocked=sorted(blocked),closest_counterfactual_cells=sorted(nearest),
                original_cell_clear_but_linear_blocked=[2299,1383],triangle_pairs=sum(overlap(c,1) for c in cells),min_forward_m=float(min(z)),
                original_exposed_unmodified=len(proposal(plate)),after_control=len(proposal(extra)))


image_paths={}
identities=set()
ledgers=[read(ROOT/'engineering'/f) for f in ['ORDINARY_105.json','ORDINARY_EXTRA_105.json']]
production=dict(ordinary(w) for ledger in ledgers for w in ledger['slots'])
calls=[c for w in production.values() for c in w['stages'].values()]
totals=[sum(col) for col in zip(*calls)]
wall=sum(w['wall_ns'] for w in production.values())
assert len(production)==29 and len(calls)==sum(i['sum_business_requests'] for i in ledgers)
assert wall==sum(i['sum_durations_ns'] for i in ledgers)
out=dict(product=B,baseline=A,first=B1,business=len(calls),stage_units=['ns','tx_bytes','rx_bytes','body_utf8','png'],
         wire_totals=totals,sum_windows_ns=wall,ordinary=production,distinct_unshared_measured_png=len(identities),
         locks=output_locks(),visibility=foreground(),limitations=[
             'Archive check only. No model, new Blender, or App call.',
             'No App qualification or natural task results in this run. User-facing links refer to engineering receipts.',
             'Open observations only cover logged Python open events, not arbitrary native file access.',
             'Window sums include overlaps. Memory peaks are samples. Rejected drafts only have proposal renders.'])
Path(__file__).with_name('ENGINEERING.json').write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n',encoding='utf-8',newline='\n')
print(len(calls),totals,len(identities),wall)
