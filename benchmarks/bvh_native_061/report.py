"""Recheck the paired prototype replays and model whole-request latency from real 060 kernel spans."""
import argparse
import json
from pathlib import Path
from statistics import mean, median
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/'bvh_ordered'),str(HERE.parent)]
from adaptive_pool import check, digest
from bvh_ordered.field import load
from qualify import paired
from run_bvh_live_051 import sha


def model(rows):
    def evaluate(field, speed):
        pairs = [(r['total_ns'], r['total_ns'] - r[field]*(1-1/speed)) for r in rows]
        return dict(request_ms=median(p for _,p in pairs)/1e6, speedup=median(t/p for t,p in pairs),
                    saved_pct=median(100*(1-p/t) for t,p in pairs))
    return dict(request_ms=median(r['total_ns'] for r in rows)/1e6,
                kernel_ms=median(r['kernel_ns'] for r in rows)/1e6,
                rest_ms=median(r['total_ns']-r['kernel_ns'] for r in rows)/1e6,
                kernel_pct=median(100*r['kernel_ns']/r['total_ns'] for r in rows),
                r3_pct=median(100*r['r3_ns']/r['total_ns'] for r in rows),
                tree_pct=median(100*r['tree_ns']/r['total_ns'] for r in rows),
                calls=[r['calls'] for r in rows],
                whole_kernel={str(s):evaluate('kernel_ns',s) for s in (2,4,8)},
                r3_only_4x=evaluate('r3_ns',4),windows=rows)


def read_field(root):
    plan = load(root/'PLAN.json')
    result, files = {}, {}
    for name in plan['field_series']:
        series = {}
        for i in range(1,plan['field_rounds']+1):
            window = root/'field'/name/str(i)
            accepted = load(window/'accepted.json')
            slot = window/accepted['attempt']
            folder = slot/'service'
            check(sha(slot/'result.json') == accepted['sha256'],'field window')
            data = load(slot/'result.json')
            occ = load(slot/'occupancy.json')
            check(occ['samples'] and not occ['errors'] and not any(s['external'] for s in occ['samples']),'occupancy')
            close = load(next((slot/'native').glob('CLOSE_*.json')))
            check(close['process_reaped'] and close['exit_code']==0 and close['error'] is None and
                  close['source_file_unchanged'] and close['protected_files_unchanged'] and
                  load(folder/'close.json')['returncode']==0,'service and Blender exited')
            check(load(slot/'native/SESSION.json')['asset_sha256']==plan['scenes'][name]['asset_sha256'],'scene asset')
            trace = load(folder/'timed_functions.json')
            source = plan['arms']['python']['source']
            check(trace['source']==source and trace['open_calls']==0,'timing identity')
            pairs = [e for e in trace['events'] if e[0]=='pair']
            trees = [e for e in trace['events'] if e[0]=='tree']
            wire = [json.loads(l) for l in (folder/'wire.jsonl').read_bytes().splitlines()]
            meta = next(v['result']['_meta']['human_eye'] for v in wire if v.get('id')==1 and 'result' in v)
            check(meta['source_sha256']==source and meta['source_file_count']==147 and meta['production_mode'],'wire identity')
            replies = [json.loads(v['result']['content'][0]['text']) for v in wire if 'content' in v.get('result',{})]
            work = [v['task_work'] for line in (folder/'audit.jsonl').read_bytes().splitlines()
                    if (v:=json.loads(line))['event']=='observe']
            check(digest(dict(zip(data['times'],replies,strict=True)))==data['answers'],'complete wire replies')
            offset,used_trees = 0,0
            for (label,row), audit,answer in zip(data['times'].items(),work,replies,strict=True):
                count = audit['kernel_calls']
                measured = pairs[offset:offset+count]
                offset += count
                stages = [e for e in trees if count and measured[0][1] <= e[1] <= e[2] <= measured[-1][2]]
                used_trees += len(stages)
                check(row['coverage']==answer['coverage'] and row['calls']==count==len(measured) and
                      row['kernel_ns']==sum(e[2]-e[1] for e in measured) <= row['total_ns'] and
                      row['r3_ns']==sum(e[2]-e[1] for e in measured if e[3].lower()=='r3') and
                      row['tree_ns']==sum(e[2]-e[1] for e in stages) <= row['kernel_ns'], 'charged physical spans')
                series.setdefault(label,[]).append({k:v for k,v in row.items() if k!='coverage'})
            check(offset==len(pairs) and used_trees==len(trees),'all monitored entries attributed')
            for path in (slot/'result.json',folder/'wire.jsonl',folder/'audit.jsonl',folder/'timed_functions.json',
                         folder/'close.json',slot/'occupancy.json',next((slot/'native').glob('CLOSE_*.json'))):
                files[path.relative_to(root).as_posix()] = sha(path)
        result[name] = {k:model(v) for k,v in series.items()}
    return result,digest(files)


