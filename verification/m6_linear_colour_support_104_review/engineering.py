"""Independent audit of M6-104 production stdio and zero-model App packets. No scene or network access."""
import json
from pathlib import Path
from base64 import b64decode
from hashlib import sha256
from functools import lru_cache
from PIL import Image
import numpy as np

ROOT = Path('D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104')
A = '44c9035ea0961526dd1de1f2012d684bcf97afce'
B = '709826eadde712f6d6e927b5d9ac8aee2675c096'
OLD = ROOT.parent/'M6-PLUGIN-COLOUR-FILE-DELIVERY-103'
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


def relay(d):
    return [r for lane in sorted((d/'service_wire').iterdir()) for r in wire(lane,'IN','OUT')]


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
    assert u['status']=='measured' and u['renders_completed']==6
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
    assert preview['actually_restored']==forecast['footprint']['proposed'] and preview['geometry_and_corner_normals_preserved']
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
    assert sum(a['retained_uncertainty'].values())+len(a['footprint']['proposed'])==197
    projected=a['surround_reference']['originals_delivery']['files']
    roles=['front','oblique']
    for pair,rec in zip(roles,gallery,strict=True):
        source=src[pair]['file']
        p=Path(source['path'])
        assert sha256(p.read_bytes()).hexdigest()==source['sha256']==g['photos'][pair]['sha256']==rec['sha256']
        assert rec['role']==pair and g['registered_originals']['links']['registered_'+pair]==rec['path']
        assert p.stat().st_ino!=Path(projected[0]['path']).stat().st_ino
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
        assert not s.samefile(Path(gallery[j]['path'])) and s.read_bytes()!=p.read_bytes()
        assert Image.open(s).convert('RGB').tobytes()==Image.open(p).convert('RGB').tobytes()==Image.open(gallery[j]['path']).convert('RGB').tobytes()
    return dict(png_files=sum(map(len,(gallery,projected,draft))),separate_folders=len(dirs),
                registration_equal_rgb_to_render_different_bytes=True,retained=a['retained_uncertainty'])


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
    return dict(verified_pid=p['pid'],cold_ns=p['duration_ns'],saved_sha=save['saved_sha256'],photos_and_blend_bound=True)



def conf(name):
    return read(directories[name]/'ARMED.json')['local_refine']['skin_appearance']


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


