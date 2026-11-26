"""Fixed-path/time-bounded elevated ETW controller; no arbitrary command execution.

Only this process is elevated through ordinary Windows RunAs, coordinated by root.
The experiment controller/workers retain their original ordinary tokens.
"""
from __future__ import annotations
import argparse
import ctypes as C
from ctypes import wintypes as W
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import time
import traceback

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('_039_recovery_trace_api',HERE/'recovery_trace_api.py')
api=importlib.util.module_from_spec(spec);spec.loader.exec_module(api)
ROOT=api.GENERATION_ROOT
CONTROL=ROOT/'control'
CONFIG=CONTROL/'SERVICE_CONFIG.json'
SERVICE_SECONDS=1200
TRACE_SECONDS=45
POLL_SECONDS=.01
CLEANUP_SECONDS=5
MAX_STOP_ATTEMPTS=3
CONTROLTRACE_DOC='https://learn.microsoft.com/en-us/windows/win32/api/evntrace/nf-evntrace-controltracew'
SOURCES=('recovery_trace_api.py','recovery_trace_collector.py','recovery_trace_client.py','recovery_trace_etl.py','recovery_trace_runas.ps1')

class LUID(C.Structure):_fields_=[('LowPart',W.DWORD),('HighPart',W.LONG)]
class LUID_ATTRIBUTES(C.Structure):_fields_=[('Luid',LUID),('Attributes',W.DWORD)]
class TOKEN_PRIVILEGES(C.Structure):_fields_=[('PrivilegeCount',W.DWORD),('Privileges',LUID_ATTRIBUTES*1)]

def profile_privilege():
    """Enable only an already-held profile right in this elevated token."""
    a=api.A;k=api.K
    a.OpenProcessToken.argtypes=[W.HANDLE,W.DWORD,C.POINTER(W.HANDLE)];a.OpenProcessToken.restype=W.BOOL
    a.GetTokenInformation.argtypes=[W.HANDLE,C.c_int,C.c_void_p,W.DWORD,C.POINTER(W.DWORD)];a.GetTokenInformation.restype=W.BOOL
    a.LookupPrivilegeValueW.argtypes=[W.LPCWSTR,W.LPCWSTR,C.POINTER(LUID)];a.LookupPrivilegeValueW.restype=W.BOOL
    a.AdjustTokenPrivileges.argtypes=[W.HANDLE,W.BOOL,C.POINTER(TOKEN_PRIVILEGES),W.DWORD,C.POINTER(TOKEN_PRIVILEGES),C.POINTER(W.DWORD)]
    a.AdjustTokenPrivileges.restype=W.BOOL
    k.CloseHandle.argtypes=[W.HANDLE];k.CloseHandle.restype=W.BOOL
    token=W.HANDLE();assert a.OpenProcessToken(W.HANDLE(-1),0x28,C.byref(token)),C.get_last_error()
    try:
        elevated=W.DWORD();needed=W.DWORD()
        assert a.GetTokenInformation(token,20,C.byref(elevated),C.sizeof(elevated),C.byref(needed))
        assert elevated.value==1,'collector requires explicit RunAs elevation; it never elevates itself'
        requested=TOKEN_PRIVILEGES();requested.PrivilegeCount=1
        assert a.LookupPrivilegeValueW(None,'SeSystemProfilePrivilege',C.byref(requested.Privileges[0].Luid))
        requested.Privileges[0].Attributes=2;old=TOKEN_PRIVILEGES();length=W.DWORD()
        C.set_last_error(0)
        assert a.AdjustTokenPrivileges(token,False,C.byref(requested),C.sizeof(old),C.byref(old),C.byref(length))
        error=C.get_last_error();assert error==0,('held profile privilege unavailable',error)
        return token,old,{'elevated':True,'profile_privilege':'already-held SeSystemProfilePrivilege enabled in collector token only',
            'old_state_count':old.PrivilegeCount,'old_attributes':old.Privileges[0].Attributes if old.PrivilegeCount else None,
            'rights_granted':False,'policy_changed':False,'ACL_changed':False}
    except BaseException:
        k.CloseHandle(token);raise

