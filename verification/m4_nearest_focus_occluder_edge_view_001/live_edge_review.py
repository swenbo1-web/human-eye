"""Read the two completed Blender slots, verify the preserved native source and independently identify each delivered pixel."""
from hashlib import sha256
from pathlib import Path
import json
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from edge_inputs import prior
from edge_review import score_one
from edge_certificate import proof
from live_scope import full_capture,read_pair
from scope_optics import subject

ROOT=HERE.parents[1];FIX=ROOT/'preflight/fixture'
read=prior.read
def sha(path):return sha256(path.read_bytes()).hexdigest()

def source_rebuild(actual):
    legacy=prior.source('r02',HERE)['capture']
    full={m['name']:m for m in actual['r02']['meshes']}
    names={m['name'] for m in legacy['meshes']}
    assert set(full)==names and len(full)==21 and sum(len(m['faces']) for m in full.values())==6162
    def vis(cap):
        shown={v['host_id']:v['visible_get'] for v in cap['display_snapshot']['objects']}
        return {m['name']:shown[m['object_id']] for m in cap['meshes']}
    assert vis(legacy)==vis(actual['r02'])
    for mesh in legacy['meshes']:
        m=full[mesh['name']]
        for key in ('vertices','faces','color_rgb'):assert m[key]==mesh[key]
    rr={m['name'].removesuffix(' rotated'):m for m in actual['ROTATED']['meshes']}
    assert rr.keys()==full.keys();peak=0.
    for name,m in full.items():
        r=rr[name];assert m['faces']==r['faces']
        v=np.asarray(m['vertices']);baseline=np.column_stack([2-v[:,1],v[:,0]-1,v[:,2]])
        if name=='M4_Far_00':
            ids=sorted(set(m['faces'][512])|set(m['faces'][513]));assert len(ids)==4
            baseline[ids,1]+=1/8
        peak=max(peak,float(np.max(abs(baseline-np.array(r['vertices'])))))
    assert peak<1e-6
    # Both closed fixtures use six densely covering rectangular walls. The self-occluding face is the floor,
    # with the permitted front normal pointing into the box. The distinct enclosure surrounds the entire target.
    regions={}
    for k,blocker,targetname in [('CLOSED','Opaque enclosure','S034 closed'),('SELF_OCCLUSION','S034 self_occlusion','S034 self_occlusion')]:
        cap=actual[k];mesh=cap['meshes'][subject(cap,blocker)]
        v=np.asarray(mesh['vertices']);rows=np.asarray(mesh['faces']);assert len(rows)==12
        assert vis(cap)[blocker]
        lower,upper=v.min(0),v.max(0);tri=v[rows];wall_areas=[]
        for axis in range(3):
            uv=[j for j in range(3) if j!=axis];x,y=uv
            for coord in [lower[axis],upper[axis]]:
                match=tri[np.all(tri[:,:,axis]==coord,axis=1)][:,:,uv]
                assert len(match)==2
                corners={(u,v) for u in (lower[x],upper[x]) for v in (lower[y],upper[y])}
                first,second=[{tuple(node) for node in triangle} for triangle in match]
                assert len(first)==len(second)==3 and first|second==corners
                v0,v1=sorted(first&second)
                assert v0[0]!=v1[0] and v0[1]!=v1[1]
                wall_areas.append(float((upper[x]-lower[x])*(upper[y]-lower[y])))
        obj=cap['meshes'][subject(cap,targetname)];points=np.array(obj['vertices'])[obj['faces'][0]]
        if k=='CLOSED':
            assert np.all((points>lower)&(points<upper))
        else:
            assert np.all(points[:,2]==lower[2]) and np.cross(points[1]-points[0],points[2]-points[0])[2]>0
        regions[k]=dict(visible=True,rectangle_areas=wall_areas,owner_is_target=blocker==targetname)
    m=actual['THICK_COVER']['meshes'][subject(actual['THICK_COVER'],'M4_Far_00 thick_cover')]
    vertices=np.array(m['vertices']);patch=vertices[np.array(m['faces'][512:524])]
    low,hi=patch.reshape(-1,3).min(0),patch.reshape(-1,3).max(0);assert hi[2]-low[2]==1/16
    return dict(archived_meshes_exact=21,archived_source_faces=6162,displayed_and_hidden_match=True,
                original_native_capture_sha=sha(HERE/'holdout_inputs/r02.json'),rotated_max_roundoff_m=peak,
                rotated_target_and_reference=True,rotated_roof_offset_m=.125,rotated_moved_roof_vertices=4,
                separate_and_self_enclosures=regions,cover_thickness_m=float(hi[2]-low[2]))

