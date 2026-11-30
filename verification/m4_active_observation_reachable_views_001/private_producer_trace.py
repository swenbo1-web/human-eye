"""Passive private return capture for the ordinary installed production entry."""
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns
import runpy
import sys


def start(site, owned):
    # Only installed producer returns and their public RPC boundary are
    # observed. The profiler neither replaces functions nor edits result data.
    site=site.resolve(strict=True)
    owned=owned.resolve(strict=True)
    paths={name:str(site/'human_eye_plugin'/filename) for name,filename in (
        ('handle_jsonrpc_message','live_spatial_mcp.py'),
        ('_observe_active_observation','live_service.py'),
        ('_observe_source_region','live_service.py'),
        ('_observe_directory','live_service.py'))}
    keys={str(Path(v).resolve()).casefold() for v in paths.values()}
    from os.path import normcase
    normalized={k:normcase(v) for k,v in paths.items()}
    hashes={p:sha256(Path(p).read_bytes()).hexdigest() for p in paths.values()}
    targets=set(paths)
    current=None
    current_args=None
    current_started=None
    observations=[]
    failures=[]
    def profiler(frame,event,value):
        nonlocal current,current_args,current_started
        if event not in ('call','return'):
            return
        code=frame.f_code
        name=code.co_name
        if name not in targets or normcase(code.co_filename)!=normalized[name]:
            return
        if name=='handle_jsonrpc_message' and 'self' in frame.f_locals:
            if event=='call':
                req=frame.f_locals.get('req')
                if type(req) is dict and req.get('method')=='tools/call':
                    current=req['id']
                    current_args=sha256(json.dumps(req['params']['arguments'],sort_keys=True,separators=(',',':'),
                                              ensure_ascii=False,allow_nan=False).encode()).hexdigest()
                    current_started=perf_counter_ns()
            else:
                current=current_args=current_started=None
            return
        if event!='return' or current is None or not isinstance(value,dict):
            return
        before=perf_counter_ns()
        try:
            folder=owned/f'{current:03d}'
            folder.mkdir(exist_ok=True)
            seq=sum(1 for x in observations if x['request_id']==current)+1
            dst=folder/f'PRODUCER_{seq}.json'
            with dst.open('x',encoding='utf-8',newline='\n') as f:
                json.dump(value,f,ensure_ascii=False,allow_nan=False,separators=(',',':'))
                f.write('\n')
            observations.append({'request_id':current,'canonical_arguments_sha256':current_args,
                'source':paths[name],'source_sha256':hashes[paths[name]],'qualname':code.co_qualname,
                'source_line':code.co_firstlineno,'private_file':str(dst),'private_sha256':sha256(dst.read_bytes()).hexdigest(),
                'rpc_started_ns':current_started,'started_ns':before,'closed_ns':perf_counter_ns()})
        except OSError as e:
            failures.append({'request_id':current,'type':type(e).__name__,'message':str(e)})
    sys.path.insert(0,str(site))
    sys.argv=[sys.argv[0],*sys.argv[3:]]
    sys.setprofile(profiler)
    try:
        runpy.run_module('human_eye_plugin.production_server',run_name='__main__')
    finally:
        sys.setprofile(None)
        receipt=owned/'PROFILE_CLOSE.json'
        with receipt.open('x',encoding='utf-8') as f:
            result={'events':observations,'failures':failures,'phase':'passive_sys_setprofile_installed_producer_returns',
                    'elapsed_writes_ns':sum(row['closed_ns']-row['started_ns'] for row in observations)}
            json.dump(result,f,ensure_ascii=False,indent=2)
            f.write('\n')


if __name__=='__main__':
    start(Path(sys.argv[1]),Path(sys.argv[2]))

