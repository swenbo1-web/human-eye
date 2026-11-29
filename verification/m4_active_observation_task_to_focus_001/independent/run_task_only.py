"""Drive the installed production MCP over stdio on exact frozen current captures.
The source transport is replayed. Each case uses a fresh process, state path and image store.
"""
from hashlib import sha256
from pathlib import Path
import json
import os
import subprocess
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
ENTRY=ROOT/'preflight/product_controls/natural_stdio_replay.py'
SITE=ROOT/'install/candidate-site'
SOURCE='10a4182abcfb7ddbf2f30d0e556ff9fac532e5a969acd06f1f32b6e2975eed95'

def packet(value):
    return json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode('utf8')+b'\n'

def read(path):
    return json.loads(path.read_bytes())

def save(path, value):
    with path.open('xb') as f:
        f.write(value if isinstance(value,bytes) else packet(value))

def digest(path):
    return sha256(path.read_bytes()).hexdigest()

def session(dest, captures, rows, *, runtime=SITE, identity=SOURCE):
    dest.mkdir(parents=True,exist_ok=False)
    for item in rows:
        (dest/item['label']).mkdir()
    save(dest/'config.json',dict(schema_version='1.0',enabled=True,project_root=str(dest),
                                 state_file='state.json',audit_file='audit.jsonl'))
    save(dest/'CAPTURE.json',dict(scenarios=captures))
    save(dest/'REQUESTS.json',rows)
    manifest=[dict(jsonrpc='2.0',method='initialize',id=1,params=dict(protocolVersion='2025-03-26',
        clientInfo=dict(name='independent-task-focus',version='1'),capabilities={})),
        dict(jsonrpc='2.0',method='notifications/initialized'),
        dict(jsonrpc='2.0',method='tools/list',id=2,params={})]
    for i,row in enumerate(rows,3):
        manifest.append(dict(jsonrpc='2.0',method='tools/call',id=i,
                    params=dict(name='human_eye_scene_observe',arguments=row['arguments'])))
    tx=b''.join(map(packet,manifest))
    save(dest/'STDIN.bin',tx)
    env=os.environ.copy()
    for k in ('PYTHONPATH','PYTHONHOME','HUMAN_EYE_CONFIG'):
        env.pop(k,None)
    proc=subprocess.run([sys.executable,'-IB','-X','utf8',str(ENTRY),'child',str(runtime),str(dest)],input=tx,
        cwd=dest,env=env,capture_output=True,timeout=90)
    save(dest/'STDOUT.bin',proc.stdout);save(dest/'STDERR.bin',proc.stderr)
    assert proc.returncode==0,proc.stderr.decode(errors='replace')[-720:]
    messages={r['id']:r for r in map(json.loads,proc.stdout.splitlines())}
    assert set(messages)=={r['id'] for r in manifest if 'id' in r}
    init=messages[1]['result']['_meta']['human_eye']
    assert init['source_sha256']==identity and init['production_mode']
    assert any(t['name']=='human_eye_scene_observe' for t in messages[2]['result']['tools'])
    close=read(dest/'CHILD_CLOSE.json')
    assert close['source_host_closed'] and close['formal_Blender']==0 and close['model_calls']==0
    assert Path(close['runtime_mcp_source']['path']).resolve(strict=True).is_relative_to(runtime.resolve(strict=True))
    outcomes={}
    for i,row in enumerate(rows,3):
        result=messages[i]['result']; body=json.loads(result['content'][0]['text']); d=dest/row['label']
        save(d/'TX.bin',packet(next(v for v in manifest if v.get('id')==i)))
        save(d/'RX.bin',proc.stdout.splitlines(keepends=True)[i-1])
        disp=read(d/'DISPATCH.json'); selection=body.get('facts',{}).get('task_focus') or {}
        outcomes[row['label']]=dict(status=body.get('status'),reason=selection.get('reason'),
            focal=(selection.get('focal',{}).get('selected') or {}).get('object_name'),
            reference=(selection.get('reference',{}).get('selected') or {}).get('object_name'),
            host_reads=disp['host_reads'],rasters=disp['actual_rasters'],png_count=sum(v['type']=='image' for v in result['content']),
            stdout_sha256=digest(dest/'STDOUT.bin'))
    save(dest/'PROCESS_CLOSE.json',dict(returncode=proc.returncode,input_eof=True,output_eof=True,child_close_sha256=digest(dest/'CHILD_CLOSE.json'),
                                        runtime_source=identity,statuses=outcomes))
    return outcomes

def main():
    admin=read(ROOT/'review/ADMISSION.json')
    index=HERE/'reserved_tasks/INDEX.json';assert digest(index)==admin['private_index_sha256']
    truth=read(index)
    result={}
    for label,record in truth.items():
        path=index.parent/(label+'.json')
        assert digest(path)==record['file_sha256'];item=read(path)
        args=item['arguments'];assert set(args)=={'query','task_instruction','include_image','response_detail'} and args['query']=={'mode':'active_observation'}
        row=dict(label=label,asset='frozen',arguments=args)
        result[label]=session(HERE/'blind_runs'/label,{'frozen':item['capture']},[row])[label]
        print(label, result[label],flush=True)
    save(HERE/'BLIND_EXECUTION.json',result)

if __name__=='__main__':main()
