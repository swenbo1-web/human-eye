"""Install a verified kit into an empty, private target without network or activation.

Verify the outer archive against the independently published SHA-256 before
running any code from it. Only the operator supplies directories and digests.
"""
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
from zipfile import ZipFile

FILES = {"setup_owner.py", "reader.py", "commission_current.py", "joint.py", "owner_session.py", "README.md"}
DATA = {"human_eye_plugin/plugin.json", "human_eye_plugin/mcp_config.json",
        "human_eye_plugin/local_refine_skill.md"}
HERE = Path(__file__).resolve().parent


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(raw):
    return sha256(raw).hexdigest()


def pin(path):
    raw = path.read_bytes()
    return dict(path=str(path), bytes=len(raw), sha256=digest(raw))


def check_kit(folder, expected):
    root = folder.resolve(strict=True)
    manifest = root/"KIT.json"
    need(manifest.resolve(strict=True) == manifest, "manifest_path")
    raw = manifest.read_bytes()
    need(digest(raw) == expected, "kit_digest_mismatch")
    data = json.loads(raw)
    need(data["schema"] == "human_eye.current_review_kit.v1", "bad_kit")
    name = data["wheel"]
    need(name == "human_eye_spatial_plugin-"+data["version"]+"-py3-none-any.whl"
         and re.fullmatch(r"[0-9]+(?:\.[0-9]+)*(?:\+[a-z0-9]+(?:\.[a-z0-9]+)*)?", data["version"]),
         "unexpected_distribution")
    need(set(data["files"]) == FILES | {name} and set(data["package_data"]) == DATA, "file_allowlist")
    for key, expected_hash in data["files"].items():
        path = root/key
        need(path.resolve(strict=True) == path and path.is_file()
             and digest(path.read_bytes()) == expected_hash, "changed_kit_member")
    wheel = root/name
    with ZipFile(wheel) as archive:
        names = archive.namelist()
        need(len(names) == len(set(names)), "duplicate_wheel_member")
        dist = "human_eye_spatial_plugin-"+data["version"]+".dist-info/"
        rows = json.loads(archive.read(dist+"runtime_sources.json"))
        files = {row["path"]: row["sha256"] for row in rows}
        need(len(rows) == len(files) == data["installed"]
             and set(files) == {n for n in names if n.endswith(".py")}, "module_coverage")
        for rel, sha in {**files, **data["package_data"]}.items():
            need(digest(archive.read(rel)) == sha, "changed_wheel_member")
    return data, rows, wheel


def install(folder, expected, destination):
    data, rows, wheel = check_kit(folder, expected)
    need(destination.is_absolute() and not destination.exists()
         and not destination.is_symlink(), "fresh_absolute_target_required")
    root = destination.parent.resolve(strict=True)/destination.name
    root.mkdir(exist_ok=False)
    target = root/"site-packages"
    cmd = [sys.executable, "-IB", "-m", "pip", "--isolated", "install", "--no-index", "--no-deps",
           "--no-compile", "--no-cache-dir", "--disable-pip-version-check", "--target", str(target), str(wheel)]
    with (root/"PIP.log").open("xb") as log:
        subprocess.run(cmd, cwd=root, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=90)
    check_kit(folder, expected)
    for rel, sha in {**{r["path"]: r["sha256"] for r in rows}, **data["package_data"]}.items():
        file = (target/rel).resolve(strict=True)
        need(file.is_relative_to(target) and digest(file.read_bytes()) == sha, "installed_bytes_changed")
    probe = """import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import numpy, PIL, human_eye_plugin
from human_eye_plugin.runtime_identity import runtime_identity, check_source_drift
from human_eye_plugin import current_point_handoff, current_surface_focus
i = runtime_identity()
print(json.dumps([str(Path(human_eye_plugin.__file__).resolve().parents[1]),
                  i["source_kind"], i["distribution_version"], i["source_sha256"],
                  check_source_drift()["compatible"]]))
"""
    result = subprocess.check_output([sys.executable, "-IB", "-c", probe, str(target)], cwd=root, timeout=45)
    need(json.loads(result) == [str(target), "installed_distribution", data["version"],
                                data["source_sha256"], True], "installed_identity")
    receipt = dict(kit_sha256=expected, wheel=pin(wheel), source_sha256=data["source_sha256"],
                   version=data["version"], members=rows, installed=len(rows),
                   installation=str(target), package_data=data["package_data"], default_changed=False)
    path = root/"INSTALL.json"
    with path.open("xb") as output:
        output.write(json.dumps(receipt, sort_keys=True, separators=(",", ":")).encode("ascii"))
    return pin(path)


if __name__ == "__main__":
    need(sys.flags.isolated and sys.dont_write_bytecode and len(sys.argv) == 3,
         "python -IB setup_owner.py KIT_SHA256 NEW_ABSOLUTE_DIRECTORY")
    print(json.dumps(install(HERE, sys.argv[1], Path(sys.argv[2]))))
