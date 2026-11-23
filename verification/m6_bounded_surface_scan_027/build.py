"""Extract byte-verified ba79e2f1 A/B runtimes and rebuild the bounded-scan patch."""
from __future__ import annotations

import argparse
import ast
import difflib
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import subprocess
import tarfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PRIVATE = HERE / "private"
BASE = "ba79e2f1ca79f4651a3acaef90988fef9a1a9fc6"
CHANGED = ("human_eye_plugin/surface_proximity.py", "human_eye_plugin/task_query.py",
           "human_eye_plugin/scene_cache.py", "human_eye_plugin/surface_scan.py")


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def artifact(path):
    path = Path(path).resolve(strict=True)
    raw = path.read_bytes()
    return {"path": str(path), "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def fresh(path, value):
    path = Path(path).resolve()
    if not path.is_relative_to(HERE):
        raise ValueError("027 output scope")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False).encode("utf8") + b"\n")
    return artifact(path)


def roots():
    names = git("ls-tree", "--name-only", BASE).decode().splitlines()
    return ["human_eye_plugin", "human_eye_module1_operators", *[name for name in names
            if name.endswith(".py") or name in ("pyproject.toml", "README.md")]]


def extract(arm):
    if arm not in ("A", "B"):
        raise ValueError("A/B required")
    directory = PRIVATE / "runtime" / arm
    repo = directory / "repo"
    if repo.exists():
        document = json.loads((directory / "EXTRACTION.json").read_bytes())
        built = json.loads((directory / "BUILD.json").read_bytes()) if (directory / "BUILD.json").exists() else None
        for row in document["files"]:
            ref = built["sources"].get(row["relative_path"], row) if built else row
            actual = artifact(repo / row["relative_path"])
            if any(actual[k] != ref[k] for k in ("sha256", "bytes")):
                raise ValueError("existing isolated source changed: " + row["relative_path"])
        return document
    started = time.perf_counter()
    selected = roots()
    archive = git("archive", "--format=tar", BASE, "--", *selected)
    repo.mkdir(parents=True, exist_ok=False)
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as bundle:
        for item in bundle:
            name = PurePosixPath(item.name)
            target = repo.joinpath(*name.parts).resolve()
            if (name.is_absolute() or ".." in name.parts or item.issym() or item.islnk()
                    or not target.is_relative_to(repo.resolve())):
                raise ValueError("unsafe Git archive member")
            if item.isdir():
                target.mkdir(parents=True, exist_ok=True)
            elif item.isfile():
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("xb") as stream:
                    stream.write(bundle.extractfile(item).read())
    rows = []
    for entry in git("ls-tree", "-r", "-z", BASE, "--", *selected).split(b"\0"):
        if not entry:
            continue
        header, relative = entry.split(b"\t", 1)
        mode, kind, blob = header.decode().split()
        if kind != "blob":
            continue
        relative = relative.decode("utf8")
        raw = (repo / relative).read_bytes()
        if hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() != blob:
            raise ValueError("Git object extraction differs: " + relative)
        rows.append({"relative_path": relative, "git_blob": blob, "bytes": len(raw),
                     "sha256": hashlib.sha256(raw).hexdigest()})
    result = {"status": "baseline_sources_extracted", "arm": arm, "baseline_commit": BASE,
              "repo": str(repo.resolve()), "source_roots": selected, "files": rows,
              "wall_s": time.perf_counter() - started, "Git_mutations": 0, "Blender_started": False}
    fresh(directory / "EXTRACTION.json", result)
    return result


