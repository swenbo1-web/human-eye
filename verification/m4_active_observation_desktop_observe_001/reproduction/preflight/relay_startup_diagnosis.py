"""Run the exact first failing relay handshake once, without a host or app."""
from pathlib import Path
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))

from desktop_observe_client import BATCH, HERE, FLAGS, runtime, pin, write, emit, protected

reg,custody=runtime()
before=protected(custody)
run=HERE/'relay_startup_diagnosis'
run.mkdir()
project=run/'project'
project.mkdir()
registration=reg.seed(project,'B',1,timeout_s=5)
spec=run/'SPEC.json'
write(spec,dict(batch=BATCH,cwd=str(project),argv=registration['argv'],launcher=pin(Path(registration['argv'][3])),
    connector=pin(Path(registration['config'])),project_registration=pin(Path(registration['mcp_config']))))
failed_raw=(HERE/'client_qualification_recovery/relay/TX.bin').read_bytes()
assert failed_raw.endswith(b'\n') and failed_raw.count(b'\n')==1
emit(run/'SENT.bin',failed_raw)
command=[*registration['argv'][:3],str(HERE/'mcp_stdio_relay.py'),'--spec',str(spec)]
event=subprocess.run(command,cwd=project,input=failed_raw,capture_output=True,creationflags=FLAGS,timeout=30)
emit(run/'RETURNED.bin',event.stdout)
emit(run/'STDERR.bin',event.stderr)
write(run/'RESULT.json',dict(command=command,exit=event.returncode,stdin=pin(run/'SENT.bin'),
    stdout=pin(run/'RETURNED.bin'),stderr=pin(run/'STDERR.bin'),host_launches=0,model_calls=0,
    desktop_unchanged=before==protected(custody)))
print(f'{event.returncode=} {len(event.stdout)=} {len(event.stderr)=}')
