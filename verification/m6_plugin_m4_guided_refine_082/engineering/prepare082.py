"""Stage byte-pinned originals and the existing M6 release for both 082 arms."""
from pathlib import Path
import sys


VERIFY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(VERIFY / "m6_plugin_refine_prepare_selected_reference_081/engineering"))
from prepare081 import inherited


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-M4-GUIDED-REFINE-082")
GALLERY = ROOT / "fixture/GALLERY.json"
M6_COMMIT = "aba88a2f5a6509f25032e525fed75e7abd6e4929"
M6_PRODUCT = ROOT / "product_081/PRODUCT.json"


def prepare():
    inherited.ROOT, inherited.GALLERY = ROOT, GALLERY
    inherited.A_COMMIT, inherited.A_PRODUCT = M6_COMMIT, M6_PRODUCT
    return inherited.prepare()


if __name__ == "__main__":
    print(prepare(), flush=True)