def spatial(branch,name,nearest):
    c,old=conf(name),conf(nearest)
    new=pinned(c['current_native'])
    with np.load(new,allow_pickle=False) as n,np.load(pinned(old['current_native'])) as previous:
        assert set(n)==set(previous)|{'texel_interpolation'} and n['texel_interpolation'].item()=='Linear'
        assert all(np.array_equal(n[k],previous[k]) for k in previous.files)
        assert np.unique(n['materials']).tolist()==[0] and np.array_equal(n['world'],np.eye(4))
        uv=n['uv'].reshape((-1,3,2)).astype(float)
        raw=n['points'][n['faces'][73246]].astype(float) if branch=='artec' else None
    assert c['writable_polygons']==old['writable_polygons']
    assert c['current_texture_sha256']==old['current_texture_sha256']==sha256(new.with_name('TEXTURE.png').read_bytes()).hexdigest()
    for role,file in c['photos'].items():
        assert file['camera']==old['photos'][role]['camera'] and file['file']['sha256']!=old['photos'][role]['file']['sha256']
    assert c['reference']['texture']['sha256']==old['reference']['texture']['sha256']
    ref=pinned(c['reference']['texture'])
    with Image.open(new.with_name('TEXTURE.png')) as img, Image.open(ref) as good:
        assert img.size==good.size
        size=img.width
        # Scan in strips to avoid retaining multiple full RGBA copies.
        points=[]
        for y in range(0,size,128):
            rect=(0,y,size,y+128)
            row,col=np.where(np.any(np.asarray(img.crop(rect))!=np.asarray(good.crop(rect)),axis=2))
            points.extend(zip(col,row+y))
    assert len(points)==197
    top=(uv*[1,-1]+[0,1])*size
    xy=np.array(points)
    per_mode={mode:owner_scan(top,xy,radius+size*(2**-20)) for mode,radius in [('Linear',1),('Closest',.5)]}
    seen=set()
    worst=[0.,0.]
    trace=read(ROOT/f'fixture/TRACE_001/{branch}.json')
    for hit in trace['rows']:
        i=hit['face']
        cell=tuple(hit['texel_top_left'])
        assert set(hit['rays'])=={'front','oblique'} and (i,cell) not in seen
        seen.add((i,cell))
        for ray in hit['rays'].values():
            b=np.asarray(ray['barycentric'])
            assert abs(b.sum()-1)<1e-8 and min(b)>=-1e-8
            pos=b@uv[i]
            offset=b@top[i]-np.array(cell)-.5
            weight=float(np.maximum(1-np.abs(offset),0).prod())
            assert weight>0
            worst=[max(worst[0],float(np.abs(pos-ray['uv']).max())),max(worst[1],abs(weight-ray['weight']))]
    assert seen=={(i,cell) for cell,owners in per_mode['Linear'].items() for i in owners}
    assert max(worst)<1e-8,worst
    result=dict(kept_geometry_arrays=True,licensed=len(c['writable_polygons']),different_texels=len(points),
                independent_owners={m:sum(map(len,result.values())) for m,result in per_mode.items()},
                witness_uv_and_weight_max_error=worst,paired_witnesses=len(seen))
    if branch=='artec':
        fg=read(ROOT/'fixture/OWNERS_002/foreground.json')
        pinned(fg['source'])
        assert fg['source']['sha256']==read(directories['b_foreground_001']/'ARMED.json')['local_refine']['input_sha256']
        assert np.array_equal(np.array(c['photos']['front']['camera']['world_camera'])[:3,:3],np.eye(3))
        corners=np.unique(np.array(fg['other_triangles']).reshape(-1,3),axis=0)
        # In this orthographic front view all four card corners are interior to one face.
        b=np.linalg.solve(np.vstack((raw[:,:2].T,np.ones(3))),np.vstack((corners[:,:2].T,np.ones(len(corners))))).T
        projected=b@top[73246]
        depth=corners[:,2]-b@raw[:,2]
        assert min(depth)>0 and b.min()>0 and np.abs(projected-[2300.5,1392.5]).max()<1
        assert projected[:,1].min()>1393+size*(2**-20)
        assert 73246 in per_mode['Linear'][2300,1392] and 73246 not in per_mode['Closest'][2300,1392]
        result['card']=dict(uv_projected_texel_span=[projected.min(0).tolist(),projected.max(0).tolist()],
                            min_forward_m=float(depth.min()),max_forward_m=float(depth.max()))
    maps[branch]=per_mode
    return result


def app(d):
    r = read(d/'RESULT.json')
    plan, = read(d/'OWNED_INPUT.json')['cases'].values()
    ops = read(d/'SERVICE_WIRE.json')['read_only_operations']
    assert sorted(plan['operations'])==sorted(ops) and plan['editable'] and plan['new_strokes']==1 and plan['cap']==18
    assert read(checked(plan['product']))['product']['commit']==B
    assert read(d/'THREAD_START.json')['sandbox']['type']=='readOnly' and r['count_actual_turns']==0
    rows = list(wire(d/'app_protocol',app=True))
    client_ns = []
    for j,(up,down) in enumerate(zip(rows,relay(d),strict=True),1):
        assert up[1:6]==down[1:6] and up[1]['op'] in ops,(d,j)
        step = read(d/f'CLIENT_ACTION_{j:02}.json')
        assert step['arguments']==up[1] and not up[3]
        client_ns.append(step['end_ns']-step['begin_ns'])
    assert len(rows) in (3,7) and len(rows[0][4])==2 and len(rows[1][4])==3
    assert rows[0][2]['scope']['trial_unused']
    stats = measure(rows[1][1],rows[1][2])
    evidence = photos(d,rows[0][2],rows[1][2],rows[3][2] if len(rows)==7 else None)
    assert rows[0][2]['texel_interpolation']=='Linear' and 'commit' in ops
    assert rows[1][2]['identity']['texel_interpolation']=='Linear'
    positive = len(rows)==7
    branch='artec' if rows[1][2]['footprint'].get('dense_scan') else 'lee'
    assert proposal(rows[1][2])==maps[branch]['Linear']
    evidence['checked_branch']=branch
    assert rows[2][1]==rows[1][2]['next_requests']['try_colour' if positive else 'check_strict']
    missing_after = not (d/'NATIVE_AFTER_APP.json').exists()
    if positive:
        assert len(rows[3][4])==4 and 'commit' in ops and not missing_after
        accepted(*(row[2] for row in rows[1:5]))
        evidence.update(delivery(rows[5][2], rows[6][2], rows[0][2], rows[3][2]))
        for field in ('TEXTURE','NATIVE'):
            old,new = [json.loads(state(d,field+'_'+t+'_APP').split('=',1)[1]) for t in ('BEFORE','AFTER')]
            if field=='TEXTURE':
                assert filters(old)==['Linear'] and filters(new)==['Linear']*3
                for x in (old,new):
                    obj = x['meshes']['Registered surface']
                    del obj['material_indices'],obj['materials']
            else:
                for x in (old,new):
                    del x['static_sha256'],x['state_sha256']
            assert old==new
    else:
        no_trial(rows[2][2])
        assert not missing_after
        for field in ('TEXTURE','NATIVE'):
            assert state(d,field+'_BEFORE_APP')==state(d,field+'_AFTER_APP')
    return dict(calls=len(rows),wall_ns=r['wall_ns'],call_ns=client_ns,images=[len(j[4]) for j in rows],
                commit='commit' in ops,choice=rows[2][1]['protection'],status=rows[-1][2]['status'],
                initial_status=r['status'],after_state_checked=not missing_after,measured=stats,evidence=evidence,request_scope=ops)




