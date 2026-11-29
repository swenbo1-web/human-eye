"""Install the candidate into an independent normal venv, then exercise the installed .exe on two recorded native replies."""
import ast,base64,hashlib,importlib.metadata as metadata,json,os,shutil,socket,subprocess,sys,threading
from pathlib import Path
from tempfile import gettempdir

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
DST=HERE/'clean_console';REC=ROOT/'slots/B'
def packet(v):return json.dumps(v,separators=(',',':'),ensure_ascii=True).encode()
def read(p):return json.loads(p.read_bytes())
def sha(b):return hashlib.sha256(b).hexdigest()
def main():
    DST.mkdir(exist_ok=False)
    env=dict(os.environ)
    for k in ['PYTHONPATH','PYTHONHOME','PYTHONSTARTUP','HUMAN_EYE_CONFIG','VIRTUAL_ENV']:env.pop(k,None)
    env['PYTHONNOUSERSITE']='1';env['PIP_DISABLE_PIP_VERSION_CHECK']='1';env['PIP_NO_INDEX']='1'
    def command(label,args):
        p=subprocess.run(args,cwd=DST,capture_output=True,env=env,timeout=100)
        (DST/(label+'.stdout')).write_bytes(p.stdout);(DST/(label+'.stderr')).write_bytes(p.stderr)
        assert p.returncode==0,(label,p.stderr.decode(errors='replace')[:700])
        return p.stdout.decode().strip()
    venv=DST/'venv';embedded=Path(r'D:/he_anchor_001/venv')
    command('create',[str(embedded/'Scripts/python.exe'),'-I','-m','venv',str(venv)])
    python=str(venv/'Scripts/python.exe');site=venv/'Lib/site-packages'
    assert 'include-system-site-packages = false' in (venv/'pyvenv.cfg').read_text().lower()
    before=command('isolation',[python,'-I','-c',"import importlib.util as u;print([u.find_spec(n) is None for n in ['human_eye_plugin','numpy','PIL']])"])
    assert before=='[True, True, True]'
    deps={}
    # Populate only the two declared prerequisites from the host's known installation.
    # Verify each package file against its distribution RECORD before copying it to the isolated environment.
    for d in metadata.distributions(path=[str(embedded/'Lib/site-packages')]):
        name=d.metadata['Name'].lower()
        if name not in ('numpy','pillow'):continue
        checked=0
        for rel in d.files:
            if rel.parts[0]=='..' or '__pycache__' in rel.parts or rel.suffix=='.pyc':continue
            source=Path(d.locate_file(rel));output=site/Path(rel)
            assert output.resolve().is_relative_to(site) and source.resolve().is_relative_to(embedded/'Lib/site-packages')
            b=source.read_bytes()
            if rel.hash:
                assert rel.hash.mode=='sha256' and base64.urlsafe_b64encode(hashlib.sha256(b).digest()).decode().rstrip('=')==rel.hash.value
                checked+=1
            else:assert rel.name=='RECORD'
            output.parent.mkdir(parents=True,exist_ok=True);output.write_bytes(b)
        deps[name]={'version':d.version,'record_hashes':checked}
    assert set(deps)=={'numpy','pillow'}
    wheel,=(ROOT/'install').glob('*.whl')
    assert sha(wheel.read_bytes())=='a84d8db15d3cced40e5e791b7c07c644d7ac8874a85ecf98b3fd5f67b585c7df'
    command('install',[python,'-I','-m','pip','install','--no-index',str(wheel)])
    command('pip_check',[python,'-I','-m','pip','check'])
    exe=venv/'Scripts/human-eye-mcp-server.exe'
    assert exe.is_file()
    wire=DST/'wire';wire.mkdir()
    with socket.socket() as listen:
        listen.bind(('127.0.0.1',0));listen.listen(2);listen.settimeout(20)
        port=listen.getsockname()[1]
        config=DST/'connector.json'
        config.write_bytes(packet(dict(schema_version='1.0',enabled=True,observe_on_prompt=False,project_root=str(site),state_file='state.json',audit_file='audit.jsonl',blender=dict(host='127.0.0.1',port=port,timeout_s=4))))
        seen=[];errors=[]
        def serve():
            try:
                for i,expected in [(2,'capture_directory'),(1,'capture')]:
                    with listen.accept()[0] as conn:
                        conn.settimeout(10);raw=bytearray()
                        while len(raw)<200000:
                            chunk=conn.recv(65536)
                            if not chunk:break
                            raw.extend(chunk)
                            try:tx=json.loads(raw);break
                            except json.JSONDecodeError:pass
                        assert tx['type']=='execute_code'
                        assignment,=[s.value for s in ast.parse(tx['params']['code']).body if isinstance(s,ast.Assign) and len(s.targets)==1 and isinstance(s.targets[0],ast.Name) and s.targets[0].id=='_request']
                        req=json.loads(ast.literal_eval(assignment.args[0]))
                        assert req['command']==expected
                        original=read(REC/'host_wire'/f'{i:03d}'/'RX.bin')
                        message=original['result']['result'];prefix='HUMAN_EYE_BLENDER_MCP:'
                        frame=json.loads(message[len(prefix):]);frame['id']=req['id']
                        original['result']['result']=prefix+packet(frame).decode()+'\n'
                        out=packet(original);(wire/(f'host_{i}_TX.bin')).write_bytes(raw);(wire/(f'host_{i}_RX.bin')).write_bytes(out)
                        conn.sendall(out);seen.append(expected)
            except Exception as error:errors.append(repr(error))
        thread=threading.Thread(target=serve,daemon=True);thread.start()
        child=subprocess.Popen([str(exe),'--config',str(config)],cwd=DST,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        def rpc(i,name,params):
            tx=packet(dict(jsonrpc='2.0',id=i,method=name,params=params))+b'\n';child.stdin.write(tx);child.stdin.flush()
            rx=child.stdout.readline();(wire/(f'{i}_TX.bin')).write_bytes(tx);(wire/(f'{i}_RX.bin')).write_bytes(rx)
            v=json.loads(rx);assert v['id']==i and 'error' not in v and not v['result'].get('isError'),v
            return v['result']
        def observe(i,query,image):
            res=rpc(i,'tools/call',dict(name='human_eye_scene_observe',arguments=dict(query=query,include_image=image,response_detail='full')))
            body=json.loads(res['content'][0]['text']);return body,res['content'][1:]
        try:
            init=rpc(1,'initialize',dict(protocolVersion='2025-03-26',capabilities={},clientInfo=dict(name='clean-console',version='1')))['_meta']['human_eye']
            assert init['source_sha256']=='f75fa11a0639060920aee74b46daf77107bb966c0b3f8ecf4cb4cee671f8770e' and init['production_mode']
            child.stdin.write(packet(dict(jsonrpc='2.0',method='notifications/initialized'))+b'\n');child.stdin.flush()
            catalog=rpc(2,'tools/list',{});obs,=[tool for tool in catalog['tools'] if tool['name']=='human_eye_scene_observe']
            assert 'nearest_surface' in str(obs['inputSchema'])
            directory,imgs=observe(3,{'mode':'directory'},False)
            def spans(o):return tuple(b-a for a,b in zip(o['bbox_min'],o['bbox_max'],strict=True))
            assert not imgs and len(directory['objects'])==21
            target,=[o for o in directory['objects'] if spans(o)==(2.,2.,0.)]
            walls=[o for o in directory['objects'] if spans(o)==(1.,11.,6.) and o['bbox_max'][0]<target['bbox_min'][0]]
            reference=min(walls,key=lambda v:target['bbox_min'][0]-v['bbox_max'][0])
            query=dict(mode='active_observation',objects=[{'id':target['object_id']}],focus={'task_region':{'reference':{'id':reference['object_id']},'relation':'nearest_surface'}})
            body,imgs=observe(4,query,True);f=body['facts']['focus'];s=f['sample'];fr,=body['frames'];png,=imgs
            assert f['object']['host_id']==target['object_id'] and f['reference']['host_id']==reference['object_id'] and body['status']=='complete' and body['work']['raster_completed']==1
            image=base64.b64decode(png['data'],validate=True);assert s['selected_surface_pixels']==16216 and f['complete_surface_visibility']=='unknown'
            real=json.loads(read(REC/'wire/005/RX.bin')['result']['content'][0]['text'])
            assert s['sampled_pixel']==real['facts']['focus']['sample']['sampled_pixel'] and sha(image)==fr['image_sha256']==real['frames'][0]['image_sha256']
        finally:
            child.stdin.close();child.wait(timeout=20)
            (DST/'stderr.bin').write_bytes(child.stderr.read())
        thread.join(5)
        assert not thread.is_alive() and not errors and seen==['capture_directory','capture'] and child.returncode==0
    path=Path(fr['image_path']).resolve(strict=True);assert path.is_relative_to(DST) and path.read_bytes()==image
    out=dict(cold_new_venv=True,import_path_injection=False,dependencies_from_verified_local_install=deps,wheel=wheel.name,
             wheel_sha256=sha(wheel.read_bytes()),source=init['source_sha256'],entry=str(exe),entry_sha256=sha(exe.read_bytes()),
             file=str(path),png_sha256=sha(image),pixels=s['selected_surface_pixels'],pixel=s['sampled_pixel'],scene_source='two recorded native Blender replies, request IDs rebound',native_commands=seen,public_calls=2,rasters=1,new_Blender=0,model_calls=0,exit=child.returncode)
    (HERE/'CLEAN_CONSOLE.json').write_bytes(json.dumps(out,ensure_ascii=False,indent=2).encode())
    print(out['source'][:12],out['pixels'],out['exit'],out['dependencies_from_verified_local_install'],flush=True)
if __name__=='__main__':main()