def run(a):
    slot=ROOT/'slots'/a
    closed=read(slot/'closed.json');receipt=read(slot/'RESULT.json')
    assert closed['blender_exit']==receipt['worker_exit']==receipt['model_consumers']==0 and closed['same_before_after_capture']
    assert closed['fixture_sha256_before']==closed['fixture_sha256_after']==sha(FIX/'main.blend')==sha(slot/'input.blend')
    native=read(FIX/'CURRENT_SOURCE.json')['scenarios'];truth=read(FIX/'TRUTH.json')['cases']
    stock=read(FIX/'STOCK_CAPTURE_INDEX.json')['scenarios']
    names=[s['scenario'] for s in read(slot/'SCOPES.json')['scenarios']]
    assert set(names)==set(native)==set(truth)==set(stock)
    sources={};checks={}
    for i,k in enumerate(names):
        d=slot/'scenarios'/k;b=read(d/'before.json');e=read(d/'after.json')
        assert b['source']=='blender' and read(d/'BRACKET.json')['same_geometry_identities_display']
        assert {n:v for n,v in b.items() if n not in ('capture_state','revision')}=={n:v for n,v in e.items() if n not in ('capture_state','revision')}
        if i:
            switch=read(d/'SWITCH.json')['held_native_receipt'];assert switch['native_pid']==closed['pid'] and switch['scenario']==k
        checks[k]=full_capture(b,native[k])
        raw=stock[k]['raw'];rawfile=Path(raw['path']);assert sha(rawfile)==raw['sha256'];sc=read(rawfile)
        # Actual stock order (including fuzzy name sorting) binds all receiver ordinals, not the fixture creation order.
        order=[m['name'] for m in b['meshes']]
        assert order==[p[0] for p in stock[k]['stock_order']]==[m['name'] for m in sc['meshes']]
        for live,frozen in zip(b['meshes'],sc['meshes'],strict=True):
            for n in ('name','vertices','faces'):assert live[n]==frozen[n]
        sources[k]=b
    start,end=read(slot/'initial_capture.json'),read(slot/'post_capture.json')
    assert start==sources[names[0]] and start['meshes']==end['meshes'] and start['display_snapshot']==end['display_snapshot']
    original=source_rebuild(sources)
    expected={i['label']:i['arguments'] for i in read(FIX/'REQUESTS.json')};rows={};catalog=None;exchanges=0
    for raw in (slot/'wire/INDEX.jsonl').read_bytes().splitlines():
        meta=json.loads(raw);tx,rx=read_pair(slot,meta);label=meta['label'];exchanges+=1
        if tx['method']=='tools/list':catalog=sha256(prior.g.canonical(rx['result']['tools'])).hexdigest()
        if label not in expected:continue
        k=label.removesuffix('_WARM').removesuffix('_NO_IMAGE');cap=sources[k]
        assert tx['params']=={'name':'human_eye_scene_observe','arguments':expected[label]} and not rx['result'].get('isError')
        blocks=rx['result']['content'];body=json.loads(blocks[0]['text'])
        data=dict(id=label,capture=cap,arguments=expected[label]);area=slot/'cases'/label
        w=read(area/'WORK.json');p=read(area/'PRODUCER.json');frames=read(area/'FRAMES.json')
        assert len(frames)==len(w['raster_calls'])==p['work']['raster_completed']<=2 and all(v['completed'] for v in w['raster_calls'])
        row=score_one(data,truth[k],p,body,blocks)
        if label.endswith('_WARM'):
            cold=read(slot/'cases'/k/'PRODUCER.json')
            assert p['work']['result_cache_hit'] and not frames and 'focus_view_direction_selection' not in p['stages']
            for name in ('focus_proposal_geometry','focus_occluder_edge','frames','constructed_frames','binding','facts'):
                assert p.get(name)==cold.get(name)
            assert rows[k]['optic']['image_sha']==row['optic']['image_sha']
            row['reused_cold_proof']=k
        else:row['edge_proof']=proof(cap,p)
        if label.endswith('_NO_IMAGE'):assert not frames and not p['frames'] and len(blocks)==1 and row['witness']==rows[k]['witness']
        row.update(RTT_ms=(meta['received_ns']-meta['sent_ns'])/1e6,service_ms=(w['service_returned_ns']-w['service_started_ns'])/1e6,
                   public_bytes=len(blocks[0]['text'].encode()),tx_sha=meta['tx']['sha256'],rx_sha=meta['rx']['sha256'])
        rows[label]=row
    assert list(rows)==list(expected) and len(rows)==8 and catalog
    out=dict(arm=a,business=len(rows),rasters=sum(v['rendered'] for v in rows.values()),exchanges=exchanges,source=original,
             fixture_sha=closed['fixture_sha256_after'],tools_sha=catalog,host_pid=closed['pid'],exit=0,
             slot_ms=receipt['complete_slot_ns']/1e6,models=0,scenarios=checks,cases=rows)
    prior.write(HERE/(a+'_LIVE.json'),out)
    print(a,[(k,v['status'],v.get('optic',{}).get('selected')) for k,v in rows.items()])
if __name__=='__main__':
    sys.path.insert(0,str(ROOT/'install/candidate-site'))
    run(sys.argv[1])