ledger=read(ROOT/'engineering/ORDINARY_104.json')
assert ledger['candidate']==B and ledger['baseline']==A
directories={w['generation']:checked(w['result']).parent for w in ledger['slots']}
maps={}
identities=set()
image_paths={}
scope=dict(artec=spatial('artec','b_save_001','b_closest_001'),lee=spatial('lee','b_lee_001','b_closest_lee_001'))
def ordinary(w):
    d=checked(w['result']).parent
    slot=w['generation']
    baseline=slot.startswith('a_')
    mode=w['mode']
    cfg=conf(slot)
    for row in w['wire']:
        checked(row)
    r=read(d/'RESULT.json')
    assert read(checked(r['product']))['product']['commit']==(A if baseline else B) and r['source_unchanged']
    assert read(d/'production/CLOSED.json')['exit_code']==0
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
    assert w['wall_ns']==r['wall_ns']
    memory={}
    for path in d.glob('*MEMORY.json'):
        rec=read(path)
        observed=max(s['total_working_set_bytes'] for s in rec['samples'])
        assert observed==rec['sampled_group_peak_bytes'] and not rec['failure']
        memory[path.stem]=observed
    assert memory['WINDOW_MEMORY']==w['peak_group_working_set_bytes'] and not w['owner_release']['any_listener']
    out=dict(wall_ns=r['wall_ns'],sample_peak_bytes=memory,stages=costs,business=len(costs),mode=mode)
    before=scene(d,'NATIVE_BEFORE')
    assert filters(before)==[mode]
    g=vs['GALLERY']
    if baseline or 'bad_' in slot:
        refusal=vs.get('FORECAST',g)
        assert refusal['writes']==0 and not refusal['colour_edit_authorized'] and not refusal['geometry_edit_authorized']
        assert refusal['classification']=='unknown' and not refusal.get('assessment_ref')
        assert before==scene(d,'NATIVE_AFTER_REFUSAL' if baseline else 'NATIVE_STOPPED')
        reason='local_refine_colour_sampler_footprint_unverified' if baseline else 'local_refine_colour_registered_sampler_mismatch'
        assert refusal['reason']==reason
        if baseline:
            control=conf('b_save_001' if slot=='a_001' else 'b_lee_001')
            assert cfg==control and len(qs)==1 and not g['registered_originals']['links']
        else:
            source=cfg['reference']['native'] if 'bad_ref' in slot else cfg['current_native']
            assert 'texel_interpolation' not in np.load(pinned(source)).files
        out['stop']=reason
        return slot,out
    assert g['texel_interpolation']==mode
    assert before==scene(d,'NATIVE_AFTER_FORECAST')
    a=vs['FORECAST']
    assert a['identity']['texel_interpolation']==mode
    out['measurement']=measure(qs['FORECAST'],a)
    out.update(photos(d,g,a,vs.get('DRAFT_ORIGINALS')))
    branch='lee' if 'lee' in slot else 'artec'
    fp=a['footprint']
    assert fp['uv_guard_normalized']==2**-20
    permit=set(cfg['writable_polygons'])
    denied={tuple(i['texel_top_left']):i for i in fp['retained']}
    full=maps[branch][mode]
    assert set(proposal(a)).isdisjoint(denied)
    assert proposal(a)=={xy:faces for xy,faces in full.items() if xy not in denied}
    if mode=='Closest':
        prev=read(OLD/'engineering'/('b_lee_001' if branch=='lee' else 'b_save_001')/'texture/FORECAST.json')
        assert qs['FORECAST']['box']==prev['request']['box']
        for k in ('proposed','retained'):
            assert fp[k]==prev['value']['footprint'][k]
        out['prior_list_identical']=True
    else:
        ls=fp['linear_sampling']
        assert ls['filter']==mode and ls['half_width_texels']==1
        assert ls['owners']==sum(map(len,full.values())) and ls['ray_hits']==2*sum(map(len,proposal(a).values()))
        assert out['measurement']['box']==((930,500,1080,660) if branch=='artec' else (965,570,1065,645))
        out['ray_hits']=ls['ray_hits']
        if 'reduced' in slot:
            assert set(conf('b_save_001')['writable_polygons'])-permit=={73246}
            assert set(denied)=={xy for xy,owners in full.items() if 73246 in owners}
            assert len(denied)==6 and all(i['reason']=='shared_with_unpermitted_face' and i['face']==73246 for i in denied.values())
        elif 'foreground' in slot:
            assert set(denied)=={(2300,1392)}
            x=denied[2300,1392]
            assert x['face']==73246 and x['reason']=='foreground_inside_texel_footprint' and x['view']=='front'
        else:
            assert not denied
    out.update(denied=list(denied.values()),candidate_pairs=fp['candidate_cell_face_tests'],licensed=len(permit),
               dense=fp.get('dense_scan'),work={k:v['work'] for k,v in fp['visible_whole_footprints'].items()})
    for work in out['work'].values():
        for k,cap in [('box_rows',30_000_000),('exact_pairs',12_000),('clip_units',200_000)]:
            assert work[k]<=work[k+'_cap']==cap
    if 'strict' in slot:
        assert qs['OLD_TICKET']==a['next_requests']['try_colour'] and vs['OLD_TICKET']['status']=='error'
        assert qs['STRICT_DECISION']==vs['FORECAST_REPEAT']['next_requests']['check_strict']
        no_trial(vs['STRICT_DECISION'])
        assert scene(d,'NATIVE_STOPPED')==before and vs['GALLERY_AFTER_STRICT']['scope']['trial_unused']
        out['old_ticket']=vs['OLD_TICKET']['error']
        out['stop']=vs['STRICT_DECISION']['reason']
    if 'stale' in slot:
        assert scene(d,'EXTERNAL_ACTUAL')==scene(d,'EXTERNAL_HELD')
        assert filters(scene(d,'EXTERNAL_ACTUAL'))==['Closest']
        assert qs['EXTERNAL_TRIAL_REFUSED']==a['next_requests']['try_colour']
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


