"""Use the identical 019 native observation in the 020 private workspace."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[1] / "m6_plugin_eye_first_reply_019/observe/native.py"
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-SUMMARY-ORDER-020")

if "REQUEST" in globals():
    spec = spec_from_file_location("eye020_full_019_native", SOURCE)
    previous = module_from_spec(spec)
    spec.loader.exec_module(previous)
    previous.ROOT = ROOT
    previous.run(REQUEST)
