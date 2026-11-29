"""Independently integrate projected material and check the experiment's installed endpoint and closed Blender wires."""
from functools import lru_cache
from fractions import Fraction as F
from itertools import combinations
from pathlib import Path
import json,sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
OLD=Path(r'D:/HumanEye/runs/M4-ACTIVE-OBSERVATION-TASK-TO-FOCUS-001/review/admin')
sys.path.insert(0,str(OLD))
from run_task_only import read,save,digest
import task_geometry_truth as geo
import verify_focus as audit
from review_geometry import point_face,tri_xyz,sq
from public_live_review import check_ref,native_capture

def segments(mesh):
    coords=[tuple(F(v) for v in pt[:2]) for pt in mesh['vertices']]
    faces={tuple(sorted(coords[i] for i in t)) for t in mesh['faces']}
    return tuple(sorted(faces))

@lru_cache(maxsize=128)
def slab_union(faces):
    # Within each strip between vertex abscissas, section interval ends are affine functions.
    # Split also at every interior order change. Midpoint quadrature then integrates exactly.
    xs=sorted({p[0] for face in faces for p in face})
    area=F(0)
    for l,r in zip(xs,xs[1:]):
        lines=set()
        spans=[]
        for tri in faces:
            section=[]
            for a,b in zip(tri,tri[1:]+tri[:1],strict=True):
                if a[0]>b[0]:a,b=b,a
                if a[0]==b[0] or a[0]>l or b[0]<r:continue
                m=(b[1]-a[1])/(b[0]-a[0]);line=(m,a[1]-m*a[0])
                section.append(line)
            if len(section)==2:
                spans.append(section);lines.update(section)
        cuts={l,r}
        for (m,c),(p,d) in combinations(lines,2):
            if m!=p:
                cross=(d-c)/(m-p)
                if l<cross<r:cuts.add(cross)
        cuts=sorted(cuts)
        for left,right in zip(cuts,cuts[1:]):
            x=(left+right)/2
            intervals=sorted(tuple(sorted(m*x+c for m,c in section)) for section in spans)
            high=None
            for low,end in intervals:
                base=low if high is None else max(low,high)
                if end>base:area+=(right-left)*(end-base)
                high=end if high is None else max(high,end)
    return area

def fact(cap,rx,prod,root,kind,known,target=None,ref=None,task=True,expected_tie=()):
    content=rx['result']['content'];body=json.loads(content[0]['text']);assert not rx['result'].get('isError')
    role=body['facts'].get('task_focus')
    if known=='unsupported_instruction':
        assert len(content)==1 and body['status']=='unknown' and role['reason']==known and not body['frames'] and prod is None
        return dict(reason=known,status='unknown',rasters=0,delivered_png=0)
    boxes={m['name']:geo.bounds(m) for m in cap['meshes']}
    if known=='projected_footprint_budget':
        assert body['status']=='unknown' and role['reason']==known and not prod['constructed_frames'] and len(content)==1
        assert prod['work']['task_focus']['footprint_clip_checks']==8192
        return dict(reason=known,status='unknown',rasters=0,delivered_png=0,checks=8192)
    flats={m['name']:m for m in cap['meshes'] if boxes[m['name']][2][2]==0 and min(boxes[m['name']][2][:2])>0}
    if kind=='area':
        ranks={k:slab_union(segments(m)) for k,m in flats.items()}
        peak=max(ranks.values())
        winners={k for k,v in ranks.items() if v==peak}
        assert peak==448
        if task:
            fr=role['focal'];assert set(ranks)=={c['object_name'] for c in fr['candidates']}
            for c in fr['candidates']:
                name=c['object_name'];dims=boxes[name][2]
                if c.get('projected_area_method')=='strict_upper_bound':
                    assert ranks[name]<=F(c['projected_area_upper_m2_exact'])==dims[0]*dims[1]<F(c['competing_area_m2_exact'])
                else:assert ranks[name]==F(c['projected_area_m2_exact'])
        if known=='ambiguous_focal':
            assert len(content)==1 and body['status']=='unknown' and role['reason']==known and not prod['constructed_frames'] and 'focus' not in body['facts']
            assert winners==set(expected_tie)=={cap['meshes'][i]['name'] for i in role['focal']['tied_object_indices']}
            return dict(reason=known,status='unknown',rasters=0,delivered_png=0,ties=sorted(winners),area_m2=str(peak))
        assert winners=={target}
    else:
        assert [k for k in flats if boxes[k][2]==(2,2,0)]==[target]
        ranks={}
    a,b=(geo.mesh_by_name(cap,name) for name in (target,ref))
    lower,upper,_=boxes[target]
    sign=1 if kind=='area' else -1
    refs={name for name,(lo,hi,ds) in boxes.items() if ds==(1,11,6) and (lo[0]>upper[0] if sign==1 else hi[0]<lower[0])}
    bounds={name:sum(max(F(0),boxes[name][0][k]-upper[k],lower[k]-boxes[name][1][k])**2 for k in range(3)) for name in refs}
    expected=F(1) if kind=='area' else F(1,4)
    assert set(k for k,v in bounds.items() if v==min(bounds.values()))=={ref} and bounds[ref]==expected
    if task:assert refs=={c['object_name'] for c in role['reference']['candidates']}
    w=body['facts']['focus']['nearest_surface']['witness']; points=[]; sources=[]
    for side,m in [('a',a),('b',b)]:
        pair=w[side];coord=tuple(map(F,pair['point_m']));src=pair['source_triangle_index']
        assert point_face(coord,tri_xyz(m,src))==0
        points.append(coord);sources.append(src)
    # Independent lower bound and attainable points on both returned source faces prove global optimum.
    assert sq(*points)==expected
    t=dict(status='resolved',target=target,winners=[ref],nearest_source_pairs={ref:[sources]},distance_squared_m2=str(expected))
    row=audit.verify_frame_response(cap,root,rx,prod,t,task)
    row['oriented_area_slab_m2']={k:str(v) for k,v in ranks.items()}
    row['reference_squared_lower_m2']={k:str(v) for k,v in bounds.items()}
    row['work']=(prod.get('work',{}).get('task_focus') or {})
    return row

