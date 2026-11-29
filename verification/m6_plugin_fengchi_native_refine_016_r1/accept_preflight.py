"""Recheck the real copied-source and B image boundary before any R1 prompt."""
from __future__ import annotations

import argparse
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path, PureWindowsPath
import sys

from custody import EXPECTED_ASSET, ROOT, checked, pin, read

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "m6_plugin_fengchi_native_refine_016"
sys.path.insert(0, str(BASE))
spec = spec_from_file_location("fengchi_r1_original_observer_verify", BASE / "verify_observation.py")
source = module_from_spec(spec)
spec.loader.exec_module(source)


def verify_texture_path(owner, hint):
    assert hint.startswith("//")
    windows = PureWindowsPath(hint[2:])
    assert not windows.drive and not windows.root and ".." not in windows.parts
    assert (owner / windows).resolve().is_relative_to(owner / "textures")


def check_arm(key, receipt):
    case = read(receipt)
    assert case["status"] == "pass" and case["model_submissions"] == 0 and case["arm"] == key
    folder = receipt.parent
    owned = checked(case["owned_input"])
    assert owned.is_relative_to(folder) and case["owned_input"]["sha256"] == EXPECTED_ASSET
    assert case["gui_close"]["owned_copy_unchanged"] and case["gui_close"]["source_unchanged"]
    assert case["gui_close"]["process_reaped"] and not case["gui_close"]["released_port"]["any_listener"]
    native = case["status_gate"]
    facts = native["inspected"]
    assert Path(facts["filepath"]).resolve(strict=True) == owned
    assert facts["pid"] == case["owned_blender_pid"]
    assert facts["vertices"] == 28318 and len(facts["images"]) == 4
    assert all(item["packed"] > 0 for item in facts["images"])
    for item in facts["images"]:
        assert Path(item["resolved"]).resolve().is_relative_to(owned.parent / "textures")
        for hint in [item["filepath"], *item["paths"]]:
            verify_texture_path(owned.parent, hint)
    out = {"receipt": pin(receipt), "input": case["owned_input"],
           "actual_save": pin(checked(native["saved"])), "texture_count": len(facts["images"])}
    if key == "B":
        matched, = [items for path in (folder / "observer").iterdir()
                    if path.is_dir() and (items := source.verify_observer(path))]
        observed, = matched
        assert observed["status"] == "observed" and observed["body_mode"] == "material"
        assert observed["untouched_native_and_view"] and observed["native_render_count"] == 3
        assert len(observed["exact_source_crops"]) == 4
        assert observed["version"] == native["observed"]["body"]["live_version_sha256"]
        out["actual_observer"] = observed
    return out


def approve(a, b, reopened, output):
    reopened_data = read(reopened)
    assert reopened_data["status"] == "pass"
    entries = {name: check_arm(name, path) for name, path in (("A", a), ("B", b))}
    result = {"status": "pass", "model_submissions": 0, "arms": entries,
              "independent_reopen": pin(reopened), "original_source_asset_sha256": EXPECTED_ASSET}
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
    print(pin(output))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--a", required=True, type=Path)
    cli.add_argument("--b", required=True, type=Path)
    cli.add_argument("--reopened", required=True, type=Path)
    cli.add_argument("--output", type=Path, default=ROOT / "engineering/ROOT_PREFLIGHT.json")
    args = cli.parse_args()
    approve(args.a, args.b, args.reopened, args.output)
