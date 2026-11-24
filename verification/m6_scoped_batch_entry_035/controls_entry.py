"""Controlled observer around unchanged production stdio; no host substitution."""
from __future__ import annotations
import functools,json,os,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
def main():
    runtime=Path(sys.argv[1]).resolve();dependencies=Path(sys.argv[sys.argv.index('--dependencies')+1]).resolve()
    proof=Path(sys.argv[sys.argv.index('--proof-dir')+1]).resolve()
    sys.path[:0]=[str(runtime),str(dependencies)]
    from human_eye_plugin import production_server,live_spatial_mcp
    def state(host):
        capture=host._selective_capture
        return dict(alive=host.is_alive,poisoned=host._poisoned,closed=host._closed,
            retained_capture=capture is not None,retained_key=None if capture is None else repr(capture[0]),
            retained_payload_sha256=None if capture is None else capture[1].get('payload_sha256'),
            retained_bytes=0 if capture is None else len(capture[2]),resident_ready=host._resident_ready)
    def event(value):
        proof.mkdir(parents=True,exist_ok=True)
        with (proof/'OBSERVER.jsonl').open('a',encoding='utf8') as out:
            out.write(json.dumps(value,allow_nan=False,ensure_ascii=False)+'\n')
    original=production_server.construct_live_service
    @functools.wraps(original)
    def construct(config):
        service=original(config);host=service.host
        for name in ('capture_source_region_pair','capture_source_region_batch'):
            fn=getattr(host,name,None)
            if fn is None:continue
            def wrapped(*args,_fn=fn,_name=name,**kwargs):
                before=state(host)
                try:return _fn(*args,**kwargs)
                except BaseException as exc:
                    event(dict(kind='capture_exception',method=_name,type=type(exc).__name__,message=str(exc),before=before,after=state(host)))
                    raise
            setattr(host,name,wrapped)
        event(dict(kind='constructed',pid=os.getpid(),host_id=id(host),state=state(host)))
        return service
    production_server.construct_live_service=construct
    handle=live_spatial_mcp.LiveSpatialMCPServer.handle_jsonrpc_message
    @functools.wraps(handle)
    def observed(self,req):
        result=handle(self,req)
        event(dict(kind='handled',id=req.get('id'),method=req.get('method'),state=state(self.service.host),
                   response_present=result is not None))
        return result
    live_spatial_mcp.LiveSpatialMCPServer.handle_jsonrpc_message=observed
    import runtime_entry
    return runtime_entry.main()
if __name__=='__main__':raise SystemExit(main())
