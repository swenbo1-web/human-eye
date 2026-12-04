"""Exercise the real Windows filesystem guards in one named throwaway 077 fixture."""
from argparse import Namespace
from pathlib import Path
import os
import subprocess
import tempfile
from unittest.mock import patch

from PIL import Image

from cleanup077 import ROOT, REPORT, make_plan, path_inside, real, reopens, save, unlink_plan


def verify_fixture(root):
    slot = root / "fake_owned_001"
    native = slot / "native"
    temp = native / "temp"
    temp.mkdir(parents=True)
    basis = root / "retained_basis.blend"
    basis.write_bytes(b"synthetic known source")
    copy = native / "input.blend"
    copy.write_bytes(basis.read_bytes())
    autosave = temp / "quit.blend"
    autosave.write_bytes(b"synthetic unselected temporary contents")
    closed = slot / "RESULT.json"
    save(closed, {"closed": {"process_reaped": True, "pid": os.getpid(), "exit_code": 0,
                           "released_port": {"owned_listener": False, "any_listener": False, "port": 17}}})
    user_image = slot / "delivery" / "open_test_images" / "frozen" / "portrait.png"
    user_image.parent.mkdir(parents=True)
    Image.new("RGB", (16, 12), (40, 80, 120)).save(user_image)
    source_image = slot / "delivery" / ".local_refine_views" / "draft" / "portrait_full.png"
    source_image.parent.mkdir(parents=True)
    source_image.write_bytes(user_image.read_bytes())
    failed = root / "first_failure.txt"
    failed.write_text("first failure evidence retained", encoding="utf8")
    temporary_snapshot = source_image.parent / "render_snapshot.blend"
    temporary_snapshot.write_bytes(b"unique trial source is still useful for reviewing a failure")
    pyc = root / "__pycache__" / "rebuildable.pyc"
    pyc.parent.mkdir()
    pyc.write_bytes(b"synthetic bytecode")
    # Exercise a real Windows mount alias without following or removing its target.
    junction = root / "outside_link"
    with tempfile.TemporaryDirectory(prefix="he077_check_reparse_") as external:
        outside = Path(external).resolve(strict=True)
        (outside/"untouched.txt").write_text("outside the run", encoding="utf8")
        launch = "$ErrorActionPreference='Stop'; New-Item -ItemType Junction -Path $env:HE077_TEST_JUNC -Target $env:HE077_TEST_DEST | Out-Null"
        args = {**os.environ, "HE077_TEST_JUNC":str(junction), "HE077_TEST_DEST":str(outside)}
        subprocess.run(["pwsh", "-NonInteractive", "-NoProfile", "-Command", launch], env=args, check=True)
        try:
            try:
                path_inside(junction/"untouched.txt", root)
            except ValueError as error:
                assert "Reparse point" in str(error)
            else:
                raise AssertionError("Junction access was allowed")
            options = Namespace(result=[closed],gui_exit=[],build=[],copy_of=[basis],keep=[user_image,failed])
            plan = make_plan(root, options)
            assert plan["before"]["untraversed_reparse_points"] == ["outside_link"]
            assert {row["file"]["relative"] for row in plan["actions"]} == {
                path.relative_to(root).as_posix() for path in (copy, source_image, autosave, pyc)}
            report = root / REPORT
            report.mkdir()
            journal = report / "smoke.jsonl"
            altered = {**plan, "actions": plan["actions"] + [
                {"file": {"relative": "first_failure.txt"}, "basis": "unapproved"}]}
            try:
                unlink_plan(root, altered, journal)
            except ValueError as error:
                assert "frozen plan" in str(error)
            else:
                raise AssertionError("An injected deletion was accepted")
            assert not journal.exists() and copy.is_file()
            done = unlink_plan(root, plan, journal)
            assert done["removed_files"] == 4
            assert all(path.is_file() for path in (user_image, failed, basis, temporary_snapshot, outside/"untouched.txt"))
            reopened = reopens(root, plan, report)
            assert [row["dimensions"] for row in reopened if row["kind"] == "decoded_png"] == [[16,12]]
            return {"control": "synthetic fixture", "modified_plan_rejected": True, "windows_junction_excluded": True,
                    "unique_trial_snapshot_retained": True, "kept_png_decoded": True, **done}
        finally:
            # os.rmdir on the junction removes the link entry only on Windows.
            junction.rmdir()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="cleanup_synthetic_", dir=real(ROOT)) as fixture:
        root = path_inside(Path(fixture), ROOT)
        with patch("cleanup077.probe", return_value={"synthetic_process_evidence": True}):
            result = verify_fixture(root)
        assert path_inside(root, ROOT) == root
    save(ROOT/"CLEANUP_SMOKE_002.json", result)
    print(result)
