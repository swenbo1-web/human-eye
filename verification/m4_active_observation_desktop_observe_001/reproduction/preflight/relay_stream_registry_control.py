"""Verify two exact real installed handshakes over distinct owned relay streams."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns

sys.path.insert(0,str(Path(__file__).resolve().parent))
from desktop_observe_client import HERE,FLAGS, SOURCE, emit, runtime, pin, protected, write
from mcp_stdio_relay import RelayRegistry

reg,custody=runtime()
baseline=protected(custody)
run=HERE/'relay_stream_registry_control'
run.mkdir()
project=run/'project'
project.mkdir()
registered=reg.seed(project,'B',1,timeout_s=5)
registry=RelayRegistry(run,registered)
raw=(HERE/'relay_startup_diagnosis/SENT.bin').read_bytes()
emit(run/'INITIALIZE.bin',raw)
argv=[*registered['argv'][:3],str(HERE/'mcp_stdio_relay.py'),'--spec',str(registry.spec_path)]
children=[]
proof=[]
try:
    for ordinal in range(1,3):
        dest=run/f'shim_{ordinal}'
        dest.mkdir()
        stream=(dest/'STDERR.bin').open('xb')
        proc=subprocess.Popen(argv,cwd=project,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                              stderr=stream,creationflags=FLAGS)
        children.append((proc,stream,dest))
        proc.stdin.write(raw)
        proc.stdin.flush()
    with ThreadPoolExecutor(max_workers=2) as readers:
        replies=[readers.submit(p.stdout.readline) for p,_,_ in children]
        for (p,log,dest),reply in zip(children,replies,strict=True):
            value=reply.result(timeout=15)
            emit(dest/'RX.bin',value)
            identity=json.loads(value)['result']['_meta']['human_eye']
            assert identity['source_sha256']==SOURCE and identity['production_mode'] is True
            assert p.poll() is None
            p.stdin.close()
            rc=p.wait(timeout=10)
            assert rc==0 and p.stdout.read()==b''
            proof.append(dict(pid=p.pid,returncode=rc,response=pin(dest/'RX.bin'),received_before_stdin_EOF=True))
finally:
    for p,log,dest in children:
        if p.poll() is None:
            p.kill()
            p.wait(timeout=10)
        log.close()
    closure=registry.finish(perf_counter_ns())
by_shim={stream['relay_pid']:stream for stream in closure['streams']}
assert closure['passed'] and set(by_shim)=={p['pid'] for p in proof} and len(by_shim)==2
for item in proof:
    channel=by_shim[item['pid']]
    assert channel['returncode']==0 and channel['bytes']['TX']['ending']=='client_socket_eof'
    assert Path(channel['TX.bin']['path']).read_bytes()==raw
    appfile=Path(item['response']['path'])
    assert Path(channel['RX.bin']['path']).read_bytes()==appfile.read_bytes()
report=dict(passed=True,exact_stream_count=2,proof=proof,host_starts=0,model_calls=0,
    desktop_unchanged=protected(custody)==baseline,registry=pin(run/'relay/CLOSE.json'))
write(run/'RESULT.json',report)
print(json.dumps(report))
