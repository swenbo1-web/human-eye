"""Build isolated A/O/D from fixed Git source; D is a leaf-only witness filter."""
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
PRIVATE = HERE / "private"
BASE = "ba79e2f1ca79f4651a3acaef90988fef9a1a9fc6"
KERNEL = "human_eye_plugin/surface_proximity.py"
KERNEL_BLOB = "e357a3b524cde950ee73d10df5f52e82903bfff1"
O_PATCH_REF = "42ea25deade1850b2d1a81f495d20f426b3d7e58:verification/m6_bvh_entry_qualification_024/patches/O.patch"
O_PATCH_SHA = "77a18268f4ecb421f99ba6070848dde2b9a580a7d6566eed9d6e8ba5c087dcef"
O_KERNEL_SHA = "a6ecb96d57c68312dd74004bfa3ab8b31a90117f39a182a4a423fab1edfa4d4d"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def artifact(path):
    path = Path(path).resolve(strict=True)
    raw = path.read_bytes()
    return {"path": str(path), "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def blob(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()


def write_once(path, raw):
    path = Path(path).resolve()
    if not path.is_relative_to(HERE):
        raise ValueError("029 output scope")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != raw:
            raise ValueError("existing source differs: " + str(path))
    else:
        with path.open("xb") as stream:
            stream.write(raw)
    return artifact(path)


def fresh(path, doc):
    return write_once(path, json.dumps(doc, ensure_ascii=False, indent=2, allow_nan=False).encode("utf8") + b"\n")


def apply(original, patch):
    rows = patch.decode("utf8").splitlines(keepends=True)
    if rows[:2] != ['--- a/' + KERNEL + '\n', '+++ b/' + KERNEL + '\n']:
        raise ValueError("kernel-only patch required")
    original = original.decode("utf8").splitlines(keepends=True)
    result, position, at = [], 0, 2
    while at < len(rows):
        match = re.match(r'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@', rows[at])
        if match is None:
            raise ValueError("bad patch hunk")
        target = int(match.group(1)) - 1
        if target < position:
            raise ValueError("overlapping patch hunks")
        result.extend(original[position:target])
        position, at = target, at + 1
        while at < len(rows) and not rows[at].startswith('@@ '):
            row = rows[at]
            if row[:1] in (' ', '-'):
                if position >= len(original) or original[position] != row[1:]:
                    raise ValueError("patch context differs")
                if row.startswith(' '):
                    result.append(original[position])
                position += 1
            elif row.startswith('+'):
                result.append(row[1:])
            else:
                raise ValueError("unsupported patch row")
            at += 1
    result.extend(original[position:])
    return ''.join(result).encode("utf8")


def original_o_patch():
    raw = git("show", O_PATCH_REF)
    if hashlib.sha256(raw).hexdigest() != O_PATCH_SHA:
        raise ValueError("024 original O patch changed")
    ref = write_once(HERE / "patches/O.patch", raw)
    ref.update(source=O_PATCH_REF, blob=git("rev-parse", O_PATCH_REF).decode().strip())
    return raw, ref


D_HELPERS = '''WITNESS_PROJECTION_AFTER_COMPLETED = 64
WITNESS_PROJECTION_BUILD_BITS = 256
WITNESS_PROJECTION_AXIS_BITS = 128
WITNESS_PROJECTION_SCRATCH_BITS = 512
WITNESS_PROJECTION_FIRST_ALLOWANCE = 100
WITNESS_PROJECTION_TEST_ALLOWANCE = 50


class _ProjectionUnavailable(Exception):
    """Only this optional local proof is unavailable; use original exact work."""


def _wp_optional_allowance(budget, amount):
    if MAX_WORK_UNITS - budget.counts['work_units'] >= amount:
        return True
    budget.counts['witness_projection_budget_deferrals'] = budget.counts.get('witness_projection_budget_deferrals', 0) + 1
    return False


def _wp_scalar(value, cap):
    if type(value) is not int or abs(value).bit_length() > min(cap, MAX_BITS):
        raise _ProjectionUnavailable('local_bits')
    return value


def _wp_add(a, b, cap, budget):
    budget.tick('witness_projection_arithmetic')
    cap = min(cap, _MAX_SCRATCH_BITS)
    _wp_scalar(a, cap)
    _wp_scalar(b, cap)
    if a == 0:
        return b
    if b == 0:
        return a
    if max(abs(a).bit_length(), abs(b).bit_length()) + 1 > cap:
        raise _ProjectionUnavailable('local_bits')
    return a + b


def _wp_mul(a, b, cap, budget):
    budget.tick('witness_projection_arithmetic')
    cap = min(cap, _MAX_SCRATCH_BITS)
    _wp_scalar(a, cap)
    _wp_scalar(b, cap)
    if a == 0 or b == 0:
        return 0
    if abs(a).bit_length() + abs(b).bit_length() > cap:
        raise _ProjectionUnavailable('local_bits')
    return a * b


def _wp_vector(value, budget):
    if type(value) not in (tuple, list) or len(value) != 3:
        raise _ProjectionUnavailable('descriptor')
    budget.tick('witness_projection_descriptor_components', 3)
    return tuple(_wp_scalar(x, WITNESS_PROJECTION_BUILD_BITS) for x in value)


def _wp_difference(a, b, budget):
    return tuple(_wp_add(x, -y, WITNESS_PROJECTION_BUILD_BITS, budget) for x, y in zip(a, b))


def _wp_descriptor_direction(descriptor, budget):
    """Positive-denominator symbolic form of point_b minus point_a."""
    if type(descriptor) not in (tuple, list) or not descriptor:
        raise _ProjectionUnavailable('descriptor')
    kind, *values = descriptor
    cap = WITNESS_PROJECTION_BUILD_BITS
    if kind == 'points' and len(values) == 2:
        return _wp_difference(_wp_vector(values[1], budget), _wp_vector(values[0], budget), budget)
    if kind == 'face' and len(values) == 5:
        point, normal, height, squared, reverse = values
        normal = _wp_vector(normal, budget)
        budget.tick('witness_projection_descriptor_components', 2)
        height, squared = _wp_scalar(height, cap), _wp_scalar(squared, cap)
        if squared <= 0 or type(reverse) is not bool:
            raise _ProjectionUnavailable('descriptor')
        sign = (1 if reverse else -1) * ((height > 0) - (height < 0))
        budget.tick('witness_projection_arithmetic', 3)
        return tuple(sign * x for x in normal)
    if kind == 'edge' and len(values) == 6:
        point, start, delta, parameter, squared, reverse = values
        point, start, delta = (_wp_vector(p, budget) for p in (point, start, delta))
        budget.tick('witness_projection_descriptor_components', 2)
        parameter, squared = _wp_scalar(parameter, cap), _wp_scalar(squared, cap)
        if squared <= 0 or type(reverse) is not bool:
            raise _ProjectionUnavailable('descriptor')
        difference = _wp_difference(start, point, budget)
        axis = tuple(_wp_add(_wp_mul(x, squared, cap, budget), _wp_mul(v, parameter, cap, budget), cap, budget)
                     for x, v in zip(difference, delta))
        if reverse:
            budget.tick('witness_projection_arithmetic', 3)
            axis = tuple(-x for x in axis)
        return axis
    if kind == 'edges' and len(values) == 7:
        a, b, u, v, s, t, denominator = values
        a, b, u, v = (_wp_vector(p, budget) for p in (a, b, u, v))
        budget.tick('witness_projection_descriptor_components', 3)
        s, t, denominator = (_wp_scalar(x, cap) for x in (s, t, denominator))
        if denominator <= 0:
            raise _ProjectionUnavailable('descriptor')
        difference = _wp_difference(b, a, budget)
        return tuple(_wp_add(_wp_add(_wp_mul(x, denominator, cap, budget),
                         _wp_mul(y, t, cap, budget), cap, budget),
                         -_wp_mul(z, s, cap, budget), cap, budget)
                     for x, y, z in zip(difference, v, u))
    raise _ProjectionUnavailable('descriptor')


class _WitnessProjection:
    """One actual-best epoch, one primitive axis, two lazy source-row maps."""
    @classmethod
    def from_best(cls, best, budget):
        budget.tick('witness_projection_direction_builds')
        try:
            if (type(best) not in (tuple, list) or len(best) != 3
                    or type(best[0]) is not int or type(best[1]) is not int
                    or best[0] <= 0 or best[1] <= 0):
                raise _ProjectionUnavailable('descriptor')
            axis = _wp_descriptor_direction(best[2], budget)
            budget.tick('witness_projection_arithmetic', 3)
            divisor = math.gcd(*axis)
            if not divisor:
                raise _ProjectionUnavailable('zero_axis')
            budget.tick('witness_projection_arithmetic', 3)
            axis = tuple(x // divisor for x in axis)
            if any(abs(x).bit_length() > WITNESS_PROJECTION_AXIS_BITS for x in axis):
                raise _ProjectionUnavailable('local_bits')
            cap = WITNESS_PROJECTION_SCRATCH_BITS
            squared = 0
            for x in axis:
                squared = _wp_add(squared, _wp_mul(x, x, cap, budget), cap, budget)
            numerator, denominator = (_wp_scalar(x, cap) for x in best[:2])
            product = _wp_mul(squared, numerator, cap, budget)
            budget.tick('witness_projection_arithmetic', 2)
            cutoff = math.isqrt(product // denominator)
        except _ProjectionUnavailable as exc:
            label = {'descriptor': 'descriptor', 'zero_axis': 'zero_axis', 'local_bits': 'local_limit'}[str(exc)]
            name = 'witness_projection_' + label + '_skips'
            budget.counts[name] = budget.counts.get(name, 0) + 1
            return False
        budget.tick('witness_projection_directions')
        # One real cache epoch will be released, either on best replacement or
        # query return. Charge its release now rather than after exact work may
        # have used the final original budget unit. There is no refund/reset.
        budget.tick('witness_projection_epoch_release_units')
        self = cls.__new__(cls)
        self.best = best
        self.axis = axis
        self.norm_squared = squared
        self.cutoff = cutoff
        self.epoch = budget.counts['witness_projection_directions']
        self.intervals = ({}, {})
        return self

    def interval(self, side, row, triangle, budget):
        budget.tick('witness_projection_cache_lookups')
        cache = self.intervals[side]
        if row in cache:
            budget.counts['witness_projection_cache_hits'] = budget.counts.get('witness_projection_cache_hits', 0) + 1
            return cache[row]
        cap = WITNESS_PROJECTION_SCRATCH_BITS
        try:
            values = []
            for point in triangle[0]:
                budget.tick('witness_projection_vertex_dots')
                total = 0
                for x, n in zip(point, self.axis):
                    total = _wp_add(total, _wp_mul(x, n, cap, budget), cap, budget)
                values.append(total)
            interval = min(values), max(values)
        except _ProjectionUnavailable:
            budget.counts['witness_projection_local_limit_skips'] = budget.counts.get('witness_projection_local_limit_skips', 0) + 1
            interval = False
        budget.tick('witness_projection_intervals_built')
        cache[row] = interval
        return interval

    def prunes(self, i, j, a, b, budget):
        budget.tick('witness_projection_tests')
        left = self.interval(0, i, a, budget)
        right = self.interval(1, j, b, budget)
        if left is False or right is False:
            return False
        try:
            gap = max(_wp_add(left[0], -right[1], WITNESS_PROJECTION_SCRATCH_BITS, budget),
                      _wp_add(right[0], -left[1], WITNESS_PROJECTION_SCRATCH_BITS, budget), 0)
        except _ProjectionUnavailable:
            budget.counts['witness_projection_local_limit_skips'] = budget.counts.get('witness_projection_local_limit_skips', 0) + 1
            return False
        if gap > self.cutoff:
            budget.counts['witness_projection_pruned_pairs'] = budget.counts.get('witness_projection_pruned_pairs', 0) + 1
            return True
        return False


'''


def _one(text, old, new):
    if text.count(old) != 1:
        raise ValueError('fixed D source anchor is not unique: ' + old[:90])
    return text.replace(old, new, 1)


def d_source(original):
    text = original.decode('utf8')
    text = _one(text, 'def _nearest_tree(prepared, roots, budget, witness_pair=None):',
                D_HELPERS + 'def _nearest_tree(prepared, roots, budget, witness_pair=None):')
    text = _one(text, '    best = best_pair = None\n    while pending:',
                '    best = best_pair = None\n    completed_exact = 0\n    projection = None\n    while pending:')
    text = _one(text, '                    pair = (i,j)\n                    candidate = _nearest_pair',
        "                    if (completed_exact >= WITNESS_PROJECTION_AFTER_COMPLETED\n                            and best is not None and best[0] > 0):\n                        if projection is None:\n                            optional = _wp_optional_allowance(budget, WITNESS_PROJECTION_FIRST_ALLOWANCE)\n                            if optional:\n                                projection = _WitnessProjection.from_best(best, budget)\n                        elif projection is False:\n                            optional = False\n                        else:\n                            optional = _wp_optional_allowance(budget, WITNESS_PROJECTION_TEST_ALLOWANCE)\n                        if optional and projection is not False and projection.prunes(i, j, a, b, budget):\n                            continue\n                    pair = (i,j)\n                    candidate = _nearest_pair")
    text = _one(text, '                                              budget,planes)\n                    if best is None:',
                "                                              budget,planes)\n                    completed_exact += 1\n                    budget.counts['witness_projection_completed_exact'] = completed_exact\n                    if best is None:")
    text = _one(text, '                    if best is None:\n                        best,best_pair = candidate,pair',
                '                    if best is None:\n                        best,best_pair = candidate,pair\n                        projection = None')
    text = _one(text, '                        if comparison < 0 or comparison == 0 and pair < best_pair:\n                            best,best_pair = candidate,pair',
        "                        if comparison < 0 or comparison == 0 and pair < best_pair:\n                            best,best_pair = candidate,pair\n                            if projection is not None:\n                                budget.counts['witness_projection_invalidations'] = budget.counts.get('witness_projection_invalidations', 0) + 1\n                            projection = None")
    ast.parse(text)
    return text.encode('utf8')


def source_roots():
    names = git("ls-tree", "--name-only", BASE).decode().splitlines()
    return ["human_eye_plugin", "human_eye_module1_operators", *[name for name in names if name.endswith(".py") or name in ("pyproject.toml", "README.md")]]


def build(arm, *, refresh_draft=False):
    if arm not in ("A", "O", "D"):
        raise ValueError("A/O/D required")
    directory = PRIVATE / "runtime" / arm
    repo = directory / "repo"
    marker = directory / "BUILD.json"
    if marker.exists():
        result = json.loads(marker.read_bytes())
        for ref in result["files"]:
            current = artifact(ref["path"])
            if any(current[k] != ref[k] for k in ("bytes", "sha256")):
                raise ValueError("built source changed")
        if not refresh_draft:
            return result
        if arm != 'D':
            raise ValueError('only the pre-freeze D draft may be refreshed')
        history = PRIVATE / 'drafts' / artifact(marker)['sha256']
        history.mkdir(parents=True, exist_ok=False)
        (history / 'BUILD.json').write_bytes(marker.read_bytes())
        (history / 'surface_proximity.py').write_bytes((repo / KERNEL).read_bytes())
        (history / 'D.patch').write_bytes((HERE / 'D.patch').read_bytes())
        notes = HERE / 'KERNEL_CONTROL_NOTES.md'
        if notes.exists():
            (history / notes.name).write_bytes(notes.read_bytes())
        original = git('show', BASE + ':' + KERNEL)
        updated = d_source(original)
        diff = ''.join(difflib.unified_diff(original.decode().splitlines(keepends=True), updated.decode().splitlines(keepends=True),
                       fromfile='a/' + KERNEL, tofile='b/' + KERNEL)).encode('utf8')
        if apply(original, diff) != updated:
            raise ValueError('refreshed D patch did not roundtrip')
        (HERE / 'D.patch').write_bytes(diff)
        (repo / KERNEL).write_bytes(updated)
        for row in result['files']:
            if row['relative_path'] == KERNEL:
                row.update(artifact(repo / KERNEL))
                row['actual_blob'] = blob(updated)
        build_raw = Path(__file__).read_bytes()
        result.update(patch=artifact(HERE / 'D.patch'),
            builder_snapshot=write_once(PRIVATE / 'build_sources' / (hashlib.sha256(build_raw).hexdigest() + '.py'), build_raw),
            built_at_UTC=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), previous_pre_freeze_draft=artifact(history / 'BUILD.json'))
        marker.write_bytes(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False).encode('utf8') + b'\n')
        return result
    started = time.perf_counter()
    if repo.exists():
        raise ValueError("partial build retained; inspect before retry")
    roots = source_roots()
    repo.mkdir(parents=True, exist_ok=False)
    with tarfile.open(fileobj=io.BytesIO(git("archive", "--format=tar", BASE, "--", *roots)), mode="r:") as archive:
        for member in archive:
            name = PurePosixPath(member.name)
            target = repo.joinpath(*name.parts).resolve()
            if (name.is_absolute() or '..' in name.parts or member.issym() or member.islnk()
                    or not target.is_relative_to(repo.resolve())):
                raise ValueError("unsafe Git archive member")
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            elif member.isfile():
                write_once(target, archive.extractfile(member).read())
    baseline = []
    for row in git("ls-tree", "-r", "-z", BASE, "--", *roots).split(b'\0'):
        if not row:
            continue
        header, name = row.split(b'\t', 1)
        mode, kind, expected = header.decode().split()
        if kind != 'blob':
            continue
        relative = name.decode()
        raw = (repo / relative).read_bytes()
        if blob(raw) != expected:
            raise ValueError("baseline Git blob differs")
        baseline.append({**artifact(repo / relative), "relative_path": relative, "blob": expected})
    if blob((repo / KERNEL).read_bytes()) != KERNEL_BLOB:
        raise ValueError("fixed A kernel differs")
    fresh(directory / 'EXTRACTION.json', {"arm": arm, "baseline": BASE, "repo": str(repo.resolve()), "files": baseline})
    original = (repo / KERNEL).read_bytes()
    patch = None
    if arm == 'O':
        raw, patch = original_o_patch()
        updated = apply(original, raw)
        if hashlib.sha256(updated).hexdigest() != O_KERNEL_SHA:
            raise ValueError("024 O reconstruction differs")
        (repo / KERNEL).write_bytes(updated)
    elif arm == 'D':
        updated = d_source(original)
        ast.parse(updated)
        diff = ''.join(difflib.unified_diff(original.decode().splitlines(keepends=True), updated.decode().splitlines(keepends=True),
                       fromfile='a/' + KERNEL, tofile='b/' + KERNEL)).encode('utf8')
        if apply(original, diff) != updated:
            raise ValueError("D patch did not roundtrip")
        patch = write_once(HERE / 'D.patch', diff)
        (repo / KERNEL).write_bytes(updated)
    actual, changed = [], []
    for row in baseline:
        relative = row['relative_path']
        current = artifact(repo / relative)
        current_blob = blob((repo / relative).read_bytes())
        actual.append({**current, 'relative_path': relative, 'baseline_blob': row['blob'], 'actual_blob': current_blob})
        if current_blob != row['blob']:
            changed.append(relative)
    if changed != ([] if arm == 'A' else [KERNEL]):
        raise ValueError("arm differential escaped kernel")
    build_raw = Path(__file__).read_bytes()
    builder = write_once(PRIVATE / 'build_sources' / (hashlib.sha256(build_raw).hexdigest() + '.py'), build_raw)
    result = {'schema': 'm6-029-isolated-runtime-v1', 'status': 'built', 'arm': arm, 'baseline_commit': BASE,
        'repo': str(repo.resolve()), 'files': actual, 'changed_modules': changed, 'patch': patch,
        'builder_snapshot': builder, 'extraction': artifact(directory / 'EXTRACTION.json'),
        'source_installation': 'source-only isolated checkout; no wheel install',
        'built_at_UTC': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'wall_s': time.perf_counter() - started, 'Blender_started': False, 'Git_mutations': 0}
    fresh(marker, result)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--arms', nargs='+', choices=('A', 'O', 'D'), default=['A', 'O'])
    parser.add_argument('--refresh-draft', action='store_true', help='Explicit pre-freeze D-only refresh retaining previous raw source and receipts')
    args = parser.parse_args()
    for arm in args.arms:
        result = build(arm, refresh_draft=args.refresh_draft)
        print(json.dumps({'arm': arm, 'repo': result['repo'], 'files': len(result['files']), 'status': result['status']}), flush=True)
