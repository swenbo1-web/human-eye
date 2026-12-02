"""Shared checks for replaying the sealed 052 installation and dataset."""
import hashlib
import json
from pathlib import Path
import runpy
from statistics import median
import sys
from types import FunctionType


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def dump(obj):
    return json.dumps(obj, separators=(',', ':'), ensure_ascii=True, allow_nan=False)


def digest(obj):
    return sha(json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False).encode())


def alternate(names, i):
    start = i % len(names)
    order = names[start:] + names[:start]
    return order if i // len(names) % 2 == 0 else list(reversed(order))


def paired(rows, arm, base='base'):
    times = [(row[base], row[arm]) for row in rows]
    return dict(base_ms=median(a for a, b in times) / 1e6, candidate_ms=median(b for a, b in times) / 1e6,
                paired_saving_ms=median(a - b for a, b in times) / 1e6,
                paired_saving_pct=median(100 * (1 - b/a) for a, b in times),
                faster=sum(b < a for a, b in times), blocks=len(times))


def with_globals(fn, **overrides):
    """Create a probe in this interpreter without modifying the installed function's globals."""
    probe = FunctionType(fn.__code__, dict(fn.__globals__, **overrides), fn.__name__, fn.__defaults__, fn.__closure__)
    probe.__kwdefaults__ = fn.__kwdefaults__
    return probe


class Archive:
    def __init__(self, root):
        self.root = root.resolve()
        self.summary = json.loads((Path(__file__).resolve().parents[1] / 'BVH_052_RESULTS.json').read_bytes())
        raw = (root / 'EVIDENCE.json').read_bytes()
        self.index_sha = sha(raw)
        require(self.index_sha == self.summary['archive']['index_sha256'], '052 evidence index')
        self.files = {r['path']: r['sha256'] for r in json.loads(raw)['files']}
        self.used = {}

    def read(self, name):
        content = (self.root / name).read_bytes()
        actual = sha(content)
        require(self.files[name] == actual, name)
        self.used[name] = actual
        return content

    def json(self, name):
        return json.loads(self.read(name))

    def load_install(self):
        expected = self.summary['installed']['candidate']
        launcher = self.json('install/identity.json')['launcher']
        entry = Path(launcher['entry'])
        require(sha(entry.read_bytes()) == expected['launcher_sha256'], 'entry')
        require(sha(Path(launcher['binding']).read_bytes()) == expected['binding_sha256'], 'binding')
        code = runpy.run_path(str(entry))
        binding = code['validate_binding'](expected_python=sys.executable)
        sys.path.insert(0, binding['module_root'])
        identity, _ = code['verify_imported_runtime'](binding)
        require(identity['source_sha256'] == expected['source'] and len(identity['source_files']) == 147, 'runtime')
        for item in identity['source_files']:
            require(sha((Path(binding['module_root']) / item['path']).read_bytes()) == item['sha256'], item['path'])
        return identity
