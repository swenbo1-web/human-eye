"""Launch the exact product stdio path from one owned runtime tree."""
from pathlib import Path
import argparse
import importlib.metadata
import json
import os
import sys
import time


def append(path,row):
    with path.open("ab") as stream:
        stream.write(json.dumps(row,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode("utf8")+b"\n")


def run():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime",type=Path)
    parser.add_argument("config",type=Path)
    parser.add_argument("--dependencies",type=Path,required=True)
    parser.add_argument("--kernel-trace",type=Path)
    parser.add_argument("--replay-captures",type=Path)
    opt=parser.parse_args()
    runtime=opt.runtime.resolve(strict=True)
    sys.path[:0]=[str(runtime),str(Path(__file__).resolve().parent),str(opt.dependencies.resolve(strict=True))]
    from human_eye_plugin import production_server, live_spatial_mcp
    from human_eye_plugin.runtime_identity import runtime_identity
    if not Path(production_server.__file__).resolve().is_relative_to(runtime):
        raise ValueError("stdio launcher resolved outside isolated runtime")
    startup=opt.config.with_name("LOADED.json")
    startup.write_text(json.dumps(dict(pid=os.getpid(),repository=str(runtime),
        binding=runtime_identity(mode="live"),python=sys.executable,version=sys.version,
        dependencies={name:importlib.metadata.version(name) for name in ("numpy","Pillow")}),
        ensure_ascii=False,allow_nan=False),encoding="utf8")
    if opt.kernel_trace is not None:
        from human_eye_plugin._qualification_trace import kernel_trace
        original=live_spatial_mcp.LiveSpatialMCPServer.handle_jsonrpc_message
        def trace(self,request):
            if request.get("method")!="tools/call":
                return original(self,request)
            started=time.perf_counter_ns()
            with kernel_trace() as rows:
                response=original(self,request)
            append(opt.kernel_trace,dict(id=request.get("id"),elapsed_before_wire_ns=time.perf_counter_ns()-started,rows=rows))
            return response
        live_spatial_mcp.LiveSpatialMCPServer.handle_jsonrpc_message=trace
    if opt.replay_captures is not None:
        from replay import install
        install(production_server,opt.replay_captures)
    return production_server.main(["--config",str(opt.config),"--region-task-evidence"])


if __name__=="__main__":
    raise SystemExit(run())
