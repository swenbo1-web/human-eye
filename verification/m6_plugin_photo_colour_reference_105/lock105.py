"""Bind the public inputs, one optical exclusion rule and actual ordinary results before disclosure."""
import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-REFERENCE-105")
FINAL = "47467a3e5fae2702d3c175e4c47f76ad36527012"


def read(path):
    return json.loads((ROOT / path).read_bytes())


def digest(path):
    with (ROOT / path).open("rb") as reader:
        return hashlib.file_digest(reader, "sha256").hexdigest()


def forecast(name, rel, prior=None):
    data = read(rel)["value"]
    scores = data["surround_reference"]
    assert scores["status"] == "measured" and scores["photo_estimate"]
    with np.load(ROOT / "estimates/v1public" / f"{name}.npz", allow_pickle=False) as file:
        table = file["interior"]
    assert data["photo_estimate"]["correction_sha256"] == hashlib.sha256(table.tobytes()).hexdigest()
    fp = data["footprint"]
    subset = sorted(p["texel_top_left"] for p in fp["proposed"])
    assert len(subset) == len(set(map(tuple, subset))) == fp["proposed_texels"]
    assert len(subset) == scores["material"]["proposed_texels"]
    exclusion = scores.get("restriction", {})
    if prior:
        orig = read(prior)["value"]
        assert sorted(subset + exclusion.get("drop_xy", [])) == sorted(
            p["texel_top_left"] for p in orig["footprint"]["proposed"])
        first = exclusion.get("initial_views", scores["views"])
        for view, row in first.items():
            assert row["rgb_sha256"] == orig["surround_reference"]["views"][view]["rgb_sha256"]
    return dict(forecast=rel, sha256=digest(rel), reason=data["reason"], measured_only=True,
                ticket=bool(data.get("assessment_ref")), initial=len(table), proposed=subset,
                exclusion=exclusion.get("drop_xy", []),
                views={k: row["rgb_sha256"] for k, row in scores["views"].items()})


def make_lock(hold=None):
    pins = ["product_B2/PRODUCT.json", "estimates/v1public/DEVELOPMENT.json",
            "fixture/SCORING_PRESET.json", "source/PUBLIC_002.json"]
    assert read(pins[0])["product"]["commit"] == FINAL
    outputs = {}
    if hold:
        pins += ["B_LOCK.json", "source/HOLDOUT.json", "estimates/v1public/HOLDOUT.json"]
        outputs["holdout"] = forecast("holdout", "engineering/" + hold + "/FORECAST.json")
    else:
        assert not (ROOT/"source/HOLDOUT.json").exists()
        for name in ("artec", "lee"):
            base = f"engineering/b_{name}"
            prior = base + "_001/texture/FORECAST.json"
            outputs[name] = {"first": forecast(name, prior),
                             "final": forecast(name, base + "_002/texture/FORECAST.json", prior)}
    path = ROOT / ("TEST_LOCK.json" if hold else "B_LOCK.json")
    data = {"frozen_unix_ns": time.time_ns(), "product": FINAL, "image_basis": "public RGB8 old pair only",
            "rule": "One exclusion by all guarded projected uses near any worsened channel. Recheck both whole images once. No relaxation.",
            "sha256": {p: digest(p) for p in pins}, "outputs": outputs}
    with path.open("x", encoding="utf-8") as writer:
        json.dump(data, writer, ensure_ascii=False, sort_keys=True, indent=2)
    print(path, digest(path))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--holdout")
    make_lock(parser.parse_args().holdout)