def compare(root, plan):
    cases = {}
    raw = []
    for i in range(1,plan['replay_rounds']+1):
        path = root/f'replay_{i:02d}.json'
        record = load(path)
        slot = root/record['slot']
        occ = load(slot/'occupancy.json')
        check(load(slot/'result.json')==record and occ['samples'] and not occ['errors']
              and not any(s['external'] for s in occ['samples']), 'paired replay')
        raw.append(dict(result=sha(path),occupancy=sha(slot/'occupancy.json')))
        for case,row in record['cases'].items():
            check(len(set(row['order']))==3 and all(len(r)==2 for r in row['readings'].values()), 'symmetric order')
            per_arm = {}
            for name, times in row['readings'].items():
                per_arm[name] = {key:mean(t[key] for t in times) if times[0][key] is not None else None
                                 for key in times[0]}
            check(len({t['builds'] for t in per_arm.values()})==1 and
                  all(per_arm['cpp'][key]==per_arm['rust'][key] for key in ('splits','wide')), 'same admitted work')
            cases.setdefault(case,[]).append(dict(order=row['order'], times=per_arm))
    summary = {}
    for case,rows in cases.items():
        comparisons = {}
        for label in ('tree_ns','reducer_ns'):
            for left,right in [('python','cpp'),('python','rust'),('cpp','rust')]:
                samples = [(r['times'][left][label],r['times'][right][label]) for r in rows]
                if all(a>0 for a,b in samples):
                    comparisons[f'{label}/{left}-{right}'] = paired(samples)
        summary[case] = dict(comparisons=comparisons,windows=rows)
    return summary,raw


def cold(root,plan):
    archive = Path(plan['archive'])
    check(sha(archive/'FIELD_RESULTS.json') == plan['fields_results'],'cold captured evidence')
    initial = load(archive/'FIELD_RESULTS.json')
    result = {}
    for name in ('G60_cold','Panels_cold'):
        rows = initial['cases'][name]['rows']
        cells = []
        for i in range(0,len(rows),2):
            hosts = rows[i:i+2]
            capacity = mean(r['spans_ns']['candidate']['scan_first']['observation.surface_scan'] for r in hosts)
            times = {k:mean(r['times_ns']['candidate'][k] for r in hosts) for k in ('launch_to_receipt','launch_to_close')}
            cells.append(dict(scan_stage_ns=capacity,**times))
        result[name] = {key:dict(total_ms=median(c[key] for c in cells)/1e6,
                            maximum_saving_pct_4x=median(75*c['scan_stage_ns']/c[key] for c in cells))
                        for key in times}
    return result


def report(root):
    plan = load(root/'PLAN.json')
    for arm in ('cpp','rust'):
        check(sha(root/f'sah_{arm}.dll')==plan['dll_sha256'][arm] and
              sha(HERE/('sah.cpp' if arm=='cpp' else 'sah.rs'))==plan['source_sha256'][arm], 'prototype identity')
    current,index = read_field(root)
    heavy,index_heavy = read_field(root/'heavy')
    cohorts,raw = compare(root,plan)
    return dict(stage='061 native feasibility', plan=plan, field=dict(**current,**heavy), field_indexes=[index,index_heavy],
                replay=cohorts, raw_replay=raw, correctness=load(root/'PARITY.json'), arithmetic=load(root/'WIDTHS.json'),
                cold_060=cold(root,plan), hashes={k:sha(root/k) for k in ('PLAN.json','heavy/PLAN.json','PARITY.json','WIDTHS.json')})


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    args.output.write_bytes((json.dumps(report(args.root.resolve()),indent=2,allow_nan=False)+'\n').encode())
