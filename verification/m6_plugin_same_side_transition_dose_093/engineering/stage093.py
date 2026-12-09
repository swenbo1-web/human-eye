"""Freeze the public Lee registration and exact permitted doses without loading its scores."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys


VERIFY = Path(__file__).resolve().parents[2]
REPO = VERIFY.parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-TRANSITION-DOSE-093")
PREV = ROOT.with_name("M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092")
BASE = ROOT / "engineering_inputs"
INDEX = BASE / "LEE_READY_093.json"
A = "5b425faa44f5cfffc8be9c81f475afe3c5b49cdd"
PRODUCT = ROOT / "product_A/PRODUCT.json"
BASE_OBJECT = "880bbc8b509a79acc96073d57a003f06699e49f7:verification/m6_same_side_transition_dose_093/BASELINE.json"

sys.path.insert(0, str(VERIFY / "m6_plugin_restoration_reference_choice_092/engineering"))
from stage092 import copy, ensure, exact, pin, put, read


def fixed(path, value):
    if path.is_file():
        ensure(read(path) == value, f"Frozen public evidence has changed: {path}")
        return pin(path)
    return put(path, value)


def fixed_copy(record, dest):
    exact(record)
    result = pin(dest) if dest.is_file() else copy(record, dest)
    ensure(all(result[k] == record[k] for k in ("sha256", "bytes")), "Private input copy changed")
    return result


def export(commit, product):
    sys.path.insert(0, str(VERIFY / "m6_plugin_eye_surface_reconstruction_066"))
    from run066 import export_product
    if not product.is_file():
        export_product(commit, product.parent)
    ensure(read(product)["product"]["commit"] == commit, "The required fixed product differs")
    return product


def stage():
    BASE.mkdir(parents=True, exist_ok=True)
    content = subprocess.check_output(["git", "show", BASE_OBJECT], cwd=REPO)
    baseline = json.loads(content)
    frozen = BASE / "BASELINE.json"
    if not frozen.exists():
        with frozen.open("xb") as stream:
            stream.write(content)
    ensure(frozen.read_bytes() == content, "Raw contract baseline changed")
    old_index = PREV / "engineering_inputs/LEE_READY.json"
    old_receipt = pin(old_index)
    expected = baseline["verified_092_inputs"]["engineering_inputs/LEE_READY.json"]
    ensure(old_receipt["sha256"] == expected, "The prior public Lee registration changed")
    data = read(old_index)
    points = data["points"]
    permit = deepcopy(data["public_permit"])
    source_stamps = baseline["lee_scene_sha256"]
    ensure(len(permit["licensed"]) == 30 and data["eligible_for_configured_write_trial"]
           and permit["peak_mm"] == .6 and permit["direction"] == [0., 0., 1.]
           and all(points[k]["face"] == 6873 and points[k]["two_view"] for k in "ab"),
           "The original visible point, write permit, direction or statutory caps changed")
    sources = {}
    for key, name in (("a", "source"), ("b", "known_history"), ("c", "relit")):
        source = deepcopy(data["sources"][key])
        ensure(source["source"]["sha256"] == source_stamps[name], "Scene identity differs")
        folder = ROOT / "fixture" / key
        folder.mkdir(parents=True, exist_ok=True)
        for member, leaf in (("source", "INPUT.blend"), ("native", "NATIVE.npz")):
            source[member] = fixed_copy(source[member], folder / leaf)
        for role, view in source["views"].items():
            view["file"] = fixed_copy(view["file"], folder / f"{role}.png")
        sources[key] = source
    history = fixed_copy(data["history_solver"], ROOT / "fixture/b/HISTORY_WORLD.npz")
    permit["references"] = [{"name": permit["references"][0]["name"], **history}]
    galleries = {}
    for lane, current in (("same_side", "a"), ("healthy", "b"), ("relit", "c")):
        gallery = ROOT / "fixture" / f"{lane}_GALLERY.json"
        active = deepcopy(sources[current])
        if lane == "healthy":
            # Same source and bytes, two independently addressable image roles.
            for view in active["views"].values():
                identity = "093-healthy-current:" + view["image_ref"]
                view["image_ref"] = "reference-image:" + sha256(identity.encode()).hexdigest()
        galleries[lane] = fixed(gallery, {"cases": {"registered": {"sources": {
            "current": active, "historical": sources["b"]}}}})
    gallery = ROOT / "fixture/opposite_GALLERY.json"
    galleries["opposite"] = fixed(gallery, {"cases": {"registered": {"sources": {
        "current": sources["a"]}}}})
    # The prior camera, mesh witnesses and permit remain verbatim except for copied paths.
    doses = baseline["lee_cold_baseline"]
    packet = {"galleries": galleries, "sources": sources, "points": points,
              "public_registration": data["public_registration"], "public_permit": permit,
              "history_solver": history, "old_scope_pin": old_receipt, "frozen_baseline": pin(frozen),
              "eligible_for_configured_write_trial": True, "differing_cold_input_has_no_policy_effect": True,
              "native_display": data["native_display"], "dose_choices": {
                  "B_peak": {"total_mm": doses["total_scene_mm"], "peak_mm": doses["peak_scene_mm"]},
                  "B_total": {"total_mm": doses["total_scene_mm"], "peak_mm": doses["existing_tool_peak_scene_mm"]}},
              "selection": "Same authorized same-side source and exact front material point, fixed before B. "
                           "Public fit/held sets are the original registration; scoring faces and lines are not inputs."}
    return fixed(INDEX, packet)


if __name__ == "__main__":
    print(stage(), flush=True)
