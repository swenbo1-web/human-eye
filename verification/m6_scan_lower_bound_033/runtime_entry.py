"""033 normal production stdio, replacing only archived acquisition transport."""
import argparse
import importlib.metadata
import json
import os
from pathlib import Path
import sys
import time

HERE=Path(__file__).resolve().parent

def save(path,value):
    with Path(path).open("x",encoding="utf8",newline="\n") as f:
        json.dump(value,f,ensure_ascii=False,allow_nan=False,indent=2);f.write("\n")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("runtime","config","archive","dependencies"):p.add_argument(name,type=Path)
    p.add_argument("manifest_sha256");p.add_argument("scene");p.add_argument("arm");p.add_argument("--proofs",action="store_true")
    a=p.parse_args();runtime=a.runtime.resolve(strict=True)
    sys.path[:0]=[str(runtime),str(HERE),str(a.dependencies.resolve(strict=True))]
    from human_eye_plugin import production_server
    from human_eye_plugin.runtime_identity import runtime_identity
    import inputs
    assert Path(production_server.__file__).resolve().is_relative_to(runtime)
    identity=runtime_identity(mode="live")
    profiler=None
    if a.proofs:
        import proof_profile
        profiler=proof_profile.attach()
    save(a.config.with_name("LOADED.json"),dict(pid=os.getpid(),runtime=str(runtime),identity=identity,arm=a.arm,
        python=sys.executable,version=sys.version,dependencies={n:importlib.metadata.version(n)for n in ("numpy","Pillow")},
        origin="archived_snapshot_transport_replay",new_Blender=False,scientific_cache_dump=a.proofs))
    original=production_server.construct_live_service;installed={}
    def construct(config):
        service=original(config);begin=time.perf_counter_ns()
        installed["transport"]=inputs.install(service.host,a.archive,a.scene,a.manifest_sha256)
        installed["service"]=service;installed["install_wall_ns"]=time.perf_counter_ns()-begin
        return service
    production_server.construct_live_service=construct
    try:return production_server.main(["--config",str(a.config)])
    finally:
        service=installed.pop("service",None);transport=installed.pop("transport",None)
        if transport:
            installed["records"]=transport.records;installed["installation"]=transport.installation;transport.restore()
        cache=getattr(service,"_perception_cache",None)
        if cache is not None:
            installed["cache_stats"]=cache.stats()
            if a.proofs:
                save(a.config.with_name("CACHE_PROOFS.json"),dict(kind="post_sequence_read_only_cache_dump_not_primary_timing",
                    measurements={key:json.loads(value[0])for key,value in cache._measurements.items()}))
        if profiler is not None:installed["profile_inclusive"]=profiler
        save(a.config.with_name("REPLAY.json"),installed)

if __name__=="__main__":raise SystemExit(main())
