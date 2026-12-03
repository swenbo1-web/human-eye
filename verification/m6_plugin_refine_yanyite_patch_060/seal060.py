"""Seal the ordinary stop evidence and the separate private native scoring inputs."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

HERE = Path(__file__).resolve().parent
template = HERE.parent / "m6_plugin_first_call_models_008" / "seal.py"
loader = spec_from_file_location("yanyite_patch_evidence", template)
seal = module_from_spec(loader)
loader.loader.exec_module(seal)
seal.HERE = HERE
seal.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-YANYITE-PATCH-060")
seal.INDEX, seal.INVENTORY = HERE / "EVIDENCE.json", seal.RAW / "RAW_INVENTORY.json"
seal.PARENT = "94616c66515020a1cae00e46869bb7e9c76ef7c2"
seal.CONTRACT = (
    "aef670ccdf3279d4768683b866a38e7fad61f6c8:docs/M6_PLUGIN_REFINE_YANYITE_PATCH_060_TASK.md"
)
PRIVATE = seal.RAW.with_name(seal.RAW.name + "-PRIVATE-SCORE")
PRIVATE_INVENTORY = PRIVATE / "RAW_INVENTORY.json"
archive_records = seal.records


def records(root, exclude):
    return [row for row in archive_records(root, exclude)
            if root != seal.RAW or row["relative"] != "coordination/COMPLETION_CALLBACK.json"]


def inventory(root, document, label):
    files = records(root, document)
    return {"cycle_id": seal.RAW.name, "scope": label, "files": files, "entries": len(files),
            "file_bytes": sum(row["bytes"] for row in files)}


def check_path(root, relative):
    path = (root / relative).resolve(strict=True)
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError(f"Outside the evidence archive: {relative}")
    return path


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    args = cli.parse_args()
    ordinary_scope = "public intent, actual Blender and ordinary write-free control evidence"
    private_scope = "independent native readback and scoring diagnostics, after the public freeze"
    private_checks = ("method/SYNTHETIC_001.json", "diagnostic_001/GEOMETRY_DIAGNOSTIC.json")
    if args.create:
        primary = {relative: seal.pin(check_path(seal.RAW, relative)) for relative in args.create}
        seal.save(PRIVATE_INVENTORY, inventory(PRIVATE, PRIVATE_INVENTORY, private_scope))
        seal.save(seal.INVENTORY, inventory(seal.RAW, seal.INVENTORY, ordinary_scope))
        seal.save(seal.INDEX, {"cycle_id": seal.RAW.name, "parent": seal.PARENT, "contract": seal.CONTRACT,
                              "inventory": seal.pin(seal.INVENTORY), "private_inventory": seal.pin(PRIVATE_INVENTORY),
                              "source_files": records(HERE, seal.INDEX), "primary_evidence": primary,
                              "independent_evidence": {name: seal.pin(check_path(PRIVATE, name)) for name in private_checks}})
    index = seal.read(seal.INDEX)
    assert (index["parent"], index["contract"], index["cycle_id"]) == (seal.PARENT, seal.CONTRACT, seal.RAW.name)
    assert index["source_files"] == records(HERE, seal.INDEX)
    for root, key in ((seal.RAW, "primary_evidence"), (PRIVATE, "independent_evidence")):
        for relative, pin in index[key].items():
            assert seal.pin(check_path(root, relative)) == pin
    for root, document, label, key in ((seal.RAW, seal.INVENTORY, ordinary_scope, "inventory"),
                                      (PRIVATE, PRIVATE_INVENTORY, private_scope, "private_inventory")):
        actual = inventory(root, document, label)
        assert seal.read(document) == actual and seal.pin(document) == index[key]
        print({"entries": actual["entries"], "bytes": actual["file_bytes"], "inventory": index[key]})
