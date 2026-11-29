"""Reconcile the two live slots, paired hidden scenes, current run regressions and immutable product identities."""
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from patch_inputs import PAIRS,prior,inputs
from patch_history import history_paths,artifact,sig
from scope_review import examine
from finalize_finite import finalize_foreground

ROOT=HERE.parents[1]; read=prior.read
PLAN='86718c41db7e56d2be9f1789e902ea30cf2c05a503c18cea42056707282b642d'
PIN='a58d83b3377b8148a42529cf8b3b1fd30acead57f95786c636b6eac691a502ac'
BASE='69adacd94721bb4bfcb58c6ae593bb329dc3da7b'
CANDIDATE='357d1f7302a6e3e88a899d592c3d8e45c13913fe'
FORMAL='dbb86fa9ae038ff45859ef240494d4cdd53f155e3bc211afbebd2ebcf74514df'
ARCHIVE='c19bc995b777f9543acbebd0bbc5598efa72cd06399f07efb8be915a8639a103'


def sha(p):
    return sha256(p.read_bytes()).hexdigest()


def pinned_inputs():
    assert sha(ROOT/'review/PLAN.md')==PLAN and sha(HERE/'holdout_inputs/INDEX.json')==PIN
    index=read(HERE/'holdout_inputs/INDEX.json');truth=read(HERE/'TRUTH.json')
    assert len(index)==len(truth)==41
    for label,data,t in inputs():
        p=HERE/'holdout_inputs'/(label+'.json')
        assert sha(p)==index[label]['sha256'] and prior.g.canonical(data)==p.read_bytes() and truth[label]==t


def more_history(historical,official):
    paths=history_paths(ROOT);extra={}
    for k in sorted(set(official['cases'])-set(historical['cases'])):
        bindings=[];extra[k]={}
        for arm in 'AB':
            area=paths[k,arm]
            tx,rx,cap,work=artifact(area);p,=work['producer']
            bindings.append(sig(cap,tx['params']['arguments']))
            blocks=rx['result']['content'];body=json.loads(blocks[0]['text'])
            assert not rx['result'].get('isError') and sha(area/'CAPTURE.json')==official['cases'][k][arm]['capture_sha256']
            out=examine(dict(id=k,capture=cap,arguments=tx['params']['arguments']),p,body,blocks,use_rays=False)
            assert out['status']==official['cases'][k][arm]['status'] and out['rendered']==official['cases'][k][arm]['actual_rasters']
            assert out['optic']['selected']==official['cases'][k][arm]['frames'][-1]['pixels']
            extra[k][arm]=dict(status=out['status'],pixels=out['optic']['selected'],image=out['optic']['image_sha'],
                              capture_request_sha256=bindings[-1],rx_sha=sha(area/'RX.bin'))
        assert bindings[0]==bindings[1]
        if k not in ('d02','d04'):
            assert all(extra[k]['A'][n]==extra[k]['B'][n] for n in ('status','pixels','image'))
    assert len(extra)==20
    return extra


