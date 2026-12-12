"""Compare the ordinary 100 forecasts with the meshes, packed colours and cold renders."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent / "m6_colour_surround_reference_100"))
from preflight import score
from cold_evidence import BASE, blender, box_mask, checked, digest, membership, read, rgb
from qualify import projected

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-COLOUR-SURROUND-REFERENCE-100")
SCENES = {
    "full": "b_f_005/texture",
    "half": "b_h_003/texture",
    "holdout": "b_t_005/holdout",
    "shared": "b_sh_003/shared",
}


def pixels(a, b, ref, mask):
    values = score(a, b, ref, mask)
    values.pop("mean_absolute_channel_error_reduction_dn")
    values["changed_pixels"] = values.pop("changed")
    values["max_channel_delta_8bit"] = values.pop("changed_max_dn")
    values["max_error_increase_dn"] = values.pop("max_new_error_dn")
    values["max_remaining_error_dn"] = int(np.abs(b[mask].astype(np.int16) - ref[mask]).max(initial=0))
    return values


def compare_views(body):
    report = body["surround_reference"]
    assert report["status"] == "measured"
    rows = {r["role"]: checked(r) for r in report["originals_delivery"]["files"]}
    assert len(rows) == 6
    measures = {}
    for role in ("front", "oblique"):
        expected = report["views"][role]
        sources = {state: rgb(rows[role + "_" + state]) for state in expected["rgb_sha256"]}
        assert {k: sha256(v.tobytes()).hexdigest() for k, v in sources.items()} == expected["rgb_sha256"]
        a, b, ref = [sources[state] for state in ("source", "candidate", "registered_reference")]
        assert a.shape == b.shape == ref.shape == (1440, 1440, 3)
        masks = {"whole": np.ones(a.shape[:2], dtype=bool)}
        if role == report["selected_photo_role"]:
            mask = box_mask(a.shape[:2], body["selection"]["box"])
            masks.update(inside_box=mask, outside_box=~mask)
        regions = {label: pixels(a, b, ref, m) for label, m in masks.items()}
        assert regions == expected["regions"], (role, regions)
        witness = expected["witness"]
        if witness:
            x, y = witness["xy_top_left"]
            assert masks[witness["region"]][y, x]
            for key, image in sources.items():
                assert witness[key + "_rgb8"] == image[y, x].tolist()
        measures[role] = {"regions": regions, "rgb_sha256": expected["rgb_sha256"]}
    return measures


def other_object_pixels(world, view, before, after):
    xy = projected(np.asarray(world), view)
    centre = xy.mean(axis=0)
    xy = xy[np.argsort(np.arctan2(xy[:, 1] - centre[1], xy[:, 0] - centre[0]))]
    y, x = np.ogrid[:before.shape[0], :before.shape[1]]
    mask = np.ones(before.shape[:2], dtype=bool)
    for a, b in zip(xy, np.roll(xy, -1, axis=0)):
        dx, dy = b - a
        mask &= dx * (y + .5 - a[1]) - dy * (x + .5 - a[0]) > np.hypot(dx, dy)
    assert mask.any() and np.array_equal(before[mask], after[mask])
    return int(mask.sum())


def inspect(label, slot, tmp):
    folder = ROOT / "engineering" / slot
    outcome = read(folder / "RESULT.json")
    forecast = read(checked(outcome["assessment"]))["value"]
    views = compare_views(forecast)
    base = read(ROOT / "fixture/release_001/PUBLIC.json")["cases"]
    if label == "holdout":
        registration = read(ROOT / "intake/INPUTS.json")["independent_patch"]["manifest"]
        base = read(checked(registration))["cases"]
    spec = base[folder.name]
    source = checked(outcome["asset"])
    assert digest(source) == spec["blend"]["sha256"]
    saved = label in ("holdout", "shared")
    directory = folder / ("delivery" if saved else "qa_independent_preview")
    trial, = directory.glob("*.blend")
    original_hash = digest(trial)
    allowed = set(spec["writable_faces"]) - set(spec["protected_faces"])
    blender(BASE / "cold.py", dict(source=str(source), trial=str(trial), allowed=sorted(allowed)), tmp)
    cold = read(tmp / "cold.json")
    atlas = rgb(checked(spec["colour_source"]["current"]["image"]))
    target = rgb(checked(spec["colour_source"]["reference"]["image"]))
    difference = np.argwhere((atlas != target).any(axis=2))
    materials = list(cold["native_slot_sources"].values())
    for entry in materials:
        assert np.array_equal(rgb(tmp / (entry["original"] + ".png")), atlas)
    corrected, = [rgb(tmp / (v["correction"] + ".png")) for v in materials if "correction" in v]
    changed = (corrected != atlas).any(axis=2)
    assert np.array_equal(corrected[changed], target[changed])
    proposed = {tuple(reversed(item["texel_top_left"])): set(item["native_faces"])
                for item in forecast["footprint"]["proposed"]}
    assert set(map(tuple, np.argwhere(changed))) == set(proposed)
    assert set.union(*proposed.values()) == set(cold["material_slot_changed_faces"]) <= allowed
    selection = forecast["selection"]["box"]
    with np.load(tmp / "mesh.npz", allow_pickle=False) as raw:
        transform = raw["world"]
        points = raw["xyz"].astype(float) @ transform[:3, :3].T + transform[:3, 3]
        mesh = dict(uv=raw["uv"], tri=raw["faces"], world=points)
        footprints, _, _ = membership(mesh, spec, difference, selection, atlas.shape[:2])
    selected = [item for item in footprints if changed[item["y"], item["x"]]]
    assert len(selected) == len(proposed)
    for cell in selected:
        assert cell["eligible"] and cell["margin"] >= 2
        assert set(cell["faces"]) == proposed[cell["y"], cell["x"]]
    images = {row["role"]: checked(row) for row in outcome["review_originals"]}
    predicted = {row["role"]: checked(row) for row in outcome["forecast_originals"]}
    for role, key in (("front", "front"), ("oblique", "target_angle")):
        off, on, back = [rgb(tmp / f"{state}_{role}.png") for state in ("off", "on", "back_on")]
        assert np.array_equal(on, back)
        assert np.array_equal(off, rgb(checked(spec["views"][role]["file"])))
        for phase, state, array in (("before", "source", off), ("preview", "candidate", on)):
            ordinary = images[key + "_" + phase]
            assert ordinary.read_bytes() == predicted[role + "_" + state].read_bytes()
            assert np.array_equal(array, rgb(ordinary))
            assert sha256(array.tobytes()).hexdigest() == views[role]["rgb_sha256"][state]
        if label == "shared":
            views[role]["shared_user_preserved_pixels"] = other_object_pixels(
                cold["shared_world"], spec["views"][role], off, on,
            )
        else:
            health = rgb(checked(base["healthy"]["views"][role]["file"]))
            assert np.array_equal(health, rgb(predicted[role + "_registered_reference"]))
            views[role]["source_different_from_healthy"] = int((off != health).any(axis=2).sum())
    assert digest(trial) == original_hash and checked(outcome["asset"]) == source
    return dict(
        path=str(trial), sha256=original_hash, saved=saved, version=read(checked(outcome["product"]))["product"]["commit"],
        native_identity=cold["geometry"], face_ids=cold["material_slot_changed_faces"],
        changed_texels=len(proposed), atlas_difference=len(difference), box=selection,
        minimum_inset_pixels=min(item["margin"] for item in selected), views=views,
    )


if __name__ == "__main__":
    results = {}
    for label, slot in SCENES.items():
        with TemporaryDirectory(prefix="m6-100-independent-") as folder:
            results[label] = inspect(label, slot, Path(folder))
        print(label, results[label]["changed_texels"], flush=True)
    (HERE / "COLD.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8", newline="\n")
