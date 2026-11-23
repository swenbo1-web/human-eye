"""Rebuild fixed A/F and the sole D-based work-credit G candidate for 031."""
from __future__ import annotations

import argparse
import ast
import difflib
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import tarfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PRIVATE = HERE / 'private'
BASE = 'ba79e2f1ca79f4651a3acaef90988fef9a1a9fc6'
KERNEL = 'human_eye_plugin/surface_proximity.py'
KERNEL_BLOB = 'e357a3b524cde950ee73d10df5f52e82903bfff1'
D_REF = 'fd6ef0ac623a98761a5503029b3580e762c7ab9e:verification/m6_bvh_witness_projection_029/D.patch'
D_PATCH_SHA = 'da13400ea4a4d359e64472429c25f4499d94c9424200329bcbcb781fac291711'
D_KERNEL_SHA = '4788d538081bd8337bc1e20bd39abb11739f89e1b86c556e8f34be8e73f09950'
F_REF = '0929b341e67f30d6a2c71e920e948009a511fc26:verification/m6_bvh_projection_yield_030/F.patch'
F_PATCH_SHA = '354f2760feff1f0505be0a0966cc11e86bb39a3b6db31d97338351fa28f7ad61'
F_KERNEL_SHA = 'a8f4263efbd9958e0fa79daafbbcd12f7546d524388efc1c9be780d99012e09c'


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def artifact(path):
    path = Path(path).resolve(strict=True)
    data = path.read_bytes()
    return {'path': str(path), 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}


def blob(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()


def write_once(path, data):
    path = Path(path).resolve()
    if not path.is_relative_to(HERE):
        raise ValueError('031 output scope')
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError('retained output changed: ' + str(path))
    else:
        with path.open('xb') as stream:
            stream.write(data)
    return artifact(path)


def fresh(path, value):
    return write_once(path, json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False).encode('utf8') + b'\n')


def apply(original, patch):
    rows = patch.decode('utf8').splitlines(keepends=True)
    if rows[:2] != ['--- a/' + KERNEL + '\n', '+++ b/' + KERNEL + '\n']:
        raise ValueError('single kernel patch required')
    original = original.decode('utf8').splitlines(keepends=True)
    result, position, at = [], 0, 2
    while at < len(rows):
        match = re.match(r'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@', rows[at])
        if match is None:
            raise ValueError('bad patch hunk')
        target = int(match.group(1)) - 1
        if target < position:
            raise ValueError('overlapping patch hunks')
        result.extend(original[position:target])
        position, at = target, at + 1
        while at < len(rows) and not rows[at].startswith('@@ '):
            row = rows[at]
            if row[:1] in (' ', '-'):
                if position >= len(original) or original[position] != row[1:]:
                    raise ValueError('patch context differs')
                if row.startswith(' '):
                    result.append(original[position])
                position += 1
            elif row.startswith('+'):
                result.append(row[1:])
            else:
                raise ValueError('unsupported patch row')
            at += 1
    result.extend(original[position:])
    return ''.join(result).encode('utf8')


def upstream(original, name):
    reference, patch_sha, kernel_sha = (D_REF, D_PATCH_SHA, D_KERNEL_SHA) if name == 'D' else (F_REF, F_PATCH_SHA, F_KERNEL_SHA)
    patch = git('show', reference)
    if hashlib.sha256(patch).hexdigest() != patch_sha:
        raise ValueError('fixed upstream patch differs')
    ref = write_once(PRIVATE / 'patch_inputs' / (name + '.patch'), patch)
    ref.update(source=reference, blob=git('rev-parse', reference).decode().strip())
    updated = apply(original, patch)
    if hashlib.sha256(updated).hexdigest() != kernel_sha:
        raise ValueError('fixed upstream kernel differs')
    return updated, ref


