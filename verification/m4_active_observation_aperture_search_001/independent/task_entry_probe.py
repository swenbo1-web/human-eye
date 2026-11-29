"""Run the ordinary installed Windows console on recorded full rail geometry.
Each published request starts a new state and cold connection. Only the archived read-only capture
commands can receive native responses; any additional native command is recorded as inconclusive.
"""
from base64 import b64decode
from hashlib import sha256
from pathlib import Path
import ast
import json
import os
import socket
import subprocess
import threading

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RAIL = ROOT/'slots/B'
DST = HERE/'task_entry'
PRODUCT = HERE/'clean_console/venv/Scripts/human-eye-mcp-server.exe'
GOAL = '请测量世界坐标中边长为2米的水平正方形板和它负X侧最近的一根外包尺寸为1×11×6米的导轨之间的距离。'
def read(p):return json.loads(p.read_bytes())
def packet(v):return json.dumps(v,ensure_ascii=True,allow_nan=False,separators=(',',':')).encode('ascii')
def digest(raw):return sha256(raw).hexdigest()
def save(p,v):
    with p.open('xb') as f:f.write(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False).encode('utf8')+b'\n')
def iter_dict(value):
    if isinstance(value,dict):
        yield value
        for v in value.values():yield from iter_dict(v)
    elif isinstance(value,list):
        for v in value:yield from iter_dict(v)

def case(name,args):
    local=DST/name
    if (local/'RX.bin').is_file():
        original=(local/'TX.bin').read_bytes()
        tx=json.loads(original.splitlines()[-1]);assert tx['params']['arguments']==args
        used=[]
        for f in sorted(local.glob('host_*_TX.bin')):
            msg=read(f);assignment,=[n.value for n in ast.parse(msg['params']['code']).body if isinstance(n,ast.Assign) and getattr(n.targets[0],'id',None)=='_request']
            used.append(json.loads(ast.literal_eval(assignment.args[0]))['command'])
            assert f.with_name(f.name.replace('_TX.bin','_RX.bin')).is_file()
        assert name in ('geometry_text','named_text') and used==['capture']
        return decode(local,args,original,used,[],0)
    local.mkdir(parents=True,exist_ok=False)
    used=[];fault=[];stop=threading.Event()
    env=dict(os.environ)
    for k in ('PYTHONPATH','PYTHONHOME','PYTHONSTARTUP','HUMAN_EYE_CONFIG','VIRTUAL_ENV'):env.pop(k,None)
    env['PYTHONNOUSERSITE']='1'
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));sock.listen(4);sock.settimeout(.2)
        cfg=dict(read(RAIL/'ordinary/config.json'))
        cfg.update(project_root=str(HERE/'clean_console/venv/Lib/site-packages'),state_file='state.json',audit_file='audit.jsonl')
        cfg['blender']=dict(host='127.0.0.1',port=sock.getsockname()[1],timeout_s=5)
        assert not cfg.get('focal_name') and not cfg.get('reference_name')
        save(local/'CONFIG.json',cfg)
        def host():
            while not stop.is_set():
                try:conn,_=sock.accept()
                except socket.timeout:continue
                try:
                    with conn:
                        conn.settimeout(5);raw=bytearray()
                        while len(raw)<600000:
                            b=conn.recv(65536)
                            if not b:break
                            raw.extend(b)
                            try:msg=json.loads(raw);break
                            except json.JSONDecodeError:continue
                        assert msg['type']=='execute_code'
                        assignments=[s.value for s in ast.parse(msg['params']['code']).body if isinstance(s,ast.Assign) and len(s.targets)==1 and getattr(s.targets[0],'id',None)=='_request']
                        req=json.loads(ast.literal_eval(assignments[0].args[0]));op=req['command']
                        used.append(op);seq=len(used);(local/f'host_{seq}_TX.bin').write_bytes(raw)
                        source={'capture':1,'capture_directory':2}
                        if op not in source:raise ValueError('no original native response for '+op)
                        original=read(RAIL/'host_wire'/f'{source[op]:03}'/'RX.bin')
                        prefix='HUMAN_EYE_BLENDER_MCP:';body=original['result']['result'];assert body.startswith(prefix)
                        reply=json.loads(body[len(prefix):]);reply['id']=req['id']
                        original['result']['result']=prefix+packet(reply).decode()+'\n'
                        rx=packet(original);(local/f'host_{seq}_RX.bin').write_bytes(rx);conn.sendall(rx)
                except Exception as error:fault.append(repr(error))
        server=threading.Thread(target=host,daemon=True);server.start()
        tx=[dict(jsonrpc='2.0',id=1,method='initialize',params=dict(protocolVersion='2025-03-26',capabilities={},clientInfo=dict(name='current-rail-goal-check',version='1'))),
            dict(jsonrpc='2.0',method='notifications/initialized'),dict(jsonrpc='2.0',id=2,method='tools/list',params={}),
            dict(jsonrpc='2.0',id=3,method='tools/call',params=dict(name='human_eye_scene_observe',arguments=args))]
        original=b''.join(packet(v)+b'\n' for v in tx);(local/'TX.bin').write_bytes(original)
        try:
            p=subprocess.run([str(PRODUCT),'--config',str(local/'CONFIG.json')],cwd=local,env=env,input=original,capture_output=True,timeout=60)
        finally:
            stop.set();server.join(6)
        assert not server.is_alive()
    (local/'RX.bin').write_bytes(p.stdout);(local/'stderr.bin').write_bytes(p.stderr)
    assert p.returncode==0
    save(local/'CLOSE.json',dict(exit=p.returncode,commands=used,unavailable=fault))
    return decode(local,args,original,used,fault,p.returncode)

