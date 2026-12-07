"""Recheck the two frozen non-Lee calibration routes through ordinary tools."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import subprocess
import sys


VERIFY = Path(__file__).resolve().parents[1]
RUNS = Path("D:/HumanEye/runs")
ROOT = RUNS / "M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092"
PREVIOUS = RUNS / "M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091"
CONTRACT = "4aee0690dec6d4e556e60c3877f4a20f82ab1271"
BOOK_PATH = "verification/m6_restoration_reference_choice_092/CASEBOOK.json"
BOOK_DIGEST = "0cd13de7db47c9ef7a2fc60b5dac5fede14d42b4be04b3bca4b68ea21aa9ccee"
A = "aaa07d3dc734b15d62c7b54e36535ebbd838224f"
B = "5b425faa44f5cfffc8be9c81f475afe3c5b49cdd"
READBACK_091 = PREVIOUS / "scoring/ACTUAL_MODEL_NATIVE_091.json"

sys.path.insert(0, str(VERIFY / "m6_plugin_continuous_stroke_midpoint_091/engineering"))
import run091 as prior


def stage():
    book = subprocess.check_output(["git", "show", f"{CONTRACT}:{BOOK_PATH}"], cwd=VERIFY.parent)
    prior.ensure(sha256(book).hexdigest() == BOOK_DIGEST, "Frozen 092 casebook changed")
    folder = ROOT / "calibration_inputs"
    prior.frozen_catalog(folder / "CASEBOOK.json", book)
    earlier = prior.read(PREVIOUS / "engineering_inputs/FROZEN_ORDINARY_SOURCES.json")
    selected = prior.read(READBACK_091)["model_selected_actual_same_material"]
    prior.ensure(selected["same_original_material_proven"] and selected["explicit_model_strength"] == "moderate",
                 "The prior ordinary model endpoint and dose could not be verified")
    points = {}
    pairs = {}
    for label, item in selected["two_ordinary_native_endpoints"].items():
        row = item["address"]
        prior.exact(item["source"])
        points[label] = {"face": row["triangle"], "image": row["image_ref"], "pixel": row["pixel"],
                         "sha256": row["source_sha256"], "world": row["world"], "barycentric": row["barycentric"]}
    prior.ensure(points["current"]["face"] == 73242, "The actual prior model landing site changed")
    for case in ("main", "wind"):
        entry = earlier["pairs"][case]
        into = folder / case
        pairs[case] = {**entry, "gallery": prior.copy_exact(entry["gallery"], into / "GALLERY.json")}
        if entry.get("history_solver"):
            pairs[case]["history_solver"] = prior.copy_exact(entry["history_solver"], into / "HISTORY_WORLD.npz")
    path = folder / "CALIBRATION.json"
    prior.fixed(path, {"pairs": pairs, "points": {"main": points}, "prior_readback": prior.pin(READBACK_091),
                       "casebook": prior.pin(folder / "CASEBOOK.json"), "private_operator_strength": "moderate"})
    return path


def guided(generation, product, case):
    path = stage()
    prior.SOURCES = path
    ordinary = prior.ordinary
    ordinary.ROOT = ROOT
    ordinary.PROGRAM = prior.ARCHIVAL_PROGRAM
    ordinary.exact_pair, ordinary.reviewed_trial, ordinary.observe = prior.compare, prior.trial, observe_calibration
    arm = "A" if prior.read(product)["product"]["commit"] == A else "B"
    return ordinary.exercise(generation, arm, case, prior.read(path)["pairs"][case], product,
                             "save" if case == "main" else "readonly")


def observe_calibration(rpc, leaf, session, sources, case):
    ordinary = prior.ordinary
    if case == "wind":
        return ordinary.prior090.regions(rpc, leaf, session, sources, case, "B", False)
    box = {"x1": 970, "y1": 525, "x2": 1035, "y2": 600}
    arguments = {"op": "compare_reference", "session_id": session,
                 "target": {"source": "current", "view": "front", "box": box},
                 "reference": {"source": "historical", "view": "front", "box": box},
                 "feature": "horizontal_relief", "measurement_detail": "points", "include_originals": True}
    body = ordinary.invoke(rpc, leaf, "ACTUAL_GALLERY_AND_INITIAL_BOX", arguments)
    prior.ensure(body["status"] == "regional_reference_compared" and body["writes"] == 0,
                 "Ordinary first regional read did not return read-only evidence")
    return {"initial_region": prior.pin(leaf / "ACTUAL_GALLERY_AND_INITIAL_BOX.json")}


def bilateral(generation, product):
    sys.path.insert(0, str(VERIFY / "m6_plugin_refine_opposite_eye_entry_049"))
    import run049 as old

    old.ROOT = ROOT
    old.SESSION = "calibration-bilateral-092"
    old.CASES = ("base",)
    package = prior.read(product)
    old.product.ROOT, old.product.SOURCE, old.product.SESSION = ROOT, Path(package["path"]), old.SESSION
    old.product.connect_helpers()
    old.ordinary.ROOT, old.ordinary.SESSION, old.ordinary.PREV.STD.ROOT = ROOT, old.SESSION, ROOT
    old.stock.SESSION = old.SESSION
    source = old.product.repair.verify_product(A)
    prior.ensure(source == package["product"], "Independent verification of production identity changed")
    dossier = RUNS / "M6-PLUGIN-REFINE-OPPOSITE-EYE-ENTRY-049/registration/DOSSIER.json"
    out, reg, stages = old.setup_directory(generation, "B", source, dossier)
    leaf, row, native = stages["base"]
    old.execute(leaf, row, reg, native, "base", arm="B", source=source, dossier=dossier)
    return bilateral_readback(out)


def bilateral_readback(out):
    original = out / "base/RESULT.json"
    result = prior.read(original)
    body = result.get("business", {}).get("opposite_eye", {}).get("query", {}).get("body", {})
    prior.fixed(out / "CALIBRATION_092.json", {"actual": prior.pin(original), "status": result["status"],
                "opposite_eye_body": body, "same_draft_exclusively_read_only": True})
    return result["status"] == "readback_complete" and bool(body.get("opposite_eye_comparison"))


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("route", choices=("stage", "artec", "wind-cross", "wind-bilateral", "audit-bilateral"))
    cli.add_argument("--generation", default="calibration_001")
    cli.add_argument("--product", type=Path, default=ROOT / "product_091_A/PRODUCT.json")
    args = cli.parse_args()
    if args.route == "stage":
        print(prior.pin(stage()))
    elif args.route == "audit-bilateral":
        raise SystemExit(int(not bilateral_readback(ROOT / "ordinary" / args.generation)))
    else:
        products = (A,) if args.route == "wind-bilateral" else (A, B)
        prior.ensure(prior.read(args.product)["product"]["commit"] in products, "Exact calibration product required")
        passed = (bilateral(args.generation, args.product) if args.route == "wind-bilateral"
                  else guided(args.generation, args.product, "main" if args.route == "artec" else "wind"))
        raise SystemExit(int(not passed))
