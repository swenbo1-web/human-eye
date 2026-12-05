"""Stage the pinned 081 inputs and unmodified 080 product control."""
from pathlib import Path
import sys


VERIFY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(VERIFY / "m6_plugin_refine_concise_reference_review_080/engineering"))
from prepare080 import inherited


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-PREPARE-SELECTED-REFERENCE-081")
GALLERY = ROOT / "fixture/GALLERY.json"
A_COMMIT = "71983bc4b390789764f0b6cec6998238b7896743"
A_PRODUCT = ROOT / "product_080/PRODUCT.json"


def prepare():
    inherited.ROOT, inherited.GALLERY = ROOT, GALLERY
    inherited.A_COMMIT, inherited.A_PRODUCT = A_COMMIT, A_PRODUCT
    return inherited.prepare()


if __name__ == "__main__":
    print(prepare(), flush=True)