G_HELPERS = '''def _wp_attempt_work_bound(projection, i, j, a, b):
    """51 axis units; test base5; cold side1+7 per prepared hull point.

    Cached False intervals are still cached: their failed construction has
    already been paid, and a future lookup cannot repeat that construction.
    """
    cost = 51 if projection is None else 0
    cost += 5
    for side, row, triangle in ((0, i, a), (1, j, b)):
        if projection is None or row not in projection.intervals[side]:
            cost += 1 + 7 * len(triangle[0])
    return cost


def _wp_narrow_work_floor(a, b):
    """Strict positive separation excludes contact early returns.

    A completed original narrow call must pay narrow+intersection=2 and every
    native point-face, point-edge and edge-edge feature entry counted here.
    Normal triangles give35. No optional or old plane/AABB work is credited.
    """
    va, vb = len(a[0]), len(b[0])
    ea, eb = len(a[3]), len(b[3])
    return 2 + va * (int(bool(b[2])) + eb) + vb * (int(bool(a[2])) + ea) + ea * eb


class _ProjectionCredit:
    """Query-local, non-borrowing account of already saved original work.

    Start0. A reused unshifted dequeue bound saves1 at the same checkpoint.
    Only a proved strict leaf exclusion earns its original narrow work floor.
    Each attempt must fit both settled credit and original remaining budget;
    finally debit the actual original _Work delta, including every failure.
    There is no refund, replay, increase of a limit or whole-query result cache.
    """
    def __init__(self, budget):
        self.budget = budget
        self.balance = 0
        self.spent = 0
        self.earned_bounds = 0
        self.earned_narrow = 0
        self.attempts = 0
        self.pending_upper = None
        self.pending_work_start = None
        for name in ('balance', 'node_units', 'narrow_units', 'spent_units', 'attempts',
                     'credit_deferrals', 'budget_deferrals', 'upper_units', 'last_upper', 'last_actual'):
            budget.counts['witness_projection_credit_' + name] = 0

    @property
    def available_credit(self):
        """True prefix margin also while an admitted attempt is in progress."""
        pending = (0 if self.pending_work_start is None else
                   self.budget.counts['work_units'] - self.pending_work_start)
        return self.balance - pending

    def saved_bound(self):
        self.balance += 1
        self.earned_bounds += 1
        counts = self.budget.counts
        counts['witness_projection_credit_node_units'] = self.earned_bounds
        counts['witness_projection_credit_balance'] = self.balance

    def attempt(self, projection, best, i, j, a, b):
        budget = self.budget
        counts = budget.counts
        upper = _wp_attempt_work_bound(projection, i, j, a, b)
        if upper > self.balance:
            counts['witness_projection_credit_credit_deferrals'] += 1
            return projection, False
        if upper > MAX_WORK_UNITS - counts['work_units']:
            counts['witness_projection_credit_budget_deferrals'] += 1
            return projection, False
        self.attempts += 1
        counts['witness_projection_credit_attempts'] = self.attempts
        counts['witness_projection_credit_upper_units'] += upper
        counts['witness_projection_credit_last_upper'] = upper
        self.pending_upper = upper
        self.pending_work_start = counts['work_units']
        pruned = False
        try:
            if projection is None:
                projection = _WitnessProjection.from_best(best, budget)
            if projection is not False:
                pruned = projection.prunes(i, j, a, b, budget)
        finally:
            actual = counts['work_units'] - self.pending_work_start
            self.balance -= actual
            self.spent += actual
            self.pending_upper = self.pending_work_start = None
            counts['witness_projection_credit_spent_units'] = self.spent
            counts['witness_projection_credit_last_actual'] = actual
            counts['witness_projection_credit_balance'] = self.balance
            if actual < 0 or actual > upper or self.balance < 0:
                raise ArithmeticError('witness_projection_credit_invariant')
        if pruned:
            saved = _wp_narrow_work_floor(a, b)
            self.balance += saved
            self.earned_narrow += saved
            counts['witness_projection_credit_narrow_units'] = self.earned_narrow
            counts['witness_projection_credit_balance'] = self.balance
        return projection, pruned


'''


