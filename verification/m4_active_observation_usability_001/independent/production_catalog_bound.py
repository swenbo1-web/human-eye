"""Exercise the installed launchers over production stdio with isolated catalogs and no Blender reads."""
from hashlib import sha256
from pathlib import Path
import json
import subprocess
import sys
import tomllib

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PREVIOUS=ROOT.parent/'M4-NEAREST-FOCUS-CONNECTED-OCCLUDER-PATCH-001'
DESKTOP=Path(r'D:/hefe/.human-eye/releases/9.7.2+k049final')
LOCAL=Path(r'D:/hefe/.codex/config.toml')
CANDIDATE_SOURCE='bb9985e89603a263d4976ae6442e9360f7ef762e159ced716db8c02aef7c359c'
def read(p):
    return json.loads(p.read_bytes().decode('utf-8-sig'))
def write(p,value):
    with p.open('x',encoding='utf8',newline='\n') as f:
        json.dump(value,f,ensure_ascii=False,indent=2);f.write('\n')
def rpc(method,identifier=None,params=None):
    r=dict(jsonrpc='2.0',method=method)
    if identifier is not None:r['id']=identifier
    if params is not None:r['params']=params
    return r
def launch(label):
    directory=HERE/'catalog_bound'/label
    directory.mkdir(parents=True,exist_ok=False)
    config_path=directory/'config.json'
    if label=='last_tested_wheel':
        python=Path(r'D:/he_anchor_001/venv/Scripts/python.exe')
        site=PREVIOUS/'install/candidate-site'
        digest=CANDIDATE_SOURCE
        entry='import sys; sys.path.insert(0,sys.argv.pop(1)); from human_eye_plugin.production_server import main; raise SystemExit(main())'
        args=[str(python),'-I','-B','-c',entry,str(site),'--config',str(config_path)]
        identity_basis=str(site)
    else:
        root=DESKTOP
        if label=='project_config':
            service=tomllib.loads(LOCAL.read_text(encoding='utf8'))['mcp_servers']['human_eye_live']
            assert service['enabled'] is True
            a=[service['command']]+service['args']
            assert a[-2]=='--config' and a[3].endswith('target_runtime_entry.py') and a[4]=='serve'
            root=Path(a[3]).parent.parent
            args=a[:-1]+[str(config_path)]
        else:
            b=read(root/'admin/RUNTIME_BINDING.json')
            args=[b['dependency_python'],'-I','-B',str(root/'admin/target_runtime_entry.py'),'serve','--config',str(config_path)]
        binding=read(root/'admin/RUNTIME_BINDING.json')
        digest=binding['identity']['source_sha256']
        identity_basis=str(root/'admin/RUNTIME_BINDING.json')
    write(config_path,dict(schema_version='1.0',enabled=True,project_root=str(site if label=='last_tested_wheel' else Path(binding['site_packages'])),state_file='state.json',audit_file='audit.jsonl',
                           expected_identity={'build_id':'sha256:'+digest}))
    init=dict(protocolVersion='2025-03-26',capabilities={},clientInfo={'name':'active-observation-admission','version':'1'})
    req=[rpc('initialize',1,init),rpc('notifications/initialized'),rpc('tools/list',2),rpc('ping',3)]
    tx=b''.join(json.dumps(v,separators=(',',':')).encode()+b'\n' for v in req)
    (directory/'TX.bin').write_bytes(tx)
    proc=subprocess.run(args,input=tx,capture_output=True,cwd=directory,timeout=60)
    (directory/'RX.bin').write_bytes(proc.stdout);(directory/'stderr.bin').write_bytes(proc.stderr)
    write(directory/'PROCESS.json',dict(args=args,identity_basis=identity_basis,expected_source=digest,exit_code=proc.returncode,
        tx_sha256=sha256(tx).hexdigest(),rx_sha256=sha256(proc.stdout).hexdigest()))
    assert proc.returncode==0,(label,proc.stderr.decode(errors='replace')[:1000])
    replies=[json.loads(v) for v in proc.stdout.splitlines() if v.strip()]
    assert [r['id'] for r in replies]==[1,2,3] and replies[2]['result']=={}
    ident=replies[0]['result']['_meta']['human_eye']
    assert ident['mode']=='live' and ident['build_id']=='sha256:'+digest
    tools=replies[1]['result']['tools']
    obs=next(t for t in tools if t['name']=='human_eye_scene_observe')
    query=obs['inputSchema']['properties']['query']
    props=query['properties'];focus=props.get('focus',{});forms=focus.get('oneOf',[])
    role=next((v['properties']['task_region'] for v in forms if 'task_region' in v.get('properties',{})),{})
    modes=props.get('mode',{}).get('enum',[])
    if label=='last_tested_wheel':
        assert 'active_observation' in modes and role['properties']['relation']['const']=='nearest_surface'
    summary=dict(launcher=args[:3],identity_basis=identity_basis,source_sha256=digest,version=ident.get('distribution_version'),
        tool_names=[v['name'] for v in tools],modes=modes,region_task='region_task' in props,
        focus_forms=[v.get('const') or v.get('required') for v in forms],
        nearest_surface=role.get('properties',{}).get('relation',{}).get('const')=='nearest_surface',
        transcript_sha256=sha256(proc.stdout).hexdigest(),exit_code=proc.returncode,actual_business_requests=0)
    write(directory/'CATALOG.json',summary)
    return summary
if __name__=='__main__':
    result=launch(sys.argv[1])
    print(sys.argv[1],result['source_sha256'][:8],result['modes'],result['focus_forms'],result['nearest_surface'])