def decode(local,args,original,used,fault,returncode):
    stdout=(local/'RX.bin').read_bytes()
    rs={v.get('id'):v for v in map(json.loads,stdout.splitlines())}
    assert rs[1]['result']['_meta']['human_eye']['source_sha256']=='f75fa11a0639060920aee74b46daf77107bb966c0b3f8ecf4cb4cee671f8770e'
    decl,=[r for r in rs[2]['result']['tools'] if r['name']=='human_eye_scene_observe']
    assert 'task_instruction' in decl['inputSchema']['properties']
    result=rs[3]['result'];body=json.loads(result['content'][0]['text'])
    images=[b64decode(i['data'],validate=True) for i in result['content'] if i['type']=='image']
    focus=(body.get('facts') or {}).get('focus') or {}
    binding=[dict(status=v['status'],focal=v.get('focal_id'),reference=v.get('reference_id'),reason=v['reason_codes']) for v in iter_dict(body) if str(v.get('policy_revision','')).startswith('prompt-pair-') and 'status' in v and 'reason_codes' in v]
    # Legacy responses can also encode the measurement facts in a JSON text field.
    for node in list(iter_dict(body)):
        for key in ('context_text',):
            if isinstance(node.get(key),str):
                try:context=json.loads(node[key])
                except ValueError:continue
                binding.extend(dict(status=v['status'],focal=v.get('focal_id'),reference=v.get('reference_id'),reason=v['reason_codes']) for v in iter_dict(context) if str(v.get('policy_revision','')).startswith('prompt-pair-') and 'status' in v and 'reason_codes' in v)
    unique={packet(v):v for v in binding}
    return dict(status=body.get('status'),result_kind=body.get('result_kind'),error=body.get('error'),mcp_is_error=result.get('isError',False),
                pair_binding=list(unique.values()), focus_objects=[(focus.get(k) or {}).get('object_name') for k in ('object','reference')],
                target_source_pixels=(focus.get('sample') or {}).get('primary_surface_pixels'),anchor=(focus.get('sample') or {}).get('sampled_pixel'),
                image_blocks=len(images), image_sha256=[digest(b) for b in images], emitted_focus=bool(focus),text_bytes=len(result['content'][0]['text'].encode('utf8')),
                submitted=args,host_commands=used,host_unavailable=fault,exit=returncode,rx_sha256=digest(stdout),tx_sha256=digest(original),body_keys=list(body))

def run():
    explicit=read(RAIL/'wire/005/TX.bin')['params']['arguments']
    cases=dict(geometry_text=dict(task_instruction=GOAL,include_image=False),
            named_text=dict(task_instruction='请测量“M21”和“M13”之间的距离。',include_image=False),
            geometry_image=dict(task_instruction=GOAL,include_image=True),
            active_geometry_task=dict(task_instruction=GOAL,query=dict(mode='active_observation'),include_image=True),
            explicit_active=explicit)
    out={n:case(n,v) for n,v in cases.items()}
    save(HERE/'TASK_ENTRY.json',dict(scope='fresh production stdio with closed observed native capture replay',new_Blender=0,model_calls=0,results=out))
    print([(k,v['status'],v['error'],v['pair_binding'],v['focus_objects'],v['target_source_pixels'],v['image_blocks'],v['host_commands'],v['host_unavailable']) for k,v in out.items()])
if __name__=='__main__':run()