def _one(text, old, new):
    if text.count(old) != 1:
        raise ValueError('fixed G anchor is not unique: ' + old[:100])
    return text.replace(old, new, 1)


def g_source(original_d):
    text = original_d.decode('utf8')
    text = _one(text, 'def _nearest_tree(prepared, roots, budget, witness_pair=None):',
        G_HELPERS + 'def _nearest_tree(prepared, roots, budget, witness_pair=None):')
    text = _one(text, '    best = best_pair = None\n    completed_exact = 0',
        '    best = best_pair = None\n    best_floor = None\n    credit = _ProjectionCredit(budget)\n    completed_exact = 0')
    text = _one(text, '        _, _, left, right = heapq.heappop(pending)',
        '        key, _, left, right = heapq.heappop(pending)')
    text = _one(text,
        "        if best is not None:\n            budget.tick('aabb_bound_tests')\n            if _aabb_exceeds_best(zip(left[0], left[1]), zip(right[0], right[1]), best):",
        "        if best is not None:\n            if shift == 0:\n                budget.checkpoint('surface_proximity_aabb_bound_tests')\n                budget.counts['aabb_bound_tests'] += 1\n                credit.saved_bound()\n                node_excluded = key > best_floor\n            else:\n                budget.tick('aabb_bound_tests')\n                node_excluded = _aabb_exceeds_best(zip(left[0], left[1]), zip(right[0], right[1]), best)\n            if node_excluded:")
    text = _one(text,
        "                    if (completed_exact >= WITNESS_PROJECTION_AFTER_COMPLETED\n                            and best is not None and best[0] > 0):\n                        if projection is None:\n                            optional = _wp_optional_allowance(budget, WITNESS_PROJECTION_FIRST_ALLOWANCE)\n                            if optional:\n                                projection = _WitnessProjection.from_best(best, budget)\n                        elif projection is False:\n                            optional = False\n                        else:\n                            optional = _wp_optional_allowance(budget, WITNESS_PROJECTION_TEST_ALLOWANCE)\n                        if optional and projection is not False and projection.prunes(i, j, a, b, budget):\n                            continue",
        "                    if (completed_exact >= WITNESS_PROJECTION_AFTER_COMPLETED\n                            and best is not None and best[0] > 0 and projection is not False):\n                        projection, projection_pruned = credit.attempt(projection, best, i, j, a, b)\n                        if projection_pruned:\n                            continue")
    text = _one(text, '                    if best is None:\n                        best,best_pair = candidate,pair\n                        projection = None',
        '                    if best is None:\n                        best,best_pair = candidate,pair\n                        best_floor = best[0] // best[1]\n                        projection = None')
    text = _one(text, '                        if comparison < 0 or comparison == 0 and pair < best_pair:\n                            best,best_pair = candidate,pair\n                            if projection is not None:',
        '                        if comparison < 0 or comparison == 0 and pair < best_pair:\n                            best,best_pair = candidate,pair\n                            best_floor = best[0] // best[1]\n                            if projection is not None:')
    ast.parse(text)
    return text.encode('utf8')


def roots():
    names = git('ls-tree', '--name-only', BASE).decode().splitlines()
    return ['human_eye_plugin', 'human_eye_module1_operators', *[n for n in names if n.endswith('.py') or n in ('pyproject.toml', 'README.md')]]


