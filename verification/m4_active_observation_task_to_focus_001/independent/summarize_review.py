"""Assemble separate native, frozen holdout, regression and diagnostic ledgers."""
import json
from hashlib import sha256
from pathlib import Path
R=Path(__file__).resolve().parent
def load(n):return json.loads((R/n).read_bytes())
def sha(n):return sha256((R/n).read_bytes()).hexdigest()
native=load('NATIVE_REVIEW.json');blind=load('BLIND_SCORE.json');diag=load('DIAGNOSTIC_RESULT.json');control=load('DENSITY_CONTROLS.json')
published=load('CUSTODY.json')
good=sum(r['passed'] for r in blind.values());assert good==3
labels=('rail_panel','rail_floor','rail_none','rail_literal_square','assembly_panel')
active={}
for k in labels:
    asset='assembly' if k.startswith('assembly') else 'rail';actual=native['arms'][asset+'_B']['results'][k]
    active[k]={key:v for key,v in actual.items() if key not in ('path','ref')}
    assert actual['host_reads']==1 and all(fr['owner_or_source_mismatches']==0 for fr in actual.get('all_frames',[]))
hs=load('HISTORY_REVIEW.json');clean=load('CLEAN_CONSOLE.json')
result=dict(candidate=published['B'],base=published['A'],engineering_evidence='0043f3bccda6543f4e886bca2429a1f395423630',
    frozen_plan='3a5288726ab3d8829e8d48ffca9a05e21b3439b1',
    native_original_tasks=dict(passed=5,total=5,solved=3,negative=2,normal_exit=4,cases=active,actual=native['totals'],new_admin_Blender=0),
    independent_frozen=dict(passed=good,total=len(blind),all_required=False,rows={k:dict(expected=r['expected'],passed=r['passed'],host_reads=r['host_reads'],
            actual={kk:v for kk,v in r['actual'].items() if kk not in ('path','ref')},tx=r['wire_tx'],rx=r['wire_rx']) for k,r in blind.items()}),
    differential=dict(original_wording_in_renamed_scene=dict(pixels=control['canonical_on_renamed']['pixels'],distance=control['canonical_on_renamed']['distance_m']),
        revised_wording_on_original_scene=diag['results']['rephrased_on_original'],independent_clean_console={k:v for k,v in clean.items() if k!='second_path'},
        exact_coplanar_distractor=dict(before_faces=4,after_faces=256,material_m2='7/4',control=control['floor_with_tessellated_l_plate']),
        exact_coplanar_winner=dict(before_faces=8,after_faces=512,material_m2='448',control=control['floor_with_tessellated_ring'])),
    historical=dict(groups=hs['groups'],total_wires=388,known_reachable_unknown=hs['known_reachable_unknown']),
    mechanism_scope='Task-conditioned focus for a bounded Chinese geometric language, verified on actual source instances; natural model/desktop deployment outside this trial.',
    default_integration='pending',formal_model_calls=0,review_model_calls=0,formal_archive=published['archive'],
    receipts={n:sha(n) for n in ('NATIVE_REVIEW.json','BLIND_SCORE.json','CUSTODY.json','HISTORY_REVIEW.json','CLEAN_CONSOLE.json','DIAGNOSTIC_RESULT.json','DENSITY_CONTROLS.json')})
with (R/'INDEPENDENT_RESULT.json').open('x',encoding='utf8',newline='\n') as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n')
print('public export',good,len(blind),native['totals'])
