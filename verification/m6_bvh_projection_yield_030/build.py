"""Rebuild fixed A, unchanged 029 D, and the sole query-local no-yield F patch."""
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
D_PATCH_SOURCE = "fd6ef0ac623a98761a5503029b3580e762c7ab9e:verification/m6_bvh_witness_projection_029/D.patch"
D_PATCH_SHA = "da13400ea4a4d359e64472429c25f4499d94c9424200329bcbcb781fac291711"
D_KERNEL_SHA = "4788d538081bd8337bc1e20bd39abb11739f89e1b86c556e8f34be8e73f09950"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def artifact(path):
    path = Path(path).resolve(strict=True)
    data = path.read_bytes()
    return {"path": str(path), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def write_once(path, data):
    path = Path(path).resolve()
    if not path.is_relative_to(HERE):
        raise ValueError("030 output escaped owned directory")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError("retained output changed: " + str(path))
    else:
        with path.open("xb") as stream:
            stream.write(data)
    return artifact(path)


def fresh(path, value):
    return write_once(path, json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False).encode("utf8") + b"\n")


def apply(original, patch):
    rows = patch.decode("utf8").splitlines(keepends=True)
    if rows[:2] != ['--- a/' + KERNEL + '\n', '+++ b/' + KERNEL + '\n']:
        raise ValueError("single kernel patch required")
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


def d_source(original):
    patch = git('show', D_PATCH_SOURCE)
    if hashlib.sha256(patch).hexdigest() != D_PATCH_SHA:
        raise ValueError("original 029 D patch differs")
    ref = write_once(HERE / 'patches/D.patch', patch)
    ref.update(source=D_PATCH_SOURCE, blob=git('rev-parse', D_PATCH_SOURCE).decode().strip())
    updated = apply(original, patch)
    if hashlib.sha256(updated).hexdigest() != D_KERNEL_SHA:
        raise ValueError("unchanged D kernel reconstruction differs")
    return updated, ref


def _one(text, old, new):
    if text.count(old) != 1:
        raise ValueError("frozen F anchor is not unique: " + old[:100])
    return text.replace(old, new, 1)


