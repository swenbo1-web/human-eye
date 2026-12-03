"""Reprice the unchanged 057 dispatch rule on already-submitted jobs under the 060 slice kernel."""
import argparse
from pathlib import Path
from statistics import median
import sys
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from adaptive_pool import Pool, bind, check, digest
from adaptive_router import bucket, decide
from adaptive_study import Archive, resources, rotating, write
from field import load, monitored
from run_bvh_live_051 import sha
from scan_partition import batch, panel_fixture, trial
from scan_profile import load_fixture


def main(root):
    previous = load(HERE/'057_RESULTS.json')
    selection = load(root/'clean/PLAN.json')['arms']['candidate']
    folder = root/'reprice'
    folder.mkdir(exist_ok=True)
    path = folder/'PLAN.json'
    plan = dict(release=selection['release'], installed=selection, rule_057=digest(previous['model']),
                oracle_056=sha(root/'pool_01.json'), windows=4, partition='round_robin',
                measure='independent jobs only; direct, ready receipt, and new process launch through close')
    if not path.exists():
        write(path,plan)
    check(load(path) == plan, 'frozen reprice plan')
    identity = bind(plan['release'], selection)
    archive = Archive(previous['plan'])
    source = load(HERE/'056_RESULTS.json')
    fixtures = {name:load_fixture(archive.root,archive.hashes,source,name+'_first',5) for name in ('G60','Assembly')}
    fixtures['Panels'] = panel_fixture(root,previous['plan']['installed'])
    cases = {}
    for name,(packet,deps,answer,audit) in fixtures.items():
        check(answer['binding']['runtime_source_sha256'] == archive.source, '056 receipt source')
        expected = dict(answer,binding=dict(answer['binding'],runtime_source_sha256=identity['source_sha256']))
        cases[name] = batch((packet,deps,expected,audit), identity)
    assembly = cases['Assembly']
    cases['One'] = dict(assembly,tickets=assembly['tickets'][:1],expected=assembly['expected'][:1])
    oracles = {name:digest(case['expected']) for name,case in cases.items()}
    check(oracles == load(root/'pool_01.json')['oracles'], 'same ordered whole pair results as 056')
    decisions = {}
    model = previous['model']
    capacity,free = resources(previous['plan']['hardware']['physical_cores'])
    for name,case in cases.items():
        weights = [model['bucket_ms'].get(bucket(case['meshes'],t)) for t in case['tickets']]
        decisions[name] = {thermal:decide(weights,model,ready=thermal=='ready',capacity=capacity,free_bytes=free,
                            remaining_ms=30_000,independent=True) for thermal in ('ready','cold')}
    windows = []
    for i in range(plan['windows']):
        target = folder/f'window_{i+1}.json'
        attempt = 0
        while not target.exists():
            attempt += 1
            slot = folder/f'{i+1}_{attempt}'
            if slot.exists():
                continue
            slot.mkdir()
            rows, closes = {}, []
            with monitored(folder,slot) as occupancy:
                for width in rotating([1,2,4],i):
                    for thermal in (['direct'] if width==1 else rotating(['ready','cold'],i)):
                        pool = Pool(path,width,perf_counter_ns()+60_000_000_000) if thermal=='ready' else None
                        try:
                            for name in rotating(list(cases),i+width):
                                rows[f'{name}/{thermal}/{width}'] = trial(path,cases[name],width,'round_robin',{},pool)
                        finally:
                            if pool:
                                pool.close()
                                closes.extend(pool.returncodes)
            result = dict(rows=rows, ready_exit=closes, slot=slot.name)
            write(slot/'result.json',result)
            if not any(s['external'] for s in occupancy):
                write(target,result)
        windows.append(load(target))
    summary = {}
    for key in windows[0]['rows']:
        cells = [row['rows'][key] for row in windows]
        summary[key] = dict(receipt_ms=median(t['receipt_ns'] for t in cells)/1e6,
                            through_close_ms=median(t['close_ns'] for t in cells)/1e6 if cells[0]['close_ns'] else None)
    codes = [code for row in windows for code in row['ready_exit']]
    codes.extend(code for row in windows for cell in row['rows'].values() for code in cell['returncodes'])
    check(all(code == 0 for code in codes), 'repriced process exits')
    write(folder/'RESULTS.json',dict(plan=plan, windows=windows, oracles=oracles, decisions=decisions, costs=summary,
          capacity=capacity, free_bytes=free, clean_exits=len(codes)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    main(parser.parse_args().root.resolve())
