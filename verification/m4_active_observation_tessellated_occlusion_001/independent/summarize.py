"""Assemble the published comparison from independently verified receipts."""
from hashlib import sha256
from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]

def read(p):return json.loads(p.read_bytes())

def build():
    custody=read(HERE/'CUSTODY.json')
    native=read(HERE/'NATIVE_REVIEW.json')
    blind=read(HERE/'BLIND_RESULT.json')
    aperture=read(HERE/'APERTURE_REVIEW.json')
    diagnostics=read(HERE/'OUTLINE_DIAGNOSTIC.json')
    history=read(HERE/'REGRESSION.json')['groups']
    independent=read(HERE/'CLEAN_CONSOLE.json')
    audit=read(ROOT/'postflight/FORMAL_AUDIT.json')
    overview={}
    for arm in 'AB':
        calls=native[arm]['cases']
        scopes=[k for k in calls if k in native[arm]['source_shapes']]
        stages=audit['arms'][arm]
        dir=calls['RAIL_DIRECTORY']
        receipt=ROOT/'slots'/arm/'wire/003/RX.bin'
        assert sha256(receipt.read_bytes()).hexdigest()==calls['RAIL_DEFAULT']['rx']
        facts=json.loads(read(receipt)['result']['content'][0]['text'])['facts']
        assert facts['inspection']['state']=='prediction_only' and len(facts['regions'])==84 and all(i['status']=='unknown' for i in facts['regions'])
        rail=calls['RAIL_NEAREST']
        overview[arm]=dict(observed={k:calls[k]['pixels'] for k in scopes},public_envelopes=native[arm]['public_exchanges'],host_tcp_calls=native[arm]['host_calls'],
              public_business=len(calls),constructed_rasters=stages['actual_rasters'],closed_png_reopens=native[arm]['reopens'],wall_time_s=stages['complete_slot_ns']/1e9,
              model_calls=stages['model_calls'],rail=dict(initial_regions=len(facts['regions']),initial_region_state='prediction_only',directory_objects=dir['objects'],selected=dir['selected'],
              source_pixels=rail['pixels'],distance_m=rail['distance'],source_pair=rail['source_pair'],public_witness=rail['anchor'],warm_rasters=calls['RAIL_WARM']['rasters']))
    assert overview['A']['observed']==overview['B']['observed']
    blind_rows={k:dict(A=v['A']['pixels'],B=v['B']['pixels'],fixed_view=v['oracle_pixels'],closed=v['closed']) for k,v in blind.items()}
    previous_misses=[v for v in blind_rows.values() if v['A']==0 and not v['closed']]
    assert len(previous_misses)==1
    result=dict(product=custody['B'],baseline=custody['A'],source_remote_verified=custody['refs'],original_archive=custody['archive'],original_audit=custody['formal_audit_sha256'],
       quality=dict(tessellated_planar_transfer=True,new_real_Blender_recoveries=0,blind_new_recovered=sum(v['B']>0 for v in previous_misses),blind_new_reachable_misses=len(previous_misses),active_observation_unconditional_release=False),
       public_replays=history,verified_public_replays=sum(v['public_exchanges'] for v in history.values()),blind=blind_rows,formal_native=overview,
       original_aperture=aperture['cases'],counterfactual=diagnostics,
       independent_clean_console={k:independent[k] for k in ('cold_new_venv','import_path_injection','wheel_sha256','pixels','public_calls','rasters','new_Blender','model_calls','exit')},
       derived_diagnostic_cost=dict(requests=7,successful=4,rejected_edge_hints=3,total_constructed_rasters=sum(s['render_count'] for s in diagnostics['results'].values()),new_Blender=0,model_calls=0),
       known_other_reachable_unknown=['s03','s15','t08','h05','h09','h13'],task_to_focus='Rail receiver got its target/reference from a client-side geometry rule and the current directory.',
       source_fields={f:sha256((HERE/f).read_bytes()).hexdigest() for f in ('CUSTODY.json','BLIND_RESULT.json','REGRESSION.json','NATIVE_REVIEW.json','CLEAN_CONSOLE.json','APERTURE_REVIEW.json','OUTLINE_DIAGNOSTIC.json')})
    assert result['verified_public_replays']==374 and all(x['model_calls']==0 for x in overview.values())
    with (HERE/'INDEPENDENT_RESULT.json').open('x',encoding='utf8',newline='\n') as f:
        json.dump(result,f,indent=2,ensure_ascii=False);f.write('\n')
    print('published facts',result['quality'])

if __name__=='__main__':build()