def f_source(original_d):
    text = original_d.decode('utf8')
    text = _one(text, '    completed_exact = 0\n    projection = None\n    while pending:',
        '    completed_exact = 0\n    projection = None\n    projection_disabled = False\n    projection_yield_baseline = None\n    while pending:')
    text = _one(text, '                    if (completed_exact >= WITNESS_PROJECTION_AFTER_COMPLETED\n                            and best is not None and best[0] > 0):',
        '                    if (completed_exact >= WITNESS_PROJECTION_AFTER_COMPLETED\n                            and not projection_disabled and best is not None and best[0] > 0):')
    text = _one(text, '                        if optional and projection is not False and projection.prunes(i, j, a, b, budget):\n                            continue',
        "                        if optional and projection is not False:\n                            if projection_yield_baseline is None:\n                                projection_yield_baseline = (budget.counts.get('witness_projection_tests', 0),\n                                    budget.counts.get('witness_projection_pruned_pairs', 0))\n                            if projection.prunes(i, j, a, b, budget):\n                                continue\n                            query_tests = budget.counts['witness_projection_tests'] - projection_yield_baseline[0]\n                            query_prunes = budget.counts.get('witness_projection_pruned_pairs', 0) - projection_yield_baseline[1]\n                            if query_tests >= 32 and query_prunes == 0:\n                                projection_disabled = True\n                                projection = None\n                                budget.counts['witness_projection_no_yield_stops'] = 1\n                                budget.counts['witness_projection_no_yield_stop_tests'] = query_tests")
    text = _one(text, '    projection_yield_baseline = None\n    while pending:',
        '    projection_yield_baseline = None\n    projection_had_yield = False\n    while pending:')
    text = _one(text, '                            if projection.prunes(i, j, a, b, budget):\n                                continue',
        '                            if projection.prunes(i, j, a, b, budget):\n                                projection_had_yield = True\n                                continue')
    text = _one(text,
        "                            query_tests = budget.counts['witness_projection_tests'] - projection_yield_baseline[0]\n                            query_prunes = budget.counts.get('witness_projection_pruned_pairs', 0) - projection_yield_baseline[1]\n                            if query_tests >= 32 and query_prunes == 0:\n                                projection_disabled = True\n                                projection = None\n                                budget.counts['witness_projection_no_yield_stops'] = 1\n                                budget.counts['witness_projection_no_yield_stop_tests'] = query_tests",
        "                            if not projection_had_yield:\n                                query_tests = budget.counts['witness_projection_tests'] - projection_yield_baseline[0]\n                                query_prunes = budget.counts.get('witness_projection_pruned_pairs', 0) - projection_yield_baseline[1]\n                                if query_tests >= 32 and query_prunes == 0:\n                                    projection_disabled = True\n                                    projection = None\n                                    budget.counts['witness_projection_no_yield_stops'] = 1\n                                    budget.counts['witness_projection_no_yield_stop_tests'] = query_tests")
    ast.parse(text)
    old_ast = ast.parse(original_d)
    new_ast = ast.parse(text)
    old_functions = {n.name: ast.dump(n, include_attributes=False) for n in old_ast.body if isinstance(n, ast.FunctionDef)}
    new_functions = {n.name: ast.dump(n, include_attributes=False) for n in new_ast.body if isinstance(n, ast.FunctionDef)}
    if [name for name in old_functions if old_functions[name] != new_functions[name]] != ['_nearest_tree']:
        raise ValueError("F changed outside the sole intended existing function")
    if any(ast.dump(a, include_attributes=False) != ast.dump(b, include_attributes=False)
           for a, b in zip(old_ast.body, new_ast.body) if not isinstance(a, ast.FunctionDef)):
        raise ValueError("F changed caps, classes or other module state")
    return text.encode('utf8')


def source_roots():
    names = git('ls-tree', '--name-only', BASE).decode().splitlines()
    return ['human_eye_plugin', 'human_eye_module1_operators', *[n for n in names if n.endswith('.py') or n in ('pyproject.toml', 'README.md')]]


