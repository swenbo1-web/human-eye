"""Screen edge-bound reuse against the installed slice candidate, then freeze one field replication."""
import argparse
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from adaptive_pool import bind, check, digest
from adaptive_study import Archive, write
from field import monitored
from qualify import paired
from scan_candidate import candidate, read
from scan_partition import panel_fixture
from scan_profile import load_fixture


def install(root):
    main = read(root/'PLAN.json')
    edge = candidate(root/'edge', '9.7.2+bvh060edge', Path(main['arms']['base']['release']))
    write(root/'EDGE_PLAN.json', dict(arms=dict(slice=main['arms']['candidate'], edge=edge),
          cases=['G60_first','Assembly_first','Panels'], windows=[9,10,11,12]*2, repeats=3,
          primary='Assembly_first', minimum_pct=3, minimum_wins=6,
          maximum_loss_ms=2, maximum_loss_ratio=.05))


def worker(root, plan, key, index):
    arm = plan['arms'][key]
    identity = bind(arm['release'], arm)
    from human_eye_plugin.scene_cache import SpatialSceneCache
    from human_eye_plugin.surface_scan import surface_scan_result
    previous = read(HERE/'057_RESULTS.json')['plan']
    archive = Archive(previous)
    old = read(HERE/'056_RESULTS.json')
    results = {}
    cases = plan['cases']
    for name in cases[index%len(cases):] + cases[:index%len(cases)]:
        fixture = (panel_fixture(root, previous['installed']) if name == 'Panels' else
                   load_fixture(archive.root, archive.hashes, old, name, plan['windows'][index]))
        packet, dependencies, original, audit = fixture
        samples = []
        charges = {k:v['surface_work'] for k,v in audit['pairs'].items()}
        for _ in range(plan['repeats']):
            work = {}
            cache = SpatialSceneCache(max_bytes=2*1024*1024)
            start = perf_counter_ns()
            result = surface_scan_result(packet, cache, lambda stage: None, diagnostics=work,
                                         _identity=identity, _dependencies=dependencies)
            samples.append(perf_counter_ns()-start)
            expected = {k:v for k,v in original.items() if k != 'trace_id'}
            expected['binding'] = {k:v for k,v in expected['binding'].items() if k in result['binding']}
            expected['binding']['runtime_source_sha256'] = identity['source_sha256']
            check(result == expected and work['dispositions'] == audit['dispositions'] and
                  charges == {k:v['surface_work'] for k,v in work['pairs'].items()} and
                  work['kernel_calls'] == audit['kernel_calls'] and not work['cache_hits'], 'archived scan and work')
        results[name] = dict(ns=samples, charges=digest(charges), pairs=work['kernel_calls'])
    print(json.dumps(results))


def run(root, plan):
    windows = []
    for i in range(len(plan['windows'])):
        folder = root/'edge'/str(i+1)
        folder.mkdir(exist_ok=True)
        if not (folder/'accepted.json').exists():
            attempt = 0
            while True:
                attempt += 1
                slot = folder/f'try_{attempt:02d}'
                if slot.exists():
                    continue
                slot.mkdir()
                rows = {}
                with monitored(root, slot) as records:
                    for key in (['slice','edge'] if i%2 == 0 else ['edge','slice']):
                        raw = subprocess.check_output([sys.executable,'-I','-B',__file__,str(root),'worker',key,str(i)])
                        rows[key] = json.loads(raw)
                write(slot/'samples.json', rows)
                if not any(r['external'] for r in records):
                    write(folder/'accepted.json', dict(attempt=slot.name, samples=digest(rows)))
                    break
        accepted = read(folder/'accepted.json')
        rows = read(folder/accepted['attempt']/'samples.json')
        check(digest(rows) == accepted['samples'], 'screen samples')
        windows.append(rows)
    stats = {}
    for name in plan['cases']:
        pairs = [(median(w['slice'][name]['ns']), median(w['edge'][name]['ns'])) for w in windows]
        stats[name] = dict(**paired(pairs), pairs_ns=pairs,
            excess_ms=median((b-a-max(plan['maximum_loss_ms']*1e6,plan['maximum_loss_ratio']*a))/1e6 for a,b in pairs))
    primary = stats[plan['primary']]
    chosen = (primary['saved_pct'] >= plan['minimum_pct'] and primary['faster'] >= plan['minimum_wins'] and
              all(row['excess_ms'] <= 0 for name,row in stats.items() if name != plan['primary']))
    write(root/'EDGE_RESULTS.json', dict(stats=stats, selected='edge' if chosen else 'slice'))


def confirmation(root):
    plan = read(root/'PLAN.json')
    selected = read(root/'EDGE_RESULTS.json')['selected']
    arm = read(root/'EDGE_PLAN.json')['arms'][selected]
    base = plan['arms']['base']
    plan['arms'] = dict(base=base, candidate=arm, base2=base, candidate2=arm)
    orders = [['base','candidate','candidate2','base2'], ['candidate','base','base2','candidate2']]
    for case in plan['cases']:
        case['orders'] = orders
    plan.update(stage='060 balanced confirmation', selected=selected, orders=orders,
                pairing='mean of two services per release per window; one finite eight-window replication',
                pooled='if slice is selected, Panels also needs >=5% paired median and >=12/16 earlier plus new wins',
                short_guards='all nearest first/repeat, scan repeat, edit after first/repeat, scan first+repeat, light first/repeat; max(2ms,5%)')
    target = root/'confirm'
    target.mkdir(exist_ok=True)
    write(target/'PLAN.json', plan)


def heavy_cold(root):
    plan = read(root/'confirm/PLAN.json')
    plan['scenes'] = {'G60':dict(plan['scenes']['G60'], cold_scan=True)}
    plan['cases'] = [dict(name='G60_cold', scene='G60', mode='cold', rounds=8, orders=plan['orders'])]
    plan['stage'] = '060 complete heavy cold scan'
    target = root/'heavy_cold'
    target.mkdir(exist_ok=True)
    write(target/'PLAN.json', plan)


def fresh_hosts(root):
    plan = read(root/'confirm/PLAN.json')
    plan['arms'] = {name:plan['arms'][name] for name in ('base','candidate')}
    ab, ba = ['base','candidate'], ['candidate','base']
    plan.update(stage='060 balanced independent Blender pairs', pairs_per_window=2,
                pairing='each two consecutive Blender slots form one window; average the two reads of each release',
                orders=[ab,ba,ba,ab], contract_rounds={'light':16,'ranking_and_relations':2,'region':2,'scan':2},
                correction='same-install second services shared host acquisition state; require full audit equality per fresh pair')
    plan['scenes']['G60']['cold_scan'] = True
    plan['cases'].append(dict(name='G60_cold', scene='G60', mode='cold'))
    for case in plan['cases']:
        case.update(rounds=16, orders=plan['orders'])
    target = root/'clean'
    target.mkdir(exist_ok=True)
    write(target/'PLAN.json', plan)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('step', choices=('install','worker','screen','confirm','heavy-cold','fresh-hosts'))
    parser.add_argument('arm', nargs='?')
    parser.add_argument('window', nargs='?', type=int)
    args = parser.parse_args()
    if args.step == 'install':
        install(args.root)
    elif args.step == 'confirm':
        confirmation(args.root)
    elif args.step == 'heavy-cold':
        heavy_cold(args.root)
    elif args.step == 'fresh-hosts':
        fresh_hosts(args.root)
    else:
        plan = read(args.root/'EDGE_PLAN.json')
        if args.step == 'worker':
            worker(args.root, plan, args.arm, args.window)
        else:
            run(args.root, plan)
