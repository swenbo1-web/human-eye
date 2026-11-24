"""Separate fixed-2mm original027 BASE/REPEAT/EDIT ordinary stdio control."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import sys
import time

HERE=Path(__file__).resolve().parent
OLD=HERE.parent/"m6_bounded_surface_scan_027"

def save(path,value):
    with Path(path).open("x",encoding="utf8",newline="\n")as f:json.dump(value,f,indent=2,ensure_ascii=False,allow_nan=False);f.write("\n")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("runtime","config","archive","dependencies"):p.add_argument(n,type=Path)
    p.add_argument("manifest_sha256");p.add_argument("arm");a=p.parse_args()
    runtime=a.runtime.resolve(strict=True);sys.path[:0]=[str(runtime),str(a.dependencies.resolve(strict=True))]
    from human_eye_plugin import production_server
    from human_eye_plugin.runtime_identity import runtime_identity
    assert Path(production_server.__file__).resolve().is_relative_to(runtime)
    spec=importlib.util.spec_from_file_location("_edit033_frozen027_transport",OLD/"inputs.py")
    legacy=importlib.util.module_from_spec(spec);spec.loader.exec_module(legacy)
    save(a.config.with_name("LOADED.json"),dict(pid=os.getpid(),runtime=str(runtime),arm=a.arm,identity=runtime_identity(mode="live"),
        origin="original027_wire_replay_fixed2mm_edit_control",new_Blender=False))
    original=production_server.construct_live_service;state={}
    def construct(config):
        service=original(config);begin=time.perf_counter_ns()
        state["transport"]=legacy.install(service.host,a.archive,sequence=("BASE","REPEAT","EDIT"),manifest_sha256=a.manifest_sha256)
        state["install_wall_ns"]=time.perf_counter_ns()-begin;return service
    production_server.construct_live_service=construct
    try:return production_server.main(["--config",str(a.config)])
    finally:
        transport=state.pop("transport",None)
        if transport is not None:
            state["restore"]=transport.restore();state["records"]=transport.records;state["installation"]=transport.installation
        save(a.config.with_name("REPLAY.json"),state)

if __name__=="__main__":raise SystemExit(main())
