"""Verify equal exterior localization, native edit, and output after one optimization."""
from __future__ import annotations

from statistics import median
from pathlib import Path

import numpy as np
from PIL import Image

from run_engineering import RAW, checked, identity, read, save


def without_fields(value, *fields):
    return {k: v for k, v in value.items() if k not in fields}


def check_pair(a, b):
    ar, br = (read(checked(case["live"]["analysis"])) for case in (a, b))
    for item in (a, b):
        assert item["case"] == a["case"] and item["input"]["sha256"] == a["input"]["sha256"]
        assert item["status"] != "error"
    assert without_fields(ar, "timings_ns", "source_uid") == without_fields(br, "timings_ns", "source_uid")
    if "proposal" in a["live"] or "proposal" in b["live"]:
        proposals = [read(checked(case["live"]["proposal"])) for case in (a, b)]
        assert without_fields(proposals[0], "source_uid") == without_fields(proposals[1], "source_uid")
    if "after" in a:
        with np.load(checked(a["after"]["geometry"]), allow_pickle=False) as x, \
             np.load(checked(b["after"]["geometry"]), allow_pickle=False) as y:
            assert x.files == y.files and all(x[k].dtype == y[k].dtype and x[k].tobytes() == y[k].tobytes()
                                              for k in x.files)
        with Image.open(checked(a["after"]["front"])) as x, Image.open(checked(b["after"]["front"])) as y:
            assert x.mode == y.mode == "RGBA" and x.size == y.size and x.tobytes() == y.tobytes()
    else:
        assert "after" not in b and "saved" not in a["live"] and "saved" not in b["live"]
    return {"id": a["case"], "status": a["status"], "identical": True,
            "candidate_ns": [case["live"]["stage_ns"]["candidate_ns"] for case in (a, b)],
            "projection_compare_ns": [val["timings_ns"]["project_and_compare_ns"] for val in (ar, br)],
            "complete_ns": [case["complete_ns"] for case in (a, b)]}


def main():
    root = RAW / "engineering"
    paths = [root / label / "RESULT.json" for label in ("original_001", "optimized_001")]
    a, b = [read(path) for path in paths]
    assert read(checked(a["opening"]))["manifest"] == read(checked(b["opening"]))["manifest"]
    pairs = [check_pair(read(checked(x)), read(checked(y))) for x, y in zip(a["slots"], b["slots"], strict=True)]
    assert len(pairs) == 5
    summary = {k: [median(pair[k][i] for pair in pairs) for i in range(2)]
               for k in ("candidate_ns", "projection_compare_ns", "complete_ns")}
    report = {"status": "pass", "pairs": pairs, "median_ns": summary,
              "actual_engineering_wall_ns": [item["complete_ns"] for item in (a, b)],
              "inputs": [identity(p) for p in paths], "scope": "same inputs, decisions, local supports, source witnesses, "
              "sparse positions, independently reopened native arrays and complete rendered RGBA pixels"}
    print(save(root / "OPTIMIZATION.json", report))


if __name__ == "__main__":
    main()
