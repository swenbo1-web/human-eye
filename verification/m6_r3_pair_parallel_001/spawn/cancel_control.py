"""Retained transcription of the executed one-shot cancel driver.

Do not rerun: cancel_001 already exists. This preserves the external driver's
trigger/liveness/termination checks; the six frozen execution sources stayed
unchanged. It is not a performance test or a new executable product source.
"""
import ctypes as C
from ctypes import wintypes as W
import hashlib
import json
import pathlib
import subprocess
import time


def main():
    r = pathlib.Path('D:/HumanEye/runs/M6-R3-PAIR-PARALLEL-001/spawn/cancel_001')
    r.mkdir(parents=True, exist_ok=False)
    slot = r/'S2'
    plan = pathlib.Path('D:/HumanEye/runs/M6-R3-PAIR-PARALLEL-001/spawn/frozen_002/ROOT_PLAN.json')
    assert hashlib.sha256(plan.read_bytes()).hexdigest() == '4b6a6d8fad915c5504acf65c26a37d73c284c6414f888f017fa1daffe6e56642'
    argv = ['D:/he_m3_bvh032_private_654c1f69/venv/Scripts/python.exe', '-E', '-s', '-B', '-X', 'utf8',
            'verification/m6_r3_pair_parallel_001/spawn/run.py', '--plan', str(plan), '--arm', 'S2', '--out', str(slot)]
    k = C.WinDLL('kernel32', use_last_error=True)
    k.OpenProcess.argtypes = [W.DWORD, W.BOOL, W.DWORD]
    k.OpenProcess.restype = W.HANDLE
    k.GetExitCodeProcess.argtypes = [W.HANDLE, C.POINTER(W.DWORD)]
    k.GetExitCodeProcess.restype = W.BOOL
    k.CloseHandle.argtypes = [W.HANDLE]

    def alive(pid):
        h = k.OpenProcess(0x1000, False, pid)
        if not h:
            return {'pid': pid, 'open': False, 'error': C.get_last_error()}
        try:
            value = W.DWORD()
            good = bool(k.GetExitCodeProcess(h, C.byref(value)))
            return {'pid': pid, 'open': True, 'query_ok': good,
                    'exit_code': value.value, 'alive': good and value.value == 259}
        finally:
            k.CloseHandle(h)

    mark = time.perf_counter_ns()
    proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    trigger = None
    while proc.poll() is None and time.perf_counter_ns() < mark+8_000_000_000:
        path = slot/'EVENTS.jsonl'
        raw = path.read_bytes() if path.exists() else b''
        events = []
        for line in raw.splitlines():
            try:
                events.append(json.loads(line))
            except ValueError:
                pass
        dispatched = [e for e in events if e['event'] == 'dispatched']
        accepted = [e for e in events if e['event'] == 'accepted']
        ready = [e for e in events if e['event'] == 'ready']
        if len(dispatched) >= 2 and len(ready) == 2 and not accepted and not any(e['event'] == 'merged' for e in events):
            identities = [alive(e['message']['pid']) for e in ready]
            if all(i.get('alive') for i in identities):
                observed = time.perf_counter_ns()
                trigger = {'at_ns': observed, 'reason': 'independent root-authorized one-shot nonperformance cancellation',
                           'dispatched_count': len(dispatched), 'accepted_count': len(accepted), 'merged_count': 0,
                           'worker_processes': identities, 'events_sha256_at_observation': hashlib.sha256(raw).hexdigest(),
                           'events_at_observation': events}
                (r/'BEFORE_CANCEL.json').write_text(json.dumps(trigger, indent=2)+'\n', encoding='utf8')
                with (slot/'CANCEL_SIGNAL.json').open('x', encoding='utf8') as out:
                    json.dump({'at_ns': time.perf_counter_ns(), 'reason': 'independent_one_shot_cancellation',
                               'witness': 'BEFORE_CANCEL.json'}, out)
                break
        time.sleep(.002)
    expired = False
    try:
        stdout, stderr = proc.communicate(timeout=40)
    except subprocess.TimeoutExpired:
        expired = True
        proc.kill()
        stdout, stderr = proc.communicate(timeout=8)
    (r/'STDOUT.bin').write_bytes(stdout)
    (r/'STDERR.bin').write_bytes(stderr)
    path = slot/'SUPERVISOR.json'
    data = json.loads(path.read_bytes()) if path.exists() else None
    ended = time.perf_counter_ns()
    events = [json.loads(line) for line in (slot/'EVENTS.jsonl').read_bytes().splitlines()] if (slot/'EVENTS.jsonl').exists() else []
    state = data.get('batch_state') if data else None
    post = [alive(e['message']['pid']) for e in ready] if trigger else []
    passed = bool(trigger and data and data['status'] == 'fail' and data['job_zero_processes']
                  and data['cleanup_ok'] and data['force_termination_ns'] is not None
                  and not any(e['event'] == 'merged' for e in events)
                  and not any(p.get('alive') for p in post)
                  and (state is None or (state.get('publication') is False and state.get('cache_writes') == 0 and state.get('retries') == 0)))
    result = {'status': 'pass' if passed else 'not_proved', 'scope': 'one fixed S2 nonperformance cancellation only',
              'command': argv, 'trigger_observed': bool(trigger), 'first_dispatches': len(dispatched) if trigger else None,
              'accepted_at_signal': 0 if trigger else None, 'exit_code': proc.returncode, 'outer_timeout': expired,
              'full_control_wall_ns': ended-mark,
              'time_from_signal_to_controller_receipt_ns': ended-trigger['at_ns'] if trigger else None,
              'worker_PID_queries_after': post, 'supervisor_receipt': str(path),
              'job_zero_processes': data.get('job_zero_processes') if data else None,
              'cleanup_ok': data.get('cleanup_ok') if data else None, 'cleanup_ns': data.get('cleanup_ns') if data else None,
              'cache_or_publication_capability': 'none allocated by frozen independent-call harness; no live service or cache is passed',
              'merged_events': sum(e['event'] == 'merged' for e in events),
              'accepted_events_total': sum(e['event'] == 'accepted' for e in events), 'partial_state': state,
              'automatic_retries': 0, 'not_a_performance_sample': True}
    (r/'RESULT.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf8')
    print(json.dumps(result), flush=True)


if __name__ == '__main__':
    main()
