"""Seal the 096 implementation against its retained local evidence."""

from argparse import ArgumentParser
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("evidence_ledger", HERE.parent / "m6_plugin_first_call_models_008" / "seal.py")
ledger = module_from_spec(spec)
spec.loader.exec_module(ledger)
ledger.HERE = HERE
ledger.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-POSE-LOCAL-GARMENT-REPAIR-096")
ledger.INDEX = HERE / "EVIDENCE.json"
ledger.INVENTORY = ledger.RAW / "RAW_INVENTORY.json"
ledger.PARENT = "675db95ac5447686e7a08d42317dc5f5eebc8693"
ledger.CONTRACT = "046bf8305dd37139839b7be8054148fd3849aae1:docs/M6_PLUGIN_POSE_LOCAL_GARMENT_REPAIR_096_TASK.md"


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    options = cli.parse_args()
    if options.create:
        raw = ledger.RAW.resolve(strict=True)
        for name in options.create:
            evidence = (raw / name).resolve(strict=True)
            if not evidence.is_relative_to(raw) or not evidence.is_file():
                cli.error(f"Not a retained 096 input: {name}")
        print(ledger.create(options.create))
    ledger.verify()
