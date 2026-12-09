"""Repeat the real 091 Artec selection in a private ordinary session and revert."""
from argparse import ArgumentParser
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
VERIFY = HERE.parent
sys.path.insert(0, str(VERIFY / "m6_plugin_restoration_reference_choice_092"))
import calibration092 as prior

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-TRANSITION-DOSE-093")
A = "5b425faa44f5cfffc8be9c81f475afe3c5b49cdd"
B = "26b3f32883548cb24eec5f5ada8c160c4e968973"


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--wind-product", type=Path)
    args = cli.parse_args()
    prior.ROOT = ROOT
    if args.wind_product is not None:
        if prior.prior.read(args.wind_product)["product"]["commit"] != B:
            cli.error("The fixed recovery product is required for the Wind reading")
        return prior.guided("wind_001", args.wind_product, "wind")
    fixed = prior.stage()
    source = prior.prior.read(fixed)
    tool = prior.prior.ordinary
    tool.ROOT, tool.PROGRAM = ROOT, prior.prior.ARCHIVAL_PROGRAM
    prior.prior.SOURCES = fixed
    tool.exact_pair, tool.reviewed_trial, tool.observe = prior.prior.compare, prior.prior.trial, prior.observe_calibration
    product = prior.prior.export(ROOT / "product_092_A/PRODUCT.json", A)
    return tool.exercise("artec_001", "A", "main", source["pairs"]["main"], product, "revert")


if __name__ == "__main__":
    raise SystemExit(int(not main()))
