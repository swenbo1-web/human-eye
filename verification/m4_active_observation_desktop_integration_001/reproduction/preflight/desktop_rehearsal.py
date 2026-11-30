"""Check real local desktop discovery, registered MCP startup and reversible migration."""

import argparse
import base64
import json
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess
import sys
import threading
from time import perf_counter_ns

sys.path.insert(0,str(Path(__file__).resolve().parent))
import desktop_registration as reg

CATALOG={'human_eye_scene_observe','human_eye_surface_nearest','human_eye_transform',
         'human_eye_arm_twist_observe','human_eye_connection_status','human_eye_clearance_segment'}


class LineSession:
    def __init__(self, argv, cwd, target, *, rpc=False):
        self.target=target
        target.mkdir(parents=True,exist_ok=False)
        self.started=perf_counter_ns()
        self.err=(target/'STDERR.bin').open('xb')
        self.child=subprocess.Popen(argv,cwd=cwd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.err,
                                    creationflags=subprocess.CREATE_NO_WINDOW)
        self.messages=queue.Queue()
        self.sends=(target/'TX.bin').open('xb')
        self.responses=[]
        self.events=[]
        self.argv=argv
        self.cwd=cwd
        self.counter=0
        self.rpc=rpc
        self.worker=threading.Thread(target=self._consume,daemon=True)
        self.worker.start()

    def _consume(self):
        with (self.target/'RX.bin').open('xb') as file:
            for raw in self.child.stdout:
                row=json.loads(raw)
                if row.get('id') is None and row.get('method') not in ('thread/started','mcpServer/status/updated'):
                    # Keep only diagnostic event kinds. The global client may mention unrelated services.
                    row={'method':row.get('method'),'notification':True}
                    raw=(json.dumps(row)+'\n').encode()
                if row.get('id')==2 and not self.rpc and 'config' in row.get('result',{}):
                    result=row['result']
                    conf=result['config']
                    conf=dict(mcp_servers={'human_eye_live':conf.get('mcp_servers',{}).get('human_eye_live')},
                              other_configured_servers=sorted(name for name,server in conf.get('mcp_servers',{}).items()
                                                                if name!='human_eye_live' and server.get('enabled',True)))
                    result['config']=conf
                    result['origins']={key:value for key,value in result.get('origins',{}).items()
                                       if key.startswith('mcp_servers.human_eye_live.')}
                    result['layers']=[{key:val for key,val in layer.items() if key in ('name','disabledReason')}
                                      for layer in (result.get('layers') or [])]
                    raw=(json.dumps(row,ensure_ascii=False)+'\n').encode()
                if row.get('id')==3 and not self.rpc and 'data' in row.get('result',{}):
                    expected=Path(self.cwd)/'.codex/hooks.json'
                    for group in row['result']['data']:
                        group['hooks']=[hook for hook in group['hooks']
                                        if hook.get('sourcePath') and reg.path_same(hook['sourcePath'],expected)]
                        group['warnings']=[]
                        group['errors']=[]
                    raw=(json.dumps(row,ensure_ascii=False)+'\n').encode()
                file.write(raw)
                file.flush()
                self.messages.put(row)
        self.messages.put(None)

    def send(self, method, params=None, *, notify=False, timeout=35):
        row={'method':method}
        if self.rpc:
            row['jsonrpc']='2.0'
        if params is not None:
            row['params']=params
        if not notify:
            self.counter+=1
            row['id']=self.counter
        raw=(json.dumps(row,ensure_ascii=False,separators=(',', ':'))+'\n').encode()
        self.sends.write(raw)
        self.sends.flush()
        self.child.stdin.write(raw)
        self.child.stdin.flush()
        if notify:
            return None
        start=perf_counter_ns()
        while True:
            remaining=timeout-(perf_counter_ns()-start)/1e9
            reg.require(remaining>0,'desktop request timed out: '+method)
            answer=self.messages.get(timeout=remaining)
            reg.require(answer is not None,'desktop EOF before: '+method)
            if answer.get('id')==self.counter:
                reg.require('error' not in answer,method+' returned '+str(answer.get('error')))
                self.responses.append({'id':self.counter,'method':method,'wait_ns':perf_counter_ns()-start})
                return answer['result']
            self.events.append(answer.get('method'))

    def close(self):
        self.sends.close()
        self.child.stdin.close()
        try:
            code=self.child.wait(timeout=25)
        except subprocess.TimeoutExpired:
            self.child.kill()
            self.child.wait()
            raise
        finally:
            self.err.close()
            self.worker.join(timeout=5)
        record={'argv':self.argv,'cwd':str(self.cwd),'returncode':code,
                'window_ns':perf_counter_ns()-self.started,'responses':self.responses,
                'aux_event_kinds':self.events,'EOF':True,
                'TX':reg.pin(self.target/'TX.bin'),'RX':reg.pin(self.target/'RX.bin'),
                'stderr':reg.pin(self.target/'STDERR.bin'),'raw_global_config_excluded':not self.rpc}
        reg.write(self.target/'CLOSE.json',record)
        reg.require(code==0,'registered stdio did not close normally')
        return record


