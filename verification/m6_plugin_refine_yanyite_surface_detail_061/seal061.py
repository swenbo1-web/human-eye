"""Seal one Yanyite trial and the separately kept private scoring archive."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


HERE = Path(__file__).resolve().parent
template = HERE.parent / "m6_plugin_refine_yanyite_patch_060" / "seal060.py"
loader = spec_from_file_location("detail_evidence", template)
previous = module_from_spec(loader)
loader.loader.exec_module(previous)
seal = previous.seal
seal.HERE = HERE
seal.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-YANYITE-SURFACE-DETAIL-061")
seal.INDEX, seal.INVENTORY = HERE / "EVIDENCE.json", seal.RAW / "RAW_INVENTORY.json"
seal.PARENT = "fa354e9386b568a75f25a74a4c4d54612de14b28"
seal.CONTRACT = (
    "4b2b8af0387ebee56c436b5d3eaccbe47b3581f1:docs/M6_PLUGIN_REFINE_YANYITE_SURFACE_DETAIL_061_TASK.md"
)
PRIVATE = seal.RAW.with_name(seal.RAW.name + "-PRIVATE-SCORE")
PRIVATE_INVENTORY = PRIVATE / "RAW_INVENTORY.json"
AREA = "one research-only render, geometry, live held trial and independent reopen"
PRIVATE_AREA = "fixed public holdout independently scored after the native saved-stage proof"
PRIVATE_PRIMARY = ("method/SYNTHETIC_001.json", "method/LIN_SYNTHETIC_001.json",
                   "method/WITNESS_SYNTHETIC_001.json", "baseline/BASELINE_001.json",
                   "baseline/ACTUAL_SCORE_001.json")


def primary(root, relatives):
    return {name: seal.pin(previous.check_path(root, name)) for name in relatives}


def domains():
    return ((seal.RAW, seal.INVENTORY, AREA, "inventory"),
            (PRIVATE, PRIVATE_INVENTORY, PRIVATE_AREA, "private_inventory"))


def create(relative):
    ordinary = primary(seal.RAW, relative)
    private = primary(PRIVATE, PRIVATE_PRIMARY)
    manifests = {}
    for root, document, description, tag in domains():
        manifests[tag] = seal.save(document, previous.inventory(root, document, description))
    seal.save(seal.INDEX, {"cycle_id": seal.RAW.name, "parent": seal.PARENT, "contract": seal.CONTRACT, **manifests,
                          "source_files": previous.records(HERE, seal.INDEX), "primary_evidence": ordinary,
                          "independent_evidence": private})


def verify():
    index = seal.read(seal.INDEX)
    assert (index["parent"], index["contract"], index["cycle_id"]) == (seal.PARENT, seal.CONTRACT, seal.RAW.name)
    assert index["source_files"] == previous.records(HERE, seal.INDEX)
    assert index["primary_evidence"] == primary(seal.RAW, index["primary_evidence"])
    assert index["independent_evidence"] == primary(PRIVATE, PRIVATE_PRIMARY)
    for root, document, description, tag in domains():
        value = previous.inventory(root, document, description)
        assert value == seal.read(document) and seal.pin(document) == index[tag]
        print({"count": value["entries"], "bytes": value["file_bytes"], "inventory": index[tag]})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create", nargs="+")
    options = parser.parse_args()
    if options.create:
        create(options.create)
    verify()
