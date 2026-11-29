"""Summarize independently verified product identity, original observations, negative controls and transfer limits."""
from hashlib import sha256
from pathlib import Path
import json
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from edge_inputs import CASES,NATIVE,SETS,inputs,prior
from connectivity_diagnostic import DIAG,SPECS,build
from history_edges import load_case,signature
from finalize_finite import finalize_foreground

ROOT=HERE.parents[1];READ=prior.read
PLAN='20ed8e49b8b2df534811cc9597a87c2e6725daea59c552fdda2bba6f579779c8'
PIN='eb5ad60be8634c1d296573079a195e4aa8ce7de4df34376e9af2e4f8eaca4eb6'
DIAGPIN='7cdc39b5c9edec7dcb8f31e486f8ca5d56c031af80b5f62037106fb980005599'
BASE='6cd7456c7defab4082ca45dcd89d5e470e357034'
CANDIDATE='69adacd94721bb4bfcb58c6ae593bb329dc3da7b'
def sha(p):return sha256(p.read_bytes()).hexdigest()

def checked_sources():
    assert sha(ROOT/'review/PLAN.md')==PLAN and sha(HERE/'holdout_inputs/INDEX.json')==PIN and sha(DIAG/'holdout_inputs/INDEX.json')==DIAGPIN
    t=READ(HERE/'TRUTH.json');idx=READ(HERE/'holdout_inputs/INDEX.json')
    for k,d,v in inputs():
        path=HERE/'holdout_inputs'/(k+'.json')
        assert path.read_bytes()==prior.g.canonical(d) and sha(path)==idx[k]['sha256'] and v==t[k]
    dt=READ(DIAG/'TRUTH.json');own=READ(DIAG/'holdout_inputs/INDEX.json')
    for k,desc in SPECS.items():
        d,v=build(k,desc);p=DIAG/'holdout_inputs'/(k+'.json')
        assert p.read_bytes()==prior.g.canonical(d) and sha(p)==own[k]['sha256'] and dt[k]==v
    return {k:{n:t[k][n] for n in ('original_native_rx_sha','original_terminal_sha','objects','faces','max_world_coordinate_difference_m')} for k in NATIVE}

def light(row):
    keys=['status','reason','rendered','independent_distance','witness','unmeasured_reason','optic','geometry','work','verified_existing_probes','edge_proof',
          'reused_cold_proof','source_pair','RTT_ms','service_ms','public_bytes','bytes','tx_sha','rx_sha','full_visibility']
    out={k:row[k] for k in keys if k in row}
    if 'public' in row:out['public']=row['public']
    return out

def extra_history(arm,hold):
    root=ROOT/'preflight/installed_regression_final';out={}
    for k in ('g09','r02'):
        d=prior.source(k,HERE);area=root/k/arm
        cap,tx,rx=load_case(area);assert signature(cap,tx['params']['arguments'])==signature(d['capture'],d['arguments'])
        assert READ(area/'PROCESS.json')['exit']==0 and not rx['result'].get('isError')
        blocks=rx['result']['content'];body=json.loads(blocks[0]['text']);prod,=READ(area/'WORK.json')['producer']
        f=body['facts']['focus'];assert f==prod['facts']['focus'] and body['status']==hold[k]['status']
        assert f['sample']['selected_surface_pixels']==hold[k]['optic']['selected']
        assert prod['frames'][0]['image_sha256']==hold[k]['optic']['image_sha']
        assert hold[k]['public']['anchor'] is None or hold[k]['public']['anchor']['source']==f['sample']['sampled_pixel']['source_triangle_index']
        out[k]=dict(status=body['status'],pixels=f['sample']['selected_surface_pixels'],png_sha256=prod['frames'][0]['image_sha256'],rx_sha=sha(area/'RX.bin'))
    return out