def build(arm):
    if arm not in ('A', 'F', 'G'):
        raise ValueError('A/F/G required')
    directory = PRIVATE / 'runtime' / arm
    repo, marker = directory / 'repo', directory / 'BUILD.json'
    if marker.exists():
        result = json.loads(marker.read_bytes())
        for ref in result['files']:
            current = artifact(ref['path'])
            if any(current[k] != ref[k] for k in ('bytes', 'sha256')):
                raise ValueError('built source changed')
        return result
    if repo.exists():
        raise ValueError('partial build retained; inspect before retry')
    start = time.perf_counter()
    selected = roots()
    repo.mkdir(parents=True, exist_ok=False)
    archive = git('archive', '--format=tar', BASE, '--', *selected)
    with tarfile.open(fileobj=io.BytesIO(archive), mode='r:') as bundle:
        for member in bundle:
            name = PurePosixPath(member.name)
            target = repo.joinpath(*name.parts).resolve()
            if (name.is_absolute() or '..' in name.parts or member.issym() or member.islnk()
                    or not target.is_relative_to(repo.resolve())):
                raise ValueError('unsafe Git archive member')
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            elif member.isfile():
                write_once(target, bundle.extractfile(member).read())
    baseline = []
    for entry in git('ls-tree', '-r', '-z', BASE, '--', *selected).split(b'\0'):
        if not entry:
            continue
        header, name = entry.split(b'\t', 1)
        mode, kind, expected = header.decode().split()
        if kind != 'blob':
            continue
        relative = name.decode()
        data = (repo / relative).read_bytes()
        if blob(data) != expected:
            raise ValueError('baseline Git blob differs')
        baseline.append({**artifact(repo / relative), 'relative_path': relative, 'blob': expected})
    original = (repo / KERNEL).read_bytes()
    if blob(original) != KERNEL_BLOB:
        raise ValueError('fixed A kernel differs')
    fresh(directory / 'EXTRACTION.json', {'arm': arm, 'baseline': BASE, 'repo': str(repo.resolve()), 'files': baseline})
    patches, own_patch = [], None
    if arm in ('F', 'G'):
        updated, ref = upstream(original, 'D')
        patches.append(ref)
        if arm == 'F':
            updated, ref = upstream(updated, 'F')
            patches.append(ref)
        else:
            changed = g_source(updated)
            ast.parse(changed)
            diff = ''.join(difflib.unified_diff(updated.decode().splitlines(keepends=True), changed.decode().splitlines(keepends=True),
                fromfile='a/' + KERNEL, tofile='b/' + KERNEL)).encode('utf8')
            if apply(updated, diff) != changed:
                raise ValueError('G patch did not roundtrip')
            own_patch = write_once(HERE / 'G.patch', diff)
            patches.append(own_patch)
            updated = changed
        (repo / KERNEL).write_bytes(updated)
    actual, changed = [], []
    for row in baseline:
        relative = row['relative_path']
        ref = artifact(repo / relative)
        actual_blob = blob((repo / relative).read_bytes())
        actual.append({**ref, 'relative_path': relative, 'baseline_blob': row['blob'], 'actual_blob': actual_blob})
        if actual_blob != row['blob']:
            changed.append(relative)
    if changed != ([] if arm == 'A' else [KERNEL]):
        raise ValueError('arm changed outside kernel')
    builder_raw = Path(__file__).read_bytes()
    builder = write_once(PRIVATE / 'build_sources' / (hashlib.sha256(builder_raw).hexdigest() + '.py'), builder_raw)
    result = {'schema': 'm6-031-isolated-runtime-v1', 'status': 'built', 'arm': arm, 'baseline_commit': BASE,
        'repo': str(repo.resolve()), 'files': actual, 'changed_modules': changed, 'patches': patches,
        'patch': own_patch if arm == 'G' else patches[-1] if patches else None,
        'builder_snapshot': builder, 'extraction': artifact(directory / 'EXTRACTION.json'),
        'source_installation': 'source-only isolated checkout; no wheel install',
        'built_at_UTC': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'wall_s': time.perf_counter() - start, 'Blender_started': False, 'Git_mutations': 0}
    fresh(marker, result)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--arms', nargs='+', choices=('A', 'F', 'G'), default=['A', 'F'])
    args = parser.parse_args()
    for arm in args.arms:
        result = build(arm)
        print(json.dumps({'arm': arm, 'repo': result['repo'], 'files': len(result['files']), 'status': result['status']}), flush=True)
