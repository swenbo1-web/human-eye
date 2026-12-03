"""Verify the two field designs and publish matched request and process-memory observations."""
import argparse
import json
from pathlib import Path
from statistics import median
import sys

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE.parent),str(HERE.parent/'bvh_ordered')]
from bvh_ordered.field import load
from run_bvh_live_051 import check, equivalent, sha


def paired(base,cpp):
    diff=[a-b for a,b in zip(base,cpp,strict=True)]
    return dict(base=median(base),cpp=median(cpp),saved=median(diff),
                saved_pct=median([100*(a-b)/a for a,b in zip(base,cpp)]) if all(base) else None,
                cpp_lower=sum(d>0 for d in diff))


def image_value(value):
    if isinstance(value,dict):
        return {k:image_value(v) for k,v in value.items() if k not in {
            'image_path','arrays_path','image_ref','host_binding_sha256','binding_sha256','source_binding_sha256',
            'runtime_source_sha256','instance_id','document_epoch','scene_revision','source_revision',
            'started_ns','closed_ns','elapsed_ns'}}
    if isinstance(value,list): return [image_value(v) for v in value]
    return value


def summarize(root,group,name,plan):
    rows=[]
    for i in range(1,plan['rounds']+1):
        window=root/group/name/str(i)
        accepted=load(window/'accepted.json')
        slot=window/accepted['attempt']
        check(sha(slot/'result.json')==accepted['sha256'],'accepted field record')
        occupancy=load(slot/'occupancy.json')
        check(not occupancy['errors'] and all(s['external']==0 for s in occupancy['samples']),'occupancy')
        data=load(slot/'result.json')
        check(data['asset']==plan['scenes'][name]['asset_sha256'],'sealed fixture')
        expected_order=['base','cpp'] if i%2 else ['cpp','base']
        check(data['order']==expected_order,'counterbalanced window')
        sample={}
        canonical={}
        geometry={}
        for arm,m in data['measures'].items():
            rec={k+'_ms':v/1e6 for k,v in m['ns'].items()}
            first=load(slot/arm/'first.json')
            repeat=load(slot/arm/'repeat.json')
            if name=='Dense':
                canonical[arm]=[image_value(v) for v in (first,repeat)]
                check(first['work']['raster_completed']>0 and repeat['work']['raster_attempts']==0,'cold images and hit')
                for frame in first['frames']+repeat['frames']:
                    check(sha(Path(frame['image_path']))==frame['image_sha256'] and
                          sha(Path(frame['arrays_path']))==frame['arrays_sha256'],'on-disk image and arrays')
                rec['raster_ms']=sum(f['stages']['actual_raster']['elapsed_ns'] for f in first['frames'])/1e6
            else:
                check(m['calls'][0]>0 and m['calls'][1]==0,'physical first and repeat')
                geometry[arm]=[first,repeat]
                if group=='independent':
                    for answer in geometry[arm]:
                        for key in ('scene_revision','scene_fingerprint','document_epoch'):
                            answer['binding'].pop(key,None)
            events=[json.loads(line) for line in (slot/arm/'audit.jsonl').read_bytes().splitlines()]
            trace=next(e['trace'] for e in events if e['event']=='request_trace' and e['trace']['operation']=='mcp.observe')
            for span in trace['spans']:
                if span['name'] in ('host.capture','observation.surface_scan'):
                    rec[span['name']+'_ms']=span['duration_ns']/1e6
            # The initial shared-host experiment sampled a venv redirector.
            # Worker identity and memory are taken only from the independent-host series.
            if group=='independent':
                check(all(e.get('pid',m['pid'])==m['pid'] for e in events),'real engine PID')
                if name in ('G508','Dense'):
                    check(bool(m['module'])==(arm=='cpp'),'actual mapped C++ image')
                if m['module']: check(sha(Path(m['module']))==load(root/'INSTALL.json')['native_sha256'],'mapped kernel pin')
                mem=m['mem']
                for k in ('peak_ws','peak_commit','private'):
                    rec[k+'_mib']=mem['repeat'][k]/2**20
                rec['first_private_growth_mib']=(mem['first']['private']-mem['ready']['private'])/2**20
            sample[arm]=rec
        if canonical: check(canonical['base']==canonical['cpp'],'all public image facts and work counters')
        if geometry:
            for a,b in zip(geometry['base'],geometry['cpp'],strict=True):
                equivalent(a,b,nearest=name=='G508')
                check(a['coverage']==b['coverage'],'complete geometric coverage')
        rows.append(dict(order=data['order'],record=accepted['sha256'],**sample))
    metrics={key:paired([r['base'][key] for r in rows],[r['cpp'][key] for r in rows]) for key in rows[0]['base']}
    return dict(windows=rows,metrics=metrics)


def main(root,output):
    plan=load(root/'PLAN.json')
    check(load(root/'base_parity.json')==load(root/'cpp_parity.json'),'full replay and checkpoint parity')
    data=dict(plan=plan,confirmation_plan=load(root/'INDEPENDENT_PLAN.json'),installation=load(root/'INSTALL.json'),
              controls=load(root/'CONTROLS.json'),asan=load(root/'ASAN.json'),pixel_memory=load(root/'PIXEL_MEMORY.json'),
              replays=load(root/'cpp_parity.json'),suites={k:load(root/(k+'_suite.json')) for k in ('base','cpp')})
    suites=data['suites']
    check(suites['base']['tests']==suites['cpp']['tests']>0,'matched suite sizes')
    for suite in suites.values():
        check(not (suite['skips'] or suite['errors'] or suite['failures']),'complete regression suite')
    for kind,values in data['controls'].items():
        for key,value in values.items():
            if key not in ('traced_peak_bytes','retained_python_bytes'):
                check(data['asan'][kind][key]==value,'instrumented differential coverage')
    for group in ('field','independent'):
        if (root/group).is_dir():
            data[group]={name:summarize(root,group,name,plan) for name in plan['scenes']}
    pilot=root.parent/'SUMMARY.json'
    if pilot.is_file():
        original=load(pilot)
        data['preliminary']=dict(sha256=sha(pilot),source=original['installation']['source_sha256'],
            binary=original['installation']['native_sha256'],
            reason='baseline-conditioned shared Blender, repeated with independent fresh hosts',
            metrics={group:{name:r['metrics'] for name,r in original[group].items()}
                     for group in ('field','independent')})
    data['primary']={n:row['metrics']['first_ms']['saved_pct']>=5 and row['metrics']['first_ms']['cpp_lower']>=6
                     for n,row in data['independent'].items() if n in ('Dense','G508')}
    contracts=root/'functional'/'contracts'
    data['functional']={}
    for acc in sorted(contracts.glob('*/*/accepted.json')):
        accepted=load(acc)
        path=acc.parent/accepted['slot']/'result.json'
        check(sha(path)==accepted['sha256'],'functional binding')
        row=load(path)
        data['functional'][acc.parent.parent.name+'/'+acc.parent.name]={
            k:row[k] for k in ('asset','receipts_per_arm','answers','order')}
    expected={'light/1':2,'light/2':2,'ranking_and_relations/1':4,'region/1':2,'scan/1':2}
    check({k:v['receipts_per_arm'] for k,v in data['functional'].items()}==expected,'functional coverage')
    output.write_text(json.dumps(data,indent=2,allow_nan=False)+'\n',encoding='utf8',newline='\n')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    ap.add_argument('output',type=Path)
    args=ap.parse_args()
    main(args.root,args.output)
