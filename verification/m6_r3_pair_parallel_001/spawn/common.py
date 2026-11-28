"""Evidence helpers; importing this module never imports a geometry kernel."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
RAW = Path('D:/HumanEye/runs/M6-R3-PAIR-PARALLEL-001/spawn')
PYTHON = Path('D:/he_m3_bvh032_private_654c1f69/venv/Scripts/python.exe')
PINS = Path('D:/HumanEye/runs/M6-049-R3-FINAL-REPLACEMENT/candidate/PINS.json')
PINS_SHA = 'd30196668038e72c1315c5f9a36825c2197b06a283006244e701594217622567'
SOURCE = '7075c79b8aff6821e3cb37882b7123be2728cbf38972f34b93e05ef8afa8e50c'
CONTRACT = '0aba514da'


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(',', ':'), allow_nan=False).encode('utf8')


def digest(value):
    return hashlib.sha256(value).hexdigest()


def read(path):
    return json.loads(Path(path).read_bytes())


def pin(path):
    p = Path(path).resolve(strict=True)
    data = p.read_bytes()
    return {'path': str(p), 'bytes': len(data), 'sha256': digest(data)}


def checked(ref):
    p = Path(ref['path'])
    actual = pin(p)
    if any(actual[k] != ref[k] for k in ('bytes', 'sha256')):
        raise ValueError('artifact_identity_changed:' + str(p))
    return p


def save(path, value):
    p = Path(path).resolve()
    if not p.is_relative_to(RAW.resolve()):
        raise ValueError('output_outside_owned_spawn_directory')
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open('xb') as out:
        out.write(encode(value) + b'\n')
    return pin(p)


def source_pins():
    return [pin(HERE / name) for name in
            ('common.py', 'owned_job.py', 'clock_affinity.py', 'native_return.py', 'harness.py', 'run.py')]


def runtime_descriptor():
    ref = pin(PINS)
    if ref['sha256'] != PINS_SHA:
        raise ValueError('final_049_runtime_pin_changed')
    data = read(PINS)
    if data['source_sha256'] != SOURCE or data['source_count'] != 145:
        raise ValueError('wrong_final_049_source')
    binding = read(checked(data['binding']))
    if len(binding['source_files']) != 145:
        raise ValueError('wrong_source_file_count')
    site = Path(data['site']).resolve(strict=True)
    for row in binding['source_files']:
        p = (site / row['path']).resolve(strict=True)
        if not p.is_relative_to(site) or pin(p)['sha256'] != row['sha256']:
            raise ValueError('installed_source_changed:' + row['path'])
    return {'pins': ref, 'binding': data['binding'], 'site': str(site),
            'source_sha256': SOURCE, 'source_count': 145,
            'version': data['version']}


def original(expected):
    """Only execution calls this; preparation and static checks do not."""
    if Path(sys.executable).resolve() != PYTHON.resolve():
        raise ValueError('wrong_interpreter')
    actual = runtime_descriptor()
    if actual != expected:
        raise ValueError('frozen_runtime_identity_mismatch')
    site = Path(actual['site'])
    sys.path.insert(0, str(site))
    from human_eye_plugin import surface_proximity as kernel
    from human_eye_plugin import task_query
    from human_eye_plugin import _surface_proximity_032
    from human_eye_plugin.runtime_identity import runtime_identity
    identity = runtime_identity(mode='live')
    if (identity['source_sha256'] != SOURCE or len(identity['source_files']) != 145
            or identity['distribution_version'] != actual['version']):
        raise ValueError('actual_import_identity_mismatch')
    if Path(kernel.__file__).resolve() != (site / 'human_eye_plugin/surface_proximity.py').resolve():
        raise ValueError('kernel_import_shadowed')
    if (kernel.MAX_FACES, kernel.MAX_NARROW_PHASE_PAIRS, kernel.MAX_WORK_UNITS) != (4096, 16384, 1179648):
        raise ValueError('stock_limits_changed')
    if task_query._rank_surface_results is not kernel._rank_surface_results:
        raise ValueError('original_task_reducer_binding_differs')
    return kernel, actual
