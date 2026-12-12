"""Audit one lost response without impersonating the lost host or replaying any operation."""
from ordinary108 import ENG,read,pin,put,ensure
from time import time_ns
import json,subprocess

def lines(path):
    return [json.loads(x) for x in path.read_bytes().splitlines()]

def rpc(path):
    tx,rx=(lines(path/'production'/name) for name in ('TX.jsonl','RX.jsonl'))
    return tx,[(x['id'],x.get('error') is not None) for x in rx]

def pin_status(d):
    native=d/'native'
    host=read(native/'READY.json')
    server=read(d/'production/SPAWN.json')
    service_pids=sorted({x['pid'] for x in lines(d/'AUDIT.jsonl')})
    ids=sorted(set(service_pids+[host['pid'],server['pid']]))
    port=host['port']
    probe="""$ErrorActionPreference='Stop'
$ids=@(%s)
$pids_own=@(Get-CimInstance -ClassName Win32_Process -Filter '%s' | Select-Object -Property ProcessId,CreationDate,Name)
$port_own=@(Get-NetTCPConnection -State Listen | Where-Object {$_.LocalPort -eq %d} | Select-Object -Property LocalPort,OwningProcess)
@{workers=$pids_own;listeners=$port_own}|ConvertTo-Json -Compress"""%(','.join(map(str,ids)),' OR '.join('ProcessId = '+str(pid) for pid in ids),port)
    obs=json.loads(subprocess.check_output(['pwsh','-NoProfile','-NonInteractive','-Command',probe],
                 creationflags=subprocess.CREATE_NO_WINDOW,timeout=30))
    return dict(captured_at_ns=time_ns(),native=host['pid'],service_launcher=server['pid'],service_children=service_pids,
                port=port,queried_pids=ids,probe=probe,observed=obs,close_code=None,ordinary_close_proven=False,
                currently_gone=not (obs['workers'] or obs['listeners']))

def forensic(d):
    p=d/'production'
    tx,rx=rpc(d)
    ensure([x['id'] for x in tx]==[1,2,3,4] and [x[0] for x in rx]==[1,2,3],'Unexpected interruption source')
    clocks=[read(f) for f in sorted(p.glob('*_CLOCK.json'))]
    renders=[]
    for root in sorted((d/'delivery/.local_refine_views').iterdir(),key=lambda s:s.stat().st_ctime_ns):
        renders.append(dict(location=str(root),log=pin(root/'RENDER.log'),result_present=(root/'RENDER_RESULT.json').exists(),
            elapsed_ns=read(root/'RENDER_PROCESS.json')['background_wall_ns'] if (root/'RENDER_PROCESS.json').exists() else None,
            full_frames=sorted(str(f.relative_to(root)) for f in root.rglob('*_full.png'))))
    ensure(len(renders) in (1,2) and sum(r['result_present'] for r in renders)==len(renders)-1,'Unexpected render count')
    ensure(all(len(x['full_frames'])==4 for x in renders if x['result_present']),'Incomplete initial render')
    partial=next(x for x in renders if not x['result_present'])
    ensure(len(partial['full_frames'])==2 and
           all(f.startswith('source') for f in partial['full_frames']),'Evidence changed')
    provenance=read(d/'native/SPAWN.json')
    ensure(pin(provenance['input']['path'])==provenance['input'] and
           pin(d/'native/input.blend')['sha256']==provenance['input']['sha256'],'Input changed')
    ordinal='second' if len(renders)==2 else 'first'
    return dict(location=str(d),state=f'interrupted_after_{ordinal}_render_started',unrecoverable_response='no_candidate_frames_or_rpc4',
                calls_sent=2,calls_received=1,all_tx=tx,all_rx_ids=rx,clocks=clocks,
                gallery_transport_ns=clocks[-1]['received_ns']-clocks[-1]['start_ns'],
                render_runs=renders,raw_tx=pin(p/'TX.jsonl'),raw_rx=pin(p/'RX.jsonl'),peer_check=pin_status(d),
                absent=[str(f.relative_to(d)) for f in (d/'FORECAST.json',d/'RESULT.json',p/'CLOSED.json',d/'NATIVE_FINAL.json',d/'WINDOW_MEMORY.json') if not f.exists()],
                lower_bound_wall_ns=max(f.stat().st_mtime_ns for f in d.rglob('*') if f.is_file())-(d/'native/SPAWN.json').stat().st_mtime_ns,
                lower_bound_basis='observed file timestamps only, no controller finish event or final native recheck',
                source_copy_matches=True,all_files=[pin(f) for f in sorted(d.rglob('*')) if f.is_file()])

def compare(recovery,interrupted):
    a,b=(rpc(d)[0] for d in (interrupted,recovery))
    args=lambda record:record['params']['arguments']
    stable=lambda record:{k:v for k,v in args(record).items() if k not in ('session_id','picture_ref')}
    ensure(stable(a[3])==stable(b[3]) and stable(a[2])==stable(b[2]),'Unexpected changed inputs')
    for prior in [interrupted,recovery]:
        ensure(read(prior/'GALLERY.json')['value']['photos']['front']['picture_ref']==
               args(rpc(prior)[0][3])['picture_ref'],'Unbound gallery')
    ensure(read(interrupted/'NATIVE_BEFORE.json')['response']==read(recovery/'NATIVE_BEFORE.json')['response'],
           'Real source mismatch')
    events=[read(q) for q in sorted((recovery/'production').glob('*_CLOCK.json'))]
    return dict(source=str(recovery),native_before_equal=True,same_box_and_registered_reference=True,
                volatile_keys=['session_id','picture_ref'],new_connection_clocks=events[:3],forecast_clock=events[3:4],
                post_return_check=events[4:],timing_policy='Two additional GALLERY calls bracket the original forecast only after recovery.')

if __name__=='__main__':
    import sys
    visibility=sys.argv[1:]==['--visibility']
    d=ENG/('b_visibility_001/foreground' if visibility else 'b_new_001/texture')
    witness=forensic(d)
    witness['recovery']=compare(ENG/('b_visibility_002/foreground' if visibility else 'b_new_002/texture'),d)
    print(witness['peer_check'])
    print(put(ENG/('INTERRUPTION_VISIBILITY_108.json' if visibility else 'INTERRUPTION_108.json'),witness))