def hidden():
    ip=HERE/'inputs/INDEX.json'; adm=read(HERE.parent/'ADMISSION.json'); idx=read(ip)
    assert digest(ip)==adm['hidden_source_index_sha256'] and digest(HERE/'BASELINE.json')==adm['hidden_baseline_sha256']
    before=read(HERE/'BASELINE.json')
    out={}
    for k,t in idx.items():
        ipath=ip.parent/(k+'.json'); assert digest(ipath)==t['input_sha256']
        a=read(ipath);d=HERE/'candidate'/k/'task';b0=HERE/'baseline'/k/'task'
        assert digest(d/'TX.bin')==digest(b0/'TX.bin')==before[k]['task_tx_sha256']
        assert read(d/'TX.bin')['params']['arguments']==a['arguments']
        prod=read(d/'PRODUCER.json') if (d/'PRODUCER.json').exists() else None
        targs=t['expected_pair'] or [None,None]
        x=fact(a['capture'],read(d/'RX.bin'),prod,d.parent,'dim' if k in ('k01','k05') else 'area',t['status'],*targs,expected_tie=t['ties'])
        assert x['rasters']==read(d/'DISPATCH.json')['actual_rasters']
        gold=before[k]['explicit_source_control']
        if gold:
            assert x['pixels']==gold['pixels'] and x['png']==gold['png']
            assert x['source_pair']==gold['source_pair'] and x['distance_squared_m2']==t['exact_squared_m2']
        x.update(baseline=before[k]['base']['reason'] or before[k]['base']['status'],input_sha256=digest(ipath),public_tx_sha256=digest(d/'TX.bin'),public_rx_sha256=digest(d/'RX.bin'),host_reads=read(d/'DISPATCH.json')['host_reads'])
        out[k]=x
    save(HERE/'BLIND_SCORE.json',out)
    print('hidden',[(k,x['status'],x.get('reason'),x.get('pixels')) for k,x in out.items()],flush=True)

