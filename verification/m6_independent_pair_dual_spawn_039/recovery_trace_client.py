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
ROOT=api.GENERATION_ROOT
CONTROL=ROOT/'control';CONFIG=CONTROL/'SERVICE_CONFIG.json'
SOURCES=('recovery_trace_api.py','recovery_trace_collector.py','recovery_trace_client.py','recovery_trace_etl.py','recovery_trace_runas.ps1')

def prepare():
    config={'schema':'039-fixed-elevated-trace-service-v2','generation':api.GENERATION,'nonce':secrets.token_hex(32),
        'sources':{name:api.pin(HERE/name) for name in SOURCES},'python':api.pin(api.PYTHON),
        'max_service_seconds':1200,'max_trace_seconds':45,'poll_seconds':.01}
    if CONFIG.exists():
        prior=json.loads(CONFIG.read_bytes())
        for key in ('schema','generation','sources','python','max_service_seconds','max_trace_seconds','poll_seconds'):assert prior[key]==config[key]
        return api.pin(CONFIG)
    return api.save(CONFIG,config)

class TraceClientError(RuntimeError):
    def __init__(self,message,receipt_path):
        super().__init__(message);self.receipt_path=Path(receipt_path)

def check_ready(row):
    api.verify(row['config']);conf=json.loads(CONFIG.read_bytes())
    assert row['nonce']==conf['nonce'] and row['generation']==conf['generation']==api.GENERATION
    assert row['process_identity']['pid']==row['pid'] and row['process_identity']['status']=='running'
    actual=api.process_identity(row['pid'])
    for key in ('pid','creation_time_100ns','image_path','image_ref'):assert actual[key]==row['process_identity'][key]
    assert actual['status']=='running';return row

def wait_ready(timeout_s=60):
    deadline=time.monotonic()+timeout_s
    while time.monotonic()<deadline:
        for name in ('SERVICE_ERROR.json','SERVICE_EXIT.json'):
            if (CONTROL/name).exists():raise RuntimeError(json.loads((CONTROL/name).read_bytes()))
        if (CONTROL/'SERVICE_READY.json').exists():
            return check_ready(json.loads((CONTROL/'SERVICE_READY.json').read_bytes()))
        time.sleep(.01)
    raise TimeoutError('bounded collector readiness wait expired; no automatic UAC retry')

def request(action,label=None,timeout_s=10):
    assert action in ('start','stop','exit')
    assert label is None if action=='exit' else isinstance(label,str) and re.fullmatch('[A-Za-z0-9_-]{1,64}',label)
    timeout_s=min(max(float(timeout_s),0.0),10.0)
    conf=json.loads(CONFIG.read_bytes());lock=CONTROL/'ORDINARY_CLIENT.lock'
    with lock.open('xb') as stream:stream.write(str(os.getpid()).encode())
    result_path=None;primary=None;cleanup_error=None;seq=None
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
                        artifact=Path(result[field]['path']).resolve()
                        assert artifact.parent==ROOT/'slots'/label
                        assert artifact.name=='READY.json' if action=='start' else bool(re.fullmatch(r'(CLOSED|CLEANUP_UNRESOLVED_[0-9]{2})\.json',artifact.name))
                        api.verify(result[field])
                result_path=reply;break
            if (CONTROL/'SERVICE_ERROR.json').exists():raise RuntimeError((CONTROL/'SERVICE_ERROR.json').read_text())
            if (CONTROL/'SERVICE_EXIT.json').exists():raise RuntimeError('collector exited before response')
            time.sleep(.01)
        if result_path is None:raise TimeoutError('collector request deadline; no automatic retry or new session')
    except BaseException as exc:primary={'type':type(exc).__name__,'message':str(exc)}
    finally:
        try:lock.unlink()
        except BaseException as exc:cleanup_error={'type':type(exc).__name__,'message':str(exc)}
    diag={'status':'reply_received' if primary is None and cleanup_error is None else 'request_failed',
        'action':action,'label':label,'sequence':seq,'primary_error':primary,'lock_cleanup_error':cleanup_error,
        'response_ref':api.pin(result_path) if result_path else None,
        'request_ref':api.pin(CONTROL/('REQUEST_%06d.json'%seq)) if seq else None,
        'service_error_ref':api.pin(CONTROL/'SERVICE_ERROR.json') if (CONTROL/'SERVICE_ERROR.json').exists() else None,
        'service_exit_ref':api.pin(CONTROL/'SERVICE_EXIT.json') if (CONTROL/'SERVICE_EXIT.json').exists() else None}
    name=('CLIENT_REQUEST_%06d.json'%seq) if seq is not None else ('CLIENT_REQUEST_SETUP_%d_%d.json'%(os.getpid(),time.monotonic_ns()))
    ref=api.save(CONTROL/name,diag)
    if primary or cleanup_error:raise TraceClientError(str(primary or cleanup_error),ref['path'])
    return result_path