def stock_mcp(registration, target):
    client=LineSession(registration['argv'],registration['cwd'],target,rpc=True)
    try:
        init=client.send('initialize',{'protocolVersion':'2025-03-26','capabilities':{},
                  'clientInfo':{'name':'desktop-integration-rehearsal','version':'1'}})
        client.send('notifications/initialized',notify=True)
        catalog=client.send('tools/list',{})['tools']
        names={tool['name'] for tool in catalog}
        reg.require(names==CATALOG and len(catalog)==6,'deployed six-tool public catalogue not preserved')
        info=init['_meta']['human_eye']
        reg.require(info['source_sha256']==registration['identity']['source_sha256']
                    and info['production_mode'] is True, 'registered production handshake has another identity')
        status=client.send('tools/call',{'name':'human_eye_connection_status','arguments':{}})
        reg.require(not status['isError'],'status of registered fixed runtime failed')
        body=json.loads(status['content'][0]['text'])
        reg.require(body['runtime_identity']['build_id']==registration['identity']['build_id']
                    and body['host_connectivity_checked'] is False, 'status/semantic startup mismatch')
    finally:
        close=client.close()
    return {'names':sorted(names),'catalogue_digest':reg.digest(json.dumps(catalog,sort_keys=True).encode()),
            'build_id':info['build_id'],'close':close,'remembered_host_access':False}


