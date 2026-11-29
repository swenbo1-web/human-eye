"""Confirm all five frozen tasks reject before any Blender connection in the installed baseline."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from queue import Empty, Queue
import socket
import subprocess
import sys
from threading import Thread
from time import perf_counter_ns

ERROR='active_observation accepts visual observation without instruction, pair, goal or scene_delta'
ENTRY='import runpy,sys; sys.path.insert(0,sys.argv.pop(1)); runpy.run_module("human_eye_plugin.production_server",run_name="__main__")'


def read(path):
    return json.loads(path.read_bytes())


def encode(value):
    return (json.dumps(value,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n').encode('utf8')


def put(path,value):
    with path.open('xb') as f: f.write(value if isinstance(value,bytes) else encode(value))


def measure(root,baseline):
    prefix=root/'preflight'
    admission=read(prefix/'ADMIN_ADMISSION.json')
    matrix=prefix/'TASK_MATRIX.json'
    assert sha256(matrix.read_bytes()).hexdigest()==admission['public_tasks_sha256']
    tasks=read(matrix)['cases']
    reg=read(baseline)
    assert reg['candidate_commit']==admission['candidate_parent'] and reg['runtime_sources']==146
    path=prefix/'base_task_rejection'
    path.mkdir()
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        sock.listen()
        sock.setblocking(False)
        port=sock.getsockname()[1]
        cfg=path/'config.json'
        put(cfg,{'schema_version':'1.0','enabled':True,'project_root':reg['installation']['path'],
                 'state_file':'state.json','audit_file':'audit.jsonl','request_budget_s':30,
                 'blender':{'host':'127.0.0.1','port':port,'timeout_s':1}})
        started=perf_counter_ns()
        args=[sys.executable,'-IB','-X','utf8','-c',ENTRY,reg['installation']['path'],'--config',str(cfg)]
        with (path/'STDERR.bin').open('xb') as err:
            proc=subprocess.Popen(args,cwd=path,stdout=subprocess.PIPE,stdin=subprocess.PIPE,stderr=err,
                                  creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            queue=Queue()
            def reader():
                for line in proc.stdout:
                    queue.put(line)
                queue.put(None)
            thread=Thread(target=reader,daemon=True)
            thread.start()
            records={}
            calls=[('initialize','initialize',{'protocolVersion':'2024-11-05','capabilities':{},
                                          'clientInfo':{'name':'frozen_role_task_gate','version':'1'}}),
                   ('tools','tools/list',{})]
            calls.extend((name,'tools/call',{'name':'human_eye_scene_observe','arguments':row['arguments']})
                         for name,row in tasks.items())
            try:
                for i,(label,method,params) in enumerate(calls,1):
                    request={'jsonrpc':'2.0','id':i,'method':method,'params':params}
                    sent=encode(request)
                    lane=path/label
                    lane.mkdir()
                    put(lane/'TX.bin',sent)
                    proc.stdin.write(sent)
                    proc.stdin.flush()
                    reply=queue.get(timeout=45)
                    assert reply is not None
                    put(lane/'RX.bin',reply)
                    public=json.loads(reply)
                    assert public['id']==i
                    result=public['result']
                    if label=='initialize':
                        assert result['_meta']['human_eye']['source_sha256']==reg['source_sha256']
                    if label in tasks:
                        actual=json.loads(result['content'][0]['text'])
                        assert result['isError'] and actual['error']==ERROR
                        assert len(result['content'])==1 and result['content'][0]['type']=='text'
                        assert request['params']['arguments']==tasks[label]['arguments']
                        records[label]={'error':actual['error'],'asset':tasks[label]['asset'],
                                        'tx_bytes':len(sent),'rx_bytes':len(reply),
                                        'tx_sha256':sha256(sent).hexdigest(),'rx_sha256':sha256(reply).hexdigest()}
                proc.stdin.close()
                exit_code=proc.wait(timeout=12)
                trailing=queue.get(timeout=2)
                assert trailing is None and exit_code==0
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    proc.wait(timeout=15)
                thread.join(timeout=2)
            blocked=False
            try:
                client,_=sock.accept()
                client.close()
            except BlockingIOError:
                blocked=True
            assert blocked, 'a_text_request_reached_the_blender_connection'
    put(path/'RESULT.json',{'passed':True,'cases':records,'source_sha256':reg['source_sha256'],
                            'actual_business_calls':len(tasks),'host_connections':0,'host_commands':0,
                            'blender':0,'models':0,'exit_code':exit_code,'window_ns':perf_counter_ns()-started})
    print(json.dumps(records,ensure_ascii=False))


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    cli.add_argument('baseline',type=lambda p:Path(p).resolve(strict=True))
    q=cli.parse_args()
    measure(q.root,q.baseline)

