"""Ordinary-token control client. Preparing a command never invokes RunAs."""
from __future__ import annotations
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import time

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('_039_recovery_trace_api',HERE/'recovery_trace_api.py')
api=importlib.util.module_from_spec(spec);spec.loader.exec_module(api)
CONTROL=api.RAW/'control';CONFIG=CONTROL/'SERVICE_CONFIG.json'
SOURCES=('recovery_trace_api.py','recovery_trace_collector.py','recovery_trace_client.py','recovery_trace_etl.py','recovery_trace_runas.ps1')

def prepare():
    config={'schema':'039-fixed-elevated-trace-service-v1','nonce':secrets.token_hex(32),
        'sources':{name:api.pin(HERE/name) for name in SOURCES},'python':api.pin(api.PYTHON),
        'max_service_seconds':1200,'max_trace_seconds':45,'poll_seconds':.01}
    if CONFIG.exists():
        prior=json.loads(CONFIG.read_bytes())
        for key in ('schema','sources','python','max_service_seconds','max_trace_seconds','poll_seconds'):assert prior[key]==config[key]
        return api.pin(CONFIG)
    return api.save(CONFIG,config)

def wait_ready(timeout_s=60):
    deadline=time.monotonic()+timeout_s
    while time.monotonic()<deadline:
        for name in ('SERVICE_ERROR.json','SERVICE_EXIT.json'):
            if (CONTROL/name).exists():raise RuntimeError(json.loads((CONTROL/name).read_bytes()))
        if (CONTROL/'SERVICE_READY.json').exists():
            row=json.loads((CONTROL/'SERVICE_READY.json').read_bytes());api.verify(row['config'])
            assert row['nonce']==json.loads(CONFIG.read_bytes())['nonce'];return row
        time.sleep(.01)
    raise TimeoutError('bounded collector readiness wait expired; no automatic UAC retry')

def request(action,label=None,timeout_s=10):
    assert action in ('start','stop','exit')
    assert label is None if action=='exit' else isinstance(label,str) and re.fullmatch('[A-Za-z0-9_-]{1,64}',label)
    conf=json.loads(CONFIG.read_bytes());lock=CONTROL/'ORDINARY_CLIENT.lock'
    with lock.open('xb') as stream:stream.write(str(os.getpid()).encode())
    try:
        numbers=[int(path.stem.split('_')[1]) for path in CONTROL.glob('REQUEST_*.json')]
        seq=max(numbers,default=0)+1
        row={'schema':'039-owned-trace-request-v1','nonce':conf['nonce'],'sequence':seq,'action':action,'label':label}
        api.save(CONTROL/('REQUEST_%06d.json'%seq),row)
        deadline=time.monotonic()+timeout_s;reply=CONTROL/('RESPONSE_%06d.json'%seq)
        while time.monotonic()<deadline:
            if reply.exists():
                result=json.loads(reply.read_bytes());assert result['nonce']==conf['nonce'] and result['sequence']==seq and result['action']==action
                if action in ('start','stop'):
                    assert result['label']==label
                    field='ready' if action=='start' else 'closed'
                    if field in result:
                        assert Path(result[field]['path']).resolve()==api.RAW/'slots'/label/('READY.json' if action=='start' else 'CLOSED.json')
                        api.verify(result[field])
                return reply
            if (CONTROL/'SERVICE_ERROR.json').exists():raise RuntimeError((CONTROL/'SERVICE_ERROR.json').read_text())
            if (CONTROL/'SERVICE_EXIT.json').exists():raise RuntimeError('collector exited before response')
            time.sleep(.01)
        raise TimeoutError('collector request deadline; no automatic retry or new session')
    finally:lock.unlink()

def start(label):
    path=request('start',label);row=json.loads(path.read_bytes());assert row['status']=='trace_ready',row;return path

def stop(label):
    path=request('stop',label);row=json.loads(path.read_bytes());assert row['status']=='trace_stopped',row;return path

def close():return request('exit')

def ready(timeout_s=60):
    wait_ready(timeout_s);return CONTROL/'SERVICE_READY.json'

def parse(label):
    assert isinstance(label,str) and re.fullmatch('[A-Za-z0-9_-]{1,64}',label)
    folder=api.RAW/'slots'/label;closed=folder/'CLOSED.json'
    row=json.loads(closed.read_bytes());assert row['label']==label and row['status']=='trace_closed'
    api.verify(row['etl'])
    spec=importlib.util.spec_from_file_location('_039_recovery_trace_reader',HERE/'recovery_trace_etl.py')
    reader=importlib.util.module_from_spec(spec);spec.loader.exec_module(reader)
    ref=reader.parse(row['etl']['path'],folder/'parsed',collector=closed)
    return Path(ref['path'])

def main():
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=('prepare','ready','start','stop','exit','parse','runas-command'))
    parser.add_argument('--label');args=parser.parse_args()
    if args.action=='prepare':row=prepare()
    elif args.action=='ready':row={'path':str(ready())}
    elif args.action=='parse':row={'path':str(parse(args.label))}
    elif args.action=='runas-command':row={'command':"& '"+str(HERE/'recovery_trace_runas.ps1')+"'",'executed':False}
    else:row={'path':str(request(args.action,args.label))}
    print(json.dumps(row))

if __name__=='__main__':main()
