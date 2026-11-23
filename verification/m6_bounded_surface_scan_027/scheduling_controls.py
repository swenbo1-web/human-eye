"""Supplementary actual-reducer scheduling/delivery limits; archived replay only.

Separate from the frozen primary controls. Sources and ordinary max limits are
unchanged; only the existing surface_scan_result public test parameters differ.
"""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
PRIVATE=HERE/'private'
OUT=PRIVATE/'oracle/scheduling'


def artifact(p):
    p=Path(p).resolve();raw=p.read_bytes()
    return {'path':str(p),'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}
def save(p,value):
    with Path(p).open('x',encoding='utf-8')as f:json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n')
    return artifact(p)


def child(arm):
    repo=PRIVATE/'runtime'/arm/'repo';sys.path[:0]=[str(repo.resolve()),str(HERE)]
    import inputs
    from human_eye_plugin import blender_mcp_host,surface_scan,scene_cache
    source_before=artifact(surface_scan.__file__)
    host=blender_mcp_host.BlenderMCPHost(repo,port=9,timeout_s=30.)
    replay=inputs.install(host,PRIVATE/'inputs/INPUTS.json',sequence=('BASE',))
    packet=host.capture_surface_scan(.002,time.perf_counter_ns()+30_000_000_000,64*1024*1024)
    dependencies=host.surface_scan_dependencies(packet)
    assert dependencies is not None
    root=OUT/arm;root.mkdir()
    full_cache=scene_cache.SpatialSceneCache()
    work={};full=surface_scan.surface_scan_result(packet,full_cache,lambda _:None,diagnostics=work,_dependencies=dependencies)
    identity=inputs.verify(PRIVATE/'inputs/INPUTS.json','BASE',full,work,'full')
    assert full['status']=='complete' and full['coverage']['total_pairs']==276
    full_ref=save(root/'ORDINARY_COMPLETE.json',{'body':full,'work':work,'independent_archive_equivalence':identity})
    controls=[]
    for maximum in (0,1):
        cache=scene_cache.SpatialSceneCache();stats={}
        body=surface_scan.surface_scan_result(packet,cache,lambda _:None,diagnostics=stats,max_new_pairs=maximum,_dependencies=dependencies)
        coverage=body['coverage'];states=stats['dispositions']
        checks={'declared_partial':body['status']=='partial','all_pairs_in_diagnostic':len(states)==276,
                'all_pairs_in_public_denominator':coverage['total_pairs']==276,
                'nonempty_deferred':coverage['deferred']>0,
                'no_unknown_invented':coverage['unknown']==0,
                'kernel_calls_capped':stats['kernel_calls']<=maximum,
                'partition_complete':sum(coverage[k]for k in ('bound_excluded','measured_match','measured_nonmatch','unknown','deferred'))==276,
                'matches_not_more_than_computed':len(body['matches'])<=maximum,
                'all_unmeasured_declared':all(row['status']!='measured_match'or 'distance_m'in row for row in states)}
        controls.append({'mode':'scheduler_limit','max_new_pairs':maximum,'checks':checks,'status':'PASS'if all(checks.values())else'FAIL',
                         'raw':save(root/('PAIR_LIMIT_'+str(maximum)+'.json'),{'body':body,'work':stats})})
    # Full real distance/negative cache is already populated. Force only the
    # existing delivery limit, keeping the complete geometric pair accounting.
    budget=len(json.dumps(full,sort_keys=True,separators=(',',':')).encode())//2
    delivery_stats={}
    partial=surface_scan.surface_scan_result(packet,full_cache,lambda _:None,diagnostics=delivery_stats,
                max_new_pairs=0,max_delivery_bytes=budget,_dependencies=dependencies)
    delivered=partial['delivery'];n=delivered['delivered_matches']
    checks={'declared_partial':partial['status']=='partial','delivery_declared_incomplete':delivered['complete']is False,
            'complete_match_total_preserved':delivered['matches_total']==71,
            'strict_prefix_delivered':0<=n<71 and partial['matches']==full['matches'][:n],
            'all276_geometry_dispositions_retained':len(delivery_stats['dispositions'])==276 and partial['coverage']['total_pairs']==276,
            'no_fake_geometric_deferred':partial['coverage']['deferred']==0,
            'no_new_kernel_work':delivery_stats['kernel_calls']==0,
            'public_reason_explicit':delivered['reason']=='surface_scan_delivery_budget'}
    controls.append({'mode':'delivery_limit','checks':checks,'status':'PASS'if all(checks.values())else'FAIL',
                     'raw':save(root/'DELIVERY_PARTIAL.json',{'body':partial,'work':delivery_stats})})
    replay_record=replay.restore();host.close()
    assert artifact(surface_scan.__file__)==source_before
    result={'status':'PASS'if all(r['status']=='PASS'for r in controls)else'FAIL','arm':arm,'ordinary_complete':full_ref,
            'controls':controls,'source_unchanged':source_before,'replay':replay_record,
            'new_Blender_runs':0,'scope':'actual surface_scan_result on archived decoded BASE; no timing or live-host claim'}
    save(root/'RESULT.json',result)
    return result['status']=='PASS'


def run():
    OUT.mkdir(parents=True,exist_ok=False);start=time.perf_counter();rows=[]
    for arm in ('A','B'):
        p=subprocess.run([sys.executable,'-I','-B','-X','utf8',str(Path(__file__).resolve()),'--child',arm],stdout=subprocess.PIPE,stderr=subprocess.PIPE,
            timeout=60,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        (OUT/(arm+'.stdout')).write_bytes(p.stdout);(OUT/(arm+'.stderr')).write_bytes(p.stderr)
        row={'arm':arm,'returncode':p.returncode,'stdout':artifact(OUT/(arm+'.stdout')),'stderr':artifact(OUT/(arm+'.stderr'))}
        ref=OUT/arm/'RESULT.json';row['result']=artifact(ref)if ref.exists()else None
        row['status']='PASS'if p.returncode==0 and ref.exists()and json.loads(ref.read_bytes())['status']=='PASS'else'FAIL';rows.append(row)
    result={'status':'PASS'if all(r['status']=='PASS'for r in rows)else'FAIL','arms':rows,'wall_s':time.perf_counter()-start,
            'completed_utc':datetime.now(timezone.utc).isoformat(),'source':artifact(__file__),'new_Blender_runs':0}
    print(json.dumps(save(OUT/'RESULT.json',result)),flush=True)
    return result['status']=='PASS'


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--child',choices=('A','B'));args=parser.parse_args()
    raise SystemExit(0 if(child(args.child)if args.child else run())else 1)
