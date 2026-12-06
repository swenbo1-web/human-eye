"""Pin identical original geometry and a fixed ordinary product for 086."""
from pathlib import Path
import subprocess
import sys

VERIFY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(VERIFY/"m6_plugin_refine_observation_to_trial_085/engineering"))
from prepare085 import EXACT, ensure, host, inherited, pin, put, read

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-REVIEWED-DRAFT-DECISION-086")
GALLERY = ROOT/"fixture/GALLERY.json"
A_COMMIT = "24fcc89953320ff64fdc2288500b39983284df9f"
A_PRODUCT = ROOT/"product_085/PRODUCT.json"
BOOK = ROOT/"engineering_inputs/CASEBOOK.json"


def stage():
    inherited.ROOT,inherited.GALLERY = ROOT,GALLERY
    inherited.A_COMMIT,inherited.A_PRODUCT = A_COMMIT,A_PRODUCT
    product = inherited.prepare()
    BOOK.parent.mkdir(exist_ok=True)
    frozen = subprocess.check_output(["git","-C",str(VERIFY.parent),"show",
        "e6c37b76:verification/m6_reviewed_draft_decision_086/CASEBOOK.json"])
    if not BOOK.exists():
        with BOOK.open("xb") as fh:
            fh.write(frozen)
    ensure(BOOK.read_bytes()==frozen, "Frozen 086 casebook changed")
    book = read(BOOK)
    runtime=read(product)["product"]["identity"]["source_sha256"]
    ensure(runtime==book["baseline_product"]["source_sha256"], "Wrong real baseline source")
    prior=read(EXACT)
    seed=book["engineering_seed_only"]["origin"]
    args=prior["same_explicit_trial_argument"]
    ensure(args["target"]["pixel"]==seed["point"] and args["reference"]["pixel"]==seed["reference_point"] and
           args["feature"]==seed["feature"] and args["strength"]==book["engineering_seed_only"]["strength"],args)
    return product


if __name__=="__main__":
    print(stage())