def validate_config():
    assert Path(sys.executable).resolve()==api.PYTHON
    value=json.loads(CONFIG.read_bytes())
    assert set(value)=={'schema','generation','nonce','sources','python','max_service_seconds','max_trace_seconds','poll_seconds'}
    assert value['schema']=='039-fixed-elevated-trace-service-v2' and value['generation']==api.GENERATION
    assert re.fullmatch('[0-9a-f]{64}',value['nonce'])
    assert value['max_service_seconds']==SERVICE_SECONDS and value['max_trace_seconds']==TRACE_SECONDS and value['poll_seconds']==POLL_SECONDS
    assert set(value['sources'])==set(SOURCES)
    for name in SOURCES:
        assert Path(value['sources'][name]['path']).resolve()==HERE/name
        api.verify(value['sources'][name])
    assert Path(value['python']['path']).resolve()==api.PYTHON;api.verify(value['python'])
    return value

class OwnedTrace:
    """Ownership exists only after this object receives successful StartTrace.

    A failed STOP never clears active. Only a query by that successful handle
    returning INSTANCE_NOT_FOUND establishes its absence. Names are QUERY-only.
    """
    def __init__(self,config,topology,identity,event,hard_end):
        self.config=config;self.topology=topology;self.identity=identity;self.event=event
        self.hard_end=hard_end;self.active=None;self.finished=[];self.cleanup_deadline=None;self.ownership_unknown=False

    def begin(self,label):
        assert self.active is None
        folder=(ROOT/'slots'/label).resolve();assert folder.is_relative_to(ROOT/'slots')
        folder.mkdir(parents=True,exist_ok=False)
        buf,p=api.properties(folder/'scheduling.etl');handle=C.c_ulonglong()
        frequency=api.qpf();before=api.qpc();code=int(api.A.StartTraceW(C.byref(handle),api.SESSION,p))
        # Acquire the ownership token immediately. Even the next QPC call or
        # READY artifact may fail; finally still has the successful handle.
        if code==0 and handle.value:
            self.cleanup_deadline=None
            self.active={'label':label,'directory':str(folder),'handle':handle.value,'session_name':api.SESSION,
                'ownership_acquired':True,'generation':api.GENERATION,'collector_identity':self.identity,
                'start_call_before_qpc':before,'start_call_after_qpc':None,'active_start_qpc':None,
                'qpc_frequency_hz':frequency,'topology_path':self.topology['path'],'config':self.config,
                'EnableFlags':0x813,'LogFileMode':0x02000001,'clock_kind':'QPC','clock_client_context':1,
                'buffers_kib':256,'minimum_buffers':64,'maximum_buffers':256,'maximum_file_mib':256,
                'stop_attempts':[],'owned_absence_verified':False,'control_api_reference':CONTROLTRACE_DOC}
        after=api.qpc()
        if code or not handle.value:
            if code==0:self.ownership_unknown=True
            response={'status':'start_failed','code':code,'invalid_success_handle':code==0 and not handle.value,
                'error':C.FormatError(code),'label':label,'before_qpc':before,'after_qpc':after,
                'ownership_acquired':False,'generation':api.GENERATION}
            api.save(folder/'START_FAILED.json',response);return response
        self.active.update(start_call_after_qpc=after,active_start_qpc=after)
        return {'status':'trace_ready','label':label,'qpc':after,'qpc_frequency_hz':api.qpf(),
            'ready':api.save(folder/'READY.json',self.active)}

    def stop(self,reason):
        assert self.active is not None
        row=self.active;freq=api.qpf();row.setdefault('active_end_qpc',api.qpc())
        if self.cleanup_deadline is None:self.cleanup_deadline=min(api.qpc()+CLEANUP_SECONDS*freq,self.hard_end+CLEANUP_SECONDS*freq)
        while len(row['stop_attempts'])<MAX_STOP_ATTEMPTS and api.qpc()<self.cleanup_deadline:
            attempt={'number':len(row['stop_attempts'])+1,'before_qpc':api.qpc(),'owned_handle':row['handle']}
            prior_completed=any(r.get('stop',{}).get('code') in (0,234) for r in row['stop_attempts'])
            # Retain the attempt before native calls. A later QPC/file failure
            # must not erase a completed STOP and cause a blind repeated STOP.
            row['stop_attempts'].append(attempt)
            if prior_completed:attempt['stop']={'code':None,'skipped':'successful STOP already returned; only absence QUERY may be retried'}
            else:
                try:attempt['stop']=api.control(row['handle'],1)
                except BaseException as exc:attempt['stop']={'code':None,'exception':type(exc).__name__,'message':str(exc)}
            for key,call in (('owned_query',lambda:api.control(row['handle'],0)),
                             ('name_query',api.query_name)):
                try:attempt[key]=call()
                except BaseException as exc:attempt[key]={'code':None,'exception':type(exc).__name__,'message':str(exc)}
            attempt['after_qpc']=api.qpc()
            api.save(Path(row['directory'])/('CLEANUP_ATTEMPT_%02d.json'%attempt['number']),attempt)
            completed_stop=any(r.get('stop',{}).get('code') in (0,234) for r in row['stop_attempts'])
            # STOP success invalidates its handle. A subsequent handle QUERY may
            # therefore return INVALID_PARAMETER87 instead of NOT_FOUND4201.
            #87 is absence proof only with successful STOP AND private-name absence.
            absent=(attempt['owned_query'].get('code')==4201 or
                (completed_stop and attempt['owned_query'].get('code')==87 and attempt['name_query'].get('code')==4201))
            if absent:
                row['owned_absence_verified']=True
                row['absence_basis']='owned_handle_NOT_FOUND4201' if attempt['owned_query'].get('code')==4201 else 'successful_owned_STOP_invalidated_handle87_and_name_NOT_FOUND4201'
                row['stop_call_before_qpc']=row['stop_attempts'][0]['before_qpc'];row['stop_call_after_qpc']=attempt['after_qpc']
                row['stop']=row['stop_attempts'][0]['stop'];row['post_stop_query']=attempt['owned_query'];row['name_absence_query']=attempt['name_query']
                row['reason']=reason
                clean=(reason=='requested' and len(row['stop_attempts'])==1 and row['stop'].get('code') in (0,234)
                    and attempt['name_query'].get('code')==4201 and attempt['after_qpc']<=self.cleanup_deadline)
                row['status']='trace_closed' if clean else 'trace_not_qualified'
                etl=Path(row['directory'])/'scheduling.etl';row['etl']=api.pin(etl) if etl.exists() else None
                if row['etl'] is None:row['status']='trace_not_qualified'
                # The ownership token is retained until the handle absence proof.
                self.active=None
                ref=api.save(Path(row['directory'])/'CLOSED.json',row);self.finished.append(ref)
                self.event('trace_stopped',label=row['label'],reason=reason,receipt=ref);return ref
            if api.qpc()<self.cleanup_deadline:time.sleep(POLL_SECONDS)
        # Preserve unresolved active ownership for finally; never fall back to STOP by name.
        row['reason']=reason;row['status']='cleanup_unresolved';row['cleanup_deadline_qpc']=self.cleanup_deadline
        serial=len(row['stop_attempts'])
        path=Path(row['directory'])/('CLEANUP_UNRESOLVED_%02d.json'%serial)
        if path.exists():return api.pin(path)
        return api.save(path,row)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--serve',action='store_true',required=True);parser.parse_args()
    conf=validate_config();CONTROL.mkdir(parents=True,exist_ok=True)
    # Existing receipts deny accidental duplicate RunAs service launches.
    assert not (CONTROL/'SERVICE_READY.json').exists() and not (CONTROL/'SERVICE_EXIT.json').exists()
    token=None;old=None;owner=None;failed=False;sequence=1;errors=[]
    boot=api.qpc();freq=api.qpf();hard_end=boot+SERVICE_SECONDS*freq
    journal=(CONTROL/'COLLECTOR_EVENTS.jsonl').open('x',encoding='utf8',buffering=1)
    def event(kind,**kw):journal.write(json.dumps({'event':kind,'qpc':api.qpc(),'pid':os.getpid(),**kw})+'\n')
    try:
        token,old,priv=profile_privilege();topo=api.topology(CONTROL)
        assert {r['group'] for r in topo['topology']}=={0},'fixed host requires one processor group'
        topo_ref=api.save(CONTROL/'TOPOLOGY.json',topo)
        identity=api.process_identity(os.getpid());assert identity['status']=='running'
        owner=OwnedTrace(api.pin(CONFIG),topo_ref,identity,event,hard_end)
        ready={'status':'service_ready','pid':os.getpid(),'process_identity':identity,'generation':api.GENERATION,
            'qpc':api.qpc(),'qpc_frequency_hz':freq,
            'service_absolute_end_qpc':hard_end,'service_max_seconds':SERVICE_SECONDS,'trace_max_seconds':TRACE_SECONDS,
            'poll_seconds':POLL_SECONDS,'session_name':api.SESSION,'config':api.pin(CONFIG),'nonce':conf['nonce'],
            'source_identity':conf['sources'],'python':api.pin(sys.executable),'privilege':priv,'topology':topo_ref}
        api.save(CONTROL/'SERVICE_READY.json',ready);event('service_ready')
        while api.qpc()<hard_end:
            if owner.active and api.qpc()>owner.active['active_start_qpc']+TRACE_SECONDS*freq:
                owner.stop('trace_watchdog_45s');failed=True;break
            path=CONTROL/('REQUEST_%06d.json'%sequence)
            if not path.exists():time.sleep(POLL_SECONDS);continue
            assert path.stat().st_size<=2048,'bounded request envelope'
            request=json.loads(path.read_bytes())
            assert set(request)=={'schema','nonce','sequence','action','label'}
            assert request['schema']=='039-owned-trace-request-v1' and request['nonce']==conf['nonce'] and request['sequence']==sequence
            action=request['action'];label=request['label']
            assert action in ('start','stop','exit')
            assert label is None if action=='exit' else isinstance(label,str) and re.fullmatch('[A-Za-z0-9_-]{1,64}',label)
            event('request',sequence=sequence,action=action,label=label)
            if action=='start':
                response=owner.begin(label)
                if response['status']!='trace_ready':failed=True
            elif action=='stop':
                assert owner.active is not None and owner.active['label']==label
                ref=owner.stop('requested');closed=json.loads(Path(ref['path']).read_bytes())
                response={'status':'trace_stopped' if closed['status']=='trace_closed' else 'trace_cleanup_failed','label':label,'closed':ref}
                if response['status']!='trace_stopped':failed=True
            else:
                response={'status':'service_exiting'}
                if owner.active:
                    response['cleanup']=owner.stop('exit_requested');failed=True
            api.save(CONTROL/('RESPONSE_%06d.json'%sequence),dict(response,action=action,sequence=sequence,nonce=conf['nonce']))
            sequence+=1
            if action=='exit' or failed:break
        if owner.active:owner.stop('service_absolute_watchdog');failed=True
    except BaseException as exc:
        failed=True
        error={'type':type(exc).__name__,'message':str(exc),'traceback':traceback.format_exc(),'qpc':api.qpc()};errors.append(error)
        api.save(CONTROL/'SERVICE_ERROR.json',error)
    finally:
        if owner and owner.active:
            try:owner.stop('exception_finally')
            except BaseException as exc:
                failed=True;errors.append({'phase':'finally_cleanup','type':type(exc).__name__,'message':str(exc)})
                event('cleanup_error',type=type(exc).__name__,message=str(exc))
        if token:
            try:
                C.set_last_error(0)
                ok=api.A.AdjustTokenPrivileges(token,False,C.byref(old),0,None,None)
                event('restore_profile_privilege',ok=bool(ok),error=C.get_last_error())
                if not ok or C.get_last_error():failed=True;errors.append({'phase':'restore_profile_privilege','ok':bool(ok),'error':C.get_last_error()})
            except BaseException as exc:failed=True;errors.append({'phase':'restore_profile_privilege','error':str(exc)})
            finally:api.K.CloseHandle(token)
        # QUERY does not stop or update any preexisting/foreign session.
        try:absent=api.query_name()
        except BaseException as exc:absent={'code':None,'error':str(exc)}
        unresolved=owner.active if owner else None
        unknown=bool(owner and owner.ownership_unknown)
        if unresolved or unknown or absent['code']!=4201:failed=True
        try:final_identity=api.process_identity(os.getpid())
        except BaseException as exc:final_identity={'pid':os.getpid(),'status':'unknown','error':str(exc)};failed=True
        api.save(CONTROL/'SERVICE_EXIT.json',{'status':'failed' if failed else 'closed','pid':os.getpid(),
            'process_identity':final_identity,'generation':api.GENERATION,
            'qpc':api.qpc(),'boot_qpc':boot,'hard_end_qpc':hard_end,'within_service_bound':api.qpc()<=hard_end+5*freq,
            'own_name_final_query':absent,'unresolved_owned_trace':unresolved,
            'owned_cleanup_verified':not unresolved and not unknown,'name_absence_verified':absent['code']==4201,
            'unknown_start_ownership':unknown,
            'finished_traces':owner.finished if owner else [],'errors':errors,
            'source_config':api.pin(CONFIG),'last_sequence':sequence-1,
            'process_exit_scope':'receipt written before process return; ordinary client independently waits native identity exit'})
        journal.close()

if __name__=='__main__':main()
