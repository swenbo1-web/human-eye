"""Stage exact 083 fixture and the unchanged dual-tool comparison product."""
from pathlib import Path
import sys
import subprocess


VERIFY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(VERIFY / "m6_plugin_m4_guided_refine_082/engineering"))
from prepare082 import inherited

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-POINT-REINSPECTION-083")
GALLERY = ROOT / "fixture/GALLERY.json"
A_COMMIT = "aba88a2f5a6509f25032e525fed75e7abd6e4929"
A_PRODUCT = ROOT / "product_081/PRODUCT.json"
PLANNING = "eb56793d"
SOURCES = "verification/m6_selected_point_reinspection_083"


def prepare():
    inherited.ROOT, inherited.GALLERY = ROOT, GALLERY
    inherited.A_COMMIT, inherited.A_PRODUCT = A_COMMIT, A_PRODUCT
    result = inherited.prepare()
    folder = ROOT / "engineering_inputs"
    folder.mkdir(exist_ok=True)
    for name in ("CASEBOOK.json", "POINT_CALIBRATION.json"):
        path = folder / name
        raw = subprocess.check_output(["git", "-C", str(VERIFY.parent), "show", f"{PLANNING}:{SOURCES}/{name}"])
        if not path.exists():
            with path.open("xb") as out:
                out.write(raw)
        inherited.ensure(path.read_bytes() == raw, f"Frozen {name} changed")
    return result


if __name__ == "__main__":
    print(prepare(), flush=True)
