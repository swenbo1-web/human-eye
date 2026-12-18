"""Private, deterministic experiment bookkeeping. Nothing here is a tool endpoint."""
from hashlib import sha256
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
AMB = HERE.parent/"m6_surface_ambiguity"
HOST = HERE.parent/"m6_evidence_brief_116"
HARNESS = HERE.parent/"m4_m6_current_point_113"
PLAN = HERE.parent/"m6_reference_surface_114"
GEN = HERE.parent/"m6_surface_numbers_115"
BASE = "0ea3e79b4c624f5c0ce53056ebdba30f76c4ad2a"
BOX = [144, 144, 496, 496]


def need(ok, why="unverified evidence"):
    if not ok:
        raise ValueError(why)


def read(f):
    return json.loads(Path(f).read_bytes())


def hashed(x):
    return sha256(x).hexdigest()


def encoded(x):
    return json.dumps(x, ensure_ascii=True, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('ascii')


def pin(f):
    f = Path(f).resolve(strict=True)
    data = f.read_bytes()
    return dict(path=str(f), sha256=hashed(data), bytes=len(data))


def verify(p):
    f = Path(p["path"])
    need(pin(f) == p, "evidence changed: "+f.name)
    return f


def loaded(p):
    return read(verify(p))


def save(f, payload):
    with f.open("xb") as out:
        out.write(encoded(payload)+b'\n')
    return pin(f)


def ensure_isolated():
    need(sys.flags.isolated and sys.dont_write_bytecode and sys.flags.optimize == 0,
         "use Python -IB without optimization")


def sources_lock(files):
    return {str(f.resolve().relative_to(ROOT)).replace("\\", "/"):
            hashed(f.read_bytes().replace(b"\r\n", b"\n")) for f in sorted(set(files))}


def verify_sources(stamp):
    for f, digest in stamp.items():
        p = (ROOT/f).resolve(strict=True)
        need(p.is_relative_to(ROOT) and hashed(p.read_bytes().replace(b"\r\n", b"\n")) == digest, "method changed "+f)
