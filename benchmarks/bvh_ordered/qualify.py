"""Recheck the installed field evidence, produce paired timings and seal the raw file index."""
import argparse
import json
from pathlib import Path
import statistics
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bvh_ordered.field import identities, load, same
from run_bvh_live_051 import check, save, sha


def paired(pairs):
    return dict(base_ms=statistics.median(a for a,b in pairs)/1e6,
                arm_ms=statistics.median(b for a,b in pairs)/1e6,
                saved_ms=statistics.median((a-b)/1e6 for a,b in pairs),
                saved_pct=statistics.median(100*(1-b/a) for a,b in pairs),
                faster=sum(b<a for a,b in pairs), windows=len(pairs))


def stable_work(value):
    if isinstance(value, dict):
        # Tokens are scoped to one decoder. The remaining audit values cover
        # every charged count, disposition, dependency hit and cache size.
        return {k: stable_work(v) for k,v in value.items()
                if k not in ('surface_dependency_key','surface_dependency_objects','display_read_ns',
                             'estimated_compute_ms_avoided')}
    if isinstance(value, list):
        return [stable_work(v) for v in value]
    return value


def trace_spans(folder):
    traces=[r['trace'] for line in (folder/'audit.jsonl').read_bytes().splitlines()
            if (r:=json.loads(line))['event']=='request_trace' and r['trace']['operation']=='mcp.observe']
    return [{s['name']:s['duration_ns'] for s in trace['spans']} for trace in traces]


