"""Run the frozen grader with the separately recorded JSON serialization repair."""

import argparse
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

import numpy as np

BASELINE = '847d2c490c9ef5d7f5129424452c2662e6d6acd969955e84e3aa1d141bbb749e'
GRADER = '7ecf9ae0975ac8dd4994172fd7b0bc0e02e43e6117ea3aa070e50c8d970e32b2'
PARTIAL = '3bfaf956b2fc98aab0457cc1269c0a31a3f3e05b3e6c24dfad0432061e6e8d17'
REJECTED = '10152bca82e9c55ba1aa06995e5b3ef95d1f0c8a156f210d425b9c5b9893b01a'
BASE_OPTIONS = {'sort_keys': True, 'ensure_ascii': False, 'allow_nan': False, 'indent': 2}

GRADE_PATH = Path(__file__).with_name('grade.py')
if sha256(GRADE_PATH.read_bytes()).hexdigest() != GRADER:
    raise ValueError('frozen_grader_source_changed')
spec = spec_from_file_location('frozen_enumerable_grade', GRADE_PATH)
grade = module_from_spec(spec)
spec.loader.exec_module(grade)


def write_new(path, value):
    with path.open('xb') as out:
        out.write(value)


def legacy_failure(preflight):
    old_path = preflight / 'GRADER_CALIBRATION_FINAL.json'
    partial = old_path.read_bytes()
    old_pin = grade.pin(old_path)
    old_freeze = grade.pin(preflight / 'FROZEN_BASELINE.json')
    rejection = grade.pin(preflight / 'A_BASELINE_AUDIT_FROZEN_REJECTED.json')
    grade.require(old_freeze['sha256'] == BASELINE and grade.pin(grade.__file__)['sha256'] == GRADER
                  and sha256(partial).hexdigest() == old_pin['sha256'] == PARTIAL
                  and rejection['sha256'] == REJECTED
                  and old_pin in grade.read(old_freeze['path'])['inputs'],
                  'initial_a_freeze_or_truncated_calibration_or_frozen_rejection_changed')
    try:
        grade.read(old_path)
    except json.JSONDecodeError as error:
        expected = {'passed': False, 'phase': 'A', 'error': f'JSONDecodeError: {error}'}
        grade.require(grade.read(rejection['path']) == expected,
                      'actual_frozen_a_failure_is_not_the_same_calibration_json_rejection')
    else:
        raise ValueError('canonical_a_calibration_is_expected_to_remain_original_truncated_bytes')
    return old_path, partial, old_pin, old_freeze, rejection


def build(root, preflight, path, failure_path, partial, old_pin, old_freeze, rejected):
    output = grade.calibrate(root)
    typed = {}

    def signed_scalar(value):
        if not isinstance(value, np.signedinteger):
            raise TypeError(f'Unexpected non-integer JSON object {type(value).__name__}')
        scalar_type = type(value).__name__
        typed[scalar_type] = typed.get(scalar_type, 0) + 1
        return int(value)

    try:
        json.dumps(output, **BASE_OPTIONS)
    except TypeError as error:
        original_encoder_error = f'TypeError: {error}'
    else:
        raise ValueError('frozen_calibration_no_longer_has_original_numpy_json_encoding_error')
    projected = (json.dumps(output, **BASE_OPTIONS, default=signed_scalar) + '\n').encode('utf8')
    grade.require(output['passed'] and typed and len(projected) > len(partial) and projected.startswith(partial),
                  'reconstructed_serialization_does_not_share_every_original_byte_before_the_error')
    write_new(path, projected)
    failure = {'passed': True, 'kind': 'derived_JSON_projection_of_same_frozen_calibration',
               'frozen_a_gate': old_freeze, 'frozen_grader': grade.pin(grade.__file__),
               'original_truncated_calibration': old_pin, 'original_frozen_a_grade_rejection': rejected,
               'original_calibration_encoder_error': original_encoder_error,
               'prefix_bytes_exact': len(partial), 'serialized_numpy_signed_integers': typed,
               'calibration_projection': grade.pin(path), 'projection_adapter': grade.pin(__file__),
               'formal_Blender': 0, 'models': 0, 'new_rasters': 0}
    write_new(failure_path, (json.dumps(failure, **BASE_OPTIONS) + '\n').encode('utf8'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=lambda v: Path(v).resolve(strict=True))
    parser.add_argument('phase', choices=('A', 'AB'))
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    grade.bind(args.root)
    preflight = args.root / 'preflight'
    projection = preflight / 'GRADER_CALIBRATION_DERIVED.json'
    failure = preflight / 'A_GRADE_ORIGINAL_FAILURE.json'
    old_path, partial, old_pin, old_freeze, rejected = legacy_failure(preflight)
    if args.phase == 'A':
        build(args.root, preflight, projection, failure, partial, old_pin, old_freeze, rejected)
    record = grade.read(failure)
    record_pin, projection_pin, adapter_pin = map(grade.pin, (failure, projection, __file__))
    substitution = grade.read(projection)
    grade.require(record['passed'] and record['projection_adapter'] == adapter_pin
                  and record['calibration_projection'] == projection_pin
                  and record['original_truncated_calibration'] == old_pin
                  and record['original_frozen_a_grade_rejection'] == rejected
                  and record['frozen_a_gate'] == old_freeze and record['prefix_bytes_exact'] == len(partial)
                  and projection.read_bytes().startswith(partial) and substitution['passed'],
                  'calibration_repair_does_not_bind_the_identical_projected_artifact')
    if args.phase == 'AB':
        current_gate = grade.read(preflight / 'FROZEN_CANDIDATE.json')
        grade.require(all(pin in current_gate['inputs'] for pin in (adapter_pin, projection_pin, record_pin)),
                      'candidate_freeze_missing_exact_serialization_only_derivative_and_failure')

    original_reader = grade.read

    def read_with_projection(path):
        if Path(path).resolve() == old_path:
            return substitution
        return original_reader(path)

    grade.read = read_with_projection
    try:
        results = grade.formal(args.root, args.phase)
    except (KeyError, TypeError, ValueError, OSError, StopIteration, IndexError, NameError) as error:
        results = {'passed': False, 'phase': args.phase, 'error': f'{type(error).__name__}: {error}'}
    finally:
        grade.read = original_reader
    results['calibration_projection_binding'] = record_pin
    payload = (json.dumps(results, **BASE_OPTIONS) + '\n').encode('utf8')
    write_new(args.output, payload)
    print(json.dumps(grade.pin(args.output)))
    if not results['passed']:
        print(results['error'])
        raise SystemExit(1)


if __name__ == '__main__':
    main()
