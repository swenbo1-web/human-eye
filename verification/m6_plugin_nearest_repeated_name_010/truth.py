"""Recompute the changing 010 targets over the byte-bound, independently reopened 001 geometry."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
RUNS = Path("D:/HumanEye/runs")
RAW = RUNS / "M6-PLUGIN-NEAREST-REPEATED-NAME-010"
SOURCE = RUNS / "M6-PLUGIN-FIRST-ANSWER-001/fixtures"
CONTRACT = "65c074ec89727bf68525e1a0a82b943178a7c9f3"
EXPECTED_SOURCE_FREEZE = {
    "truth": "106f5b126ede02dd321081a420282e52d4fd9d526f9b55f53e07f328cc7f7287",
    "native_ready": "409d3ecf2d03ac7a5b35178c745f9b0834aac613b0207ee7180d847426bca36d",
}
ORDER = (
    ("X1", "X1", "Ivo_952", "AB"),
    ("Y1", "Y", "Obj_003", "BA"),
    ("X2", "X2", "Ivo_952", "BA"),
    ("Y2", "Y", "Obj_008", "AB"),
    ("X3", "X3", "Asha_886", "BA"),
    ("Y3", "Y", "Obj_017", "AB"),
    ("X4", "X4", "Venu_682", "AB"),
    ("Y4", "Y", "Obj_021", "BA"),
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as file:
        sha = hashlib.file_digest(file, "sha256").hexdigest()
    return {"path": str(path), "sha256": sha, "bytes": path.stat().st_size}


def checked(ref):
    actual = pin(ref["path"])
    require(all(actual[k] == ref[k] for k in ("sha256", "bytes")), f"source changed: {actual['path']}")
    return Path(actual["path"])


def read(path):
    return json.loads(Path(path).read_bytes())


def save(path, document):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as file:
        json.dump(document, file, ensure_ascii=False, indent=2, allow_nan=False)
        file.write("\n")
    return pin(path)


def load_oracle(path):
    spec = importlib.util.spec_from_file_location("existing_native_fixture_oracle", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def construct():
    start = perf_counter_ns()
    frozen_path = SOURCE / "FREEZE.json"
    frozen = read(frozen_path)
    require(frozen["status"] == "pass" and frozen["model_turns"] == 0, "not the original 001 geometry freeze")
    for key, expected in EXPECTED_SOURCE_FREEZE.items():
        require(frozen[key]["sha256"] == expected, f"incorrect source pin: {key}")
        checked(frozen[key])
    ready = read(checked(frozen["native_ready"]))
    require(ready["saved_then_independent_reopen"], "no independent reopen")
    prep = read(checked(ready["plan"]))
    oracle_source = checked(frozen["truth_code"])
    oracle = load_oracle(oracle_source)
    original_source = {key: pin(checked(prep[key])) for key in
                       ("assembly_source", "assembly_original_native", "independent_oracle")}
    reopened = read(checked(ready["native_reopen"]))
    build = read(checked(ready["native_save"]))
    stdout = checked(reopened["stdout"]).read_text(encoding="utf-8")
    require(reopened["returncode"] == build["returncode"] == 0
            and reopened["start_ns"] >= build["complete_ns"]
            and "readback" in reopened["argv"], "invalid original native process order")
    cases, assets = {}, {}
    for case_id, label, target, arm_order in ORDER:
        original_asset = ready["assets"][label]
        path = checked(original_asset)
        source_native = ready["native"][label]
        native = read(checked(source_native))
        require(Path(native["asset"]).resolve() == path and str(path) in stdout, "reopened asset not bound")
        require(native["background"] and native["frame"] == 1 and native["subframe"] == 0
                and native["scale"] == 1.0 and target in native["objects"], "wrong native frame, units, or target")
        family = "B02" if label == "Y" else "X"
        solved = oracle.evaluate({"target": target, "family": "Y" if label == "Y" else "X", "kind": "named"},
                                 native, prep)
        require(solved["expected_other_objects"] == (23 if label == "Y" else 5),
                "wrong full visible competitor domain")
        cases[case_id] = {
            **solved, "asset_label": label, "family": family, "kind": "named", "arm_order": arm_order,
            "unit": "mm", "precision": 3, "competitors": sorted(set(native["objects"]) - {target}),
            "asset": original_asset, "native": source_native, "frame": native["frame"],
            "subframe": native["subframe"], "scale": native["scale"],
        }
        assets[label] = original_asset
    require(len(cases["X3"]["nearest_all"]) == 2, "X3 tie lost")
    require(cases["X1"]["nearest_all"] != cases["X2"]["nearest_all"], "same-name switch does not discriminate")
    return {
        "contract": CONTRACT, "status": "pass", "cases": cases, "assets": assets,
        "prior_freeze": pin(frozen_path), "prior_reopen": ready["native_reopen"],
        "prior_native_ready": frozen["native_ready"], "source_oracle": pin(oracle_source),
        "exact_primitive_oracle": original_source["independent_oracle"], "assembly_original_source": original_source,
        "private": True, "model_calls": 0, "elapsed_ns": perf_counter_ns() - start,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=RAW / "truth/TRUTH.json")
    args = parser.parse_args()
    print(save(args.out, construct()))

