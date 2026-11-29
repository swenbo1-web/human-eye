"""Summarize only independently verified results; the private captures and image arrays stay in the local archive."""
from hashlib import sha256
from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_bytes())
def main():
    blind=read(HERE/'BLIND_RESULT.json');native=read(HERE/'NATIVE_REVIEW.json');cust=read(HERE/'CUSTODY.json')
    reg=read(HERE/'REGRESSION.json')['groups'];comparison=read(HERE/'coplanar_comparison/RESULT.json')
    reported=read(HERE.parents[1]/'sealed/RESULT.json');normal=read(HERE/'CLEAN_CONSOLE.json')
    cases={}
    for k,r in blind.items():
        b=r['B'];v=b['verified'] or {};ang=v.get('angular') or {}
        cases[k]=dict(independent_camera_pixels=r['oracle_pixels'],closed=r['closed'],baseline_pixels=r['A']['pixels'],candidate_pixels=b['pixels'],state=b['status'],scoped=v.get('scope'),angle_stage=ang.get('state'),additional_local_limit=64,total_additional_local=v.get('local_used'),full_surface=b['full_surface'],rasters=b['rasters'],candidate_png_sha256=b['png'],candidate_rx_sha256=b['rx'])
    native_summary={}
    for arm,side in native.items():
        measured=reported['native'][arm];saved=side['cases'];spot=saved['RAIL_NEAREST']
        assert side['public_exchanges']==measured['public_calls'] and measured['business']==side['host_calls'] and measured['closed_PNGs']==side['reopens']
        native_summary[arm]=dict(public_calls=side['public_exchanges'],geometry_and_directory_calls=side['host_calls'],rasters=sum(row['rasters'] for row in saved.values()),actual_closed_reopens=side['reopens'],window_seconds=measured['complete_seconds'],candidate_cases={k:dict(pixels=saved[k]['pixels'],initial=saved[k]['first_source_pixels'],png=saved[k]['png'],state=saved[k]['status'],scope=(saved[k]['probe_check'] or {}).get('scope')) for k in side['source_shapes']},rail=dict(prediction_regions=saved['RAIL_DEFAULT']['prediction_regions'],directory_objects=saved['RAIL_DIRECTORY']['objects'],selected=saved['RAIL_DIRECTORY']['selected'],pixels=spot['pixels'],distance_m=spot['distance'],pixel=spot['anchor'],png=spot['png']),host_bytes=measured['host_bytes'])
    accepted=[r for r in cases.values() if r['baseline_pixels']==0 and r['independent_camera_pixels']>=16]
    count=sum(r['candidate_pixels']>=16 for r in accepted);assert len(accepted)==4 and count==3
    out=dict(product=cust['B'],installed_baseline=cust['A'],official_archive=cust['archive'],official_formal_score=cust['formal_audit_sha256'],independent_decision='Engineering mechanism confirmed. One of four independently reachable prior misses remains unknown. Complete usability criterion remains open.',holdout=dict(index=sha256((HERE/'holdout_inputs/INDEX.json').read_bytes()).hexdigest(),cases=cases,newly_recovered=count,baseline_misses_with_positive_witness=len(accepted),closed_controls=sum(v['closed'] for v in cases.values()),visible_controls=sum(v['baseline_pixels']>0 for v in cases.values())),confirmed_regressions=reg,coplanar_comparison=comparison,real_Blender=native_summary,console_install=dict(wheel=normal['wheel'],source=normal['source'],pixels=normal['pixels'],PNG_SHA256=normal['png_sha256'],model_calls=normal['model_calls'],additional_Blender=normal['new_Blender'],exit=normal['exit']),known_sparse_unresolved=['s03','s15','t08','h05','h09','h13'])
    with (HERE/'INDEPENDENT_RESULT.json').open('x',encoding='utf8',newline='\n') as f:json.dump(out,f,ensure_ascii=False,indent=2);f.write('\n')
    print(count,len(accepted),list(native_summary),flush=True)
if __name__=='__main__':main()
