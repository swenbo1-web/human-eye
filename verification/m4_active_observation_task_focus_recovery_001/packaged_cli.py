"""Check the released console entry point and wire contract using the isolated wheel."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
from time import perf_counter_ns

BATCH='M4-ACTIVE-OBSERVATION-TASK-FOCUS-RECOVERY-001'
MODES={'auto','source_triangle_index','normal_world','task_region'}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def put(path,value):
    record=(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)+'\n').encode()
    with path.open('xb') as f:
        f.write(record)
    assert json.loads(path.read_bytes())==value


def probe(root,custody,arm):
    slot=root/'preflight/packaged_cli/verified'/arm
    slot.mkdir(parents=True)
    entry=json.loads(custody.read_bytes())
    site=Path(entry['installation']['path']).resolve(strict=True)
    exe=(site/'bin/human-eye-mcp-server.exe').resolve(strict=True)
    conf=slot/'readonly.json'
    put(conf,{'schema_version':'1.0','enabled':True,'observe_on_prompt':False,
              'project_root':str(site),'state_file':'state.json','audit_file':'audit.jsonl',
              'blender':{'host':'127.0.0.1','port':9,'timeout_s':1}})
    env=os.environ.copy()
    env['PYTHONPATH']=str(site)
    env['PYTHONNOUSERSITE']='1'
    requests=[
        {'jsonrpc':'2.0','id':1,'method':'initialize','params':{'protocolVersion':'2024-11-05','capabilities':{},
                         'clientInfo':{'name':'packaged-observation-cli','version':'1'}}},
        {'jsonrpc':'2.0','id':2,'method':'tools/list','params':{}},
        {'jsonrpc':'2.0','id':3,'method':'tools/call','params':{'name':'human_eye_scene_observe',
                         'arguments':{'query':{'mode':'active_observation','objects':[{'name':'example'}],
                                               'focus':{'normal_world':[0,0,0]}},'include_image':False}}},
        {'jsonrpc':'2.0','id':4,'method':'tools/list','params':{}},
    ]
    tx=b''.join(json.dumps(x,separators=(',',':')).encode()+b'\n' for x in requests)
    (slot/'TX.bin').write_bytes(tx)
    options={'env':env,'cwd':slot,'creationflags':getattr(subprocess,'CREATE_NO_WINDOW',0),'capture_output':True,'timeout':20}
    start=perf_counter_ns()
    result=subprocess.run([str(exe),'--config',str(conf)],input=tx,**options)
    elapsed=perf_counter_ns()-start
    (slot/'RX.bin').write_bytes(result.stdout)
    (slot/'STDERR.bin').write_bytes(result.stderr)
    if result.returncode:
        raise RuntimeError(f'console entry exited {result.returncode}: {result.stderr.decode(errors="replace")}')
    packets=[json.loads(line) for line in result.stdout.splitlines()]
    assert [x['id'] for x in packets]==[1,2,3,4]
    metadata=packets[0]['result']['_meta']['human_eye']
    assert metadata['source_sha256']==entry['source_sha256'] and metadata['source_kind']=='installed_distribution'
    assert metadata['production_mode'] is True
    assert packets[1]['result']==packets[3]['result']
    tools=packets[1]['result']['tools']
    tool,=(x for x in tools if x['name']=='human_eye_scene_observe')
    schema=tool['inputSchema']['properties']['query']['properties']
    focus=schema['focus']
    found={pair.get('const',tuple(pair.get('required',[]))[0] if pair.get('required') else '') for pair in focus['oneOf']}
    assert found==MODES
    assert 'active_observation' in schema['mode']['enum']
    assert 'nearest_surface' in str(focus)
    rejected=packets[2]
    assert 'error' in rejected or rejected['result'].get('isError') is True
    put(slot/'TOOLS.json',packets[1]['result'])
    missing=subprocess.run([str(exe),'--config',str(slot/'MISSING_CONFIG.json')],input=b'',**options)
    (slot/'BAD_CONFIG_STDERR.bin').write_bytes(missing.stderr)
    assert missing.returncode==2 and not missing.stdout
    put(slot/'RESULT.json',{'passed':True,'arm':arm,'model_calls':0,'blender_runs':0,'scene_calls':0,
                            'duration_ns':elapsed,'wheel_sha256':entry['wheel']['sha256'],
                            'source_sha256':metadata['source_sha256'],'console_launcher_sha256':digest(exe),
                            'response_sha256':digest(slot/'RX.bin'),'config_sha256':digest(conf),
                            'public_tools':[x['name'] for x in tools],'focus_schema':sorted(found),
                            'invalid_rejected':True,'missing_config_exit':missing.returncode,
                            'normal_close_exit':result.returncode})
    print(json.dumps({'arm':arm,'source':metadata['source_sha256'],'report_sha256':digest(slot/'RESULT.json')}))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=lambda s:Path(s).resolve(strict=True))
    p.add_argument('custody',type=lambda s:Path(s).resolve(strict=True))
    p.add_argument('arm',choices=('A','B'))
    a=p.parse_args()
    assert a.root.name==BATCH
    probe(a.root,a.custody,a.arm)