def summarize(seal):
    pinned_inputs()
    rec,_=finalize_foreground.import_custody()
    rec.ROOT=rec.last.ROOT=rec.custody.ROOT=ROOT;rec.HERE=rec.last.HERE=rec.custody.HERE=HERE
    builds={a:rec.custody.checked_build(ROOT/'preflight'/file) for a,file in [('A','BASELINE_INSTALL_CUSTODY.json'),('B','INSTALL_CUSTODY.json')]}
    assert builds['A']['commit']==BASE and builds['B']['commit']==CANDIDATE
    assert rec.custody.git('rev-parse',CANDIDATE+'^').decode().strip()==BASE
    assert rec.custody.git('diff','--name-only',BASE,CANDIDATE).decode().splitlines()==['human_eye_plugin/observation_focus.py']
    official=read(ROOT/'postflight/FORMAL_AUDIT.json')
    assert sha(ROOT/'postflight/FORMAL_AUDIT.json')==FORMAL
    assert official['passed'] and official['formal_Blender']==2 and official['model_calls']==0
    blind={a:read(HERE/(a+'_REVIEW.json')) for a in 'AB'}; live={a:read(HERE/(a+'_LIVE.json')) for a in 'AB'}
    paired={a:read(HERE/(a+'_PAIRS.json')) for a in 'AB'}
    frames={a:read(HERE/(a+'_FRAME_CUSTODY.json')) for a in 'AB'}
    oracle=read(HERE/'CALIBRATED.json'); certificates=read(HERE/'PATCH_CERTIFICATES.json')
    history=read(HERE/'HISTORICAL_THIS_BATCH.json')
    reg=read(ROOT/'preflight/installed_regression_final/RESULT.json')
    extra=more_history(history,reg)
    assert history['labels']==78 and history['distinct_capture_request_pairs']==77 and not history['new_errors'] and not history['lost']
    assert all(len(history['statuses'][a]['complete'])==62 for a in 'AB')
    assert history['statuses']['A']['error']==history['statuses']['B']['error']==['t10','t11']
    assert len(reg['cases'])==98 and reg['processes']==196 and reg['existing_closed_processes']==6
    assert all(len(v['cases'])==41 and len(v['rejections'])==9 for v in frames.values())
    assert len(certificates['altered_evidence'])==10 and len(certificates['cases'])==41
    assert live['A']['host_pid']!=live['B']['host_pid']
    assert all(live['A'][k]==live['B'][k] for k in ('fixture_sha','tools_sha','shapes','scenarios'))
    assert all(r['business']==10 and r['exchanges']==12 and r['rasters']==15 and r['exit']==r['models']==0 for r in live.values())
    for k in live['A']['cases']:
        a,b=[r['cases'][k] for r in live.values()]
        assert a['witness']==b['witness'] and a['rendered']==b['rendered'] and a['full_visibility']==b['full_visibility']=='unknown'
        if 'optic' in a:
            assert a['geometry']['first_png']==b['geometry']['first_png']
    rows={}
    for k,v in live['B']['cases'].items():
        rows[k]={}
        for arm in 'AB':
            r=live[arm]['cases'][k]
            rows[k][arm]=dict(status=r['status'],rendered=r['rendered'],pixels=r.get('optic',{}).get('selected'),
                              witness=r['witness'],source=r.get('public',{}).get('anchor'),image=r.get('optic',{}).get('image_sha'),
                              first_image=r.get('geometry',{}).get('first_png'),first_pixels=r.get('geometry',{}).get('initial',{}).get('target_visible'),
                              certificate=r.get('certificate'),full_surface_visibility=r['full_visibility'],
                              RTT_ms=r['RTT_ms'],service_ms=r['service_ms'],public_bytes=r['public_bytes'],PNG_bytes=r['PNG_bytes'])
    for k,pixels in [('d02',14648),('d04',6662)]:
        a,b=rows[k]['A'],rows[k]['B'];assert a['status']=='unknown' and a['pixels']==0 and b['pixels']==pixels and b['status']=='complete'
        c=b['certificate'];target=c['candidates'][c['selected']]
        assert b['first_pixels']==0 and c['rows_checked']==28 and c['retained_rows']==[18] and c['local_points']==40
        assert target['hits']==target['probes']==16 and target['full_scene_source_pixels']==pixels
    received={}
    for k in PAIRS:
        base,candidate=[paired[a][k] for a in 'AB']
        assert candidate['pixels'][0]==candidate['pixels'][1] and candidate['same_returned_pose'] and candidate['same_returned_image']
        actual_poses=[read(HERE/'holdout_runs/B'/(k+suffix)/'PRODUCER.json')['frames'][0]['pose'] for suffix in 'sw']
        assert actual_poses[0]==actual_poses[1]
        assert base['pixels'][0]==candidate['pixels'][0]
        assert all(v['owner_source_depth_all_equal'] for v in [base,candidate])
        ob=oracle[k];assert ob['identical_complete_depth_owner_source_directions']==7
        assert ob['geometry_closed']==(ob['calibrated']['near_opening']==0)
        received[k]=dict(calibrated_pixels=ob['calibrated']['near_opening'],enclosed=ob['geometry_closed'],
                         actual={a:paired[a][k]['pixels'] for a in 'AB'},source_geometry=ob['shape'],
                         fixed_camera_full_scene_optics_equal=True,returned_camera_equal=True,returned_png_equal=True,
                         full_scene_depth_owner_source_signed_equal=True,returned_png=blind['B'][k+'w']['optic']['image_sha'])
    open_set=[k for k,v in received.items() if not v['enclosed']]
    failures=[k for k in open_set if not received[k]['actual']['B'][1]]
    regained=[k for k in open_set if received[k]['actual']['A'][0]>0 and received[k]['actual']['A'][1]==0 and received[k]['actual']['B'][1]>0]
    assert failures==['p05'] and len(regained)==5 and len(open_set)==6
    assert all(v['actual']['A']==v['actual']['B']==[0,0] for v in received.values() if v['enclosed'])
    missed=certificates['cases']['p05w']
    assert missed['initial_foreground']==['J3'] and not missed['selected']
    assert any(c['owners_at_sampled_addresses']=={'J1':8} for c in missed['candidates'].values())
    assert all(c['full_scene_source_pixels']==0 for c in missed['candidates'].values())
    assert oracle['p05']['calibrated']['near_opening']==2886
    caps={k:max(r['rendered'] for r in value.values()) for k,value in blind.items()}
    assert max(caps.values())==2
    optics={a:sum(len(r.get('frames',[])) for r in rr.values()) for a,rr in blind.items()}
    cover={a:sorted(k for k in blind[a] if k.startswith('h') and blind[a][k]['status']=='complete') for a in 'AB'}
    assert cover['A']==cover['B'] and len(cover['B'])==6
    out=dict(experiment=ROOT.name,quality_decision='PASS_FOR_WELDED_COVER_AND_SUPPORT_TOPOLOGY',default_promotion=False,
             quality_is_acceptance=True,models=0,plan_sha256=PLAN,blind_manifest_sha256=PIN,formal_audit_sha256=FORMAL,
             installs=builds,changed_product_files=['human_eye_plugin/observation_focus.py'],
             actual_Blender={a:{k:v for k,v in data.items() if k not in ('cases','host_pid')} for a,data in live.items()},
             live_cases=rows,independent_pairs=received,independent_recovered_seam_gaps=regained,geometrically_open=open_set,
             geometric_reach_without_product_hit=failures,unreached_example=dict(pair='p05',candidate_evidence=missed,calibration=oracle['p05']['calibrated']),
             archived_source_replay={k:{a:dict(status=blind[a][k]['status'],pixels=blind[a][k].get('optic',{}).get('selected'),
                reason=blind[a][k].get('unmeasured_reason'),source_mask=blind[a][k].get('optic',{}).get('mask_sha')) for a in 'AB'}
                for k in ['r01','r02','r03','r04','g09']},earlier_opening_cases=cover,
             original_history=dict(labels=78,distinct_inputs=77,states=history['statuses'],retained_successes=62,new=history['new'],
                 lost=history['lost'],raw_review_sha256=sha(HERE/'HISTORICAL_THIS_BATCH.json'),additional_installed_checks=extra,
                 installed_records=196,reused_closed_baseline_records=6),
             independent_controls=dict(verified_closed_cases_per_arm=41,rejections_per_arm={a:frames[a]['rejections'] for a in 'AB'},
                 altered_proofs_rejected=certificates['altered_evidence'],actual_image_files_per_arm={a:sum(map(len,frames[a]['cases'].values())) for a in 'AB'},
                 replay_max_actual_frames_per_request=caps,physical_frames_scored=optics,
                 highest_recorded_edge_stage_local_count=max((c or {}).get('local_points',0) for c in certificates['cases'].values()),
                 independent_candidate_camera_attestations_sha256=sha(HERE/'PATCH_CERTIFICATES.json')),
             measurement_scope='Cold Blender engineering A/B and installed endpoint replays. No model, no mainline change.')
    if seal:
        out['original_archive'],out['independent_archive']=rec.last.supplement()
        assert out['original_archive']['files']==4008 and out['original_archive']['sha256']==ARCHIVE
        prior.write(HERE/'INDEPENDENT_METRICS.json',out)
        print(out['original_archive'],out['independent_archive'])
    print(out['quality_decision'],regained,'unreached',failures)

if __name__=='__main__':
    sys.path.insert(0,str(ROOT/'install/candidate-site'))
    summarize('--seal' in sys.argv)