def actual_client(project, registered, evidence):
    codex=shutil.which('codex.exe')
    reg.require(codex is not None,'existing desktop CLI unavailable')
    trust='projects={'+json.dumps(str(project).lower())+'={trust_level="trusted"}}'
    args=[codex,'-C',str(project),'-c',trust]
    for name in ('agent_learning','blender','cua_repl','node_repl'):
        args+=['-c',f'mcp_servers.{name}.enabled=false']
    args += ['app-server','--listen','stdio://']
    client=LineSession(args,project,evidence)
    result={}
    try:
        result['client']=client.send('initialize',{'clientInfo':{'name':'human_eye_desktop_rehearsal','version':'1'}})
        client.send('initialized',notify=True)
        cfg=client.send('config/read',{'cwd':str(project),'includeLayers':True})
        owned=cfg['config']['mcp_servers']['human_eye_live']
        reg.require(isinstance(owned,dict) and [owned['command'],*owned['args']]==registered['argv']
                    and reg.path_same(owned['cwd'],project),'app-server did not load this isolated project registration')
        result['project_config_loaded']=True
        result['conf_layer_kinds']=cfg['layers']
        hooks=client.send('hooks/list',{'cwds':[str(project)]})
        local_hooks=[hook for group in hooks['data'] for hook in group['hooks']]
        result['hook_registry_lists_project']=len(local_hooks)==5
        result['hook_trust']=[{key:hook.get(key) for key in ('eventName','matcher','enabled','trustStatus')}
                              for hook in local_hooks]
        if not cfg['config']['other_configured_servers']:
            # No model turn. Start one ephemeral local thread to ask the actual
            # desktop process to initialize this registered MCP and call status.
            run=client.send('thread/start',{'cwd':str(project),'ephemeral':True,'approvalPolicy':'never','sandbox':'read-only'})
            thread=run['thread']['id']
            status=client.send('mcpServerStatus/list',{'threadId':thread,'detail':'toolsAndAuthOnly'})['data']
            server,=(z for z in status if z['name']=='human_eye_live')
            reg.require(set(server['tools'])==CATALOG,'actual Codex client sees wrong public tool catalogue')
            call=client.send('mcpServer/tool/call',{'threadId':thread,'server':'human_eye_live',
                              'tool':'human_eye_connection_status','arguments':{}})
            body=json.loads(call['content'][0]['text'])
            reg.require(not call['isError'] if 'isError' in call else True,'desktop local tool dispatch failed')
            reg.require(body['runtime_identity']['build_id']==registered['identity']['build_id'],
                        'actual Codex desktop status used another runtime')
            result.update(app_server_invoked_actual_MCP=True, tool_count=len(server['tools']),thread_ephemeral=True)
        else:
            result.update(app_server_invoked_actual_MCP=False, skipped_other_global_servers=True)
    except (ValueError,KeyError,queue.Empty,TypeError) as error:
        result.update(app_server_invoked_actual_MCP=False,observed_error=type(error).__name__+': '+str(error))
    finally:
        result['close']=client.close()
    return result


def protocol_hooks(project, registered, evidence):
    hook_map=reg.read(project/'.codex/hooks.json')['hooks']
    phases={
        'GENERAL_PROMPT':('UserPromptSubmit',None,{'prompt':'Explain the difference between a noun and a verb.'}),
        'STRUCTURE_ONLY':('PreToolUse','^mcp__human_eye_live__human_eye_clearance_segment$',
             {'tool_name':'mcp__human_eye_live__human_eye_clearance_segment',
              'tool_input':{'request_id':'desktop-local-dry-hook',
                            'request':{'focal_id':'unused-focal','reference_id':'unused-reference',
                                       'axis':'+x','target_clearance_m':0.5,'clearance_tolerance_m':0.01},
                            'execute':False,'include_image':False}}),
        'WRONG_TOOL':('PreToolUse','^mcp__human_eye_live__human_eye_transform$',
             {'tool_name':'mcp__human_eye_live__human_eye_scene_observe','tool_input':{}}),
    }
    records={}
    for label,(event,matcher,extra) in phases.items():
        group,=(group for group in hook_map[event] if group.get('matcher')==matcher)
        hook,=group['hooks']
        found=re.fullmatch(r'(?:"([^"]+)"|(\S+)) -NoProfile -NonInteractive -EncodedCommand ([A-Za-z0-9+/=]+)',hook['command'])
        reg.require(found is not None,'unexpected hook launcher form')
        host=found[1] or found[2]
        reg.require(Path(host).resolve()==Path(os.environ['SystemRoot'],'System32/WindowsPowerShell/v1.0/powershell.exe').resolve(),
                    'unexpected registered shell')
        decoded=base64.b64decode(found[3],validate=True).decode('utf-16-le')
        should=[*registered['argv'][:4],'hook','--agent','codex','--event',event,'--config',registered['config']]
        expect="& "+" ".join("'"+x.replace("'","''")+"'" for x in should)+"; exit $LASTEXITCODE"
        reg.require(decoded==expect,'registered hook command escaped its declared launcher, event or config')
        body={'hook_event_name':event,'session_id':'he-desktop-protocol-only',
              'cwd':str(project),'transcript_path':'','permission_mode':'default',**extra}
        input_file=evidence/f'{label}.TX.json'
        evidence.mkdir(parents=True, exist_ok=True)
        reg.write(input_file,body)
        raw,rc=reg.command([host,'-NoProfile','-NonInteractive','-EncodedCommand',found[3]],project,evidence,label,
                           data=input_file.read_bytes(),success=False)
        records[label]={'exit':rc,'response':json.loads(raw) if raw.strip() else None,
                        'exact_registered_launcher':True,'matched_selector':matcher}
    reg.require(records['GENERAL_PROMPT']['exit']==0 and records['GENERAL_PROMPT']['response']=={},
                'general nonspatial hook dispatch failed')
    context=json.loads(records['STRUCTURE_ONLY']['response']['hookSpecificOutput']['additionalContext'])
    reg.require(context['human_eye_live']=='goal_request_structure_valid' and context['scene_read'] is False
                and context['execution_authority'] is False and context['engine_invoked'] is False,
                'read-only protocol rehearsal reached a host or returned the wrong hook action contract')
    reg.require(records['WRONG_TOOL']['response'] in ({},None) or
                'deny' in json.dumps(records['WRONG_TOOL']['response']).lower(),
                'hook accepted an unregistered read tool in the transform stage')
    return records


