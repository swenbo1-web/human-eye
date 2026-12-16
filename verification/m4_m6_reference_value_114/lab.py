"""Small immutable receipts for a private experiment. No plugin dependencies."""
from pathlib import Path
import hashlib
import json

HERE = Path(__file__).resolve().parent
P113 = HERE.parent/"m4_m6_current_point_113"
P112 = HERE.parent/"m4_m6_reference_observation_112"
BOX = [144, 144, 496, 496]


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def pin(path):
    p = Path(path).resolve(strict=True)
    return dict(path=str(p), bytes=p.stat().st_size, sha256=sha(p))


def checked(obj):
    path = Path(obj["path"])
    require(pin(path) == obj, "receipt changed " + str(path))
    return path


def load(path):
    if isinstance(path, dict):
        path = checked(path)
    return json.loads(Path(path).read_bytes())


def save(path, value):
    path = Path(path)
    data = (json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                       indent=2)+"\n").encode("utf8")
    with path.open("xb") as f:
        f.write(data)
    return pin(path)


def check_install(manifest):
    a = load(manifest)
    site = Path(a["installation"]).resolve(strict=True)
    for item in a["members"]:
        path = (site/item["path"]).resolve(strict=True)
        require(path.is_relative_to(site) and sha(path) == item["sha256"], "install mismatch")
    return site