def check_arm(folder, arm):
    life=load(next(p for p in (folder/'lifecycle.json',folder/'close.json') if p.is_file()))
    check(life['returncode']==0,'service exit')
    answers=load(folder/'answers.json')
    wire=[json.loads(v) for v in (folder/'wire.jsonl').read_bytes().splitlines()]
    requests={v['id']:v for v in wire if 'method' in v and 'id' in v}
    replies={v['id']:v['result'] for v in wire if 'result' in v}
    check(requests.keys()==replies.keys(),'wire correspondence')
    meta=replies[1]['_meta']['human_eye']
    check(meta['production_mode'] and meta['source_sha256']==arm['source'] and meta['source_file_count']==147,'wire identity')
    receipts=[]
    for idx,req in requests.items():
        if req['method']=='tools/call':
            check(req['params']['arguments']['include_image'] is False and req['params']['arguments']['response_detail']=='full','whole no-image read')
            result=replies[idx]
            check(not result.get('isError') and [x['type'] for x in result['content']]==['text'],'text receipt')
            receipts.append(json.loads(result['content'][0]['text']))
    check(receipts==list(answers.values()),'archived answers match wire')
    work=[r['task_work'] for line in (folder/'audit.jsonl').read_bytes().splitlines()
          if (r:=json.loads(line))['event']=='observe']
    check(len(work)==len(answers),'audit count')
    return answers,work


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    plan=load(args.plan)
    root=args.plan.parent
    arms=identities(plan)
    results=dict(plan=plan, installs={}, cases={}, receipts=0)
    for k,arm in arms.items():
        build=arm['release'].parents[2]/'build'
        data=load(build/'BUILD.json')
        wheel=next(f for f in data['artifacts'] if f['file'].endswith('.whl'))
        check(sha(build/wheel['file'])==wheel['sha256'],'wheel')
        results['installs'][k]=dict(source=arm['source'],host=arm['host'],entry=plan['arms'][k]['entry'],
                                    wheel=wheel['sha256'],version=data['distribution_version'])
    for case in plan['cases']:
        rows=[]
        coverages=[]
        rejected=[]
        mode=case['mode']
        for i in range(1,case['rounds']+1):
            window=root/'field'/case['name']/str(i)
            accepted=load(window/'accepted.json')
            slot=window/accepted['attempt']
            check(sha(slot/'result.json')==accepted['result_sha256'],'accepted row hash')
            result=load(slot/'result.json')
            others=[p.name for p in window.glob('attempt_*') if p!=slot]
            rejected.extend((i,name) for name in sorted(others))
            occupancy=load(slot/'occupancy.json')
            check(occupancy['samples'] and not occupancy['errors'] and
                  not any(x['external'] for x in occupancy['samples']),'occupied window')
            close=load(next((slot/'native').glob('CLOSE_*.json')))
            session=load(slot/'native/SESSION.json')
            check(close['exit_code']==0 and close['process_reaped'] and close['error'] is None and
                  close['source_file_unchanged'] and close['protected_files_unchanged'] and
                  session['asset_sha256']==plan['scenes'][case['scene']]['asset_sha256'],'native close and fixture')
            base,base_work=check_arm(slot/'base',arms['base'])
            results['receipts']+=len(base)
            def cache_time(work):
                return [row.get('measurement_cache_after',{}).get('estimated_compute_ms_avoided') for row in work]
            cache_estimates={'base':cache_time(base_work)}
            for k in result['order']:
                if k=='base':
                    continue
                arm,work=check_arm(slot/k,arms[k])
                cache_estimates[k]=cache_time(work)
                results['receipts']+=len(arm)
                check(base.keys()==arm.keys() and stable_work(base_work)==stable_work(work),'work counters '+case['name'])
                for label,a in base.items():
                    same(a,arm[label],arms['base']['host'],arms[k]['host'])
            if case['scene']=='ContactGrid':
                check(base['nearest_first']['distance_m']==0 and len(base['nearest_first']['nearest_objects'])==4 and
                      [p['surface_work']['solver_path'] for p in base_work[0]['pairs'].values()]==['032']*4,'tied 032 control')
            raw=dict(window=i,order=result['order'],times_ns=result['times_ns'],result_sha256=accepted['result_sha256'],
                     spans_ns={k:dict(zip(base,trace_spans(slot/k),strict=True)) for k in result['order']})
            if 'audits' in result:
                raw.update(audits=result['audits'],display_hide_render=result['display_hide_render'])
            if mode=='scan_edit':
                raw['estimated_compute_ms_avoided']=cache_estimates
            if 'gc_ns' in result:
                raw['gc_ns']=result['gc_ns']
            rows.append(raw)
            coverage=result['coverage']
            if coverage not in coverages:
                coverages.append(coverage)
        summaries={}
        for k in rows[0]['times_ns'].keys()-{'base'}:
            summaries[k]={label:paired([(r['times_ns']['base'][label],r['times_ns'][k][label]) for r in rows])
                          for label in rows[0]['times_ns']['base'] if not label.startswith('read_')}
        results['cases'][case['name']]=dict(statistics=summaries,rows=rows,coverage=coverages,unused_attempts=rejected)
    index={p.relative_to(root).as_posix():sha(p) for case in plan['cases']
           for p in sorted((root/'field'/case['name']).rglob('*')) if p.is_file()}
    index_file=root/(args.plan.stem+'_FIELD_INDEX.json')
    save(index_file,index)
    results['raw']=dict(root=str(root),files=len(index),index=index_file.name,field_index_sha256=sha(index_file),plan_sha256=sha(args.plan))
    for name in ('unit.log','base-parity.json','candidate-parity.json'):
        if (root/name).is_file():
            results['raw'][name]=sha(root/name)
    if (root/'base-parity.json').exists():
        a,b=[load(root/(k+'-parity.json')) for k in ('base','candidate')]
        check(a.pop('source')==arms['base']['source'] and b.pop('source')==arms['candidate']['source'] and a==b,'complete parity')
        results['parity']=b
    args.output.write_bytes((json.dumps(results,indent=2,allow_nan=False)+'\n').encode('utf8'))
    for name,case in results['cases'].items():
        print(name,{l:(round(v['base_ms'],2),round(v['arm_ms'],2),round(v['saved_pct'],2),v['faster'])
                    for l,v in case['statistics']['candidate'].items()})


if __name__=='__main__':
    main()
