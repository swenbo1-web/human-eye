"""Run the independent 021 native inspection against this isolated generation."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
RAW = Path("D:/HumanEye/runs/M6-PLUGIN-LOCAL-REFINE-ENTRY-021-R1").resolve()
spec = spec_from_file_location("r1_independent_021_inspector",
                              HERE.parent / "m6_plugin_local_refine_entry_021/fixture_native.py")
previous = module_from_spec(spec)
spec.loader.exec_module(previous)
previous.ROOT = previous.fixture.ROOT = RAW

if __name__ == "__main__":
    previous.run(sys.argv[sys.argv.index("--") + 1])
