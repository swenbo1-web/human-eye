"""Verify the actual A/B source copies and freeze the final source/quality inputs."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from inputs import CYCLE, PRIVATE, PRODUCT, pin, read, save


def main():
    build_paths = {arm: PRIVATE / "runtime" / arm / "BUILD.json" for arm in "AB"}
    artifacts = {arm: pin(path) for arm, path in build_paths.items()}
    offline = PRIVATE / "controls" / "GATE.json"
    gate = read(offline)
    assert gate["status"].lower() == "pass"
    for arm, path in build_paths.items():
        row = read(path)
        assert row["arm"] == arm and row["baseline_commit"] == PRODUCT
        assert len(row["files"]) == (147 if arm == "A" else 148)
        for file in row["files"]:
            assert pin(file["path"]) == {key: file[key] for key in ("path", "bytes", "sha256")}
        assert not list((path.parent / "repo").rglob("*.pyc"))
    files = ["B.patch", "build.py", "inputs.py", "native.py", "live.py", "runtime_entry.py", "window_check.ps1",
             "c_runner.py", "native_c.py", "qa_c.py", "test_controls.py", "freeze.py"]
    save(PRIVATE / "SOURCE_FREEZE.json", {"cycle_id": CYCLE, "status": "pass", "builds": artifacts,
        "inputs": pin(PRIVATE/"inputs"/"FROZEN.json"), "offline": pin(offline),
        "independent_C": pin(PRIVATE/"c_qa"/"RESULTS.json"), "files": {name: pin(HERE/name) for name in files}})


if __name__ == "__main__":
    main()