def rehearsal(project, *, only_a=False):
    project=reg.isolated(project)
    logs=project/'registration'
    start=reg.seed(project,'A',1)
    files=(project/'.codex/config.toml',project/'.codex/hooks.json',Path(start['config']),Path(start['state_file']))
    previous=[reg.pin(x) for x in files]
    previous_json={path:reg.read(path) for path in files if path.suffix=='.json'}
    a=stock_mcp(start,logs/'A_registered_MCP')
    ui_a=actual_client(project,start,logs/'A_actual_desktop')
    if only_a:
        record={'passed':True,'A':a,'A_actual_client':ui_a,'native_launches':0,'models':0}
    else:
        b_registration=reg.activate(project,'B',Path(start['config']),logs,'ACTIVATE_B',prior='A')
        b=stock_mcp(b_registration,logs/'B_registered_MCP')
        ui_b=actual_client(project,b_registration,logs/'B_actual_desktop')
        hook_b=protocol_hooks(project,b_registration,logs/'B_hook_protocol')
        rolled=reg.activate(project,'A',Path(start['config']),logs,'ROLL_BACK_A',prior='B')
        restored=stock_mcp(rolled,logs/'RESTORED_registered_MCP')
        ui_restored=actual_client(project,rolled,logs/'RESTORED_actual_desktop')
        restored_pins=[reg.pin(x) for x in files]
        reg.require(restored==a or (restored['catalogue_digest'],restored['build_id'])==(a['catalogue_digest'],a['build_id']),
                   'rolled-back stdio did not recover exact original identity and catalogue')
        rollback_identity=[]
        for path,before,after in zip(files,previous,restored_pins,strict=True):
            raw_equal=before==after
            semantic=raw_equal or (path in previous_json and reg.read(path)==previous_json[path])
            reg.require(semantic,f'rolled-back managed state differs semantically: {path.name}')
            rollback_identity.append({'file':path.name,'same_bytes':raw_equal,'same_values':semantic,
                                      'before':before,'after':after})
        reg.require(rollback_identity[0]['same_bytes'] and rollback_identity[3]['same_bytes'],
                    'registered TOML or state did not roll back byte-for-byte')
        record={'passed':True,'A':a,'B':b,'restored':restored,'A_actual_client':ui_a,'B_actual_client':ui_b,
                'restored_actual_client':ui_restored,'actual_injected_protocol_only_hooks':hook_b,
                'protected_registration':reg.verify_live_registration(),'rollback_managed_files':rollback_identity,
                'native_launches':0,'models':0,'human_GUI_dispatch_used':False}
    reg.write(logs/'RESULT.json',record)
    print(json.dumps({key:(value.get('app_server_invoked_actual_MCP'),value.get('observed_error'))
                     for key,value in record.items() if key.endswith('_actual_client')},ensure_ascii=False))


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('project',type=Path)
    cli.add_argument('--only-a',action='store_true')
    args=cli.parse_args()
    rehearsal(args.project,only_a=args.only_a)

