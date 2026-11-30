"""Replay 194 signed visible-focus originals with the installed integrated MCP."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from hashlib import file_digest, sha256
import importlib.util
import json
from pathlib import Path
import sys
from time import perf_counter_ns
from zipfile import ZipFile

sys.path.insert(0,str(Path(__file__).resolve().parent))
from desktop_registration import BATCH, NEW_SITE, ROOT, pin, read, require, write

PREVIOUS='M4-ACTIVE-OBSERVATION-VISIBLE-FOCUS-001'
LEGACY_DIR='verification/m4_active_observation_visible_focus_001'
ARCHIVE='4ccd9715c284189f686ecdaf6bd12a140d67e71163ef53218201f14480cd0fdf'
INDEX='fd86c9794570925f2fd925133ff8616255f75773fc85c5b6e23e18876f2ad0d9'
BASE='79665c01f66fce9e441f516f4d68b34b84389b13a043336e0ce634f859af82d6'


def prior_cases():
    old=ROOT.parent/PREVIOUS
    frozen=old/'postflight/frozen_sources'
    folder=frozen/LEGACY_DIR
    source=folder/'regression.py'
    signed=read(frozen/'INDEX.json')
    for name in ('regression.py','wire_check.py','locator_oracle.py'):
        v=pin(folder/name)
        require(signed[f'{LEGACY_DIR}/{name}']=={'sha256':v['sha256'],'bytes':v['bytes']},'prior replay code changed')
    spec=importlib.util.spec_from_file_location('trusted_previous_replay',source)
    previous=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(previous)
    _,tools,worker,_=previous.sealed_cases(old)
    worker.inspect_probe_rows=previous.chart_reader(worker.inspect_probe_rows)
    previous.read_both_image_parts(worker)
    index=old/'sealed/RAW_INDEX.json'
    archive=old/'sealed/ORIGINAL_RUNTIME.zip'
    require(pin(index)['sha256']==INDEX,'prior archive index changed')
    with archive.open('rb') as bundle:
        require(file_digest(bundle,'sha256').hexdigest()==ARCHIVE,'prior archive changed')
    members=read(index)['members']
    basics={}
    with ZipFile(archive) as bundle:
        def recorded(name):
            return tools.fetch(old,bundle,members,name)
        result=json.loads(recorded('preflight/history/RESULT.json'))
        require(result['passed'] and result['new_processes']==194 and result['source']['E']==BASE,
                'prior installed E historical quality or source changed')
        for suite,rows in result['suites'].items():
            for label,old_result in rows.items():
                relative=f'preflight/history/{suite}/{label}/E'
                case={
                    'shape': old_result['E'],
                    'folder':old/relative,
                    'capture':recorded(relative+'/CAPTURE.json'),
                    'TX':recorded(relative+'/TX.bin'),
                    'RX':recorded(relative+'/RX.bin'),
                    'work':json.loads(recorded(relative+'/WORK.json')),
                    'process':json.loads(recorded(relative+'/PROCESS.json')),
                }
                require(case['process']['exit']==0 and case['work']['closed']==['stdio_eof'],
                        'old measurement is not from a genuine closed MCP worker')
                case['request']=json.loads(case['TX'].splitlines()[1])
                last=json.loads(case['RX'].splitlines()[1])
                require(last['id']==case['request']['id']
                        and last['result']['isError']==(case['shape']['status']=='error'),
                        'old status or response identity not attributable')
                case['producer']=case['work']['producer'][0] if case['work']['producer'] else None
                if case['producer'] is not None:
                    tools.original_frames(old,recorded,case['producer'])
                basics[(suite,label)]=case
    require(len(basics)==194, 'actual prior denominator differs')
    return worker,basics


def replay(worker, key, case, installed, destination):
    want=case['shape']
    base=(case['capture'], case['request'],case['producer'],want['status'],want['pixels'],
          want['visible_truth'],want['group'],want['error'],want['actual_rasters'])
    home=destination/key[0]/key[1]
    prior=worker.run_case(case['folder'],base,{'source_sha256':BASE},archived=True)
    actual=worker.run_case(home,base,installed)
    stable=('status','pixels','error','frames','actual_rasters','raster_attempts','capture_sha256','delivery')
    checks={k:prior[k]==actual[k]==want[k] for k in stable}
    checks['identical_original_pose_and_data']=prior['exact_historical_pose_png_arrays']==actual['exact_historical_pose_png_arrays']
    if case['producer'] and case['producer']['constructed_frames']:
        checks['identical_original_pose_and_data'] &= actual['exact_historical_pose_png_arrays']
    require((home/'TX.bin').read_bytes()==case['TX'],'archived natural request bytes changed')
    row={'passed':all(checks.values()),'checks':checks,'old_result':want,'new_result':actual,
         'old_wire_sha256':sha256(case['RX']).hexdigest(),
         'new_wire_sha256':pin(home/'RX.bin')['sha256']}
    write(home/'PAIR.json',row)
    return row


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--workers',type=int,default=3,choices=(1,2,3,4))
    ap.add_argument('--sample',help='A single frozen suite/label for preflight')
    args=ap.parse_args()
    started=perf_counter_ns()
    binding=read(NEW_SITE.parent/'admin/RUNTIME_BINDING.json')
    installed={'source_sha256':binding['identity']['source_sha256'],'installation':{'path':str(NEW_SITE)}}
    worker,cases=prior_cases()
    dest=ROOT/'preflight'/('replay_smoke' if args.sample else 'history')
    if args.sample:
        key=tuple(args.sample.split('/'))
        cases={key:cases[key]}
    dest.mkdir(exist_ok=False)
    results={}
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        pending={pool.submit(replay,worker,key,case,installed,dest):'/'.join(key) for key,case in cases.items()}
        for job in as_completed(pending):
            key=pending[job]
            try:
                results[key]=job.result()
            except Exception as error:
                results[key]={'passed':False,'reason':type(error).__name__+': '+str(error)}
                print(key,results[key],flush=True)
            if len(results)%40==0:
                print('closed_replays',len(results),flush=True)
    passed=sum(row['passed'] for row in results.values())
    counts=Counter(row['new_result']['status'] for row in results.values() if 'new_result' in row)
    to_add=sum(row['new_result']['delivery']['locator_images'] for row in results.values() if 'new_result' in row)
    record={'passed':passed==len(cases),'raw_closed_inputs':len(cases),'archived_source':BASE,
            'candidate_source':installed['source_sha256'],'cases_passed':passed,'statuses':dict(counts),
            'locator_parts':to_add,'elapsed_ns':perf_counter_ns()-started,'Blender':0,'models':0,'cases':results,
            'execution':'actual installed standard LiveSpatialMCP with preserved historical scene replay worker'}
    write(dest/'RESULT.json',record)
    print(json.dumps({k:v for k,v in record.items() if k!='cases'}),flush=True)
    return int(not record['passed'])


if __name__ == '__main__':
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    raise SystemExit(main())

