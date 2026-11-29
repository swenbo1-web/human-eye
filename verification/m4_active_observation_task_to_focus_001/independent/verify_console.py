"""Use a normal isolated console installation and replay one archived native rail response."""
from base64 import urlsafe_b64encode,b64decode
from hashlib import sha256
from importlib import metadata
from pathlib import Path
import ast
import json
import os
import socket
import subprocess
import sys
import threading

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE))
from run_task_only import read,save,packet,digest,SOURCE
def native_request(raw):
    obj=json.loads(raw);assert obj['type']=='execute_code' and set(obj['params'])=={'code'}
    match,=[s.value for s in ast.parse(obj['params']['code']).body if isinstance(s,ast.Assign) and getattr(s.targets[0],'id',None)=='_request']
    return json.loads(ast.literal_eval(match.args[0]))
def main():
    d=HERE/'clean_console';d.mkdir(exist_ok=False)
    env=dict(os.environ)
    for k in ('PYTHONPATH','PYTHONHOME','PYTHONSTARTUP','VIRTUAL_ENV','HUMAN_EYE_CONFIG'):env.pop(k,None)
    env.update(PYTHONNOUSERSITE='1',PIP_NO_INDEX='1',PIP_DISABLE_PIP_VERSION_CHECK='1')
    def command(label,args):
        p=subprocess.run([str(x) for x in args],cwd=d,capture_output=True,env=env,timeout=120)
        save(d/(label+'.stdout'),p.stdout);save(d/(label+'.stderr'),p.stderr)
        assert p.returncode==0,(label,p.stderr.decode(errors='replace')[-500:])
        return p.stdout.decode().strip()
    original=Path('D:/he_anchor_001/venv');venv=d/'venv';site=venv/'Lib/site-packages'
    command('create',[original/'Scripts/python.exe','-I','-m','venv',venv])
    assert 'include-system-site-packages = false' in (venv/'pyvenv.cfg').read_text().lower()
    py=venv/'Scripts/python.exe'
    assert command('isolate',[py,'-I','-c',"import importlib.util as u;print(all(u.find_spec(n) is None for n in ['human_eye_plugin','numpy','PIL']))"])=='True'
    dependencies={}
    for dist in metadata.distributions(path=[str(original/'Lib/site-packages')]):
        name=dist.metadata['Name'].lower()
        if name not in ('pillow','numpy'):continue
        count=0
        for rel in dist.files:
            if rel.parts[0]=='..' or '__pycache__' in rel.parts or rel.suffix=='.pyc':continue
            src=Path(dist.locate_file(rel));out=site/rel;data=src.read_bytes()
            assert src.resolve().is_relative_to(original/'Lib/site-packages') and out.resolve().is_relative_to(site)
            if rel.hash:
                assert rel.hash.mode=='sha256' and urlsafe_b64encode(sha256(data).digest()).decode().rstrip('=')==rel.hash.value
                count+=1
            else:assert rel.name=='RECORD'
            out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(data)
        dependencies[name]=dict(version=dist.version,files_verified=count)
    assert set(dependencies)=={'numpy','pillow'}
    wheel,=(ROOT/'install').glob('*.whl'); assert digest(wheel)=='2f708c060edae154194136047fffd874a543f8aded92898f5027f0b10b3a5fa9'
    command('install',[py,'-IB','-m','pip','install','--no-index',wheel]);command('pip_check',[py,'-IB','-m','pip','check'])
    console=venv/'Scripts/human-eye-mcp-server.exe'
    assert console.is_file()
    frozen=ROOT/'slots/rail_B/host_wire/001';record=native_request((frozen/'TX.bin').read_bytes());assert record['command']=='capture' and record['params']=={}
    errors=[];calls=[]
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0));listener.listen(2);listener.settimeout(.2)
        done=threading.Event()
        def serve():
            while not done.is_set():
                try:
                    conn,_=listener.accept()
                except socket.timeout:continue
                try:
                    with conn:
                        conn.settimeout(8);raw=bytearray()
                        while len(raw)<350000:
                            block=conn.recv(65536)
                            if not block:break
                            raw.extend(block)
                            try:json.loads(raw);break
                            except json.JSONDecodeError:pass
                        req=native_request(raw)
                        assert set(req)==set(record) and req['command']==record['command'] and req['params']==record['params']
                        calls.append(req['command']);save(d/f'HOST_{len(calls)}_TX.bin',bytes(raw))
                        frame=read(frozen/'RX.bin');tag='HUMAN_EYE_BLENDER_MCP:'
                        body=json.loads(frame['result']['result'].removeprefix(tag));assert body['id']==record['id']
                        body['id']=req['id'];frame['result']['result']=tag+json.dumps(body,separators=(',',':'))+'\n'
                        response=packet(frame);save(d/f'HOST_{len(calls)}_RX.bin',response);conn.sendall(response)
                except Exception as e:errors.append(repr(e))
        thread=threading.Thread(target=serve,daemon=True);thread.start()
        save(d/'config.json',dict(schema_version='1.0',enabled=True,project_root=str(site),state_file='state.json',audit_file='audit.jsonl',blender=dict(host='127.0.0.1',port=listener.getsockname()[1],timeout_s=8)))
        canonical=read(ROOT/'review/TASK_MATRIX.json')['cases']['rail_panel']['arguments']
        changed=read(HERE/'reserved_tasks/role01.json')['arguments']
        calls_in=[dict(jsonrpc='2.0',id=1,method='initialize',params=dict(protocolVersion='2025-03-26',capabilities={},clientInfo=dict(name='independent-clean-console',version='1'))),
            dict(jsonrpc='2.0',method='notifications/initialized'),dict(jsonrpc='2.0',id=2,method='tools/list',params={})]
        for i,args in enumerate((changed,canonical),3):
            calls_in.append(dict(jsonrpc='2.0',id=i,method='tools/call',params=dict(name='human_eye_scene_observe',arguments=args)))
        raw=b''.join(map(packet,calls_in));save(d/'TX.bin',raw)
        try:p=subprocess.run([str(console),'--config',str(d/'config.json')],cwd=d,env=env,input=raw,capture_output=True,timeout=90)
        finally:done.set();thread.join(10)
    save(d/'RX.bin',p.stdout);save(d/'STDERR.bin',p.stderr)
    assert not thread.is_alive() and calls==['capture'] and not errors and p.returncode==0
    r={m['id']:m['result'] for m in map(json.loads,p.stdout.splitlines())}
    assert r[1]['_meta']['human_eye']['source_sha256']==SOURCE and r[1]['_meta']['human_eye']['production_mode']
    assert 'task_instruction' in str(next(t for t in r[2]['tools'] if t['name']=='human_eye_scene_observe')['inputSchema'])
    miss=json.loads(r[3]['content'][0]['text']);assert miss['facts']['task_focus']['reason']=='unsupported_instruction' and len(r[3]['content'])==1
    body=json.loads(r[4]['content'][0]['text']);f=body['facts']['focus'];ts=body['facts']['task_focus']
    assert ts['focal']['selected']['object_name']=='M21' and ts['reference']['selected']['object_name']=='M13'
    assert f['nearest_surface']['distance_m']==.5 and f['sample']['primary_surface_pixels']==16216
    fr,=body['frames'];path=Path(fr['image_path']).resolve(strict=True)
    assert path.is_relative_to(d) and path.read_bytes()==b64decode(r[4]['content'][1]['data'],validate=True)
    assert digest(path)==read(HERE/'NATIVE_REVIEW.json')['arms']['rail_B']['results']['rail_panel']['png']
    save(HERE/'CLEAN_CONSOLE.json',dict(stdout=digest(d/'RX.bin'),stdin=digest(d/'TX.bin'),native_calls=calls,public_task_attempts=2,
        source_sha256=SOURCE,installed_wheel=digest(wheel),dependencies=dependencies,standard_entry=console.name,exit_code=p.returncode,
        first_task=miss['facts']['task_focus']['reason'],second_task=[ts['focal']['selected']['object_name'],ts['reference']['selected']['object_name']],
        second_source_pixels=16216,second_png=digest(path),second_path=path.as_posix(),real_Blender=0,model=0))
    print('normal console','unsupported then recovered',calls,'16216 px',digest(path))
if __name__=='__main__':main()
