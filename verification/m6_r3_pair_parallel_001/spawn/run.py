"""Outside-job supervisor; hard deadline and no surviving owned descendants."""
from __future__ import annotations
import argparse
import os
from pathlib import Path
from time import monotonic_ns, process_time_ns, sleep
import traceback

from common import HERE, PYTHON, RAW, checked, pin, read, save, source_pins
from harness import check_clearance, need


def supervise(plan_path, arm, slot):
    """Run exactly one pre-cleared arm. No matrix loop and no automatic retry."""
    mark, cpu = monotonic_ns(), process_time_ns()
    slot = Path(slot).resolve()
    need(slot.is_relative_to(RAW.resolve()), 'slot_outside_owned_spawn')
    plan = read(plan_path)
    check_clearance(plan, arm)
    need(plan['sources'] == source_pins(), 'plan_source_mismatch')
    need(arm in ('A', 'S1', 'S2'), 'unknown_arm')
    checked(plan['bundle'])
    slot.mkdir(parents=True, exist_ok=False)
    # Delayed import keeps static/schema preparation free of Windows OS calls.
    from owned_job import Job, _winapi
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith(('PYTHON', 'HUMAN_EYE_'))}
    env.update({k: '1' for k in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS',
                               'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS')})
    deadline, last_cleanup = mark+30_000_000_000, mark+35_000_000_000
    job, handle = Job(), None
    samples, killed, notice, state, failure, code, launcher = [], None, None, None, None, None, None
    totals, pids = None, None
    try:
        argv = [str(PYTHON), '-E', '-s', '-B', '-X', 'utf8', str(HERE/'harness.py'),
                '_child', str(slot), str(Path(plan_path).resolve()), arm, str(mark)]
        handle, launcher = job.launch(argv, env, slot)
        while True:
            tick = monotonic_ns()
            if notice is None and (slot/'CLEANUP_START.json').is_file():
                try:
                    notice = read(slot/'CLEANUP_START.json')
                    last_cleanup = min(last_cleanup, notice['at_ns']+5_000_000_000)
                except (OSError, ValueError):
                    notice = None
            if state is None and (slot/'BATCH_STATE.json').is_file():
                try:
                    state = read(slot/'BATCH_STATE.json')
                except (OSError, ValueError):
                    state = None
            if job.accounting()['active_processes'] == 0:
                break
            # Parent/root cancellation may create this marker; never accept a
            # result or retain work after cancellation even if it arrived first.
            if ((slot/'CANCEL_SIGNAL.json').exists() or
                    (tick >= deadline and notice is None) or
                    tick >= last_cleanup-100_000_000):
                killed = tick
                job.kill()
                break
            samples.append(job.sample())
            sleep(.010)
        while job.accounting()['active_processes'] and monotonic_ns() < last_cleanup:
            sleep(.005)
        totals, pids = job.accounting(), job.pids()
        need(totals['active_processes'] == 0 and pids == [], 'job_not_empty_before_close')
        if state is None and (slot/'BATCH_STATE.json').is_file():
            state = read(slot/'BATCH_STATE.json')
        if notice is None and (slot/'CLEANUP_START.json').is_file():
            notice = read(slot/'CLEANUP_START.json')
        code = _winapi.GetExitCodeProcess(handle)
        need(code != 259, 'coordinator_not_reaped')
    except BaseException as error:
        failure = {'reason': type(error).__name__+':'+str(error), 'traceback': traceback.format_exc()}
        # Even a sampler/parser/handle error cannot leave an owned tail running.
        try:
            if job.accounting()['active_processes']:
                killed = monotonic_ns()
                job.kill()
                while job.accounting()['active_processes'] and monotonic_ns() < last_cleanup:
                    sleep(.005)
            totals, pids = job.accounting(), job.pids()
        except BaseException as nested:
            failure['cleanup_error'] = type(nested).__name__+':'+str(nested)
    finally:
        if handle is not None:
            _winapi.CloseHandle(handle)
        # KILL_ON_JOB_CLOSE remains the final OS backstop on every error path.
        job.close()
    ended = monotonic_ns()
    cleanup_start = notice['at_ns'] if notice else min(deadline, killed or ended)
    cleanup_ok = ended <= min(mark+35_000_000_000, cleanup_start+5_000_000_000)
    empty = bool(totals is not None and totals['active_processes'] == 0 and pids == [])
    valid = bool(state and state['status'] == 'validated_before_cleanup'
                 and state['merged_ns'] < deadline and state['deadline_ns'] == deadline
                 and code == 0 and killed is None and failure is None and cleanup_ok and empty
                 and not (slot/'CANCEL_SIGNAL.json').exists())
    complete = [s for s in samples if s['group_working_bytes'] is not None]
    result = {'schema': 'm6-r3-pair-parallel-owned-run-v1',
              'status': 'pass' if valid else 'fail', 'arm': arm,
              'plan': pin(plan_path), 'request_id': plan['request_id'],
              't0_ns': mark, 'end_ns': ended, 'full_lifecycle_ns': ended-mark,
              'absolute_deadline_ns': deadline, 'cleanup_start_ns': cleanup_start,
              'cleanup_ns': ended-cleanup_start, 'cleanup_ok': cleanup_ok,
              'job_zero_processes': empty, 'job_final_pids': pids,
              'job_accounting': totals, 'supervisor_CPU_ns': process_time_ns()-cpu,
              'sampled_group_peak_working_bytes': max((s['group_working_bytes'] for s in complete), default=None),
              'sampled_group_peak_private_bytes': max((s['group_private_bytes'] for s in complete), default=None),
              'working_set_semantics': 'simultaneous sum across current job PIDs, sampled10ms; excludes outside supervisor; not sum of per-process peaks',
              'samples': samples, 'force_termination_ns': killed,
              'venv_launcher_pid': launcher, 'coordinator_exit_code': code,
              'batch_state': state, 'failure': failure,
              'actual_physical_core_overlap': state.get('physical_overlap_proof') if state else None,
              'publication': False, 'cache_writes': 0, 'retries': 0,
              'outside_supervisor_interpreter_startup_included': False,
              'qualification_requires_outer_request_timer': True,
              'cost_scope': 'fresh external supervisor call starts before plan/source read and ends after owned Job empty and handles closed; includes launch/import/IPC/validation/merge/cleanup; output serialization excluded'}
    save(slot/'SUPERVISOR.json', result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', required=True, type=Path)
    parser.add_argument('--arm', required=True, choices=('A', 'S1', 'S2'))
    parser.add_argument('--out', required=True, type=Path)
    a = parser.parse_args()
    result = supervise(a.plan, a.arm, a.out)
    print({'status': result['status'], 'receipt': pin(a.out/'SUPERVISOR.json')}, flush=True)
    return int(result['status'] != 'pass')


if __name__ == '__main__':
    raise SystemExit(main())