def start(label):
    path=request('start',label);row=json.loads(path.read_bytes())
    if row['status']!='trace_ready':raise TraceClientError(str(row),path)
    return path

def stop(label):
    path=request('stop',label);row=json.loads(path.read_bytes())
    if row['status']!='trace_stopped':raise TraceClientError(str(row),path)
    return path

def close(timeout_s=10):
    """One bounded terminal close; return evidence even after a failed ACK.

    A SERVICE_EXIT file is not process-exit proof. Native PID/create-time/image
    identity and independent name QUERY are checked before reporting success.
    """
    final=CONTROL/'CLIENT_EXIT.json'
    if final.exists():return final
    deadline=time.monotonic()+min(max(float(timeout_s),0),10.0)
    ack=None;ack_error=None;exit_row=None;observations=[]
    if not (CONTROL/'SERVICE_EXIT.json').exists():
        try:ack=request('exit',None,max(0,deadline-time.monotonic()))
        except BaseException as exc:
            ack_error={'type':type(exc).__name__,'message':str(exc),
                'receipt_path':str(exc.receipt_path) if isinstance(exc,TraceClientError) else None}
    expected=None;bound_errors=[]
    if (CONTROL/'SERVICE_READY.json').exists():
        try:
            ready_row=json.loads((CONTROL/'SERVICE_READY.json').read_bytes())
            assert ready_row['config']==api.pin(CONFIG) and ready_row['generation']==api.GENERATION
            api.verify(ready_row['config']);expected=ready_row['process_identity']
        except BaseException as exc:bound_errors.append('ready binding: '+str(exc))
    gone=False
    while time.monotonic()<deadline:
        if (CONTROL/'SERVICE_EXIT.json').exists():
            try:
                exit_row=json.loads((CONTROL/'SERVICE_EXIT.json').read_bytes())
                assert exit_row['source_config']==api.pin(CONFIG) and exit_row['generation']==api.GENERATION
                api.verify(exit_row['source_config'])
            except BaseException as exc:bound_errors.append('exit binding: '+str(exc));break
            if expected is None:expected=exit_row.get('process_identity')
            if expected:
                for key in ('pid','creation_time_100ns','image_path'):
                    if exit_row['process_identity'].get(key)!=expected.get(key):bound_errors.append('collector identity '+key+' mismatch')
        if expected:
            observation=api.process_identity(expected['pid'],image_hash=False);observations.append(observation)
            if observation['status']=='absent':gone=True;break
            if observation.get('creation_time_100ns') not in (None,expected['creation_time_100ns']):
                gone=True;observations[-1]['original_process_exited_PID_reused']=True;break
            if observation['status']=='exited':gone=True;break
        time.sleep(.01)
    try:absence=api.query_name()
    except BaseException as exc:absence={'code':None,'error':str(exc)}
    clean=bool(exit_row and gone and not bound_errors and absence.get('code')==4201
        and exit_row.get('owned_cleanup_verified') and exit_row.get('name_absence_verified'))
    status='close_verified' if clean and ack_error is None and exit_row['status']=='closed' else 'closed_with_prior_error' if clean else 'close_unverified'
    ref=api.save(final,{'status':status,'generation':api.GENERATION,'process_identity_expected':expected,
        'original_process_exit_verified':gone,'process_observations':observations,'name_absence_query':absence,
        'collector_exit_ref':api.pin(CONTROL/'SERVICE_EXIT.json') if exit_row else None,
        'ack_ref':api.pin(ack) if ack else None,'ack_error':ack_error,'binding_errors':bound_errors,
        'collector_status':exit_row['status'] if exit_row else None,'cleanup_verified':clean,
        'timeout_s':min(max(float(timeout_s),0),10.0),'no_retry_or_compensating_trace':True})
    return Path(ref['path'])

def exit(timeout_s=10):return close(timeout_s)

def ready(timeout_s=60):
    wait_ready(timeout_s);return CONTROL/'SERVICE_READY.json'

def parse(label):
    assert isinstance(label,str) and re.fullmatch('[A-Za-z0-9_-]{1,64}',label)
    folder=ROOT/'slots'/label;closed=folder/'CLOSED.json'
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
    elif args.action=='exit':row={'path':str(close())}
    else:row={'path':str(request(args.action,args.label))}
    print(json.dumps(row))

if __name__=='__main__':main()
