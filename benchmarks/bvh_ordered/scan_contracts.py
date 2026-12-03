"""Replay the named 032 public reads against both controlled 060 services on one Blender state."""
import argparse
import importlib.util
import json
from pathlib import Path
import sys
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from adaptive_study import write
from adaptive_pool import check, digest
from field import monitored
from resident import client
from run_bvh_live_051 import sha


ARCHIVE = Path('D:/he_m3_bvh032_private_654c1f69/native/actual')
ASSEMBLY = '7f6452d1d706a9f2db31126eb3aa7d08622e37a28abb9610992006bad5f5ad66'
CASES = {
    'light': ('warm_01/m3_untuned', '1_A', '27f197a8cc312832382ae06cb633cbf846f20a1a22797909a15dfda8513ade46',
              [(6,'3e034ab1977386e225b1a31dcd219b12b5d50a7ba197c8773310310f68ce0e01')]),
    'ranking_and_relations': ('correctness_01/group2','A',ASSEMBLY,
              [(5,'a9378b2343068b00ae2463b69a88e394396e1f98186e1f8151fe158e4a47e11d'),
               (6,'4eb809f1e20a23c73256044bc83e67d26dbd9ee02126f28cfa3755f26c78964d')]),
    'region': ('correctness_01/group3','A','91129d2e82749162bd0c9f4b232be10bd74d422be53c73e248325c0894b14a85',
               [(5,'1007267481e57964ffb73ccd181c440dc6ba81607bbab3f33c79a58066eba763')]),
    'scan': ('correctness_01/group5','A',ASSEMBLY,
             [(5,'cfbefe81461fa009a3d3d1a597bb778beca702c3fe331988508cbd99e45c9cf0')]),
}


def validate(query, answer, identity):
    if query['mode'] == 'source_region_measurement':
        check(answer['schema'] == 'human-eye-source-region-scoped-measurement-v1' and answer['read_only'] is True
              and answer['status'] == 'complete' and answer['selected_triangle_count'] > 0, 'region result')
    else:
        is_task = query['mode'] == 'task'
        check(answer['binding']['runtime_source_sha256'] == identity['source_sha256']
              and answer['result_kind'] == ('task_query' if is_task else query['mode'])
              and answer['status'] == ('observed' if is_task else 'complete')
              and answer['execution_authority'] is False, 'controlled read')
        if is_task:
            check(answer['binding']['selected_count'] == 2 and set(query['requested_facts']) == set(answer['facts']),
                  'selected facts')


def comparable(answer):
    value = {k:v for k,v in answer.items() if k != 'trace_id'}
    if 'binding' in value:
        value['binding'] = dict(value['binding'], runtime_source_sha256=None)
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    root = parser.parse_args().root.resolve()
    plan = json.loads((root/'PLAN.json').read_bytes())
    helper = Path(plan['helper'])
    blender = Path(plan['blender'])
    check(sha(helper) == plan['helper_sha256'] and sha(blender) == plan['blender_sha256'], 'field binaries')
    spec = importlib.util.spec_from_file_location('native060',helper)
    native = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(native)
    for key,(folder,arm,asset_hash,wires) in CASES.items():
        src = ARCHIVE/folder
        asset = src/'native/input.blend'
        check(sha(asset) == asset_hash, '032 fixture')
        queries = []
        for seq,expected in wires:
            path = src/arm/f'{seq:03d}.TX.bin'
            check(sha(path) == expected, '032 original read')
            queries.append(json.loads(path.read_bytes())['params']['arguments']['query'])
        rounds = plan.get('contract_rounds', {}).get(key, 8 if key == 'light' else 1)
        for i in range(rounds):
            target = root/'contracts'/key/str(i+1)
            target.mkdir(parents=True,exist_ok=True)
            out = target/'accepted.json'
            attempt = 0
            while not out.exists():
                attempt += 1
                slot = target/f'try_{attempt:02d}'
                if slot.exists():
                    continue
                slot.mkdir()
                receipts, times = {}, {}
                with monitored(root,slot) as samples:
                    host = native.NativeSession.start(blender=blender,asset=asset,workspace=slot/'native',condition='P',
                        deadline_ns=perf_counter_ns()+150_000_000_000,max_calls=24,expected_asset_sha256=asset_hash)
                    try:
                        orders = plan.get('orders', [['base','candidate'], ['candidate','base']])
                        order = orders[i%len(orders)]
                        for name in order:
                            results, ns = [], []
                            with client(Path(plan['arms'][name]['release']),host,slot/name,validate_answer=validate,
                                        region_measurement=key == 'region') as run:
                                for q in queries:
                                    for _ in range(2):
                                        answer, elapsed = run(q)
                                        results.append(comparable(answer))
                                        ns.append(elapsed)
                            receipts[name],times[name] = results,ns
                    finally:
                        closed = host.close()
                        check(closed['process_reaped'] and closed['exit_code'] == 0 and not closed['error']
                              and closed['protected_files_unchanged'] and closed['source_file_unchanged'], 'private close')
                check(all(receipts['base'] == receipts[name] for name in order) and
                      all(receipts['base'][j] == receipts['base'][j+1] for j in range(0,len(receipts['base']),2)),
                      'whole current responses and immediate repeats')
                result = dict(asset=asset_hash, queries=queries, receipts_per_arm=len(receipts['base']),
                              answers=digest(receipts['base']), order=order, times_ns=times)
                write(slot/'result.json', result)
                if not any(s['external'] for s in samples):
                    write(out, dict(slot=slot.name, sha256=sha(slot/'result.json')))
                    print(key,i+1,flush=True)


if __name__ == '__main__':
    main()
