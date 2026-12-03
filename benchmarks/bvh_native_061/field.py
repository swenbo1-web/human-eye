"""Measure the replaceable pair-kernel time inside complete, pinned 060 Blender requests."""
import argparse
import importlib.util
import json
from pathlib import Path
import sys
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
ORDERED = HERE.parent/'bvh_ordered'
sys.path[:0] = [str(ORDERED),str(HERE.parent)]
from adaptive_pool import check, digest
from adaptive_study import rotating, write
from bvh_ordered.field import identities, load, monitored
from resident import client
from run_bvh_live_051 import sha


def prepare(root):
    prev = load(ORDERED/'060_RESULTS.json')
    archive = Path(prev['root'])/'clean'
    load_plan = archive/'PLAN.json'
    check(sha(load_plan) == prev['inputs']['clean/PLAN.json'], '060 plan pin')
    old = load(load_plan)
    spec = prev['installations']['slice']
    plan = dict(base_commit='88d6db24c5f3ecd45706744f7b1208e21d132d9f', archive=str(archive),
                arms={'python':{k:spec[k] for k in ('source','release','entry')}},
                dll_sha256={k:sha(root/f'sah_{k}.dll') for k in ('cpp','rust')},
                source_sha256={k:sha(HERE/name) for k,name in [('cpp','sah.cpp'),('rust','sah.rs')]},
                tools=dict(cpp='MSVC 19.44 x64 /O2 /MD',rust='rustc 1.88.0 x64 opt-level=3 panic=abort'),
                field_rounds=8, replay_rounds=12, field_series=['G60','Assembly','Panels','ContactGrid'],
                replay_protocol='six permutations repeated twice, each followed by its reverse; average two calls per arm',
                forecast='per request T-K+K/s; s=2,4,8; same charges, unchanged rest and zero additional boundary cost',
                fields_identity=prev['confirmation']['raw']['field_index_sha256'],
                fields_results=prev['inputs']['clean/FIELD_RESULTS.json'],
                scenes={k:old['scenes'][k] for k in ('G60','Assembly','Panels','ContactGrid')},
                **{k:old[k] for k in ('blender','blender_sha256','helper','helper_sha256')})
    if not (root/'PLAN.json').exists():
        write(root/'PLAN.json',plan)
    check(load(root/'PLAN.json') == plan, 'frozen study settings')


def run(root):
    plan = load(root/'PLAN.json')
    release = identities(plan)['python']['release']
    helper, blender = Path(plan['helper']),Path(plan['blender'])
    check(sha(helper)==plan['helper_sha256'] and sha(blender)==plan['blender_sha256'], 'field programs')
    spec = importlib.util.spec_from_file_location('native061',helper)
    native = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(native)
    for i in range(plan['field_rounds']):
        for name in rotating(plan['field_series'],i):
            folder = root/'field'/name/str(i+1)
            folder.mkdir(parents=True,exist_ok=True)
            accepted = folder/'accepted.json'
            scene = plan['scenes'][name]
            asset = Path(scene['asset'])
            check(sha(asset)==scene['asset_sha256'], 'frozen Blender input')
            attempt = 0
            while not accepted.exists():
                attempt += 1
                slot = folder/f'try_{attempt:02d}'
                if slot.exists():
                    continue
                slot.mkdir()
                service = slot/'service'
                queries = [('nearest',dict(mode='surface_nearest',objects=[dict(name=scene['focal'])]))]
                if scene['scan']:
                    queries.append(('scan',dict(mode='surface_scan',threshold_m=.005)))
                records, answers = [], {}
                with monitored(root,slot) as occupancy:
                    host = native.NativeSession.start(blender=blender,asset=asset,workspace=slot/'native',condition='P',
                        deadline_ns=perf_counter_ns()+120_000_000_000,max_calls=12,expected_asset_sha256=sha(asset))
                    try:
                        with client(release,host,service,timing_observer=HERE/'observe.py') as observe:
                            for label,q in queries:
                                for stage in ('first','repeat'):
                                    key = label+'_'+stage
                                    start = perf_counter_ns()
                                    answer,ns = observe(q)
                                    records.append((key,start,perf_counter_ns(),ns))
                                    answers[key] = answer
                                check(dict(answers[label+'_first'],trace_id=None)==dict(answer,trace_id=None),
                                      'repeat response')
                    finally:
                        closed = host.close()
                        check(closed['process_reaped'] and closed['exit_code']==0 and closed['error'] is None and
                              closed['source_file_unchanged'] and closed['protected_files_unchanged'],'Blender close')
                stages = load(service/'timed_functions.json')
                check(stages['source'] == plan['arms']['python']['source'] and not stages['open_calls'],'profile identity')
                audits = [v['task_work'] for line in (service/'audit.jsonl').read_bytes().splitlines()
                          if (v:=json.loads(line))['event']=='observe']
                rows = {}
                for (key,start,end,ns), work in zip(records,audits,strict=True):
                    events = [e for e in stages['events'] if start <= e[1] <= e[2] <= end]
                    pairs = [e for e in events if e[0]=='pair']
                    check(len(pairs)==work['kernel_calls'] and all(e[3] in ('r3','032','R3') for e in pairs),
                          'kernel count and solver route')
                    rows[key] = dict(total_ns=ns,kernel_ns=sum(e[2]-e[1] for e in pairs),
                        r3_ns=sum(e[2]-e[1] for e in pairs if e[3].lower()=='r3'),
                        tree_ns=sum(e[2]-e[1] for e in events if e[0]=='tree'),calls=len(pairs),
                        result_cache_hit=work['result_cache_hit'],coverage=answers[key]['coverage'])
                write(slot/'result.json',dict(times=rows,answers=digest(answers)))
                if not any(s['external'] for s in occupancy):
                    write(accepted,dict(attempt=slot.name,sha256=sha(slot/'result.json')))
                    print(name,i+1,flush=True)


def heavy_query(root):
    plan = load(root/'PLAN.json')
    archive = Path(plan['archive'])
    prev = load(ORDERED/'060_RESULTS.json')
    check(sha(archive/'PLAN.json') == prev['inputs']['clean/PLAN.json'], 'G508 fixture plan')
    scene = load(archive/'PLAN.json')['scenes']['G508']
    plan.update(field_series=['G508'],scenes={'G508':scene})
    folder = root/'heavy'
    folder.mkdir(exist_ok=True)
    if not (folder/'PLAN.json').exists():
        write(folder/'PLAN.json',plan)
    check(load(folder/'PLAN.json') == plan, 'supplement plan')
    run(folder)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('step',choices=('plan','field','heavy'))
    args=parser.parse_args()
    {'plan':prepare,'field':run,'heavy':heavy_query}[args.step](args.root.resolve())