def live():
    arms={}
    for slot in ('original_A','original_B','dense_A','dense_B'):
        root=ROOT/'slots'/slot;kind,arm=slot.split('_');meta=read(root/'HOST_CLOSED.json')
        end=read(root/'HOST_EXIT.json');close=read(root/'probed/CLOSED.json')
        assert meta['failure'] is None and meta['raw_host_geometry_unchanged'] and end['returncode']==0
        assert read(root/'HOST_READY.json')['pid']==meta['pid']==end['pid']
        assert close['closed_from_public_eof'] and close['process_exit']==close['trailing_bytes']==0
        assert meta['initial']['sha256']==digest(Path(meta['initial']['path']))==digest(Path(meta['final']['path']))==meta['final']['sha256']
        assert meta['asset_before']==meta['asset_after'] and meta['asset_after']['sha256']==digest(root/'input.blend')
        if kind=='original':assert meta['asset_after']['sha256']=='f5469ae84503fdad436f2d6dd86efaa6666f1af1fb80ef9b38af15cbc1ece8ce'
        calls=read(root/'WIRE_INDEX.json');cache={};caps={};tag='HUMAN_EYE_BLENDER_MCP:'
        for j,e in enumerate(meta['events'],1):
            hp=root/'host_wire'/f'{j:03}';tx=check_ref(hp/'TX.bin',e['tx']);rx=check_ref(hp/'RX.bin',e['rx'])
            assert tx['type']=='execute_code' and rx['status']=='success' and e['command']=='capture'
            raw=rx['result']['result']; assert raw.startswith(tag)
            msg=json.loads(raw[len(tag):]);assert msg['id']==e['command_id']
            caps[j]=native_capture(msg['result'],cache)
        out={}
        for call in calls:
            i=call['id'];dd=root/'wire'/f'{i:03}';tx=check_ref(dd/'TX.bin',call['tx']);rx=check_ref(dd/'RX.bin',call['rx'])
            assert tx['id']==rx['id']==i
            if call['method']!='tools/call':continue
            lab=call['label'];task=not lab.endswith('_EXPLICIT')
            known=('unsupported_instruction' if kind=='original' else 'projected_footprint_budget') if (task and arm=='A') else 'resolved'
            input=tx['params']['arguments']
            if task:assert input['query']=={'mode':'active_observation'} and set(input)=={'task_instruction','query','include_image','response_detail'}
            else:assert 'task_instruction' not in input and input['query']['focus']['task_region']['relation']=='nearest_surface'
            matches=[j for j,e in enumerate(meta['events'],1) if call['started_ns']<=e['started_ns']<=e['sent_ns']<=call['closed_ns']]
            assert len(matches)==int(known!='unsupported_instruction')
            path=root/'private_returns'/f'{i:03}'/'PRODUCER_1.json'
            prod=read(path) if path.exists() else None
            names=('M21','M13') if kind=='original' else ('M05','M12')
            row=fact(caps[matches[0]] if matches else {},rx,prod,root,'dim' if kind=='original' else 'area',known,*names,task=task)
            if matches and kind=='dense':
                cc=caps[matches[0]]
                assert {x:len(geo.mesh_by_name(cc,x)['faces']) for x in ('M05','M21')}=={'M05':512,'M21':256}
                if row['status']=='complete':assert row['oriented_area_slab_m2']['M21']=='7/4'
            row.update(tx=digest(dd/'TX.bin'),rx=digest(dd/'RX.bin'),host_reads=len(matches),rtt_ms=(call['closed_ns']-call['started_ns'])/1e6)
            out[lab]=row
        reopens=read(root/'IMAGE_REOPEN.json')
        for opened in reopens:
            a=out[opened['label']]
            assert opened['closed_slot_reopened_ns']>=meta['close_ns']
            assert a['png']==opened['png']['sha256']==opened['native_mcp_content_sha256']==digest(Path(opened['png']['path']))
            assert a['ref']==opened['image_ref'] and a['path']==Path(opened['png']['path']).as_posix()
        arms[slot]=dict(blender_pid=meta['pid'],calls=out,asset=meta['asset_after']['sha256'],mcp=len(calls),business=len(out),host=len(caps),rasters=sum(row['rasters'] for row in out.values()),reopens=len(reopens))
    assert len({u['blender_pid'] for u in arms.values()})==4
    for scope,label in [('original','role01'),('dense','dense_floor')]:
        a=arms[scope+'_A'];b=arms[scope+'_B'];assert a['asset']==b['asset']
        x=a['calls'];y=b['calls'];assert x[label]['tx']==y[label]['tx']
        for field in ('source_pair','png','pixels','distance_squared_m2'):
            assert y[label][field]==x[label+'_EXPLICIT'][field]==y[label+'_EXPLICIT'][field]
    sums={k:sum(r[k] for r in arms.values()) for k in ('mcp','business','host','rasters','reopens')}
    assert sums==dict(mcp=16,business=8,host=7,rasters=6,reopens=6)
    save(HERE/'NATIVE_REVIEW.json',dict(totals=sums,slots=arms))
    print('native',sums,flush=True)
if __name__=='__main__':
    hidden()
    live()