def finalize(seal):
    native=checked_sources()
    rec,_=finalize_foreground.import_custody()
    rec.ROOT=rec.last.ROOT=rec.custody.ROOT=ROOT;rec.HERE=rec.last.HERE=rec.custody.HERE=HERE
    builds={a:rec.custody.checked_build(ROOT/'preflight'/n) for a,n in [('A','BASELINE_INSTALL_CUSTODY.json'),('B','INSTALL_CUSTODY.json')]}
    assert builds['A']['commit']==BASE and builds['B']['commit']==CANDIDATE
    git=rec.custody.git;assert git('rev-parse',CANDIDATE+'^').decode().strip()==BASE
    assert set(git('diff','--name-only',BASE,CANDIDATE).decode().splitlines())=={'human_eye_plugin/source_region.py','human_eye_plugin/observation_focus.py'}
    hist=READ(HERE/'HISTORICAL.json');blind={a:READ(HERE/(a+'_REVIEW.json')) for a in 'AB'}
    diag={a:READ(DIAG/(a+'_REVIEW.json')) for a in 'AB'};cal=READ(HERE/'CALIBRATED.json');audit=READ(HERE/'EDGE_AUDIT.json')
    live={a:READ(HERE/(a+'_LIVE.json')) for a in 'AB'};official=READ(ROOT/'postflight/FORMAL_AUDIT.json')
    assert official['formal_Blender']==2 and official['model_calls']==0
    assert live['A']['host_pid']!=live['B']['host_pid'] and live['A']['tools_sha']==live['B']['tools_sha'] and live['A']['fixture_sha']==live['B']['fixture_sha']
    assert not hist['lost'] and not hist['new'] and hist['same_errors'] and all(len(hist['statuses'][a]['complete'])==62 for a in 'AB')
    assert all(len(live[a]['cases'])==8 and live[a]['business']==8 and live[a]['models']==0 and live[a]['rasters']==11 for a in 'AB')
    for k in live['A']['cases']:
        a,b=[v['cases'][k] for v in live.values()]
        assert 'witness' in a and a['witness']==b['witness'] and a['rendered']==b['rendered']
        if 'optic' in a:assert a['geometry']['first_png']==b['geometry']['first_png']
    extra={a:extra_history(a,blind[a]) for a in 'AB'}
    refs=READ(ROOT/'preflight/installed_regression_final/RESULT.json')
    assert refs['processes']==160 and refs['existing_closed_processes']==3 and set(refs['cases'])==set(hist['results']['A'])|{'g09','r02'}
    raw={a:sorted(k for k in CASES if blind[a][k]['status']=='complete') for a in 'AB'}
    known=sorted(k for k in CASES if cal[k]['reach']);closed=sorted(k for k in CASES if cal[k]['closed_proof']['fully_closed'])
    assert len(known)==11 and len(closed)==3 and not set(known)&set(closed)
    assert all(set(v)<=set(known) for v in raw.values())
    assert all(blind['A'][k]['geometry']['first_png']==blind['B'][k]['geometry']['first_png'] for k in CASES)
    matrix=audit['exchange']['reprojected_source_counts']
    assert all(set(row)==set(matrix) and all((i==j)==(n>=16) for j,n in row.items()) for i,row in matrix.items())
    assert len(audit['altered_evidence'])==24
    statuses={a:{k:r['status'] for k,r in diag[a].items()} for a in 'AB'}
    panels=READ(DIAG/'CALIBRATED.json')
    assert all(v['identical_depth'] and v['identical_owner_and_source'] for v in panels.values())
    frames=[]
    for dataset in (blind,diag,{a:v['cases'] for a,v in live.items()}):
        for arm_data in dataset.values():
            frames.extend(o for r in arm_data.values() for o in r.get('frames',[]))
    assert all(p['all_objects_owner_or_source_mismatches']==0 for p in frames)
    assert all(not v.get('optic',{}).get('all_objects_owner_or_source_mismatches',0) for arm in hist['results'].values() for v in arm.values())
    missed=READ(HERE/'MISSED_VIEWS.json');assert set(missed)==set(known)-set(raw['B'])
    src=live['B']['cases']['r02'];cert=src['edge_proof'];edge=cert['candidates'][cert['selected']]
    assert src['geometry']['initial']['target_visible']==0 and cert['source_components'][0]['rows']==[512,513]
    assert all(k in cert['source_components'][0]['rows'] for k in [edge['source']])
    assert src['geometry']['native_roof']['actual_source_pixels']==src['optic']['selected']
    angles=[r['edge_proof']['candidates'][r['edge_proof']['selected']]['direction'] for r in [live['B']['cases'][k] for k in ('r02','ROTATED','THICK_COVER')]]
    out=dict(experiment=ROOT.name,quality_is_acceptance=True,cost_is_diagnostic=True,plan_sha=PLAN,blind_sha=PIN,post_design_diagnostic_sha=DIAGPIN,
             installs=builds,fixture_geometry=native,formal_implementation_pass=official['passed'],formal_audit_sha=sha(ROOT/'postflight/FORMAL_AUDIT.json'),
             closed_hosts={a:{k:v for k,v in x.items() if k not in ('cases','host_pid')} for a,x in live.items()},
             same_host_cases={k:{a:light(live[a]['cases'][k]) for a in 'AB'} for k in live['A']['cases']},
             original_roof=dict(owner=cert['source_components'][0]['name'],source_triangles=cert['source_components'][0]['rows'],
                   selected_external_edge=edge['edge'],first_saved_addresses=cert['first_sampled_addresses'],new_rays=cert['extra_probes'],
                   base_ray_samples=src['work']['focus_view_probe_samples'],camera_directions_original_rotated_thick=angles,selected=src['optic']['selected'],
                   physically_outside_roof=src['geometry']['native_roof'],surface_visibility=src['full_visibility']),
             original_history=dict(labels=78,unique=77,same_input_twice=hist['reused_geometry_labels'],groups=hist['statuses'],new=hist['new'],lost=hist['lost'],
                   accepted=[len(hist['statuses'][a]['complete']) for a in 'AB'],additional_installed_labels=extra,original_closed_reused=3,historical_review_sha=sha(HERE/'HISTORICAL.json')),
             independent_new=dict(known_reachable=known,confirmed_closed=closed,success=raw,miss=sorted(missed),camera_exchange=audit['exchange'],
                   cases={k:{a:light(blind[a][k]) for a in 'AB'} for k in CASES},calibrated_source_pixels={k:cal[k]['calibrated']['selected'] for k in CASES},
                   missed_view_diagnosis=missed),
             native_replays={k:{a:light(blind[a][k]) for a in 'AB'} for k in NATIVE},
             previous_private=dict(success={a:sorted(k for k in SETS if blind[a][k]['status']=='complete') for a in 'AB'}),
             separate_connectivity_diagnostic=dict(independent_geometry=panels,results=statuses,cases={k:{a:light(diag[a][k]) for a in 'AB'} for k in SPECS}),
             audit_summary=dict(new_independent_calls=len(blind['B'])*2,additional_topology_calls=len(diag['B'])*2,
                  verifier_corruptions=audit['altered_evidence'],local_edge_proofs={k:v['certificate'] for k,v in audit['cases'].items() if v['certificate']},
                  accepted_raster_arrays=len(frames),source_owner_mismatches=0,all_history_delivered_masks_checked=True,
                  max_absolute_matching_linear_depth_residual_m=max(f['max_matching_depth_error_m'] for f in frames)),
             model_sessions=0,default_promotion=False)
    if seal:
        out['original_archive'],out['independent_archive']=rec.last.supplement()
        prior.write(HERE/'INDEPENDENT_METRICS.json',out)
    print('quality',official['passed'],'original',src['optic']['selected'],'new',len(raw['A']),len(raw['B']),'of',len(known),'closed',len(closed),'history',out['original_history']['accepted'])
    if seal:print(out['original_archive'],out['independent_archive'])
if __name__=='__main__':
    sys.path.insert(0,str(ROOT/'install/candidate-site'))
    finalize('--seal' in sys.argv)
