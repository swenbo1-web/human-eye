"""Rebuild a trusted kit and verify every member without launching a service."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from package_owner import make
from setup_owner import check_kit, need


def verify(archive, installation, expected):
    blob = archive.read_bytes()
    need(sha256(blob).hexdigest() == expected, "archive_digest")
    rebuilt, pin = make(installation)
    need(rebuilt == blob, "different_archive")
    rejected = []
    with ZipFile(BytesIO(blob)) as z, TemporaryDirectory() as temp:
        names = z.namelist()
        need(len(names) == len(set(names)) and z.testzip() is None, "bad_members")
        root = Path(temp).resolve(strict=True)
        for name in names:
            need(name not in ("", ".", "..") and not any(c in name for c in "/\\:"),
                 "not_a_flat_archive")
            with (root / name).open("xb") as fp:
                fp.write(z.read(name))
        good = check_kit(root, pin)
        need(set(names) == set(good[0]["files"]) | {"KIT.json"}, "unexpected_member")
        for name in names:
            path = root / name
            original = path.read_bytes()
            need(original, "empty_member")
            path.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
            try:
                check_kit(root, pin)
            except ValueError as exc:
                reason = "kit_digest_mismatch" if name == "KIT.json" else "changed_kit_member"
                need(str(exc) == reason, "wrong_failure")
                rejected.append(name)
            else:
                raise ValueError("accepted_changed_member")
            finally:
                path.write_bytes(original)
        need(check_kit(root, pin) == good, "original_not_recovered")
    return dict(archive_sha256=expected, bytes=len(blob), kit_sha256=pin,
                source_sha256=good[0]["source_sha256"], modules=len(good[1]),
                changed_members_rejected=sorted(rejected), original_accepted=True)


if __name__ == "__main__":
    need(sys.flags.isolated and sys.dont_write_bytecode and len(sys.argv) == 4,
         "python -IB check_release.py ZIP INSTALL_JSON EXPECTED_ZIP_SHA256")
    print(json.dumps(verify(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]), sort_keys=True))
