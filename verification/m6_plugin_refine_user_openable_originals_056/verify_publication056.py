"""Exercise the saved-image file lifetime and non-overwriting guarantees."""

from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from urllib.parse import unquote

from human_eye_plugin.local_refine_originals import deliver


def _frame(folder, view, content):
    source = folder / (view + ".png")
    source.write_bytes(content)
    row = {"view": view, "role": view + "_preview", "width": 10, "height": 8,
           "bytes": len(content), "sha256": sha256(content).hexdigest()}
    return row, source


class PublicationTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.cache = Path(folder).resolve() / "cache"
        self.root = Path(folder).resolve() / "review originals (local)"
        self.cache.mkdir()
        self.root.mkdir()
        self.draft = {"before_sha256": "a" * 64, "preview_sha256": "b" * 64}

    def test_reuse_and_new_draft_keep_original_bytes(self):
        originals = [_frame(self.cache, "target_angle", b"first image"),
                     _frame(self.cache, "portrait", b"second image")]
        first = deliver(self.root, self.draft, originals)
        self.assertEqual((first["status"], first["new_files"], first["file_payload_bytes_written"]),
                         ("complete", 2, 0))
        paths = [Path(item["path"]) for item in first["files"]]
        for item in first["files"]:
            address = item["markdown_link"].split("](", 1)[1][:-1]
            self.assertIn("%20", address)
            self.assertIn("%28", address)
            self.assertEqual(unquote(address), item["path"])
        self.assertTrue(all(target.samefile(source) for target, (_, source) in zip(paths, originals, strict=True)))
        repeat = deliver(self.root, self.draft, originals)
        self.assertEqual((repeat["new_files"], repeat["reused_files"]), (0, 2))
        for _, source in originals:
            source.unlink()
        self.assertEqual([path.read_bytes() for path in paths], [b"first image", b"second image"])
        different = dict(self.draft, preview_sha256="c" * 64)
        second = deliver(self.root, different, [_frame(self.cache, "target_angle", b"new image")])
        self.assertEqual(second["status"], "partial")
        self.assertNotEqual(second["files"][0]["path"], first["files"][0]["path"])
        self.assertEqual([path.read_bytes() for path in paths], [b"first image", b"second image"])

    def test_missing_source_and_existing_conflict_do_not_return_links(self):
        row, source = _frame(self.cache, "target_angle", b"expected data")
        folder = self.root / self.draft["preview_sha256"]
        folder.mkdir()
        conflict = folder / ("target-angle-" + row["sha256"][:24] + ".png")
        conflict.write_bytes(b"invalid bytes")
        missing, path = _frame(self.cache, "portrait", b"second image")
        path.unlink()
        report = deliver(self.root, self.draft, [(row, source), (missing, path)])
        self.assertEqual((report["status"], report["files"], report["new_files"]), ("unavailable", [], 0))
        self.assertEqual([row["view"] for row in report["unavailable"]], ["target_angle", "portrait"])
        self.assertEqual(conflict.read_bytes(), b"invalid bytes")


if __name__ == "__main__":
    unittest.main()
