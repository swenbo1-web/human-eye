"""Exercise the existing 070 editable operation against the isolated 071 product."""
from argparse import ArgumentParser
from pathlib import Path
import sys

from run071 import ROOT, need, read


HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "m6_plugin_editable_shading_transition_070"
sys.path[:0] = [str(OLD),str(OLD/"native")]
import run070 as earlier
import run_native070 as native


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("candidate",type=Path)
    args = parser.parse_args()
    input_path = earlier.ROOT / "intake/frozen_001/INPUTS.json"
    earlier.ROOT = ROOT / "regression_070"
    earlier.launch("ordinary_replay",args.candidate,input_path,"yunhex_half")
    receipt = read(earlier.ROOT/"ordinary/ordinary_replay/yunhex_half/RESULT.json")
    need(receipt["status"] == "saved_verified" and receipt["revert"]["exact_baseline_restored"]
         and receipt["reopen"]["verified"] and receipt["save"]["shading_delivery"]["mechanism"] == "authored_corner_rows",
         "Legacy 070 edit, revert or save regression")
    bundle = native.package(earlier.ROOT/"addon",Path(read(args.candidate)["path"])/"human_eye_plugin")
    print(native.verify(earlier.ROOT/"native_reevaluation","yunhex_normal_only",bundle["path"],receipt["save"]["path"],False))
