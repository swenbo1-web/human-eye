"""Publish independently checked quality facts. Task entry observations stay separate from formal Blender A/B counts."""
from pathlib import Path
from hashlib import sha256
import json
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
def read(p):return json.loads(p.read_bytes())
def save(p,value):
    with p.open('x',encoding='utf8',newline='\n') as f:json.dump(value,f,ensure_ascii=False,indent=2);f.write('\n')
def run():
    idn=read(HERE/'CUSTODY.json');formal=read(ROOT/'postflight/FORMAL_AUDIT.json');native=read(HERE/'NATIVE_REVIEW.json')
    rg=read(HERE/'REGRESSION.json');blind=read(HERE/'BLIND_RESULT.json');opt=read(HERE/'APERTURE_REVIEW.json');fresh=read(HERE/'CLEAN_CONSOLE.json')
    probes=read(HERE/'TASK_ENTRY.json')['results']
    for n,r in probes.items():
        d=HERE/'task_entry'/n
        assert sha256((d/'RX.bin').read_bytes()).hexdigest()==r['rx_sha256'] and r['exit']==0 and not r['host_unavailable']
    assert all(probes[n]['pair_binding'][0]['status']=='unresolved' and not probes[n]['emitted_focus'] for n in ('geometry_text','geometry_image'))
    named=probes['named_text'];assert named['pair_binding'][0]['status']=='resolved'
    named_wire=json.loads((HERE/'task_entry/named_text/RX.bin').read_bytes().splitlines()[-1]);named_body=json.loads(named_wire['result']['content'][0]['text'])
    assert named['status']=='blocked' and named_body['reason_codes']==['reference_pair_geometry_unknown']
    assert probes['active_geometry_task']['mcp_is_error'] and probes['active_geometry_task']['host_commands']==[]
    assert probes['explicit_active']['focus_objects']==['M21','M13'] and probes['explicit_active']['target_source_pixels']==16216
    assert probes['explicit_active']['image_sha256']==[fresh['png_sha256']]
    cases={}
    for arm in ('A','B'):
        v=native[arm];cases[arm]={k:v['cases'][k]['pixels'] for k in ('hole_open','hole_filled','closed_self')}
        x=formal['arms'][arm]
        assert v['host_calls']==x['actual_public_business_calls']==12 and v['public_exchanges']==16 and x['actual_rasters']==8 and v['reopens']==6
        assert v['cases']['hole_open']['surface' if 'surface' in v['cases']['hole_open'] else 'status']==('unknown' if arm=='A' else 'complete')
    gains={k:m['recovered'] for k,m in rg['groups'].items() if m['recovered']}
    assert gains=={'native_source_3':['hole_open'],'revealed_4':['w01']} and sum(x['public_exchanges'] for x in rg['groups'].values())==388
    for k,v in blind.items():
        assert v['A']['surface']==v['B']['surface']=='unknown'
        assert v['B']['pixels']>0 or (v['closed'] and v['B']['status']=='unknown')
        assert v['B']['rasters']==2 and v['A']['rasters']==2
    selected={k:{'baseline':v['A']['pixels'],'candidate':v['B']['pixels'],'fixed_camera':v['fixed_camera_pixels'],'closed':v['closed'],
                 'anchor':v['B']['public_anchor'],'first_frame_same':v['A']['first_png']==v['B']['first_png']} for k,v in blind.items()}
    m=native['B']['cases']['hole_open']
    assert m['pixels']==4299 and m['first_source_pixels']==0 and m['anchor']==dict(row=211,column=484,source_triangle_index=0)
    assert m['png']=='8ba1de48a5c160e84a31407e5cb9aa0a4e236a1fe8e54c4a90cd73709e1f9c88'
    remaining=['s03','s15','t08','h05','h09','h13']
    for name in remaining:assert any(rows.get(name,{}).get('B',{}).get('pixels')==0 for rows in rg['rows'].values())
    save(HERE/'INDEPENDENT_RESULT.json',dict(product=idn['B'],baseline=idn['A'],archive=idn['archive'],original_audit_sha256=idn['formal_audit_sha256'],verified_refs=idn['refs'],
         formal_by_arm={arm:dict(pixels=cases[arm],public_business=12,public_envelopes=16,native_tcp=12,rasters=8,reopened_png=6,
                 model=0,slot_s=formal['arms'][arm]['complete_slot_ns']/1e9) for arm in 'AB'},independent_witness=dict(pixels=m['pixels'],png=m['png'],anchor=m['anchor'],
                 full_scene_initial_pixels=m['first_source_pixels'],full_surface_visibility='unknown',geometry=m['probe_check']['tessellation'],basis=m['probe_check']['scope'],
                 actual_local_samples=m['probe_check']['local_used']),reserved_cases=selected,
         fixed_pose=opt['cases'],regressions=rg['groups'],public_replay_envelopes=388,known_reachable_unknown=remaining,
         focus_entry_probe=probes,legacy_named_reason_codes=named_body['reason_codes'],
         independent_clean_console={k:fresh[k] for k in ('cold_new_venv','import_path_injection','wheel_sha256','pixels','exit','rasters','model_calls','new_Blender')},
         formal_excludes='post-closure installed public replays, cold console and task entry probes',
         notes=['The first independent candidate launcher stopped at the package-identity assertion before any call. Frozen source and original baseline then used a fresh candidate interpreter.',
                'A legacy output summarizer initially selected a non-pair record without status after two closed CLI processes. Both original stdout streams were reread without a retry.'],
         administrative_sources={k:sha256((HERE/k).read_bytes()).hexdigest() for k in ('CUSTODY.json','NATIVE_REVIEW.json','APERTURE_REVIEW.json','BLIND_RESULT.json','REGRESSION.json','TASK_ENTRY.json','CLEAN_CONSOLE.json')}))
    print(gains,[(k,v['candidate'])for k,v in selected.items()])
if __name__=='__main__':run()
