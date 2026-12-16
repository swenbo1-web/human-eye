"""Offline owner-kit acceptance controls. No host, pip install or user configuration."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from verification.m4_m6_current_point_113 import setup_owner as kit


class KitTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.base = Path(work.name).resolve()
        self.root = self.base / "sample kit"
        self.root.mkdir()
        self.name = "human_eye_spatial_plugin-1.2+demo-py3-none-any.whl"
        self.wheel = self.root / self.name
        self.module = "human_eye_plugin/sample.py"
        self.data = {p: kit.digest(p.encode()) for p in kit.DATA}
        for name in kit.FILES:
            (self.root / name).write_bytes(name.encode())
        self.make_wheel()

    def make_wheel(self, *, extra=False, duplicate_row=False, wrong_source=False, wrong_data=False):
        row = dict(path=self.module, sha256=kit.digest(b"expected"))
        records = [row, row] if duplicate_row else [row]
        with ZipFile(self.wheel, "w") as archive:
            archive.writestr(self.module, b"unexpected" if wrong_source else b"expected")
            for key in self.data:
                archive.writestr(key, b"changed" if wrong_data else key.encode())
            if extra:
                archive.writestr("human_eye_plugin/extra.py", b"unlisted")
            archive.writestr("human_eye_spatial_plugin-1.2+demo.dist-info/runtime_sources.json",
                             json.dumps(records))
        files = {n: kit.digest((self.root / n).read_bytes()) for n in kit.FILES | {self.name}}
        self.manifest = dict(schema="human_eye.current_review_kit.v1", files=files, installed=len(records),
                             wheel=self.name, version="1.2+demo", package_data=self.data)
        self.publish()

    def publish(self):
        raw = json.dumps(self.manifest).encode()
        (self.root / "KIT.json").write_bytes(raw)
        self.expected = kit.digest(raw)

    def test_valid_inventory(self):
        info, rows, wheel = kit.check_kit(self.root, self.expected)
        self.assertEqual(info, self.manifest)
        self.assertEqual(wheel, self.wheel)
        self.assertEqual([r["path"] for r in rows], [self.module])

    def test_manifest_digest(self):
        with self.assertRaisesRegex(ValueError, "kit_digest_mismatch"):
            kit.check_kit(self.root, "0" * 64)

    def test_changed_entry_point_or_wheel(self):
        for path in (self.root / "reader.py", self.wheel):
            original = path.read_bytes()
            path.write_bytes(original + b"x")
            with self.subTest(path=path.name), self.assertRaisesRegex(ValueError, "changed_kit_member"):
                kit.check_kit(self.root, self.expected)
            path.write_bytes(original)

    def test_required_asset_missing_from_manifest(self):
        del self.manifest["package_data"]["human_eye_plugin/local_refine_skill.md"]
        self.publish()
        with self.assertRaisesRegex(ValueError, "file_allowlist"):
            kit.check_kit(self.root, self.expected)

    def test_unlisted_module_or_repeated_record(self):
        for key in ("extra", "duplicate_row"):
            self.make_wheel(**{key: True})
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "module_coverage"):
                kit.check_kit(self.root, self.expected)

    def test_inner_source_and_asset_digests(self):
        for key in ("wrong_source", "wrong_data"):
            self.make_wheel(**{key: True})
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "changed_wheel_member"):
                kit.check_kit(self.root, self.expected)

    def test_install_never_reuses_a_directory_or_accepts_a_relative_target(self):
        with patch.object(kit.subprocess, "run") as pip:
            for dest in (self.base, Path("relative")):
                with self.subTest(dest=dest), self.assertRaisesRegex(ValueError, "fresh_absolute_target"):
                    kit.install(self.root, self.expected, dest)
            pip.assert_not_called()

    def test_bad_kit_cannot_create_an_install_target(self):
        target = self.base / "destination"
        with patch.object(kit.subprocess, "run") as pip:
            with self.assertRaisesRegex(ValueError, "kit_digest_mismatch"):
                kit.install(self.root, "0" * 64, target)
            self.assertFalse(target.exists())
            pip.assert_not_called()
