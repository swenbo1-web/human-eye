"""Pure schema/ledger checks: no product import, OS job, process, or solve."""
from __future__ import annotations
import ast
from copy import deepcopy
from pathlib import Path
import sys
import sysconfig
from time import monotonic_ns

from common import HERE, RAW, digest, encode, pin, save, source_pins
from harness import Terminal, allocate, geometry_sha, verify_result
from clock_affinity import overlap_lower
from native_return import NativeReturn, exact_json


def main():
    rows = []

    def test(name, fn):
        fn()
        rows.append({'id': name, 'status': 'pass'})

    def rejects(fn):
        try:
            fn()
        except (Terminal, ValueError):
            return
        raise AssertionError('expected refusal')

    for path in HERE.glob('*.py'):
        test('AST_' + path.name,
             lambda p=path: ast.parse(p.read_text(encoding='utf8'), filename=str(p)))
    old = HERE.parents[1]/'m6_independent_pair_dual_spawn_039/job.py'
    expected = old.read_text(encoding='utf8').split('\ndef supervise(', 1)[0].replace(
        'from common import HERE, PYTHON, read', 'from common import PYTHON')
    test('039_owned_job_body_exact', lambda: assert_equal((HERE/'owned_job.py').read_text(encoding='utf8'), expected))
    abstract = [{'task_id': str(i), 'ordinal': i+1} for i in range(4)]
    cost = {'0': 8, '1': 6, '2': 4, '3': 2}
    test('sealed_LPT_assignment', lambda: assert_equal(allocate(abstract, cost)['workers'], {'0': ['0', '3'], '1': ['1', '2']}))
    test('sealed_LPT_missing_cost_refuses', lambda: rejects(lambda: allocate(abstract, {'0': 1})))
    test('sealed_LPT_negative_cost_refuses', lambda: rejects(lambda: allocate(abstract, {**cost, '0': -1})))
    # Numeric rows below are encoding-only; never supplied to any geometry code.
    row = {'vertices': [[0., -0., 1.]], 'faces': [[0, 0, 0]]}
    task = {'left': row, 'right': deepcopy(row)}
    h = geometry_sha(task)
    test('float_json_binary64_roundtrip', lambda: assert_equal(geometry_sha(__import__('json').loads(encode(task))), h))
    changed = deepcopy(task)
    changed['right']['vertices'][0][1] = 0.
    test('signed_zero_source_identity', lambda: assert_equal(geometry_sha(changed) != h, True))
    changed = deepcopy(task)
    changed['left']['faces'][0][0] = 1
    test('native_index_refusal', lambda: rejects(lambda: geometry_sha(changed)))
    changed = deepcopy(task)
    changed['right']['vertices'][0][0] = float('nan')
    test('nonfinite_source_refusal', lambda: rejects(lambda: geometry_sha(changed)))
    value = {'measurement_valid': True, 'distance_m': 0.25, 'work': {'work_units': 3},
             '_exact_distance_sq': [1, 1, -4]}
    binding = {'task_id': 'encoding_only', 'result_sha256': digest(encode(value))}
    test('full_return_accepts_exact', lambda: verify_result(binding, value))
    test('changed_work_refuses', lambda: rejects(lambda: verify_result(binding, {**value, 'work': {'work_units': 4}})))
    test('changed_rank_refuses', lambda: rejects(lambda: verify_result(binding, {**value, '_exact_distance_sq': [1, 1, -3]})))
    def interval(a, b, cpu):
        return {'start_qpc': a, 'end_qpc': b, 'execution_thread_cpu_ns': cpu}
    test('overlap_full_CPU_positive', lambda: assert_equal(overlap_lower(interval(0,100,80),interval(0,100,80),1_000_000_000),60))
    test('overlap_disjoint_zero', lambda: assert_equal(overlap_lower(interval(0,100,100),interval(100,200,100),1_000_000_000),0))
    test('overlap_partial_subtract_outside', lambda: assert_equal(overlap_lower(interval(0,100,100),interval(50,150,100),1_000_000_000),50))
    test('overlap_insufficient_CPU_unmeasured', lambda: assert_equal(overlap_lower(interval(0,100,30),interval(50,150,30),1_000_000_000),0))
    def monitor_check():
        def toy():
            best_pair = (2, 3)
            return (7, 2, ('toy_only', best_pair))
        with NativeReturn(toy) as observed:
            expected_return = toy()
        assert_equal(observed.rows, [{'native_pair': [2,3], 'integer_best': exact_json(expected_return)}])
    test('PY_RETURN_original_locals_toy_only', monitor_check)
    spawn_source = Path(sysconfig.get_path('stdlib'))/'multiprocessing/popen_spawn_win32.py'
    test('CPython_venv_spawn_bypasses_redirector', lambda: assert_equal('cmd[0] = python_exe = sys._base_executable' in spawn_source.read_text(encoding='utf8'), True))
    test('zero_tested_kernel_imports', lambda: assert_equal(any(n.startswith('human_eye') for n in sys.modules), False))
    result = {'schema': 'm6-r3-pair-parallel-static-checks-v1', 'status': 'pass',
              'checks': rows, 'sources': source_pins(), 'test_source': pin(__file__),
              '039_original_supervisor_source': pin(old), 'at_ns': monotonic_ns(),
              'CPython_spawn_source': pin(spawn_source), 'python_version': sys.version,
              'product_imports': 0, 'kernel_calls': 0, 'processes_started': 0,
              'OS_jobs_created': 0, 'actual_geometry_benchmark_samples': 0}
    print(save(RAW/'preparation_002/STATIC_CHECKS.json', result), flush=True)


def assert_equal(actual, expected):
    if actual != expected:
        raise AssertionError((actual, expected))


if __name__ == '__main__':
    main()
