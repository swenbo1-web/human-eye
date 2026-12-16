"""Fetch the listed public scan files, treating all incoming bytes as data.

The private evaluation stores the decimated geometry and input fingerprints.
Neither the source archive nor a second uncompressed STL is retained.
"""
from hashlib import sha256
import io
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def put(file, value):
    with file.open('xb') as out:
        out.write(json.dumps(value, indent=2, sort_keys=True).encode('ascii') + b'\n')


def prepare(spec, src, root, blender):
    name, page, path, size = src
    dest = root / name
    dest.mkdir(exist_ok=False)
    url = spec["downloads"] + path
    if not url.startswith("https://threedscans.com/wp-content/uploads/") or size > 45000000:
        raise ValueError("unexpected_download")
    started = time.monotonic()
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url, timeout=45) as response:
        body = response.read(size+1)
        if response.status != 200 or response.geturl() != url or len(body) != size:
            raise ValueError("source_mismatch")
    info = dict(source=spec['home']+page, archive=url, archive_sha256=sha256(body).hexdigest(),
                bytes=len(body), download_s=time.monotonic()-started)
    with ZipFile(io.BytesIO(body)) as z:
        member, = [m for m in z.infolist() if m.filename.lower().endswith('.stl')
                   and '__MACOSX' not in m.filename and not Path(m.filename).name.startswith('._')]
        if member.file_size > 135000000:
            raise ValueError("large_stl")
        raw = z.read(member)
    count, = struct.unpack_from('<I', raw, 80)
    if count > 2600000 or 84+50*count != len(raw):
        raise ValueError("expected_binary_stl")
    info.update(stl_sha256=sha256(raw).hexdigest(), stl_triangles=count, member=member.filename)
    put(dest/'DOWNLOAD.json', info)
    with tempfile.TemporaryDirectory(dir=dest) as tmp, (dest/'BLENDER.log').open('xb') as log:
        file = Path(tmp)/'source.stl'
        file.write_bytes(raw)
        del raw, body
        args = [blender,'--background','--factory-startup','--disable-autoexec','-t','3',
                '--python-exit-code','1','--python',HERE/'prepare_carrier.py',
                '--',file,dest,*map(str, spec['max_faces'])]
        res = subprocess.run(args, cwd=dest, timeout=320, stdout=log, stderr=subprocess.STDOUT,
                             creationflags=FLAGS)
    put(dest/'CLOSED.json', dict(returncode=res.returncode, private_stl_removed=not file.exists(),
        seconds=time.monotonic()-started, log_sha256=sha256((dest/'BLENDER.log').read_bytes()).hexdigest()))
    res.check_returncode()
    mesh = json.loads((dest/'REDUCTION.json').read_bytes())
    if mesh['input_sha256'] != info['stl_sha256'] or file.exists():
        raise ValueError("preparation_mismatch")
    return [k['faces'] for k in mesh['outputs']]


if __name__ == "__main__":
    base, binary = [Path(t).resolve(strict=True) for t in sys.argv[1:3]]
    spec = json.loads((HERE/'carriers.json').read_bytes())
    for item in spec['carriers']:
        if item[0] not in sys.argv[3:]:
            continue
        try:
            print(item[0], prepare(spec, item, base, binary), flush=True)
        except Exception as exc:
            print(item[0], type(exc).__name__, str(exc)[:180], flush=True)
            if item[0].startswith('pilot'):
                raise
