"""Stage the exact ordinary 083 B and blinded sources shared by 084."""
from pathlib import Path
import subprocess
import sys


VERIFY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(VERIFY / "m6_plugin_refine_selected_point_reinspection_083/engineering"))
from prepare083 import inherited


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084")
GALLERY = ROOT / "fixture/GALLERY.json"
STOCK_COMMIT = "67ccca2b309849ca20b94eba6f98d95e3191fc06"
STOCK_PRODUCT = ROOT / "product_083_v2/PRODUCT.json"


def prepare():
    inherited.ROOT, inherited.GALLERY = ROOT, GALLERY
    inherited.A_COMMIT, inherited.A_PRODUCT = STOCK_COMMIT, STOCK_PRODUCT
    product = inherited.prepare()
    folder = ROOT / "engineering_inputs"
    folder.mkdir(exist_ok=True)
    for name in ("CASEBOOK.json", "PREFLIGHT.json"):
        out = folder / name
        raw = subprocess.check_output(["git", "-C", str(VERIFY.parent), "show",
                                       f"dd6af947:verification/m6_cheekward_center_direction_084/{name}"])
        if not out.exists():
            with out.open("xb") as receipt:
                receipt.write(raw)
        inherited.ensure(out.read_bytes() == raw, "Frozen planning input changed")
    return product


if __name__ == "__main__":
    print(prepare(), flush=True)