qualification=read(ROOT/'consumer/QUALIFICATION.json')
apps={checked(x).parent.name:app(checked(x).parent) for x in qualification['verified']}
production=dict(ordinary(w) for w in ledger['slots'])
calls=[c for w in production.values() for c in w['stages'].values()]
totals=[sum(col) for col in zip(*calls)]
assert len(calls)==ledger['total_requests']==71 and totals[1:3]==[ledger['request_bytes'],ledger['response_bytes']]
wall=sum(w['wall_ns'] for w in production.values())
assert wall==ledger['overlap_window_sum_ns']
out=dict(product=B,baseline=A,scope=scope,business=len(calls),stage_units=['ns','tx_bytes','rx_bytes','body_utf8','png'],
         wire_totals=totals,sum_windows_ns=wall,ordinary=production,app=apps,distinct_unshared_published_png=len(identities),
         app_calls=sum(t['calls'] for t in apps.values()),limitations=[
             'Checked archived calls, original records and image files. No new Blender or App launch.',
             'UV triangle ownership recalculated by separating axes. Barycentric checks reuse recorded ray witnesses.',
             'Foreground depths calculated from archived triangle corners. No continuous occlusion solver rerun.',
             'Window totals are summed per window, including overlaps. Memory peaks are sampled working sets.'])
Path(__file__).with_name('ENGINEERING.json').write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n',encoding='utf-8',newline='\n')
print(len(calls),totals,len(identities),out['app_calls'])
