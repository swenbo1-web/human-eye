"""Stage the byte-pinned gallery and unchanged control product in the 080 workspace."""
from pathlib import Path
import sys


VERIFY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(VERIFY / "m6_plugin_regional_reference_check_079/engineering"))
import check079 as inherited


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080")
GALLERY = ROOT / "fixture/GALLERY.json"
A_COMMIT = "fe554235c10eeb1886dbb59dff4c514f9477d855"
A_PRODUCT = ROOT / "product_079/PRODUCT.json"


def prepare():
    inherited.ROOT, inherited.GALLERY = ROOT, GALLERY
    inherited.A_COMMIT, inherited.A_PRODUCT = A_COMMIT, A_PRODUCT
    return inherited.prepare()


if __name__ == "__main__":
    print(prepare(), flush=True)
