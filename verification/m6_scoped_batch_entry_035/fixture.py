"""Bind the exact existing Yanyite task and independent conditional leaveout."""
from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PRIVATE = HERE / "private"
PRIOR = HERE.parent / "m6_same_frame_scoped_batch_034"
CYCLE = "M6-SCOPED-BATCH-ENTRY-035"
CONTRACT = "fe9af462b93e0aeae741ae668b154f6ea426d8d9"
PRODUCT = "ba79e2f1ca79f4651a3acaef90988fef9a1a9fc6"
BASE = "42c4a6b0aa6f841ad5b3c3e44e0dcf971d1a9d53"
FROZEN_034_SHA256 = "e52c9d575bc06da45bfac7e5cef4098027159ca34ad5cb6d07e4858f8f617b23"
ORDERS = ("AB", "BA") * 3


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj


prior = module("_fixed_034_inputs_035", PRIOR / "inputs.py")
pin, save, read, ver = prior.pin, prior.save, prior.read, prior.ver


def freeze():
    folder = PRIVATE / "inputs"
    folder.mkdir(parents=True)
    historical = PRIOR / "private" / "inputs" / "FROZEN.json"
    historical_ref = pin(historical)
    assert historical_ref["sha256"] == FROZEN_034_SHA256
    frozen = prior.load()
    assert frozen["product_base"] == PRODUCT and frozen["orders"] == list(ORDERS)
    contract_file = folder / "CONTRACT.md"
    with contract_file.open("xb") as stream:
        stream.write(subprocess.check_output(["git","show",CONTRACT+":docs/M6_SCOPED_BATCH_ENTRY_035_TASK.md"],cwd=ROOT))
    frozen.update(cycle_id=CYCLE, implementation_base=BASE, previous_frozen=historical_ref,
                  released_task_contract=pin(contract_file), live_listener="standard BlenderMCP Python add-on in GUI",
                  measure="first scoped MCP request written through final fully decoded business result",
                  repeat="Separate same product/GUI generation, repeat complete two-box task once",
                  condition_for_second_fixture="performance qualifies on old high/low task")
    save(folder/"FROZEN.json",frozen)


def load(kind="main"):
    f = read(PRIVATE/"inputs"/"FROZEN.json")
    for field in ("asset","terminal","previous_frozen","released_task_contract"):
        ver(f[field])
    if kind=="main":
        return f
    assert kind=="holdout"
    h = read(PRIVATE/"holdout"/"FROZEN.json")
    for field in ("asset","terminal","target","reference","frame","subframe","scale_length","objects","threshold_m"):
        assert h[field] == f[field], field
    return h


if __name__ == "__main__":
    freeze()
