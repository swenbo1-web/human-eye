"""Build the isolated CPython 3.12 x64 extension with MSVC and Boost 1.87 headers."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import sysconfig


def build(output, vcvars, includes, asan=False):
    if sys.platform != 'win32' or sys.implementation.cache_tag != 'cpython-312' or sys.maxsize < 2**32:
        raise RuntimeError('this native candidate targets CPython 3.12 Windows x64')
    output.mkdir(parents=True, exist_ok=True)
    command = f'call "{vcvars.resolve()}" >nul && set'
    captured = subprocess.check_output(command, shell=True, text=True, encoding='mbcs')
    env = {k.upper(): v for k,v in os.environ.items()}
    for line in captured.splitlines():
        if '=' in line and not line.startswith('='):
            key, value = line.split('=',1)
            env[key.upper()] = value
    source = Path(__file__).resolve().parent
    target = output / '_human_eye_kernels.pyd'
    compiler = shutil.which('cl.exe', path=env['PATH'])
    if not compiler:
        raise RuntimeError('MSVC x64 compiler was unavailable after vcvars')
    args = [compiler, '/nologo', '/LD', '/O2', '/MD', '/EHsc', '/fp:strict', '/DNDEBUG',
            '/std:c++17', '/Brepro', '/I'+sysconfig.get_path('include')]
    if asan:
        args.append('/fsanitize=address')
        shutil.copyfile(Path(compiler).with_name('clang_rt.asan_dynamic-x86_64.dll'),
                        output/'clang_rt.asan_dynamic-x86_64.dll')
    args.extend('/I'+str(path.resolve()) for path in includes)
    args.extend(str(source/name) for name in ('module.cpp','exact_features.cpp','attention_pixels.cpp'))
    args.extend(['/link','/INCREMENTAL:NO','/Brepro','/OUT:'+str(target.resolve()),
                 '/LIBPATH:'+str(Path(sys.base_prefix)/'libs'),'python312.lib'])
    subprocess.run(args, cwd=output, env=env, check=True)
    return hashlib.sha256(target.read_bytes()).hexdigest()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--vcvars', type=Path, required=True)
    parser.add_argument('--include', type=Path, action='append', required=True)
    parser.add_argument('--asan',action='store_true')
    args = parser.parse_args()
    print(build(args.output.resolve(), args.vcvars, args.include,args.asan))
