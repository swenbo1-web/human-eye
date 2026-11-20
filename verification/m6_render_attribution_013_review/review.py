"""Independently verify the four Spot geometries, their rendered images and the contrasts."""

from argparse import ArgumentParser
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image


def read(path):
    return json.loads(path.read_bytes())


def bound(ref):
    path = Path(ref["path"]).resolve()
    data = path.read_bytes()
    assert len(data) == ref["bytes"] and hashlib.sha256(data).hexdigest() == ref["sha256"]
    return path


def native(readback_path):
    with np.load(readback_path, allow_pickle=False) as data:
        coords = data["vertices_local"]
        assert coords.dtype == np.float32
        return coords.view(np.uint32)


def rgb(path):
    with Image.open(path) as image:
        assert image.size == (640, 640)
        return np.array(image.convert("RGB"), dtype=np.int16)


def contrast(scores):
    with_damage_a = scores["AB"] - scores["AA"]
    with_damage_b = scores["BB"] - scores["BA"]
    return dict(scores=scores, normal_change_at_damage_A=with_damage_a, normal_change_at_damage_B=with_damage_b,
                damage_change_at_normal_A=scores["BA"] - scores["AA"],
                damage_change_at_normal_B=scores["BB"] - scores["AB"], interaction=with_damage_b - with_damage_a)


def review(stage):
    prior = stage.parent / "m6_local_repair_pair_012"
    seal = read(prior / "SEALED_PAIR.json")
    configurations = read(stage / "CONFIGURATIONS.json")["configurations"]
    renders = read(stage / "RENDERS.json")
    base = native(bound(seal["sources"]["initial"]["readback"]))
    truth = read(bound(seal["private_truth_descriptor"]))
    damage = np.any(base != native(bound(truth["readback"])), axis=1)
    with np.load(bound(seal["public_packet"]), allow_pickle=False) as data:
        editable = np.isin(data["source_ids"], data["I_ids"])
    assert np.all(editable[damage])
    healthy = editable & ~damage
    donors = {name: native(bound(state["readback"])) for name, state in seal["candidates"].items()}
    references = {view["role"]: view for view in seal["sources"]["reference"]}
    scores = {view: {} for view in references}
    endpoints_equal = 0
    for state, sources in configurations.items():
        render = read(bound(renders["render_traces"][state]["receipt"]))
        reader = read(bound(sources["receipt"]))
        assert reader["input_unchanged"] and not reader["writer_arrays_or_receipts_read"]
        assert bound(reader["input_blend"]) == bound(render["current_blend"]) == bound(sources["blend"])
        assert bound(reader["readback_npz"]) == bound(sources["readback"])
        actual = native(bound(sources["readback"]))
        expected = base.copy()
        expected[damage] = donors[state[0]][damage]
        expected[healthy] = donors[state[1]][healthy]
        np.testing.assert_array_equal(actual, expected)
        native_render = {view["specification"]["name"]: view for view in render["views"]}
        for view in renders["images"][state]:
            role = view["role"]
            reference = references[role]
            assert view["camera"] == reference["camera"]
            reference_pixels = rgb(bound(reference["image"]))
            image = rgb(bound(view["image"]))
            np.testing.assert_array_equal(image, rgb(bound(native_render[role]["image"])))
            if state[0] == state[1]:
                archive = prior / "private/candidates" / state[0] / "images" / (role + ".png")
                np.testing.assert_array_equal(image, rgb(archive))
                endpoints_equal += 1
            scores[role][state] = int(np.abs(image - reference_pixels).sum(dtype=np.int64))
    assert len(references) == 2 and set(configurations) == {"AA", "AB", "BA", "BB"} and endpoints_equal == 4
    result = {view: contrast(table) for view, table in scores.items()}
    result["combined"] = contrast({state: sum(row[state] for row in scores.values()) for state in configurations})
    return dict(damage=int(damage.sum()), healthy=int(healthy.sum()), outside=int((~editable).sum()),
                exact_endpoints=endpoints_equal, per_state_channel_samples=len(references) * reference_pixels.size,
                attribution=result)


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("stage", type=Path)
    args = parser.parse_args()
    print(json.dumps(review(args.stage.resolve()), indent=2, allow_nan=False))