NEGATIVE_TYPE = '''class _SurfaceScanNegative:
    """Private completed d>threshold proof, never a measured distance."""
    __slots__ = ('threshold_key', 'work')

    def __init__(self, threshold_key, work=None):
        self.threshold_key = tuple(threshold_key)
        self.work = {} if work is None else dict(work)

    def _cache_payload(self):
        return {'_surface_scan_negative_v1': list(self.threshold_key)}

    @classmethod
    def _from_cache(cls, value):
        if type(value) is not dict or set(value) != {'_surface_scan_negative_v1'}:
            return None
        key = value['_surface_scan_negative_v1']
        if (type(key) is not list or len(key) != 3 or any(type(x) is not int for x in key)
                or key[0] < 0 or key[1] <= 0 or key[0].bit_length() > MAX_BITS
                or key[1].bit_length() > MAX_BITS):
            raise ValueError('Invalid private surface scan negative proof')
        return cls(key)


'''


def _one(text, old, new):
    if text.count(old) != 1:
        raise ValueError("fixed source anchor is not unique: " + old[:100])
    return text.replace(old, new, 1)


def _function(text, name, change):
    nodes = [n for n in ast.walk(ast.parse(text)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name]
    if len(nodes) != 1:
        raise ValueError("fixed function is not unique: " + name)
    node = nodes[0]
    lines = text.splitlines(keepends=True)
    old = ''.join(lines[node.lineno - 1:node.end_lineno])
    new = change(old)
    if new == old:
        raise ValueError("function transform did nothing: " + name)
    return ''.join(lines[:node.lineno - 1]) + new + ''.join(lines[node.end_lineno:])


def _kernel(text):
    text = _one(text, 'class _DomainError(ValueError):\n    pass\n\n\n',
                'class _DomainError(ValueError):\n    pass\n\n\n' + NEGATIVE_TYPE)
    def linear(old):
        old = _one(old, 'def _nearest_linear(prepared, budget, witness_pair=None):',
                   'def _nearest_linear(prepared, budget, witness_pair=None, *, _search_bound=None):')
        old = _one(old, "            if best is not None:\n                budget.tick('aabb_bound_tests')",
                   "            limit = best if best is not None else _search_bound\n            if limit is not None:\n                budget.tick('aabb_bound_tests')")
        old = _one(old, '_aabb_exceeds_best(left[4], right[4], best)', '_aabb_exceeds_best(left[4], right[4], limit)')
        old = _one(old, "            if witness_pair is not None and candidate is not best:\n                witness_pair[:] = (i, j)\n            best = candidate\n            if best[0] == 0:",
            "            if (candidate is not None and (_search_bound is None\n                    or candidate[0] * _search_bound[1] <= _search_bound[0] * candidate[1])):\n                if witness_pair is not None and candidate is not best:\n                    witness_pair[:] = (i, j)\n                best = candidate\n            if best is not None and best[0] == 0:")
        return _one(old, 'candidate is not None and (_search_bound is None',
                    'candidate is not None and (best is not None or _search_bound is None')
    text = _function(text, '_nearest_linear', linear)
    def tree(old):
        old = _one(old, 'def _nearest_tree(prepared, roots, budget, witness_pair=None):',
                   'def _nearest_tree(prepared, roots, budget, witness_pair=None, *, _search_bound=None):')
        old = _one(old, "        if best is not None:\n            budget.tick('aabb_bound_tests')",
                   "        limit = best if best is not None else _search_bound\n        if limit is not None:\n            budget.tick('aabb_bound_tests')")
        old = _one(old, '_aabb_exceeds_best(zip(left[0], left[1]), zip(right[0], right[1]), best)',
                   '_aabb_exceeds_best(zip(left[0], left[1]), zip(right[0], right[1]), limit)')
        old = _one(old, "                    if best is not None:\n                        budget.tick('aabb_bound_tests')",
                   "                    limit = best if best is not None else _search_bound\n                    if limit is not None:\n                        budget.tick('aabb_bound_tests')")
        old = _one(old, '_aabb_exceeds_best(a[4], b[4], best)', '_aabb_exceeds_best(a[4], b[4], limit)')
        old = _one(old, '_triangle_plane_bounds(a,b,best,budget)', '_triangle_plane_bounds(a,b,limit,budget)')
        old = _one(old, '                    if best is None:\n                        best,best_pair = candidate,pair',
            '                    if (candidate is None or (_search_bound is not None\n                            and candidate[0] * _search_bound[1] > _search_bound[0] * candidate[1])):\n                        continue\n                    if best is None:\n                        best,best_pair = candidate,pair')
        return _one(old, 'candidate is None or (_search_bound is not None',
                    'candidate is None or (best is None and _search_bound is not None')
    text = _function(text, '_nearest_tree', tree)
    def nearest(old):
        old = _one(old, 'prepared_holder=None, witness_pair=None):', 'prepared_holder=None, witness_pair=None, _search_bound=None):')
        old = _one(old, '_nearest_linear(prepared, budget, witness_pair)', '_nearest_linear(prepared, budget, witness_pair, _search_bound=_search_bound)')
        old = _one(old, '_nearest_tree(prepared, roots, budget, witness_pair)', '_nearest_tree(prepared, roots, budget, witness_pair, _search_bound=_search_bound)')
        return old
    text = _function(text, '_nearest', nearest)
    def measure(old):
        old = _one(old, '_prepared_holder=None):', '_prepared_holder=None, _scan_threshold_m=None):')
        old = _one(old, '        if contact is None:\n            trees = None',
            "        scan_key = search_bound = None\n        if _scan_threshold_m is not None:\n            if (type(_scan_threshold_m) not in (int, float)\n                    or not math.isfinite(float(_scan_threshold_m)) or _scan_threshold_m < 0):\n                raise ValueError('Invalid private surface scan threshold')\n            threshold = Fraction.from_float(float(_scan_threshold_m))\n            scan_key = _exact_distance_key(threshold.numerator ** 2, 1, threshold.denominator)\n            squared = _bounded((threshold * factor) ** 2)\n            search_bound = (squared.numerator, squared.denominator)\n        if contact is None:\n            trees = None")
        old = _one(old, '            numerator, denominator, descriptor = _nearest(prepared, budget, prepared_trees=trees,\n                                                         prepared_holder=_prepared_holder,\n                                                         witness_pair=witness_pair)',
            "            answer = _nearest(prepared, budget, prepared_trees=trees,\n                              prepared_holder=_prepared_holder, witness_pair=witness_pair,\n                              _search_bound=search_bound)\n            if answer is None:\n                if scan_key is None:\n                    raise ArithmeticError('Unbounded surface query found no source witness')\n                checkpoint('surface_proximity_publish')\n                negative = _SurfaceScanNegative(scan_key, budget.counts)\n                checkpoint('surface_proximity_complete')\n                return negative\n            numerator, denominator, descriptor = answer")
        return _one(old, '            squared = _bounded((threshold * factor) ** 2)\n            search_bound = (squared.numerator, squared.denominator)',
            "            try:\n                squared = _bounded((threshold * factor) ** 2)\n                search_bound = (squared.numerator, squared.denominator)\n            except _DomainError as bound_error:\n                budget.counts['scan_bound_fallback'] = str(bound_error)")
    return _function(text, 'measure_surface_proximity', measure)


def _task_query(text):
    def pair(old):
        old = _one(old, '_surface_scan=False, witness_capture=None):', '_surface_scan=False, witness_capture=None, _scan_threshold_m=None):')
        old = _one(old, '        return measure_surface_proximity(left, right, checkpoint, diagnostics=surface_work, **options)',
            "        if _scan_threshold_m is not None:\n            if not _surface_scan:\n                raise ValueError('Bounded surface computation is scan-only')\n            options['_scan_threshold_m'] = _scan_threshold_m\n        return measure_surface_proximity(left, right, checkpoint, diagnostics=surface_work, **options)")
        old = _one(old, "    cache_options = {'_surface_scan': True, '_diagnostics': diagnostics} if _surface_scan else {}",
            "    cache_options = {'_surface_scan': True, '_diagnostics': diagnostics} if _surface_scan else {}\n    if _scan_threshold_m is not None:\n        from .surface_proximity import _exact_distance_key\n        numerator, denominator = float(_scan_threshold_m).as_integer_ratio()\n        cache_options.update(_surface_scan_threshold_key=_exact_distance_key(numerator * numerator, 1, denominator),\n                             _surface_scan_checkpoint=checkpoint)")
        return old
    return _function(text, '_surface_pair_measurement', pair)


def _cache(text):
    def pair(old):
        old = _one(old, 'before_compute=None, _surface_scan=False, _diagnostics=None):',
                   'before_compute=None, _surface_scan=False, _diagnostics=None,\n                         _surface_scan_threshold_key=None, _surface_scan_checkpoint=None):')
        old = _one(old, '        with self._lock:\n            cached = self._measurements.get(key)',
            '        from .surface_proximity import _SurfaceScanNegative, _compare_distance_keys\n        proof_checkpoint = _surface_scan_checkpoint or (lambda stage: None)\n        with self._lock:\n            cached = self._measurements.get(key)')
        old = _one(old, '            if cached is not None:\n                self._measurements.move_to_end(key)\n                self._hits += 1\n                self._estimated_saved_ms += cached[1]\n                return _decode(cached[0]), True',
            "            if cached is not None:\n                decoded = _decode(cached[0])\n                negative = _SurfaceScanNegative._from_cache(decoded)\n                usable = (negative is None or (dependency_bound and _surface_scan_threshold_key is not None\n                    and _compare_distance_keys(_surface_scan_threshold_key, negative.threshold_key, proof_checkpoint) <= 0))\n                if usable:\n                    self._measurements.move_to_end(key)\n                    self._hits += 1\n                    self._estimated_saved_ms += cached[1]\n                    if negative is not None and _diagnostics is not None:\n                        _diagnostics['surface_negative_cache_hit'] = True\n                    return (negative if negative is not None else decoded), True")
        old = _one(old, '            encoded = _encode(value)\n            if isinstance(value, dict) and value.get("measurement_valid") is True:',
            "            is_negative = type(value) is _SurfaceScanNegative\n            if is_negative and (not _surface_scan or _surface_scan_threshold_key is None):\n                raise ValueError('Private negative proof requested as measured distance')\n            encoded = _encode(value._cache_payload() if is_negative else value)\n            cacheable = (dependency_bound and is_negative\n                and tuple(_surface_scan_threshold_key) == value.threshold_key) or (\n                isinstance(value, dict) and value.get('measurement_valid') is True)\n            if is_negative:\n                proof_checkpoint('surface_scan_negative_cache_store')\n            if cacheable:")
        old = _one(old, '            return _decode(encoded), False',
                   '            return (_SurfaceScanNegative._from_cache(_decode(encoded)) if is_negative else _decode(encoded)), False')
        return old
    return _function(text, 'pair_measurement', pair)


def _scan(text):
    text = _one(text, 'from .surface_proximity import MAX_BITS, _compare_distance_keys, _exact_distance_key',
                'from .surface_proximity import MAX_BITS, _compare_distance_keys, _exact_distance_key, _SurfaceScanNegative')
    def threshold(old):
        return _one(old, "    if measured.get('measurement_valid') is not True:",
            "    if type(measured) is _SurfaceScanNegative:\n        if _compare_distance_keys(threshold_key, measured.threshold_key, checkpoint) <= 0:\n            return False, None\n        return None, 'surface_scan_negative_threshold_insufficient'\n    if measured.get('measurement_valid') is not True:")
    text = _function(text, '_threshold_state', threshold)
    def summary(old):
        return _one(old, '    fields = ',
                    '    if type(measured) is _SurfaceScanNegative:\n        return _SurfaceScanNegative(measured.threshold_key)\n    fields = ')
    text = _function(text, '_summary', summary)
    def reduce(old):
        old = _one(old, 'retain_exact_rank=True, before_compute=reserve, _surface_scan=True)',
                   'retain_exact_rank=True, before_compute=reserve, _surface_scan=True,\n                        _scan_threshold_m=threshold)')
        old = _one(old, "                    entry['distance_m'] = measured['distance_m']",
            "                    if type(measured) is _SurfaceScanNegative:\n                        entry['negative_certificate'] = True\n                        entry['negative_threshold_sq_key'] = list(measured.threshold_key)\n                    else:\n                        entry['distance_m'] = measured['distance_m']")
        return old
    return _function(text, 'surface_scan_result', reduce)


def transformed(*, refresh=False):
    transforms = (_kernel, _task_query, _cache, _scan)
    sources = {relative: transform(git("show", BASE + ":" + relative).decode("utf8"))
               for relative, transform in zip(CHANGED, transforms)}
    patch = ''.join(''.join(difflib.unified_diff(git("show", BASE + ":" + relative).decode("utf8").splitlines(keepends=True),
        text.splitlines(keepends=True), fromfile='a/' + relative, tofile='b/' + relative)) for relative, text in sources.items())
    directory = HERE / "patches"
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / "B.patch"
    if target.exists() and target.read_bytes() != patch.encode("utf8"):
        if not refresh:
            raise ValueError("retained patch differs; explicit pre-freeze --refresh required")
        old = target.read_bytes()
        history = PRIVATE / "drafts" / "patches" / (hashlib.sha256(old).hexdigest() + ".patch")
        history.parent.mkdir(parents=True, exist_ok=True)
        if not history.exists():
            history.write_bytes(old)
        target.write_bytes(patch.encode("utf8"))
    elif not target.exists():
        target.write_bytes(patch.encode("utf8"))
    for source in sources.values():
        ast.parse(source)
    return sources


def build(arm, *, refresh=False):
    extraction = extract(arm)
    directory = Path(extraction["repo"]).parent
    marker = directory / "BUILD.json"
    sources = transformed(refresh=refresh) if arm == "B" else {}
    previous = None
    if marker.exists():
        old = json.loads(marker.read_bytes())
        if all((directory / "repo" / relative).read_bytes() == text.encode("utf8") for relative, text in sources.items()):
            return old
        if not refresh:
            raise ValueError("B draft differs; explicit pre-freeze --refresh required")
        history = PRIVATE / "drafts" / (arm + "_" + artifact(marker)["sha256"])
        history.mkdir(parents=True, exist_ok=False)
        (history / "BUILD.json").write_bytes(marker.read_bytes())
        for relative in old["sources"]:
            target = history / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((directory / "repo" / relative).read_bytes())
        previous = artifact(history / "BUILD.json")
    for relative, text in sources.items():
        ast.parse(text)
        (directory / "repo" / relative).write_bytes(text.encode("utf8"))
    result = {"status": "built", "arm": arm, "baseline_commit": BASE, "repo": extraction["repo"],
              "extraction": artifact(directory / "EXTRACTION.json"),
              "sources": {relative: artifact(directory / "repo" / relative) for relative in sources},
              "patch": artifact(HERE / "patches/B.patch") if arm == "B" else None,
              "previous_pre_freeze_draft": previous,
              "built_at_UTC": time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
              "semantic_scope": "A original; B threshold initialization and typed same-lifecycle negative scan proof only",
              "budgets_and_exact_publication_unchanged": True}
    if marker.exists():
        marker.write_bytes(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False).encode("utf8") + b"\n")
    else:
        fresh(marker, result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("extract", "build"))
    parser.add_argument("--arms", nargs="+", choices=("A", "B"), default=["A"])
    parser.add_argument("--refresh", action="store_true", help="Explicit pre-freeze draft refresh; preserve prior patched source bytes")
    args = parser.parse_args()
    for arm in args.arms:
        result = extract(arm) if args.stage == "extract" else build(arm, refresh=args.refresh)
        print(json.dumps({"arm": arm, "repo": result["repo"], "status": result["status"]}), flush=True)
