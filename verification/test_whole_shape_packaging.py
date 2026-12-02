"""Exercise the production whole-shape module loader against packaged bytes.

Run with the distribution's dependency Python. HUMAN_EYE_WHOLE_SHAPE_SITE can
point to an isolated installed site root to check the actual packaged modules.
"""

import hashlib
import importlib.util
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch


FILES = ("blender_host.py", "contour_rank.py", "native_whole_shape.py")
PACKAGE = Path(os.environ.get("HUMAN_EYE_WHOLE_SHAPE_SITE", Path(__file__).resolve().parents[1]))
PACKAGE = (PACKAGE / "human_eye_plugin").resolve(strict=True)


def stock_loader(package):
    path = package / FILES[0]
    spec = importlib.util.spec_from_file_location("_whole_shape_packaging_host", path)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded, loaded.BlenderSceneHost.__new__(loaded.BlenderSceneHost)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestWholeShapePackaging(unittest.TestCase):
    def test_packaged_loader_returns_actual_rank_and_observation_modules(self):
        _, stock = stock_loader(PACKAGE)
        with patch.dict(sys.modules):
            rank, native = stock._whole_shape_modules()
            self.assertEqual(Path(rank.__file__).resolve(), PACKAGE / "contour_rank.py")
            self.assertEqual(Path(native.__file__).resolve(), PACKAGE / "native_whole_shape.py")
            # Verify that the module actually loaded by the host retains its
            # published behavior even when both surface signal types are present.
            candidates = [
                {"representative_world": [i / 5, 0., 0.],
                 "kind": "local_recess_of_visible_surface" if i < 4 else "localized_outline_turn",
                 "sign": -1, "_priority": (1, 1, 2 if i >= 3 else 3, .03),
                 "_footprint": [[i / 5, 0., 0.]]}
                for i in range(5)
            ]
            self.assertEqual(rank._select_public(candidates, 1.), candidates[:4])

    def test_real_loader_rejects_each_mismatched_source_and_original_still_loads(self):
        original = {name: sha256(PACKAGE / name) for name in FILES}
        for dependency in FILES[1:]:
            with self.subTest(dependency=dependency), tempfile.TemporaryDirectory() as name:
                copy = Path(name)
                for file in FILES:
                    shutil.copyfile(PACKAGE / file, copy / file)
                host, stock = stock_loader(copy)
                with patch.dict(sys.modules):
                    stock._whole_shape_modules()
                    path = copy / dependency
                    with path.open("ab") as stream:
                        stream.write(b"\n# deliberate byte mismatch on the disposable copy\n")
                    self.assertNotEqual(sha256(path), original[dependency])
                    with self.assertRaises(host.BlenderHostError) as refused:
                        stock._whole_shape_modules()
                    self.assertEqual(str(refused.exception), "whole_shape_source_mismatch:" + path.stem)
        self.assertEqual({name: sha256(PACKAGE / name) for name in FILES}, original)
        _, stock = stock_loader(PACKAGE)
        with patch.dict(sys.modules):
            self.assertEqual(len(stock._whole_shape_modules()), 2)


if __name__ == "__main__":
    unittest.main()
