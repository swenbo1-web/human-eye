"""Create a portable current-only operator kit from a verified offline build."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO))
from setup_owner import DATA, FILES, need
from verification.build_candidate_release import archive_bytes, verify_wheel, wheel_bytes


def digest(raw):
    return sha256(raw).hexdigest()


def make(installation):
    import tomllib

    info = json.loads(installation.read_bytes())
    src = Path(info["wheel"]["path"])
    need(src.is_absolute() and src.resolve(strict=True) == src, "private_wheel_path")
    manifest = info["members"]
    spec = tomllib.loads((REPO/"pyproject.toml").read_text(encoding="utf8"))
    need(info["version"] == spec["project"]["version"], "different_version")
    name, wheel = wheel_bytes(REPO, manifest, spec["project"], info["version"])
    need(name == src.name and wheel == src.read_bytes() and digest(wheel) == info["wheel"]["sha256"],
         "different_build")
    need(verify_wheel(wheel)["all_hashes_verified"] and set(info["package_data"]) == DATA,
         "invalid_distribution")
    with ZipFile(BytesIO(wheel)) as z:
        need(all(digest(z.read(k)) == v for k, v in info["package_data"].items()), "package_data_mismatch")
    members = {name: wheel}
    for rel in sorted(FILES):
        path = HERE/("KIT.md" if rel == "README.md" else rel)
        raw = path.read_bytes()
        blob = subprocess.check_output(["git", "-C", str(REPO), "show",
                                        "HEAD:"+path.relative_to(REPO).as_posix()])
        need(raw == blob, "uncommitted_member")
        members[rel] = raw
    data = dict(schema="human_eye.current_review_kit.v1", version=info["version"], wheel=name,
                files={k: digest(v) for k, v in members.items()}, installed=len(manifest),
                source_sha256=info["source_sha256"], package_data=info["package_data"])
    members["KIT.json"] = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("ascii")
    result = archive_bytes(members)
    with ZipFile(BytesIO(result)) as archive:
        need(set(archive.namelist()) == members.keys() and
             all(archive.read(k) == v for k, v in members.items()), "archive_not_reproducible")
    return result, digest(members["KIT.json"])


if __name__ == "__main__":
    need(sys.flags.isolated and sys.dont_write_bytecode and len(sys.argv) == 3,
         "python -IB package_owner.py INSTALL_JSON NEW_ZIP")
    pin, target = Path(sys.argv[1]), Path(sys.argv[2])
    blob, key = make(pin)
    need((blob, key) == make(pin), "nondeterministic_build")
    with target.open("xb") as stream:
        stream.write(blob)
    need(target.read_bytes() == blob, "archive_copy_changed")
    print(json.dumps(dict(bytes=len(blob), sha256=digest(blob), kit_sha256=key)))