def build(arm, *, refresh_f_draft=False):
    if arm not in ('A', 'D', 'F'):
        raise ValueError('A/D/F required')
    directory = PRIVATE / 'runtime' / arm
    repo = directory / 'repo'
    marker = directory / 'BUILD.json'
    if marker.exists():
        result = json.loads(marker.read_bytes())
        for ref in result['files']:
            now = artifact(ref['path'])
            if any(now[k] != ref[k] for k in ('bytes', 'sha256')):
                raise ValueError('built source changed')
        if not refresh_f_draft:
            return result
        if arm != 'F':
            raise ValueError('only pre-freeze F may be refreshed')
        history = PRIVATE / 'drafts' / artifact(marker)['sha256']
        history.mkdir(parents=True, exist_ok=False)
        (history / 'BUILD.json').write_bytes(marker.read_bytes())
        (history / 'surface_proximity.py').write_bytes((repo / KERNEL).read_bytes())
        (history / 'F.patch').write_bytes((HERE / 'F.patch').read_bytes())
        original_d, upstream = d_source(git('show', BASE + ':' + KERNEL))
        updated = f_source(original_d)
        diff = ''.join(difflib.unified_diff(original_d.decode().splitlines(keepends=True), updated.decode().splitlines(keepends=True),
            fromfile='a/' + KERNEL, tofile='b/' + KERNEL)).encode('utf8')
        if apply(original_d, diff) != updated:
            raise ValueError('refreshed F patch did not roundtrip')
        (HERE / 'F.patch').write_bytes(diff)
        (repo / KERNEL).write_bytes(updated)
        for ref in result['files']:
            if ref['relative_path'] == KERNEL:
                ref.update(artifact(repo / KERNEL))
                ref['actual_blob'] = blob(updated)
        raw = Path(__file__).read_bytes()
        result.update(patch=artifact(HERE / 'F.patch'), upstream_029_patch=upstream,
            builder_snapshot=write_once(PRIVATE / 'build_sources' / (hashlib.sha256(raw).hexdigest() + '.py'), raw),
            previous_pre_freeze_draft={name: artifact(history / name) for name in ('BUILD.json', 'F.patch', 'surface_proximity.py')},
            built_at_UTC=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
        marker.write_bytes(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False).encode('utf8') + b'\n')
        return result
    if repo.exists():
        raise ValueError('partial draft retained; inspect before retry')
    started = time.perf_counter()
    roots = source_roots()
    repo.mkdir(parents=True, exist_ok=False)
    archive = git('archive', '--format=tar', BASE, '--', *roots)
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
    for entry in git('ls-tree', '-r', '-z', BASE, '--', *roots).split(b'\0'):
        if not entry:
            continue
        header, name = entry.split(b'\t', 1)
        mode, kind, expected = header.decode().split()
        if kind != 'blob':
            continue
        relative = name.decode()
        raw = (repo / relative).read_bytes()
        if blob(raw) != expected:
            raise ValueError('baseline Git blob differs')
        baseline.append({**artifact(repo / relative), 'relative_path': relative, 'blob': expected})
    original = (repo / KERNEL).read_bytes()
    if blob(original) != KERNEL_BLOB:
        raise ValueError('fixed A kernel differs')
    fresh(directory / 'EXTRACTION.json', {'arm': arm, 'baseline': BASE, 'repo': str(repo.resolve()), 'files': baseline})
    patch = upstream = None
    if arm in ('D', 'F'):
        updated, upstream = d_source(original)
        patch = upstream
        if arm == 'F':
            f_updated = f_source(updated)
            diff = ''.join(difflib.unified_diff(updated.decode().splitlines(keepends=True), f_updated.decode().splitlines(keepends=True),
                fromfile='a/' + KERNEL, tofile='b/' + KERNEL)).encode('utf8')
            if apply(updated, diff) != f_updated:
                raise ValueError('F patch did not roundtrip')
            patch = write_once(HERE / 'F.patch', diff)
            updated = f_updated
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
        raise ValueError('arm source differential escaped kernel')
    builder_raw = Path(__file__).read_bytes()
    builder = write_once(PRIVATE / 'build_sources' / (hashlib.sha256(builder_raw).hexdigest() + '.py'), builder_raw)
    result = {'schema': 'm6-030-isolated-runtime-v1', 'status': 'built', 'arm': arm, 'baseline_commit': BASE,
        'repo': str(repo.resolve()), 'files': actual, 'changed_modules': changed, 'patch': patch,
        'upstream_029_patch': upstream, 'builder_snapshot': builder, 'extraction': artifact(directory / 'EXTRACTION.json'),
        'source_installation': 'source-only isolated checkout; no wheel install',
        'F_change': 'query-local stop after 32 actual projection tests and zero cumulative prunes; no extra work ticks or refunds' if arm == 'F' else None,
        'built_at_UTC': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'wall_s': time.perf_counter() - started, 'Blender_started': False, 'Git_mutations': 0}
    fresh(marker, result)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--arms', nargs='+', choices=('A', 'D', 'F'), default=['A', 'D', 'F'])
    parser.add_argument('--refresh-f-draft', action='store_true', help='Explicit pre-freeze F-only refresh, retaining prior source/patch/receipt')
    args = parser.parse_args()
    for arm in args.arms:
        result = build(arm, refresh_f_draft=args.refresh_f_draft)
        print(json.dumps({'arm': arm, 'repo': result['repo'], 'files': len(result['files']), 'status': result['status']}), flush=True)
