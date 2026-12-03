"""Optional native payload for an explicitly assembled private Windows release."""
from functools import lru_cache
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import os
from pathlib import Path
import sys


# The private release builder verifies this pin before assembling the sidecar.
NATIVE_SHA256 = '4474be704a9069dab70802852937f50d25b8b6797c14829bda3d9655e4b0f035'
_STAGES = ('point_face_tests', 'point_edge_tests', 'edge_edge_tests')


@lru_cache(maxsize=1)
def backend():
    if sys.platform != 'win32' or sys.implementation.cache_tag != 'cpython-312' or sys.maxsize < 2**32:
        return None
    site = Path(__file__).resolve().parents[1]
    if site.name != 'site-packages':
        return None
    path = site.parent / 'native' / '_human_eye_kernels.pyd'
    if not path.exists():
        return None
    if path.resolve() != path:
        raise ImportError('invalid native kernel origin')
    # Hold a read-only, deny-write/deny-delete handle through the Windows image load.
    import _winapi
    import msvcrt
    handle = _winapi.CreateFile(str(path), _winapi.GENERIC_READ, 1, 0, _winapi.OPEN_EXISTING, 0, 0)
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except BaseException:
        _winapi.CloseHandle(handle)
        raise
    with os.fdopen(fd, 'rb') as payload:
        if os.fstat(fd).st_size > 2**20 or hashlib.file_digest(payload, 'sha256').hexdigest() != NATIVE_SHA256:
            raise ImportError('native kernel identity mismatch')
        spec = spec_from_file_location('_human_eye_kernels', path)
        module = module_from_spec(spec)
        spec.loader.exec_module(module)
    return module


class Native032Features(tuple):
    """Retain the original feature callables for unsupported pairs."""

    @staticmethod
    def sweep(left, right, best, budget):
        from ._surface_proximity_032 import _ratio
        row = backend().exact_sweep(left[0], right[0], best, budget.tick, _STAGES)
        if row is None:
            return best
        if row is NotImplemented:
            return NotImplemented
        kind, reverse, i, j, num, den, first, second = row
        a, b = (right, left) if reverse else (left, right)
        if kind == 0:
            descriptor = ('face', a[0][i], b[1], first, b[2], bool(reverse))
        elif kind == 1:
            start, _, delta, squared = b[3][j]
            descriptor = ('edge', a[0][i], start, delta, first, squared, bool(reverse))
        else:
            p, _, u, _ = a[3][i]
            q, _, v, _ = b[3][j]
            descriptor = ('edges', p, q, u, v, first, second, den)
        return (*_ratio(num, den), descriptor)
