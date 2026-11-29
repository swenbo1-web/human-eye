"""Grade an explicitly authorized peer-bootstrap recovery using the frozen scorer."""

import argparse
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path


BATCH = 'M4-ACTIVE-OBSERVATION-USABILITY-001'
ORIGINAL_GRADER = '39e165a67aaf7e7355b631afff32c6af9c2b6f53ada2962f08698d7932182525'
ORIGINAL_FAILED_A = '9f9035c592c63efa2a7dcc46188a815058bb0e833516df6314284c1a41e5a417'
ORIGINAL_FAILED_EXIT = 'd90c286e0bbfa268771b7d1d41a584c195a6c0e462731e89f2d7a809bbdf56ca'
ORIGINAL_FAILED_STDERR = '960de5cf0c2ced04059487f202b18a0567adef27f439552cd11881f0eb998622'
GATES = {
    'FROZEN_BASELINE.json': 'FROZEN_BASELINE_RECOVERY.json',
    'FROZEN_CANDIDATE.json': 'FROZEN_CANDIDATE_RECOVERY.json',
}


class RecoveryRoot(type(Path())):
    def __truediv__(self, member):
        if self.name == BATCH and member == 'slots':
            member = 'slots_recovery'
        elif self.name == 'preflight' and self.parent.name == BATCH and member in GATES:
            member = GATES[member]
        return super().__truediv__(member)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def formal(root, phase):
    original = Path(__file__).resolve().with_name('grade.py')
    failed = root / 'slots' / 'A'
    if (digest(original), digest(failed / 'RESULT.json'), digest(failed / 'HOST_EXIT.json'),
            digest(failed / 'BLENDER_LOG.bin')) != (
            ORIGINAL_GRADER, ORIGINAL_FAILED_A, ORIGINAL_FAILED_EXIT, ORIGINAL_FAILED_STDERR):
        raise ValueError('original_frozen_grader_or_first_failed_attempt_changed')
    first = json.loads((failed / 'RESULT.json').read_bytes())
    if (first['passed'] or first['actual_business_calls'] or first['public_wire_calls']
            or not first['blender_started'] or (failed / 'HOST_READY.json').exists()):
        raise ValueError('original_early_failure_was_misrepresented_as_a_closed_native_slot')
    spec = spec_from_file_location('frozen_active_usability_grade', original)
    grader = module_from_spec(spec)
    spec.loader.exec_module(grader)
    grader.bind(root)
    location = RecoveryRoot(root)
    adapter = grader.pin(__file__)
    for arm in phase:
        gate = location / 'preflight' / ('FROZEN_BASELINE.json' if arm == 'A' else 'FROZEN_CANDIDATE.json')
        if adapter not in grader.read(gate)['inputs']:
            raise ValueError('explicit_recovery_entry_not_bound_to_actual_frozen_recovery_gate')
    receipt = grader.formal(location, phase)
    return grader, {**receipt, 'recovery': {
        'audit_adapter': adapter,
        'early_failed_real_A': grader.pin(failed / 'RESULT.json'),
        'early_failed_real_exit': grader.pin(failed / 'HOST_EXIT.json'),
        'early_failed_real_blender_log': grader.pin(failed / 'BLENDER_LOG.bin'),
        'formal_closed_native_slot_excludes_bootstrap_failure': True,
        'original_frozen_grade_used_for_every_check': True,
    }}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=lambda p: Path(p).resolve(strict=True))
    parser.add_argument('phase', choices=('A', 'AB'))
    parser.add_argument('output', type=Path)
    parser.add_argument('--recovery', action='store_true', required=True)
    args = parser.parse_args()
    grader, receipt = formal(args.root, args.phase)
    grader.emit(args.output, receipt)


if __name__ == '__main__':
    main()
