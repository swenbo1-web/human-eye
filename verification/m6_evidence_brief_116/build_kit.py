"""Rebuild only the M6 developer kit. No installation, activation or Blender."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import tomllib

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"verification/m4_m6_current_point_113")]
from human_eye_plugin.runtime_identity import check_source_drift, runtime_identity
from package_owner import DATA, make, need, wheel_bytes


def build():
    project = tomllib.loads((ROOT/"pyproject.toml").read_text(encoding="utf8"))["project"]
    identity = runtime_identity()
    need(identity["source_sha256"] == "87573cd67f940cdd1ce76b5191534cf70a58ac5a4e5be6bcf5ce22ba2f7e07a2"
         and check_source_drift()["compatible"], "different_runtime")
    members = identity["source_files"]
    name, wheel = wheel_bytes(ROOT, members, project, project["version"])
    with ZipFile(BytesIO(wheel)) as archive:
        data = {k: sha256(archive.read(k)).hexdigest() for k in DATA}
    with TemporaryDirectory(prefix="m6-brief-116-") as fresh:
        scratch = Path(fresh).resolve(strict=True)
        file = scratch/name
        file.write_bytes(wheel)
        manifest = dict(wheel=dict(path=str(file), sha256=sha256(wheel).hexdigest(), bytes=len(wheel)),
                        members=members, package_data=data, source_sha256=identity["source_sha256"],
                        version=project["version"])
        seed = scratch/"SEED.json"
        seed.write_text(json.dumps(manifest), encoding="ascii")
        blob, key = make(seed)
        need((blob, key) == make(seed), "non_deterministic")
    need(key == "5f3df150379dcdfa91d4f81e23825acbecfed72922e1932ffbfc1bfc1117f73e"
         and sha256(blob).hexdigest() == "4b1ed30cefd0c2cdc852291c2bddb5b02206e5fc5c4fe7257e4526049fc313d9",
         "unmatched_pinned_kit")
    return blob, key


if __name__ == "__main__":
    need(sys.flags.isolated and sys.dont_write_bytecode and len(sys.argv) in (1, 2),
         "python -IB build_kit.py [NEW_FILE]")
    data, receipt = build()
    if len(sys.argv) == 2:
        with Path(sys.argv[1]).open("xb") as out:
            out.write(data)
    print(json.dumps(dict(kit_sha256=receipt, archive_sha256=sha256(data).hexdigest(), bytes=len(data))))
